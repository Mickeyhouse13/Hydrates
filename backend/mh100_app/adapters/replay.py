"""REPLAY adapters: recorded files played back on one timeline. Samples are kind=measured (they came from instruments) unless the
file's own metadata marks them simulated (e.g. a recording made in SIMULATION mode), in which case that tag is preserved.

Accepted inputs (a replay directory):
  telemetry.csv      columns: t_s, <channel ids...>  (missing channels -> quality=missing)
  telemetry.json     optional: {"kind": "measured"|"simulated", "source": "...", "offsets_s": {"raman": 0.0, "video": 0.0}}
  raman/*.csv        columns: x_cm1, y ; file name <t_s>.csv  (e.g. 120.0.csv)
  video.npz          arrays frames (N,H,W uint8), t_s (N,), optional um_per_px   -- or video.mp4/.avi via mh100.imaging.video_io (OpenCV)
  events.jsonl       optional event records
"""
from __future__ import annotations

import json
import pathlib

import numpy as np
import pandas as pd

from ..channels import CHANNELS
from ..models import Kind, Quality, RamanSpectrum, Sample
from .base import CameraAdapter, RamanAdapter, SensorAdapter, missing_sample


class ReplaySet:
    def __init__(self, directory: str | pathlib.Path):
        self.dir = pathlib.Path(directory)
        if not self.dir.exists():
            raise FileNotFoundError(self.dir)
        meta_p = self.dir / "telemetry.json"
        self.meta = json.loads(meta_p.read_text()) if meta_p.exists() else {}
        self.kind = Kind(self.meta.get("kind", "measured"))
        self.offsets = self.meta.get("offsets_s", {})
        self.telemetry = pd.read_csv(self.dir / "telemetry.csv") if (self.dir / "telemetry.csv").exists() else None
        self.raman_files = sorted(self.dir.glob("raman/*.csv"), key=lambda p: float(p.stem))
        self.frames, self.frame_t, self.um_per_px = None, None, None
        npz = self.dir / "video.npz"
        if npz.exists():
            z = np.load(npz)
            self.frames, self.frame_t = z["frames"], z["t_s"]
            self.um_per_px = float(z["um_per_px"]) if "um_per_px" in z else None
        else:
            for ext in ("mp4", "avi", "mkv"):
                vp = self.dir / f"video.{ext}"
                if vp.exists():
                    from mh100.imaging.video_io import read_video
                    fr, fps = read_video(str(vp))
                    self.frames = np.stack(fr)
                    self.frame_t = np.arange(len(fr)) / fps + float(self.offsets.get("video", 0.0))
                    break
        self.duration_s = self._duration()

    def _duration(self):
        ends = []
        if self.telemetry is not None and len(self.telemetry):
            ends.append(float(self.telemetry.t_s.max()))
        if self.frame_t is not None and len(self.frame_t):
            ends.append(float(self.frame_t.max()))
        if self.raman_files:
            ends.append(float(self.raman_files[-1].stem))
        return max(ends) if ends else 0.0

    def events(self):
        p = self.dir / "events.jsonl"
        return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


class ReplaySensors(SensorAdapter):
    id, name = "replay-telemetry", "Recorded telemetry (telemetry.csv)"

    def __init__(self, rs: ReplaySet):
        super().__init__()
        self.rs = rs
        self.data_kind = rs.kind
        self.channels = tuple(c for c in CHANNELS if rs.telemetry is not None and c in rs.telemetry.columns)

    async def connect(self):
        self._connected = self.rs.telemetry is not None

    async def read(self, t):
        out = {}
        df = self.rs.telemetry
        if df is None:
            return {c: missing_sample(t, c, self.id, self.data_kind) for c in CHANNELS if CHANNELS[c].kind == Kind.MEASURED}
        i = int(np.searchsorted(df.t_s.values, t, side="right")) - 1
        for c in CHANNELS:
            if CHANNELS[c].kind != Kind.MEASURED:
                continue
            if c not in df.columns or i < 0:
                out[c] = missing_sample(t, c, self.id, self.data_kind)
                continue
            v = df[c].iloc[i]
            stale = (t - float(df.t_s.iloc[i])) > 5.0
            q = Quality.MISSING if pd.isna(v) else (Quality.STALE if stale else Quality.OK)
            out[c] = Sample(t_s=float(df.t_s.iloc[i]), channel=c, value=None if pd.isna(v) else float(v), kind=self.data_kind, quality=q, source=self.id)
        self.last_update_s = t
        return out


class ReplayCamera(CameraAdapter):
    id, name = "replay-video", "Recorded video"

    def __init__(self, rs: ReplaySet):
        super().__init__()
        self.rs = rs
        self.data_kind = rs.kind
        self.um_per_px = rs.um_per_px
        if rs.frame_t is not None and len(rs.frame_t) > 1:
            self.fps = float(1.0 / np.median(np.diff(rs.frame_t)))

    async def connect(self):
        self._connected = self.rs.frames is not None

    def index_at(self, t):
        if self.rs.frame_t is None:
            return None
        i = int(np.searchsorted(self.rs.frame_t, t, side="right")) - 1
        return i if i >= 0 else None

    async def frame(self, t):
        i = self.index_at(t)
        if i is None:
            return None
        self.last_update_s = t
        return self.rs.frames[i], {"t_s": float(self.rs.frame_t[i]), "index": i, "kind": self.data_kind.value, "um_per_px": self.um_per_px, "source": self.id}


class ReplayRaman(RamanAdapter):
    id, name = "replay-raman", "Recorded Raman spectra"

    def __init__(self, rs: ReplaySet):
        super().__init__()
        self.rs = rs
        self.data_kind = rs.kind
        self._cache = {}

    async def connect(self):
        self._connected = bool(self.rs.raman_files)

    async def spectrum(self, t):
        cand = [p for p in self.rs.raman_files if float(p.stem) + float(self.rs.offsets.get("raman", 0.0)) <= t]
        if not cand:
            return None
        p = cand[-1]
        if p not in self._cache:
            df = pd.read_csv(p)
            self._cache[p] = (df.x_cm1.to_list(), df.y.to_list())
        x, y = self._cache[p]
        self.last_update_s = t
        return RamanSpectrum(t_s=float(p.stem), x_cm1=x, y=y, kind=self.data_kind, source=self.id)
