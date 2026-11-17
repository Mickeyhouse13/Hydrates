"""V0.1 print-release item 10: regenerate the renderings and interactive 3D viewer from the approved
V0.1 geometry (the actual parts v0_print.v0_parts() returns for the chosen configuration -- interposer,
reconciled window, corrected enclosure openings -- not the separate Rev A default that
mh100.viz.glb/meshes build from). A new, V0.1-specific GLB (not the existing
outputs/renderings/MH100_RevA_assembly.glb, which stays untouched) so this never overwrites the
authoritative Rev A rendering any other document links to.
"""
from __future__ import annotations

import pathlib

from mh100.viz.glb import write_glb
from mh100.viz.meshes import tessellate, tol_for
from mh100.viz import viewer as VW

from . import v0_classification as C
from . import v0_print as V

ROOT = pathlib.Path(__file__).resolve().parents[3]

CATEGORY_NOTE = {
    C.PRINT_ONLY: "PRINT_ONLY -- on the combined sliceable print plate",
    C.REFERENCE_ONLY: "REFERENCE_ONLY -- envelope export for fit-check; never printed as the functional part",
    C.BLOCKED_DO_NOT_PRINT: "BLOCKED_DO_NOT_PRINT -- unverified structural/pressure interface; clearance mockup only, never installed",
}


def build_v0_1_glb(path="A", window_variant="extended_50mm", objective="50x", tec_module="single",
                    interposer=True, out=None):
    """Tessellate every part v0_print.v0_parts() returns for this config and write one GLB, with each
    node's extras carrying its print_category (PRINT_ONLY/REFERENCE_ONLY/BLOCKED_DO_NOT_PRINT) so a GLB
    viewer can show/hide or colour by print-readiness directly, not by the unrelated Rev A
    schedule.py status/provenance taxonomy the default mh100.viz.glb.export() uses."""
    p, parts = V.v0_parts(path, window_variant, objective, tec_module, interposer)
    tag = V.config_tag(path, window_variant, tec_module, interposer)
    meshes, part_meta = [], {}
    for part in parts:
        category = (C.REFERENCE_ONLY if part.name == "capillary_dummy_rod" else C.print_category(part.name))
        m = tessellate(part.wp, list(part.color), part.alpha, part.name, tol=tol_for(part),
                       provisional=(category == C.BLOCKED_DO_NOT_PRINT or part.name == "cold_spreader"))
        if m is None:
            continue
        meshes.append(m)
        part_meta[part.name] = (category, category, category, "print_readiness", category, CATEGORY_NOTE[category])
    extras = {
        "configuration": f"V0.1 print release `{tag}`: Path {path} ({'T1' if path == 'A' else 'T2'}), "
                          f"{objective} objective, tec_module={tec_module}, window_variant={window_variant}, "
                          f"interposer={interposer} (docs/path_a_interposer_review.md)",
        "print_category_values": "PRINT_ONLY | REFERENCE_ONLY | BLOCKED_DO_NOT_PRINT -- src/mh100/cad/v0_classification.py",
        "status": "PROVISIONAL mechanical/microscope fit-check prototype -- NOT the pressurised reactor design, see docs/MH100_V0_1_print_readiness_report.md for the PASS/FAIL gate",
    }
    out = pathlib.Path(out) if out else ROOT / "outputs" / "prototype_v0_1" / "renderings" / f"MH100_V0_1_assembly_{tag}.glb"
    return write_glb(meshes, out, extras=extras, part_meta=part_meta), tag


def build_v0_1_viewer(path="A", window_variant="extended_50mm", objective="50x", tec_module="single",
                       interposer=True, out_dir=None):
    glb_path, tag = build_v0_1_glb(path, window_variant, objective, tec_module, interposer)
    out_dir = pathlib.Path(out_dir) if out_dir else glb_path.parent
    html_out = out_dir / f"viewer_{tag}.html"
    # V0.2 item 7 (owner instruction): exact objective/window length/interposer/source-commit stamped here
    # too, from the same V.config_identity() every other release manifest uses -- not re-typed ad hoc.
    identity = V.config_identity(path, window_variant, objective, tec_module, interposer)
    config_note = (f"V0.1 print release: {V.format_config_identity_line(identity)} PROVISIONAL "
                    "mechanical/microscope fit-check prototype -- not the pressurised reactor design.")
    # explode_json={}: Rev A's exploded_offsets() is keyed to the Rev A default part list (schedule.py),
    # which does not include this config's reconciled/interposer-specific parts (e.g. cold_spreader) --
    # pass no offsets rather than a partial/mismatched set; the viewer's explode control simply has
    # nothing to move for parts with no entry.
    return VW.build(glb_path=glb_path, out=html_out, config_note=config_note, explode_json={}), glb_path
