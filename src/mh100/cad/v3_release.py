"""V3 integration release manifest, interface evidence, and separation of concerns.

This is NOT an equipment release. The presence of STL/STEP is not proof of
mechanical attachment, sealing, optical clearance, thermal calibration or methane
qualification. All site/physical validation is evidence-gated and defaults false.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

ROOT=Path(__file__).resolve().parents[3]

# Exact design baseline: no manufactured parts merged into printable meshes.
PRINTED_PARTS={
    "main_body":"outputs/kimble_stack_v3/stl/platform_v3_xrr1_FIT_ONLY_d79p5.stl",
    "humidity_lower":"outputs/kimble_stack_v3/humidity_case/stl/humidity_v3_B_lower_frame_FIT_ONLY.stl",
    "humidity_upper":"outputs/kimble_stack_v3/humidity_case/stl/humidity_v3_B_removable_upper_FIT_ONLY.stl",
}
METAL_PARTS={
    "cold_block":"outputs/kimble_stack_v2/step/cold_block_v2.step",
    "split_keeper":"outputs/kimble_stack_v2/step/keeper_v2.step",
}
REFERENCE_PARTS={
    "water_block":"40 x 80 x 12 mm, purchased and installed after printing",
    "tec":"Marlow TR060-6.5-40-01LS, purchased and installed after printing",
    "window":"12.7 mm dia x 1.0 mm fused silica, purchased and installed after printing",
    "capillary":"KIMBLE 100 mm, OD 1.9..2.2 mm and ID 1.5..1.8 mm UNMEASURED",
    "inlet_sleeve":"existing independent Rev B sleeve; no position change",
    "outlet_sleeve":"existing independent Rev B sleeve; no position change",
    "xrr1":"Thorlabs XRR1 rotating face; imperial mounting geometry not verified",
}
# V2 open observation zone must NOT be replaced by the old Rev B 1.4 mm
# restrictive optical keeper. Preserve the V2 split pads.
OPTICAL_BASELINE="V2_SPLIT_KEEPER_OPEN_OBSERVATION_ZONE"
HUMIDITY_BASELINE="V3_B_TWO_PIECE_FIT_TRIAL"
PRESSURE_OPERATION_APPROVED=False

REQUIRED_GATE_NAMES=(
    "xrr1_hole_pattern_and_thread_measured",
    "xrr1_bolted_retention_and_moments_qualified",
    "objective_model_working_distance_and_turret_sweep_measured",
    "v2_window_carrier_to_humidity_lid_fit_tested",
    "humidity_joint_fasteners_and_gasket_compression_verified",
    "capillary_feedthroughs_and_dry_n2_purge_leak_tested",
    "dew_point_and_window_heater_tested",
    "kimble_od_and_sleeve_fit_measured",
    "tec_preload_stops_and_hot_side_heat_rejection_verified",
    "copper_to_dummy_capillary_temperature_calibrated",
    "full_assembly_fit_and_slicer_inspected",
)

@dataclass(frozen=True)
class ReleaseEvidence:
    checks: Mapping[str, bool]
    source_links: Mapping[str,str]

    def pending(self)->tuple[str,...]:
        return tuple(k for k in REQUIRED_GATE_NAMES
                     if self.checks.get(k) is not True or not self.source_links.get(k,"").strip())

    def qualified_for_nonpressurized_bench_use(self)->bool:
        return not self.pending()

    def qualified_for_methane_pressure(self)->bool:
        # Independent EHS-approved pressure containment design and test not supplied.
        return False


def default_evidence()->ReleaseEvidence:
    return ReleaseEvidence(checks={},source_links={})


def verify_generated_files(root:Path=ROOT)->tuple[str,...]:
    missing=[]
    for name,rel in {**PRINTED_PARTS,**METAL_PARTS}.items():
        if not (root/rel).is_file():
            missing.append(f"{name}: {rel}")
    return tuple(missing)
