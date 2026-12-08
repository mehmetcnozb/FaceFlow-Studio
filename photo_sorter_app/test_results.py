import tempfile
import threading
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import MagicMock, patch
from PIL import Image
from domain import Job, result_counts, accepts_media
from hardware import read_image
from worker import SortWorker


class ResultTests(unittest.TestCase):
    def run_job(self, score=0., error=None, video=False, copy_error=False):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root/'in'
            source.mkdir()
            (source/('media.mp4' if video else 'media.jpg')).write_bytes(b'data')
            reference = root/'ref.jpg'
            reference.touch()
            engine = MagicMock()
            engine.score.return_value = score
            engine.score.side_effect = error
            events = []
            copy_context = patch('worker.copy_unique', side_effect=OSError('Disk full')) if copy_error else nullcontext()
            with patch('worker.FaceEngine', return_value=engine), patch('worker.read_image', return_value=object()), patch('worker.analyze_video', return_value=(False, .9, .5)), copy_context:
                SortWorker(Job(reference, str(source), output=str(root/'out')), threading.Event(), lambda *e: events.append(e)).run()
            return events

    def test_no_face_is_not_an_error(self):
        events = self.run_job(score=-1.)
        self.assertIn(('counts', (1, 0, 1, 0)), events)
        self.assertIn(('result', ('media.jpg', 'not_found', 'Yüz tespit edilmedi')), events)
        self.assertFalse(any(e[0] == 'log' and 'HATA' in e[1] for e in events))

    def test_below_similarity_is_not_found(self):
        events = self.run_job(score=.2)
        self.assertIn(('counts', (1, 0, 1, 0)), events)
        self.assertIn(('result', ('media.jpg', 'not_found', 'Aranan kişiyle eşleşme bulunamadı')), events)

    def test_short_video_appearance_is_not_error(self):
        events = self.run_job(video=True)
        self.assertIn(('counts', (1, 0, 1, 0)), events)
        self.assertIn(('result', ('media.mp4', 'not_found', 'Minimum görünme süresi sağlanmadı')), events)

    def test_analysis_error_is_never_not_found(self):
        events = self.run_job(error=ValueError('Unreadable image'))
        self.assertIn(('counts', (1, 0, 0, 1)), events)
        self.assertIn(('result', ('media.jpg', 'error', 'Unreadable image')), events)

    def test_save_error_is_never_not_found(self):
        events = self.run_job(score=.9, copy_error=True)
        self.assertIn(('counts', (1, 0, 0, 1)), events)
        self.assertIn(('result', ('media.jpg', 'error', 'Disk full')), events)

    def test_no_error_label_for_zero_errors(self):
        self.assertEqual(result_counts(2, 0, 2, 0), 'Taranan 2 · Kaydedilen 0 · Bulunamadı 2')
        self.assertIn('Hata 1', result_counts(2, 0, 1, 1))

    def test_heic_decode_and_local_filter(self):
        from pillow_heif import register_heif_opener
        register_heif_opener()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'photo.HEIC'
            Image.new('RGB', (32, 24), (240, 20, 10)).save(path, format='HEIF', quality=100)
            decoded = read_image(path)
            self.assertEqual(decoded.shape, (24, 32, 3))
            self.assertGreater(int(decoded[0, 0, 2]), 200)  # BGR red channel.
            self.assertLess(int(decoded[0, 0, 0]), 40)
            self.assertTrue(accepts_media({'name': path.name}, 'photos'))
            path.write_bytes(b'corrupt file')
            with self.assertRaisesRegex(ValueError, 'HEIC/HEIF fotoğraf okunamadı'):
                read_image(path)


if __name__ == '__main__':
    unittest.main()
