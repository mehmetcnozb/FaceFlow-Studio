import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, MagicMock
from domain import Job, Cancelled
from hardware import select_provider, FaceEngine
from video import DurationTracker, analyze_video
from worker import SortWorker
from drive import DriveClient, folder_id


class DurationTests(unittest.TestCase):
    def test_brief_appearance_does_not_pass_three_seconds(self):
        tracker = DurationTracker('total', .6)
        for t, hit in [(0, False), (.5, True), (1, True), (1.5, False)]:
            seconds = tracker.add(t, hit)
        self.assertEqual(seconds, .5)

    def test_total_and_continuous_differ(self):
        total, continuous = DurationTracker('total', 1.1), DurationTracker('continuous', 1.1)
        for t, hit in enumerate([True, True, True, False, True, True, True]):
            a, b = total.add(t, hit), continuous.add(t, hit)
        self.assertEqual((a, b), (4, 2))

    def test_missing_intervals_are_not_counted(self):
        tracker = DurationTracker('total', .6)
        tracker.add(0, True)
        self.assertEqual(tracker.add(20, True), 0)

    def test_stream_sampling_and_release(self):
        class Capture:
            index = -1
            released = False
            def isOpened(self): return True
            def get(self, prop):
                return {1: 30., 2: 180., 3: max(0, self.index)*1000/30}[prop]
            def grab(self):
                self.index += 1
                return self.index < 180
            def retrieve(self): return True, object()
            def release(self): self.released = True
        capture = Capture()
        cv = SimpleNamespace(VideoCapture=lambda p: capture, CAP_PROP_FPS=1, CAP_PROP_FRAME_COUNT=2, CAP_PROP_POS_MSEC=3)
        engine = MagicMock()
        engine.score.return_value = .9
        job = SimpleNamespace(sample_fps=2, duration_mode='continuous', minimum_seconds=3, similarity=.45)
        with patch.dict(sys.modules, {'cv2': cv}):
            hit, _, duration = analyze_video('video.mp4', engine, job, threading.Event(), lambda *a: None)
        self.assertTrue(hit)
        self.assertAlmostEqual(duration, 3)
        self.assertEqual(engine.score.call_count, 7)
        self.assertTrue(capture.released)


class HardwareTests(unittest.TestCase):
    def test_selection(self):
        available = ['CPUExecutionProvider', 'CUDAExecutionProvider']
        self.assertEqual(select_provider('auto', available, 500), 'CPUExecutionProvider')
        self.assertEqual(select_provider('auto', available, 4096), 'CUDAExecutionProvider')
        self.assertEqual(select_provider('auto', ['DmlExecutionProvider']), 'DmlExecutionProvider')
        with self.assertRaises(RuntimeError):
            select_provider('cuda', ['CPUExecutionProvider'])

    def test_oom_retries_same_frame_on_cpu(self):
        engine = FaceEngine.__new__(FaceEngine)
        engine.mode, engine.provider, engine.emit = 'auto', 'CUDAExecutionProvider', lambda *a: None
        engine.app = MagicMock()
        engine.app.get.side_effect = RuntimeError('out of memory')
        cpu = MagicMock()
        cpu.get.return_value = ['face']
        frame = object()
        def load(provider):
            engine.app, engine.provider = cpu, provider
        engine._load = load
        self.assertEqual(engine.faces(frame), ['face'])
        cpu.get.assert_called_once_with(frame)


class PipelineTests(unittest.TestCase):
    def test_partial_cloud_failure_keeps_local_copy(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'source'
            source.mkdir()
            (source / 'a.jpg').write_bytes(b'image')
            reference = root / 'ref.jpg'
            reference.write_bytes(b'reference')
            output = root / 'output'
            job = Job(reference, str(source), target_mode='both', output=str(output), drive_folder='abcdefghijk')
            drive, engine = MagicMock(), MagicMock()
            drive.upload.side_effect = RuntimeError('network error')
            engine.score.return_value = .9
            events = []
            with patch('worker.DriveClient.connect', return_value=drive), patch('worker.FaceEngine', return_value=engine), patch('worker.read_image', return_value=object()):
                SortWorker(job, threading.Event(), lambda *e: events.append(e)).run()
            self.assertEqual((output / 'a.jpg').read_bytes(), b'image')
            self.assertEqual(events[-1], ('done', ('Hatalarla tamamlandı', 1, 0, 1)))

    def test_cancelled_job_does_not_initialize_model(self):
        stop = threading.Event()
        stop.set()
        with tempfile.TemporaryDirectory() as temp:
            ref = Path(temp) / 'ref.jpg'
            ref.touch()
            events = []
            with patch('worker.FaceEngine') as engine:
                SortWorker(Job(ref, temp, output=str(Path(temp)/'out')), stop, lambda *e: events.append(e)).run()
            engine.assert_not_called()
            self.assertEqual(events[-1][1][0], 'Durduruldu')

    def test_resumable_upload_progress(self):
        media = MagicMock()
        service = MagicMock()
        request = service.files.return_value.create.return_value
        request.next_chunk.side_effect = [(SimpleNamespace(progress=lambda: .5), None), (None, {'id': 'uploaded'})]
        module = SimpleNamespace(MediaFileUpload=MagicMock(return_value=media))
        progress = []
        with patch.dict(sys.modules, {'googleapiclient.http': module}):
            ident = DriveClient(service).upload('a.mp4', 'a.mp4', 'folder', threading.Event(), progress.append)
        self.assertEqual(ident, 'uploaded')
        self.assertEqual(progress, [.5, 1.])
        self.assertTrue(module.MediaFileUpload.call_args.kwargs['resumable'])
        media.stream.return_value.close.assert_called_once()

    def test_upload_cancel_closes_stream_before_network(self):
        stop = threading.Event()
        stop.set()
        media, service = MagicMock(), MagicMock()
        module = SimpleNamespace(MediaFileUpload=MagicMock(return_value=media))
        with patch.dict(sys.modules, {'googleapiclient.http': module}):
            with self.assertRaises(Cancelled):
                DriveClient(service).upload('a.mp4', 'a.mp4', 'folder', stop, lambda p: None)
        service.files.return_value.create.return_value.next_chunk.assert_not_called()
        media.stream.return_value.close.assert_called_once()

    def test_folder_id_validation(self):
        self.assertEqual(folder_id('https://drive.google.com/drive/u/0/folders/abcdefghijk'), 'abcdefghijk')
        with self.assertRaises(ValueError): folder_id("x' or trashed=false")


if __name__ == '__main__':
    unittest.main()
