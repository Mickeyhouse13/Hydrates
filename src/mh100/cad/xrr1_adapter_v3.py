"""Assembly V3 XRR1 direct-mount adapter: configuration and qualification gates.

Planning model only. All length units are millimetres. The Hammond 1550Z106
is a historical envelope only, never an assembly member. This module never
guesses the imperial XRR1 platform hole locations or dimensions.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from math import hypot, pi
from typing import Optional, Tuple

RELEASE_STATE = "PLANNING_ONLY"
PRESSURE_RATED = False
HAMMOND_IN_ASSEMBLY = False

@dataclass(frozen=True)
class MountMeasurement:
    """Measured or verified XRR1 attachment specification (all in mm except thread)."""
    holes_xy: Tuple[Tuple[float, float], ...]
    thread: str
    engagement_mm: float
    source: str
    verified: bool = False

    def validate(self) -> None:
        if not self.verified or not self.source.strip():
            raise ValueError("XRR1 mounting hole pattern requires verified evidence")
        if len(self.holes_xy) < 3 or len(set(self.holes_xy)) != len(self.holes_xy):
            raise ValueError("At least three distinct measured mounting holes required")
        if not self.thread or self.engagement_mm <= 0:
            raise ValueError("Verify imperial thread and screw engagement")
        a,b,c = self.holes_xy[:3]
        if abs((b[0]-a[0])*(c[1]-a[1])-(c[0]-a[0])*(b[1]-a[1])) < 1e-6:
            raise ValueError("Mounting holes cannot all be collinear")

@dataclass(frozen=True)
class InterfaceInputs:
    water_block_xyz: Tuple[float,float,float] = (40.0,80.0,12.0)
    receiver_preserved: bool = True
    sleeve_parts_separate: bool = True
    capillary_od_range: Tuple[float,float] = (1.9,2.2)
    capillary_id_range: Tuple[float,float] = (1.5,1.8)
    sleeve_bore_d: float = 2.2
    view_slot_wh: Tuple[float,float] = (1.4,12.0)  # historical Rev B slot only; V2 keeper is split and open
    nominal_flow_ul_min: float = 10.0
    cold_length_mm: float = 40.0
    xrr1_platform_nominal_d_mm: float = 81.0
    xrr1_platform_nominal_height_mm: float = 23.0
    v3_print_body_xy_mm: Tuple[float,float] = (102.0,135.0)
    v3_print_body_height_mm: float = 21.0
    humidity_case_xy_mm: Tuple[float,float] = (78.0,83.0)
    humidity_case_bottom_z_mm: float = 17.5
    humidity_case_top_z_mm: float = 55.0
    humidity_split_z_mm: float = 40.0
    v2_window_bottom_z_mm: float = 31.31
    v2_window_top_z_mm: float = 32.31
    tec_model: str = "Marlow TR060-6.5-40-01LS"
    xrr1_holes: Optional[MountMeasurement] = None
    measured_glass_od_mm: Optional[float] = None
    objective_na: float = 0.65
    objective_wd_mm: Optional[float] = None
    sample_to_window_mm: Optional[float] = None
    objective_body_clearance_mm: Optional[float] = None
    purge_seal_tested: bool = False
    thermal_calibrated: bool = False
    structural_load_verified: bool = False

    def validate_baseline(self) -> None:
        if not self.receiver_preserved or not self.sleeve_parts_separate:
            raise ValueError("Must preserve PlatformV5 receiver and removable sleeves")
        if self.view_slot_wh != (1.4,12.0):
            raise ValueError("Keep the Rev B historical slot reference; optical V2 uses split keeper (open 12 mm)")
        if self.water_block_xyz != (40.0,80.0,12.0):
            raise ValueError("Protect the selected 40 x 80 x 12 mm water-block envelope")
        if self.capillary_od_range[1] > self.sleeve_bore_d:
            raise ValueError("Capillary larger than sleeve bore")
        if abs((self.humidity_case_top_z_mm - self.humidity_case_bottom_z_mm)-37.5)>1e-6:
            raise ValueError("V3-B physical enclosure height must follow known 37.5 mm CAD envelope")
        if self.v2_window_bottom_z_mm != 31.31 or self.v2_window_top_z_mm != 32.31:
            raise ValueError("V2 optical window datum cannot change without renewed optical analysis")
        if self.nominal_flow_ul_min <= 0 or self.cold_length_mm <= 0:
            raise ValueError("Positive flow and cooled length required")

    def sleeve_radial_clearance_range_mm(self) -> Tuple[float,float]:
        lo,hi = self.capillary_od_range
        return ((self.sleeve_bore_d-hi)/2,(self.sleeve_bore_d-lo)/2)

    def residence_time_s(self, length_mm: float, inner_diameter_mm: float) -> float:
        """Nominal single-volume estimate, not actual two-phase phase residence time."""
        if length_mm <= 0 or inner_diameter_mm <= 0:
            raise ValueError("Positive geometry required")
        volume_ul = pi * (inner_diameter_mm/2)**2 * length_mm
        return volume_ul / self.nominal_flow_ul_min * 60

    def residence_time_range_s(self, length_mm: float) -> Tuple[float,float]:
        return tuple(self.residence_time_s(length_mm, d) for d in self.capillary_id_range)

    def observation_transit_range_s(self) -> Tuple[float,float]:
        return self.residence_time_range_s(self.view_slot_wh[1])

    def displacement_mm(self, speed_um_per_s: float, duration_s: float) -> float:
        """Illustrative crystal-motion distance, NOT a hydrate growth velocity."""
        if speed_um_per_s < 0 or duration_s < 0:
            raise ValueError("Nonnegative speed and duration required")
        return speed_um_per_s * duration_s / 1000

    def optical_half_angle_rad(self, refractive_index: float = 1.0) -> float:
        """Approximate geometrical cone only; refraction at glass/window needs ray tracing."""
        import math
        if not (0 < self.objective_na < refractive_index):
            raise ValueError("NA must be smaller than medium refractive index")
        return math.asin(self.objective_na/refractive_index)

    def outstanding_gates(self) -> Tuple[str,...]:
        gates = []
        if self.xrr1_holes is None:
            gates.append("XRR1 imperial mounting positions, screw thread and engagement not verified")
        else:
            try:
                self.xrr1_holes.validate()
            except ValueError as exc:
                gates.append(str(exc))
        if self.measured_glass_od_mm is None:
            gates.append("KIMBLE OD not measured with uncertainty")
        elif self.measured_glass_od_mm > self.sleeve_bore_d:
            gates.append("Glass OD exceeds existing sleeve bore")
        if self.objective_wd_mm is None or self.sample_to_window_mm is None or self.objective_body_clearance_mm is None:
            gates.append("Objective WD, sample/window and turret collision envelopes unverified")
        if not self.thermal_calibrated:
            gates.append("Copper-to-capillary fluid temperature delta not experimentally calibrated")
        if not self.purge_seal_tested:
            gates.append("Purge seals and dew point not validated")
        if not self.structural_load_verified:
            gates.append("Mount load, TEC spring preload and compression stops not validated")
        gates.append("Pressure containing path NOT qualified for methane")
        return tuple(gates)

    def ready_for_fabrication(self) -> bool:
        # Pressure qualification remains a separate independent release gate.
        return not self.outstanding_gates()[:-1]

DEFAULT = InterfaceInputs()
DEFAULT.validate_baseline()
