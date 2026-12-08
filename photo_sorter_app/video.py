"""Bounded-memory sampling. Duration is an estimate between positive samples."""
from dataclasses import dataclass
import math
from domain import checkpoint


@dataclass
class DurationTracker:
    mode: str
    maximum_gap: float
    total: float = 0.
    streak: float = 0.
    longest: float = 0.
    previous_time: float | None = None
    previous_match: bool = False

    def add(self, timestamp, matched):
        # An isolated positive sample contributes zero seconds. Only intervals
        # bounded by two positive samples count; negative samples break a streak.
        gap = 0. if self.previous_time is None else timestamp-self.previous_time
        if matched and self.previous_match and 0 < gap <= self.maximum_gap:
            self.total += gap
            self.streak += gap
        else:
            self.streak = 0.
        self.longest = max(self.longest, self.streak)
        self.previous_time, self.previous_match = timestamp, matched
        return self.total if self.mode == 'total' else self.longest


def analyze_video(path, engine, job, stop, progress):
    import cv2
    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise ValueError('Video açılamadı veya codec desteklenmiyor.')
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not math.isfinite(fps) or fps <= 0:
            raise ValueError('Video FPS bilgisi okunamadı; güvenilir süre hesaplanamıyor.')
        count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        period = max(1/fps, 1/job.sample_fps)
        adaptive = getattr(job, 'adaptive', False)
        coarse_period = max(period, 1.)
        dense_until = -1.
        tracker = DurationTracker(job.duration_mode, period + 2/fps + .05)
        index, next_sample, last_time, decoded = 0, 0., -1., 0
        best, seconds = -1., 0.
        while True:
            checkpoint(stop)
            if not cap.grab():
                break
            # Prefer presentation timestamps for variable-frame-rate media.
            timestamp = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
            if not math.isfinite(timestamp) or timestamp <= last_time:
                timestamp = max(index/fps, last_time + 1/fps)
            last_time = timestamp
            index += 1
            if timestamp + 1e-9 < next_sample:
                continue
            ok, frame = cap.retrieve()
            if not ok or frame is None:
                raise ValueError('Video karesi çözümlenemedi.')
            decoded += 1
            score = engine.score(frame)
            del frame
            best = max(best, score)
            seconds = tracker.add(timestamp, score >= job.similarity)
            progress(min(index/count, 1.) if count > 0 else 0., seconds)
            if seconds + 1e-9 >= job.minimum_seconds:
                return True, best, seconds
            # A positive coarse sample triggers dense verification. Sparse gaps
            # never count toward appearance duration beyond the tracker limit.
            if score >= job.similarity:
                dense_until = timestamp + max(2., 2 * period)
            next_sample = timestamp + (period if not adaptive or timestamp < dense_until else coarse_period)
        if not decoded:
            raise ValueError('Videodan okunabilir kare alınamadı.')
        if count > 0 and index < count - max(2, fps):
            raise ValueError('Video beklenenden erken sonlandı; dosya bozuk olabilir.')
        return False, best, seconds
    finally:
        cap.release()
