"""Disposable local analysis cache. No images or face embeddings are stored."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from functools import lru_cache
from importlib.metadata import version, PackageNotFoundError
from domain import PROFILES


@lru_cache(maxsize=1)
def software_versions():
    versions = []
    for package in ('insightface', 'onnxruntime', 'onnxruntime-gpu', 'onnxruntime-directml', 'opencv-python'):
        try:
            versions.append((package, version(package)))
        except PackageNotFoundError:
            pass
    return versions


def cache_path():
    return Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'FaceFlowStudio' / 'analysis.sqlite3'


def analysis_key(path, job, reference_digest):
    stat = Path(path).stat()
    # Metadata avoids rereading multi-GB videos. It is not a content integrity check.
    identity = [str(Path(path).resolve()), stat.st_size, stat.st_mtime_ns,
                stat.st_ctime_ns, stat.st_ino]
    settings = [job.profile, PROFILES[job.profile], software_versions(), job.sample_fps, job.minimum_seconds,
                job.duration_mode, job.similarity, job.adaptive, job.hardware]
    return hashlib.sha256(json.dumps(['faceflow-analysis-v3', identity, settings,
                                     reference_digest]).encode()).hexdigest()


class AnalysisCache:
    def __init__(self, path=None):
        path = Path(path) if path else cache_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path, timeout=2)
        self.connection.execute('CREATE TABLE IF NOT EXISTS results (key TEXT PRIMARY KEY, hit INTEGER, score REAL, seconds REAL, used REAL)')

    def get(self, key):
        row = self.connection.execute('SELECT hit,score,seconds FROM results WHERE key=?', (key,)).fetchone()
        return (bool(row[0]), row[1], row[2]) if row else None

    def put(self, key, result):
        import time
        self.connection.execute('INSERT OR REPLACE INTO results VALUES (?,?,?,?,?)', (key, int(result[0]), result[1], result[2], time.time()))
        self.connection.execute('DELETE FROM results WHERE key NOT IN (SELECT key FROM results ORDER BY used DESC LIMIT 20000)')
        self.connection.commit()

    def close(self):
        self.connection.close()
