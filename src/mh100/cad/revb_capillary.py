"""MH-100 Rev B capillary platform parameters (Engineering Change Request, Rev B, 2026-11-18).

Rev B introduces a SECOND capillary platform alongside the existing fused-silica design. The two
configurations share the engineering architecture but never force incompatible hardware into the
same cartridge (ECR §3, §16):

  * Config B (ECR §3) — the existing ~363 µm finished-OD fused-silica capillary. This module does
    NOT redefine it: ``parameters.Params`` (capillary_id = 0.100 mm, od_scenario = "A") stays the
    single source of truth, referenced here (ECR §12: no duplicated parameter definitions).
  * Config A (ECR §3) — a KIMBLE / KIMAX 34500-99 borosilicate melting-point glass capillary, the
    primary NONPRESSURIZED prototype path. It is a laboratory melting-point tube, NOT a verified
    methane-pressure component (ECR §3, §13); ``methane_pressure_rated`` is False by construction.

DIMENSIONAL AMBIGUITY (ECR §2; web-verified 2026-11-18). The KIMBLE 34500-99 published dimensions
contradict each other between the manufacturer and distributors, so BOTH interpretations are kept
as explicit scenarios and neither is silently chosen:
  * K1 — DWK manufacturer listing (ID basis): ID 1.5–1.8 mm, wall 0.20 mm ⇒ OD 1.9–2.2 mm.
  * K2 — many distributor listings (OD basis): OD 1.5–1.8 mm, wall 0.20 mm ⇒ ID 1.1–1.4 mm.
  (At least one distributor record, 1.8 OD × 1.5 ID, implies a 0.15 mm wall — inconsistent with the
  stated 0.20 mm — which is itself evidence the published data cannot be trusted to resolve this.)
The user's earlier 1.0 mm ID / 1.4 mm OD estimate is SUPERSEDED as unverified for this product
(ECR §2). Wall thickness is treated as nominal; no tolerances are invented (ECR §2).

Nothing here is a measurement of a physical tube. Every dimension is MANUFACTURER-/DISTRIBUTOR-
PUBLISHED and must be confirmed by receiving inspection (docs/revb/kimble_receiving_inspection.md)
before any geometry is cut for fabrication. The design stays parametric until a measured batch or an
authoritative manufacturer drawing resolves the discrepancy (ECR §2, §16).
"""
from __future__ import annotations

import dataclasses
from typing import Dict, Optional

from .parameters import Params

# Configuration identifiers (ECR §3 naming kept verbatim).
FUSED_SILICA = "fused_silica"   # ECR Configuration B — existing design
KIMBLE_GLASS = "kimble_glass"   # ECR Configuration A — new nonpressurized prototype path


@dataclasses.dataclass(frozen=True)
class KimbleScenario:
    """One dimensional interpretation of the KIMBLE 34500-99, published and UNVERIFIED."""
    name: str
    basis: str              # which published source this interpretation comes from
    id_min_mm: float
    id_max_mm: float
    od_min_mm: float
    od_max_mm: float
    wall_mm: float
    length_mm: float
    status: str = "PUBLISHED-UNVERIFIED"

    @property
    def id_nominal_mm(self) -> float:
        return 0.5 * (self.id_min_mm + self.id_max_mm)

    @property
    def od_nominal_mm(self) -> float:
        return 0.5 * (self.od_min_mm + self.od_max_mm)


# K1: manufacturer (DWK) lists 1.5–1.8 mm as ID; OD = ID + 2*wall.
K1 = KimbleScenario(
    name="K1", basis="DWK/KIMBLE manufacturer catalog (1.5–1.8 mm quoted as ID)",
    id_min_mm=1.5, id_max_mm=1.8, wall_mm=0.20,
    od_min_mm=1.5 + 2 * 0.20, od_max_mm=1.8 + 2 * 0.20,   # 1.9–2.2 mm
    length_mm=100.0,
)
# K2: many distributors list 1.5–1.8 mm as OD; ID = OD − 2*wall.
K2 = KimbleScenario(
    name="K2", basis="distributor catalogs (1.5–1.8 mm quoted as OD)",
    od_min_mm=1.5, od_max_mm=1.8, wall_mm=0.20,
    id_min_mm=1.5 - 2 * 0.20, id_max_mm=1.8 - 2 * 0.20,   # 1.1–1.4 mm
    length_mm=100.0,
)
SCENARIOS: Dict[str, KimbleScenario] = {"K1": K1, "K2": K2}

# SELECTED per ECR correction: use the DWK manufacturer spec (K1). CAP500 is removed as a constraint,
# so the larger OD is acceptable for the custom stage. The 1.4 mm OD estimate is superseded. The CAD
# reference midpoint is the K1 OD midpoint; K2 and the full 1.9–2.2 mm range are retained for
# tolerance-sensitivity studies, and the design stays parametric until receiving inspection.
SELECTED_SCENARIO = "K1"
CAD_REFERENCE_OD_MM = round(0.5 * (K1.od_min_mm + K1.od_max_mm), 2)  # 2.05 mm


