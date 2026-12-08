"""Provider selection, GPU verification and automatic CPU recovery."""
import gc
import subprocess
import time
from domain import PROFILES


def cuda_free_mb():
    try:
        result = subprocess.run(['nvidia-smi', '--id=0', '--query-gpu=memory.free', '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=5, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), check=True)
        return int(result.stdout.strip().splitlines()[0])
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def select_provider(mode, available, free_mb=None):
    if mode == 'cpu':
        return 'CPUExecutionProvider'
    if mode == 'cuda':
        if 'CUDAExecutionProvider' not in available:
            raise RuntimeError('CUDA kullanılamıyor. ONNX Runtime GPU ve uyumlu CUDA/cuDNN kurulumu gerekiyor.')
        return 'CUDAExecutionProvider'
    if 'CUDAExecutionProvider' in available and (free_mb is None or free_mb >= 1536):
        return 'CUDAExecutionProvider'
    if 'DmlExecutionProvider' in available:
        return 'DmlExecutionProvider'
    return 'CPUExecutionProvider'


class FaceEngine:
    def __init__(self, mode, emit, profile='balanced'):
        import onnxruntime as ort
        self.mode, self.emit = mode, emit
        self.profile = profile
        self.inference_count = 0
        self.inference_seconds = 0.
        self.last_report = 0.
        self.app = None
        self.reference = None
        if mode != 'cpu' and 'CUDAExecutionProvider' in ort.get_available_providers() and hasattr(ort, 'preload_dlls'):
            try:
                ort.preload_dlls(directory='')
            except Exception as exc:
                self.emit('log', f'CUDA kütüphaneleri önceden yüklenemedi: {exc}')
        provider = select_provider(mode, ort.get_available_providers(), cuda_free_mb() if mode == 'auto' else None)
        try:
            self._load(provider)
        except Exception as exc:
            if mode != 'auto' or provider == 'CPUExecutionProvider':
                raise
            self.emit('log', f'GPU başlatılamadı; CPU kullanılacak: {exc}')
            self._load('CPUExecutionProvider')

    def _load(self, provider):
        import onnxruntime as ort
        from insightface.app import FaceAnalysis
        self.app = None
        gc.collect()
        options = ort.SessionOptions()
        if provider == 'DmlExecutionProvider':
            options.enable_mem_pattern = False
            options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        providers = [provider]
        if provider != 'CPUExecutionProvider':
            providers.append('CPUExecutionProvider')
        model, size, _ = PROFILES[self.profile]
        app = FaceAnalysis(name=model, allowed_modules=['detection', 'recognition'], providers=providers, sess_options=options)
        app.prepare(ctx_id=-1 if provider == 'CPUExecutionProvider' else 0, det_size=(size, size))
        # ORT can silently fall back. Never display CUDA unless sessions registered it.
        if provider != 'CPUExecutionProvider' and any(provider not in model.session.get_providers() for model in app.models.values()):
            raise RuntimeError(f'{provider} oturumlarda etkinleştirilemedi.')
        self.app, self.provider = app, provider
        self.emit('hardware', provider.replace('ExecutionProvider', '').replace('Dml', 'DirectML'))

    def faces(self, image):
        try:
            return self.app.get(image)
        except Exception as exc:
            if self.mode != 'auto' or self.provider == 'CPUExecutionProvider':
                raise
            self.emit('log', f'GPU işlemi başarısız; aynı kare CPU ile yeniden deneniyor: {exc}')
            self._load('CPUExecutionProvider')
            return self.app.get(image)

    def load_reference(self, path):
        faces = self.faces(read_image(path))
        if not faces:
            raise ValueError('Referans fotoğrafta yüz bulunamadı.')
        face = max(faces, key=lambda f: (f.bbox[2]-f.bbox[0])*(f.bbox[3]-f.bbox[1]))
        self.reference = face.normed_embedding.copy()
        if len(faces) > 1:
            self.emit('log', 'Referansta birden fazla yüz var; en büyük yüz seçildi.')

    def score(self, image):
        import numpy as np
        if self.reference is None:
            raise RuntimeError('Referans yüz yüklenmedi.')
        started = time.monotonic()
        result = max((float(np.dot(self.reference, f.normed_embedding)) for f in self.faces(image)), default=-1.)
        self.inference_count += 1
        self.inference_seconds += time.monotonic() - started
        now = time.monotonic()
        if now - self.last_report >= .25:
            self.emit('inference', (self.inference_count, self.inference_seconds / self.inference_count))
            self.last_report = now
        return result


def read_image(path):
    import cv2
    import numpy as np
    from pathlib import Path
    if Path(path).suffix.lower() in {'.heic', '.heif'}:
        try:
            from pillow_heif import register_heif_opener
        except ImportError as exc:
            raise RuntimeError('HEIC/HEIF desteği eksik. KUR.bat dosyasını çalıştırın.') from exc
        from PIL import Image, ImageOps
        register_heif_opener(thumbnails=False)
        try:
            with Image.open(path) as image:
                rgb = np.asarray(ImageOps.exif_transpose(image).convert('RGB'))
                return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        except (OSError, ValueError) as exc:
            raise ValueError('HEIC/HEIF fotoğraf okunamadı; dosya bozuk veya biçimi desteklenmiyor.') from exc
    image = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f'Görüntü okunamadı: {path}')
    return image
