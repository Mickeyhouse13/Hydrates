"""Physics-driven design documents (docs/physics_design/00-10).

Run:  PYTHONPATH=src python -m mh100.validation.physics_design [--fast]
Writes docs/physics_design/*.md, outputs/calculations/pd_*.csv and outputs/plots/pd_geometry_study.png. `--fast` runs a single assumption scenario (for tests).
No CAD, purchasing or fabrication output."""
from __future__ import annotations

import sys

from . import pd_docs_a as A, pd_docs_b as B, pd_docs_c as C, pd_docs_d as D
from .pd_common import DOCS, compute_context

NAMES = {"00": ("00_index.md", D.doc00), "01": ("01_requirements_matrix.md", A.doc01), "02": ("02_governing_equations_boundary_conditions.md", A.doc02),
         "03": ("03_geometry_optimization_sensitivity.md", B.doc03), "04": ("04_multiphysics_interaction_uncertainty.md", B.doc04),
         "05": ("05_capillary_contact_support_cover_modular_cartridge.md", C.doc05), "06": ("06_two_phase_mixing_operating_modes.md", C.doc06),
         "07": ("07_thermal_tec_configuration.md", C.doc07), "08": ("08_pressure_boundary_blockage_safety.md", C.doc08), "09": ("09_component_supplier_register.md", D.doc09),
         "10": ("10_cad_design_change_specification.md", D.doc10)}


def build(fast=False):
    ctx = compute_context(fast=fast)
    DOCS.mkdir(parents=True, exist_ok=True)
    out = []
    for key, (fname, fn) in NAMES.items():
        text = fn(ctx)
        (DOCS / fname).write_text(text, encoding="utf-8")
        out.append(DOCS / fname)
    return out


if __name__ == "__main__":
    for p in build(fast="--fast" in sys.argv):
        print(p)