def selected_glass_platform() -> "CapillaryPlatform":
    """The selected KIMBLE glass configuration (manufacturer K1, 2.05 mm OD reference midpoint)."""
    return CapillaryPlatform(config=KIMBLE_GLASS, scenario=SELECTED_SCENARIO)


@dataclasses.dataclass(frozen=True)
class IdexP712:
    """IDEX/Upchurch P-712 PEEK low-pressure Tee — verified catalog specs (ECR §2; IDEX, 2026-11-18).

    The catalog pressure rating is for the Tee itself with 1/16" tubing; it does NOT transfer to an
    assembled glass reactor (ECR §2, §13). ``pressure_rating_bar`` is recorded as a component spec,
    never as a system qualification.
    """
    part_number: str = "P-712"
    manufacturer: str = "IDEX Health & Science / Upchurch Scientific"
    material: str = "PEEK"
    thru_hole_in: float = 0.020
    thru_hole_mm: float = 0.50
    tubing_od_in: str = "1/16"
    tubing_od_mm: float = 1.5875
    thread: str = "1/4-28 flat-bottom"
    swept_volume_uL: float = 2.9
    pressure_rating_psi: float = 1000.0
    pressure_rating_bar: float = 69.0
    included_fittings: str = "(3) XP-235 flangeless nuts"
    source_url: str = "https://chromtech.com/p-712-tee-assembly-14-28-116in-peek-020-thru-h"

    @property
    def methane_pressure_qualified_for_system(self) -> bool:
        # The component rating never qualifies the assembled glass system.
        return False


P712 = IdexP712()


@dataclasses.dataclass(frozen=True)
class CapillaryPlatform:
    """A selected capillary configuration — the Config A/B selector (ECR §3, §16).

    For ``kimble_glass`` a scenario (K1/K2) must be given, because the dimensions are ambiguous.
    For ``fused_silica`` the dimensions come from the existing ``Params`` (ECR §12), not redefined
    here. Dimensions are returned as ranges where the source is a range, never collapsed to a single
    fabricated value.
    """
    config: str
    scenario: Optional[str] = None
    _params: Params = dataclasses.field(default_factory=Params, repr=False)

    def __post_init__(self):
        if self.config not in (FUSED_SILICA, KIMBLE_GLASS):
            raise ValueError(f"config must be {FUSED_SILICA!r} or {KIMBLE_GLASS!r}, got {self.config!r}")
        if self.config == KIMBLE_GLASS:
            if self.scenario not in SCENARIOS:
                raise ValueError(f"kimble_glass requires scenario in {list(SCENARIOS)}, got {self.scenario!r}")
        elif self.scenario is not None:
            raise ValueError("fused_silica takes no scenario (dimensions come from Params)")

    # ---- dimensions (mm); ranges for the glass, points for the silica ----
    @property
    def id_range_mm(self) -> tuple[float, float]:
        if self.config == KIMBLE_GLASS:
            s = SCENARIOS[self.scenario]
            return (s.id_min_mm, s.id_max_mm)
        idv = self._params.capillary_id  # 0.100 mm, CONFIRMED by Molex (Params docstring)
        return (idv, idv)

    @property
    def od_range_mm(self) -> tuple[float, float]:
        if self.config == KIMBLE_GLASS:
            s = SCENARIOS[self.scenario]
            return (s.od_min_mm, s.od_max_mm)
        od = self._params.finished_od if hasattr(self._params, "finished_od") else self._params.capillary_od
        return (od, od)

    @property
    def length_mm(self) -> float:
        if self.config == KIMBLE_GLASS:
            return SCENARIOS[self.scenario].length_mm
        return self._params.capillary_total_length

    @property
    def material(self) -> str:
        return "borosilicate glass 3.3 (KIMAX-51)" if self.config == KIMBLE_GLASS else "fused silica (coated)"

    @property
    def methane_pressure_rated(self) -> bool:
        # Melting-point glass is never methane-pressure rated (ECR §3, §13). The fused-silica path is
        # also NOT presently qualified (pressure boundary is BLOCKED repo-wide); returns False here
        # too so no caller can read a pressure qualification out of a platform object.
        return False

    def summary(self) -> dict:
        id_lo, id_hi = self.id_range_mm
        od_lo, od_hi = self.od_range_mm
        out = {
            "config": self.config,
            "ecr_configuration": "A (KIMBLE glass)" if self.config == KIMBLE_GLASS else "B (fused silica)",
            "scenario": self.scenario,
            "material": self.material,
            "id_mm": [id_lo, id_hi],
            "od_mm": [od_lo, od_hi],
            "length_mm": self.length_mm,
            "methane_pressure_rated": self.methane_pressure_rated,
            "dimensional_status": ("PUBLISHED-UNVERIFIED — confirm by receiving inspection"
                                   if self.config == KIMBLE_GLASS else "per Params (fused-silica design of record)"),
        }
        if self.config == KIMBLE_GLASS:
            out["scenario_basis"] = SCENARIOS[self.scenario].basis
            out["wall_mm"] = SCENARIOS[self.scenario].wall_mm
        return out
