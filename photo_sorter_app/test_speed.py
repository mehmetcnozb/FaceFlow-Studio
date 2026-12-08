import sys
import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from domain import Job, accepts_media
from cache import AnalysisCache, analysis_key
from worker import SortWorker
from video import analyze_video


class SpeedTests(unittest.TestCase):
    def test_media_filter_handles_extension_and_drive_mime(self):
        for info, kind in [({'name': 'A.JPG'}, 'photos'),
                           ({'name': 'v.MKV'}, 'videos'),
                           ({'name': 'no-extension', 'mimeType': 'video/mp4'}, 'videos')]:
            self.assertTrue(accepts_media(info, kind))
            self.assertTrue(accepts_media(info, 'both'))
            self.assertFalse(accepts_media(info, 'videos' if kind == 'photos' else 'photos'))

    def test_cache_invalidates_file_reference_and_analysis_settings(self):
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / 'a.mp4'
            file.write_bytes(b'video')
            job = Job(file, temp, output=temp+'out')
            key = analysis_key(file, job, 'reference-a')
            self.assertNotEqual(key, analysis_key(file, job, 'reference-b'))
            for options in [dict(profile='fast'), dict(sample_fps=1), dict(adaptive=True),
                            dict(similarity=.6), dict(minimum_seconds=5), dict(duration_mode='continuous')]:
                self.assertNotEqual(key, analysis_key(file, replace(job, **options), 'reference-a'))
            file.write_bytes(b'changed-video')
            self.assertNotEqual(key, analysis_key(file, job, 'reference-a'))

    def test_cached_run_never_initializes_engine_but_still_saves_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'in'
            source.mkdir()
            (source / 'a.jpg').write_bytes(b'image')
            (source / 'excluded.mp4').write_bytes(b'video')
            ref = root / 'ref.jpg'
            ref.write_bytes(b'ref')
            job = Job(ref, str(source), output=str(root/'out'), use_cache=True, media_mode='photos')
            engine = MagicMock()
            engine.score.return_value = .9
            db = root / 'cache.sqlite3'
            factory = lambda: AnalysisCache(db)
            with patch('worker.AnalysisCache', side_effect=factory), patch('worker.FaceEngine', return_value=engine) as create, patch('worker.read_image', return_value=object()):
                for _ in range(2):
                    events = []
                    SortWorker(job, threading.Event(), lambda *e: events.append(e)).run()
                    self.assertEqual(events[-1][1], ('Tamamlandı', 1, 1, 0))
                self.assertEqual(create.call_count, 1)
                self.assertEqual(engine.score.call_count, 1)
            self.assertEqual(len(list((root/'out').glob('*.jpg'))), 2)

    def test_drive_filter_happens_before_download(self):
        with tempfile.TemporaryDirectory() as temp:
            ref = Path(temp)/'ref.jpg'
            ref.touch()
            drive = MagicMock()
            drive.list_media.return_value = [{'id': '1', 'name': 'x.mp4', 'mimeType': 'video/mp4'}]
            job = Job(ref, 'abcdefghijk', source_mode='drive', output=temp+'out', media_mode='photos')
            with patch('worker.DriveClient.connect', return_value=drive), patch('worker.FaceEngine') as engine:
                SortWorker(job, threading.Event(), lambda *a: None).run()
            drive.download.assert_not_called()
            engine.assert_not_called()

    def test_failed_analysis_is_not_cached(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root/'in'
            source.mkdir()
            (source/'a.jpg').write_bytes(b'image')
            ref = root/'ref.jpg'
            ref.touch()
            engine = MagicMock()
            engine.score.side_effect = RuntimeError('bad image')
            cache = MagicMock()
            cache.get.return_value = None
            with patch('worker.AnalysisCache', return_value=cache), patch('worker.FaceEngine', return_value=engine), patch('worker.read_image', return_value=object()):
                SortWorker(Job(ref, str(source), output=str(root/'out'), use_cache=True), threading.Event(), lambda *a: None).run()
            cache.put.assert_not_called()
            cache.close.assert_called_once()

    def run_video(self, adaptive, positive_after=None):
        class Capture:
            index = -1
            released = False
            def isOpened(self): return True
            def get(self, prop): return {1: 30., 2: 300., 3: max(0, self.index)*1000/30}[prop]
            def grab(self):
                self.index += 1
                return self.index < 300
            def retrieve(self): return True, self.index/30
            def release(self): self.released = True
        cap = Capture()
        cv = SimpleNamespace(VideoCapture=lambda p: cap, CAP_PROP_FPS=1, CAP_PROP_FRAME_COUNT=2, CAP_PROP_POS_MSEC=3)
        engine = MagicMock()
        engine.score.side_effect = lambda t: .9 if positive_after is not None and t >= positive_after else 0.
        job = SimpleNamespace(sample_fps=5, duration_mode='continuous', minimum_seconds=3, similarity=.45, adaptive=adaptive)
        with patch.dict(sys.modules, {'cv2': cv}):
            result = analyze_video('x.mp4', engine, job, threading.Event(), lambda *a: None)
        self.assertTrue(cap.released)
        return result, engine.score.call_count

    def test_adaptive_reduces_negative_inference_calls(self):
        regular, regular_calls = self.run_video(False)
        smart, smart_calls = self.run_video(True)
        self.assertFalse(smart[0])
        self.assertFalse(regular[0])
        self.assertLess(smart_calls, regular_calls / 2)

    def test_adaptive_densifies_and_confirms_duration(self):
        result, calls = self.run_video(True, positive_after=2.)
        self.assertTrue(result[0])
        self.assertGreaterEqual(result[2], 3.-1e-8)
        self.assertGreater(calls, 10)


if __name__ == '__main__':
    unittest.main()
