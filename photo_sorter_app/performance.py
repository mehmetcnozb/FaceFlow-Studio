"""Worker-owned timings; the UI receives snapshots, never shared objects."""
from contextlib import contextmanager
import time


class Performance:
    def __init__(self, emit):
        self.emit = emit
        self.totals = {'download': 0., 'analysis': 0., 'upload': 0., 'copy': 0.}
        self.cached = 0

    @contextmanager
    def measure(self, stage):
        start = time.monotonic()
        try:
            yield
        finally:
            self.totals[stage] += time.monotonic() - start
            self.publish()

    def publish(self):
        self.emit('performance', dict(self.totals, cached=self.cached))
