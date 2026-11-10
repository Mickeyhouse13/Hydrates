"""Calibration and acquisition metadata, and the direct-vs-inferred separation.

Every reported quantity carries a `kind`: "direct" (measured from pixels/timestamps with the stated calibration) or "inferred"
(depends on a model or a classification, e.g. 'this is methane hydrate'). Inferences must cite their basis and are never promoted
to direct observations.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict


@dataclass(frozen=True)
class Calibration:
    um_per_px: float
    um_per_px_sigma: float                    # from the stage-micrometer fit (1 sigma)
    method: str = "stage micrometer"          # must be stated
    objective: str = ""
    relay_mag: float | None = None            # UNKNOWN until the optical train is documented
    pixel_um: float | None = None             # camera pixel pitch; UNKNOWN until the camera is chosen
    date: str = ""

    def to_um(self, px: float) -> float:
        return px * self.um_per_px

    def sigma_um(self, px: float, px_sigma: float = 0.0) -> float:
        """Propagate the calibration and a pixel-position uncertainty."""
        return ((px * self.um_per_px_sigma) ** 2 + (px_sigma * self.um_per_px) ** 2) ** 0.5


@dataclass(frozen=True)
class FrameMeta:
    index: int
    t_s: float                                # timestamp on the shared time base
    exposure_ms: float | None = None
    gain: float | None = None
    source: str = "host"                      # "camera-hardware" | "host" (host timestamps carry jitter)


@dataclass(frozen=True)
class Quantity:
    name: str
    value: float
    sigma: float | None
    unit: str
    kind: str                                 # "direct" | "inferred"
    basis: str = ""

    def __post_init__(self):
        if self.kind not in ("direct", "inferred"):
            raise ValueError("kind must be 'direct' or 'inferred'")
        if self.kind == "inferred" and not self.basis:
            raise ValueError("an inferred quantity must state its basis")


@dataclass
class Report:
    quantities: list = field(default_factory=list)
    calibration: Calibration | None = None
    hardware: dict = field(default_factory=dict)      # microscope, camera, relay, illumination: UNKNOWN entries stay None
    notes: list = field(default_factory=list)

    def add(self, q: Quantity):
        self.quantities.append(q)

    def direct(self):
        return [q for q in self.quantities if q.kind == "direct"]

    def inferred(self):
        return [q for q in self.quantities if q.kind == "inferred"]

    def to_json(self) -> str:
        return json.dumps({"calibration": asdict(self.calibration) if self.calibration else None, "hardware": self.hardware,
                           "direct": [asdict(q) for q in self.direct()], "inferred": [asdict(q) for q in self.inferred()],
                           "notes": self.notes}, indent=2)
