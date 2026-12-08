"""Immutable job configuration and shared cancellation contract."""
from dataclasses import dataclass
from pathlib import Path
import math

IMAGES = {'.jpg', '.jpeg', '.png', '.bmp', '.gif', '.webp', '.tif', '.tiff', '.heic', '.heif'}


def result_counts(scanned, saved, not_found, errors):
    text = f'Taranan {scanned} · Kaydedilen {saved} · Bulunamadı {not_found}'
    return text + (f' · Hata {errors}' if errors else '')
VIDEOS = {'.mp4', '.mov', '.avi', '.mkv', '.m4v', '.wmv', '.webm', '.mpeg', '.mpg'}
PROFILES = {
    'fast': ('buffalo_sc', 320, 1.),
    'balanced': ('buffalo_l', 640, 3.),
    'accurate': ('buffalo_l', 640, 5.),
}


def accepts_media(info, mode):
    suffix = Path(info['name']).suffix.lower()
    mime = info.get('mimeType', '')
    image = suffix in IMAGES or mime.startswith('image/')
    video = suffix in VIDEOS or mime.startswith('video/')
    return (image and mode in {'photos', 'both'}) or (video and mode in {'videos', 'both'})


class Cancelled(Exception):
    pass


def checkpoint(stop):
    if stop.is_set():
        raise Cancelled()


@dataclass(frozen=True)
class Job:
    reference: Path
    source: str
    source_mode: str = 'local'
    target_mode: str = 'local'
    output: str = ''
    drive_folder: str = ''
    hardware: str = 'auto'
    similarity: float = .45
    sample_fps: float = 3.
    minimum_seconds: float = 3.
    duration_mode: str = 'total'
    media_mode: str = 'both'
    profile: str = 'balanced'
    adaptive: bool = False
    use_cache: bool = False

    def validate(self):
        if self.media_mode not in {'photos', 'videos', 'both'} or self.profile not in PROFILES:
            raise ValueError('Geçersiz medya türü veya hız profili.')
        if not self.reference.is_file():
            raise ValueError('Geçerli bir referans fotoğraf seçin.')
        for value, choices in [(self.source_mode, {'local', 'drive'}), (self.target_mode, {'local', 'drive', 'both'}), (self.hardware, {'auto', 'cuda', 'cpu'}), (self.duration_mode, {'total', 'continuous'})]:
            if value not in choices:
                raise ValueError('Geçersiz işlem ayarı.')
        if not all(math.isfinite(x) for x in (self.similarity, self.sample_fps, self.minimum_seconds)):
            raise ValueError('Ayarlar sonlu sayılar olmalıdır.')
        if not 0 < self.similarity < 1 or not 0.5 <= self.sample_fps <= 10 or not 0 < self.minimum_seconds <= 86400:
            raise ValueError('Benzerlik 0–1, tarama hızı 0.5–10 FPS ve süre 0–86400 saniye aralığında olmalıdır.')
        if self.source_mode == 'local' and (not self.source or not Path(self.source).is_dir()):
            raise ValueError('Geçerli bir kaynak klasörü seçin.')
        if self.target_mode in {'local', 'both'}:
            if not self.output:
                raise ValueError('Çıktı klasörü seçin.')
            if self.source_mode == 'local' and Path(self.source).resolve() == Path(self.output).resolve():
                raise ValueError('Kaynak ve çıktı klasörü farklı olmalıdır.')
