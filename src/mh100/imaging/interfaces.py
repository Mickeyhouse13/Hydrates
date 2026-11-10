"""Configurable instrument interfaces. EVERYTHING not confirmed is None (UNKNOWN); nothing here selects or assumes hardware.

Confirmed (owner): Olympus LCPLN50XIR, 50x / NA 0.65 / OFN 22 mm. Everything else about the camera, relay optics, illumination, Raman laser,
spectrometer and acquisition interfaces is UNKNOWN until equipment labels are read. Derived quantities (video FOV, um/pixel, Nyquist
sampling) return None with a reason until their inputs exist. Simultaneous Raman + video acquisition is UNVERIFIED.
"""
from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass, field

from mh100.calculations import optics as o


@dataclass
class ObjectiveSpec:
    name: str = "Olympus LCPLN50XIR"
    magnification: float = 50.0
    na: float = 0.65
    ofn_mm: float = 22.0
    corrected_wavelength_nm: tuple = o.OBJ_WAVELENGTH_RANGE_NM     # Edmund listing: 700-1300 nm
    status: str = "confirmed from photograph (owner); drawing and listings used for envelope"


@dataclass
class CameraSpec:
    manufacturer: str | None = None
    model: str | None = None
    sensor_w_mm: float | None = None
    sensor_h_mm: float | None = None
    pixel_um: float | None = None
    max_fps: float | None = None
    bit_depth: int | None = None
    interface: str | None = None            # USB3 / GigE / CoaXPress / Camera Link ...
    hardware_timestamps: bool | None = None
    trigger_io: str | None = None


@dataclass
class RelaySpec:
    magnification: float | None = None
    adapter_model: str | None = None


@dataclass
class IlluminationSpec:
    source_type: str | None = None          # LED / halogen / laser ...
    wavelength_nm: float | None = None
    epi_available: bool | None = None
    control_interface: str | None = None


@dataclass
class RamanSpec:
    spectrometer: str | None = None
    laser_nm: float | None = None
    grating_g_per_mm: float | None = None
    integration_s: float | None = None
    software: str | None = None
    sdk_or_automation: str | None = None
    trigger_interface: str | None = None
    timestamps: str | None = None


@dataclass
class MicroscopeConfig:
    objective: ObjectiveSpec = field(default_factory=ObjectiveSpec)
    camera: CameraSpec = field(default_factory=CameraSpec)
    relay: RelaySpec = field(default_factory=RelaySpec)
    illumination: IlluminationSpec = field(default_factory=IlluminationSpec)
    raman: RamanSpec = field(default_factory=RamanSpec)
    simultaneous_raman_video: str = "UNVERIFIED"         # do not assume bright-field and Raman can run together

    def unresolved(self):
        out = []
        for sec in ("camera", "relay", "illumination", "raman"):
            for f in dataclasses.fields(getattr(self, sec)):
                if getattr(getattr(self, sec), f.name) is None:
                    out.append(f"{sec}.{f.name}")
        if self.simultaneous_raman_video == "UNVERIFIED":
            out.append("simultaneous_raman_video")
        return out

    def video_fov_mm(self):
        """(width, height, reason): None entries until sensor size and relay magnification exist."""
        c, r = self.camera, self.relay
        if c.sensor_w_mm is None or c.sensor_h_mm is None:
            return None, None, "camera sensor size UNKNOWN"
        if r.magnification is None:
            return None, None, "relay magnification UNKNOWN"
        m = self.objective.magnification * r.magnification
        return c.sensor_w_mm / m, c.sensor_h_mm / m, "ok"

    def um_per_px(self):
        c, r = self.camera, self.relay
        if c.pixel_um is None:
            return None, "camera pixel size UNKNOWN"
        if r.magnification is None:
            return None, "relay magnification UNKNOWN"
        return c.pixel_um / (self.objective.magnification * r.magnification), "ok"

    def nyquist_ok(self, wavelength_nm=550.0):
        u, why = self.um_per_px()
        if u is None:
            return None, why
        res = 0.61 * wavelength_nm * 1e-3 / self.objective.na
        return u <= res / 2, f"object pixel {u:.3f} um vs Rayleigh {res:.3f} um"

    def laser_vs_objective(self):
        """Is the Raman laser inside the objective's corrected range? UNVERIFIED until the laser wavelength is known."""
        lam = self.raman.laser_nm
        lo, hi = self.objective.corrected_wavelength_nm
        if lam is None:
            return "UNVERIFIED: laser wavelength unknown; objective corrected for %d-%d nm (IR objective)" % (lo, hi)
        if lo <= lam <= hi:
            return "inside the objective's corrected range"
        return f"OUTSIDE the corrected {lo}-{hi} nm range: expect focus shift, chromatic and transmission penalties (validate experimentally)"

    def to_json(self):
        return json.dumps({"objective": dataclasses.asdict(self.objective), "camera": dataclasses.asdict(self.camera), "relay": dataclasses.asdict(self.relay),
                           "illumination": dataclasses.asdict(self.illumination), "raman": dataclasses.asdict(self.raman),
                           "simultaneous_raman_video": self.simultaneous_raman_video, "unresolved": self.unresolved()}, indent=2)
