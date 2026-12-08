"""One job owns its model and HTTP client; all UI communication is events."""
from pathlib import Path
import tempfile
import time
import logging
import hashlib
from domain import IMAGES, VIDEOS, Cancelled, checkpoint, accepts_media
from cache import AnalysisCache, analysis_key
from performance import Performance
from file_safety import copy_unique
from drive import DriveClient, folder_id
from hardware import FaceEngine, read_image
from video import analyze_video


class SortWorker:
    def __init__(self, job, stop, emit):
        self.job, self.stop, self.emit = job, stop, emit

    def run(self):
        scanned = matched = errors = 0
        not_found = 0
        status = 'Tamamlandı'
        cache = None
        perf = Performance(self.emit)
        try:
            job = self.job
            job.validate()
            checkpoint(self.stop)
            drive = None
            target = None
            if job.source_mode == 'drive' or job.target_mode != 'local':
                drive = DriveClient.connect()
                self.emit('drive', 'Bağlı')
            if job.target_mode != 'local':
                target = folder_id(job.drive_folder)
                drive.check_folder(target, writable=True)
            if job.source_mode == 'drive':
                source = folder_id(job.source)
                drive.check_folder(source)
                files = drive.list_media(source, self.stop)
            else:
                files = [{'name': p.name, 'path': p} for p in sorted(Path(job.source).iterdir()) if p.is_file() and p.suffix.lower() in IMAGES | VIDEOS]
            files = [info for info in files if accepts_media(info, job.media_mode)]
            if job.target_mode != 'drive':
                Path(job.output).mkdir(parents=True, exist_ok=True)
            if not files:
                self.emit('log', 'Kaynak klasörde desteklenen fotoğraf veya video bulunamadı.')
                return
            self.emit('log', f'{len(files)} medya dosyası bulundu. Model hazırlanıyor…')
            checkpoint(self.stop)
            engine = None
            reference_digest = hashlib.sha256(job.reference.read_bytes()).hexdigest()
            if job.use_cache and job.source_mode == 'local':
                try:
                    cache = AnalysisCache()
                except Exception as exc:
                    self.emit('log', f'Tarama geçmişi açılamadı; normal tarama yapılacak: {exc}')
            self.emit('hardware', 'Bekliyor · ilk yeni dosyada hazırlanacak')
            started = time.monotonic()
            with tempfile.TemporaryDirectory(prefix='photo_sorter_') as temp:
                for info in files:
                    checkpoint(self.stop)
                    name = info['name']
                    self.emit('file', name)
                    local_saved = None
                    temporary = Path(temp) / ('input' + Path(name).suffix)
                    try:
                        path = info.get('path')
                        if path is None:
                            self.emit('stage', 'İndiriliyor')
                            with perf.measure('download'):
                                drive.download(info['id'], temporary, self.stop, lambda p: self.emit('detail', (p, 'İndirme')))
                            path = temporary
                        checkpoint(self.stop)
                        self.emit('stage', 'Analiz ediliyor')
                        self.emit('detail', (0., 'Analiz'))
                        video = Path(name).suffix.lower() in VIDEOS or info.get('mimeType', '').startswith('video/')
                        key = analysis_key(path, job, reference_digest) if cache else None
                        result = None
                        if cache:
                            try:
                                result = cache.get(key)
                            except Exception as exc:
                                cache.close()
                                cache = None
                                self.emit('log', f'Tarama geçmişi devre dışı bırakıldı: {exc}')
                        if result is not None:
                            hit, score, seconds = result
                            perf.cached += 1
                            perf.publish()
                            self.emit('detail', (1., 'Önceki analiz kullanıldı'))
                        else:
                            with perf.measure('analysis'):
                                if engine is None:
                                    engine = FaceEngine(job.hardware, self.emit, profile=job.profile)
                                    engine.load_reference(job.reference)
                                if video:
                                    hit, score, seconds = analyze_video(path, engine, job, self.stop, lambda p, s: self.emit('detail', (p, f'Görünme: {s:.1f} sn')))
                                else:
                                    score = engine.score(read_image(path))
                                    hit, seconds = score >= job.similarity, 0.
                            checkpoint(self.stop)
                            if cache and key == analysis_key(path, job, reference_digest):
                                try:
                                    cache.put(key, (hit, score, seconds))
                                except Exception as exc:
                                    cache.close()
                                    cache = None
                                    self.emit('log', f'Tarama geçmişi yazılamadı: {exc}')
                        checkpoint(self.stop)
                        if hit:
                            if job.target_mode != 'drive':
                                self.emit('stage', 'Yerel kayıt')
                                with perf.measure('copy'):
                                    local_saved = copy_unique(path, job.output, name, self.stop)
                                self.emit('log', f'Yerel kayıt: {local_saved.name}')
                            if job.target_mode != 'local':
                                self.emit('stage', "Drive'a yükleniyor")
                                with perf.measure('upload'):
                                    ident = drive.upload(path, name, target, self.stop, lambda p: self.emit('detail', (p, 'Yükleme')))
                                self.emit('log', f'Drive kaydı tamamlandı: {name} ({ident})')
                            matched += 1
                            self.emit('log', f'Eşleşti: {name} · benzerlik {score:.3f}' + (f' · {seconds:.1f} sn' if video else ''))
                            self.emit('result', (name, 'saved', 'Eşleşti ve kaydedildi'))
                        else:
                            not_found += 1
                            reason = ('Yüz tespit edilmedi' if score < 0 else
                                      'Minimum görünme süresi sağlanmadı' if video and score >= job.similarity else
                                      'Aranan kişiyle eşleşme bulunamadı')
                            self.emit('log', f'Bulunamadı · {name}: {reason}')
                            self.emit('result', (name, 'not_found', reason))
                    except Cancelled:
                        if local_saved:
                            self.emit('log', f'İptal öncesi yerel kayıt korundu: {local_saved}')
                        raise
                    except Exception as exc:
                        logging.exception("Medya işlenemedi: %s", name)
                        errors += 1
                        self.emit('log', f'HATA · {name}: {exc}' + (f' | Yerel kopya korundu: {local_saved}' if local_saved else ''))
                        self.emit('result', (name, 'error', str(exc) + (' · Yerel kopya korundu' if local_saved else '')))
                    finally:
                        temporary.unlink(missing_ok=True)
                    scanned += 1
                    self.emit('counts', (scanned, matched, not_found, errors))
                    remaining = (time.monotonic()-started)/scanned*(len(files)-scanned)
                    self.emit('progress', (scanned/max(1, len(files)), scanned, matched, errors, remaining))
            if errors:
                status = 'Hatalarla tamamlandı'
        except Cancelled:
            status = 'Durduruldu'
        except Exception as exc:
            logging.exception("Ayıklama işlemi başarısız")
            errors += 1
            status = 'Başarısız'
            self.emit('log', f'HATA: {exc}')
            self.emit('result', ('İşlem', 'error', str(exc)))
        finally:
            if cache:
                cache.close()
            perf.publish()
            self.emit('counts', (scanned, matched, not_found, errors))
            self.emit('done', (status, scanned, matched, errors))
