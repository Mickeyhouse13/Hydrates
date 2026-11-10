"""OpenCV video I/O (optional dependency). The analysis core does not need OpenCV, so this layer is isolated and imported lazily.

Install: pip install opencv-python-headless   (NOT installed by the assistant: the command was blocked by the session's command guard)
Continuous long-duration recording uses a slow frame rate; a ring buffer plus an event trigger saves a high-speed burst around nucleation/growth.
"""
from __future__ import annotations

from .metadata import FrameMeta


def have_cv2() -> bool:
    try:
        import cv2  # noqa: F401
        return True
    except Exception:
        return False


def read_video(path, max_frames=None, gray=True):
    """Return (frames, metas). Timestamps come from CAP_PROP_POS_MSEC (container time), source='host' unless the container carries camera time."""
    import cv2
    cap = cv2.VideoCapture(str(path))
    frames, metas, k = [], [], 0
    while True:
        ok, f = cap.read()
        if not ok or (max_frames and k >= max_frames):
            break
        t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1e3
        frames.append(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) if gray and f.ndim == 3 else f)
        metas.append(FrameMeta(k, t, source="host"))
        k += 1
    cap.release()
    return frames, metas


class RingBuffer:
    """Pre-trigger ring buffer for high-speed bursts (pure Python; holds references to frames)."""

    def __init__(self, n):
        self.n, self.buf = n, []

    def push(self, frame, meta):
        self.buf.append((frame, meta))
        if len(self.buf) > self.n:
            self.buf.pop(0)

    def dump(self):
        return list(self.buf)
