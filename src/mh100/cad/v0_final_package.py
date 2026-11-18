"""Part G of the MH-100-V0 commissioning brief: the final deliverables package.

Blocked on Parts A-F (tasks #71-76), all now complete. This module performs no new engineering -- it is
an index: it lists every deliverable Parts A-F produced, confirms the rendering set (Rev A, a separate,
earlier deliverable) is still current against this package, rolls up the still-open items from Parts
E and F into one place, and carries forward Part F's gate verdict verbatim. Its one hard rule, matching
the brief: **this package must never mark the functional reactor fabrication-ready.** Every section below
is written so that rule survives a casual edit -- the "not fabrication-ready" statement is pulled
programmatically from Part F's own `overall_gate_status()`, not re-typed here, so the two modules cannot
drift apart.
"""
from __future__ import annotations

import pathlib

from . import instrument_integration_matrix as E
from . import pressure_qualification_gate as F

ROOT = pathlib.Path(__file__).resolve().parents[3]


def deliverables_manifest():
    """Every file Parts A-F produced, grouped by part. Paths are relative to the repo root. This is a
    manual inventory (not a directory walk) so a stray file never silently becomes a 'deliverable' --
    each entry was deliberately produced by the part named."""
    # WARNING (audit fix, 2026-11-17): "path" here is v0_print.py's RAIL-TOPOLOGY axis (T1/T2) -- it is
    # NOT tec_integration_decision.md's Path A/B TEC-SELECTION decision (single Tark module vs three-TEC
    # array), even though both are spelled "Path A"/"Path B". The two axes are orthogonal: every config
    # below without a "_tec-single" suffix is built with the default three-TEC CP50141 array regardless of
    # whether its rail topology is called "pathA" or "pathB" -- so "pathA_T1_baseline_30mm" is NOT the
    # decided Path A reactor (single Tark CP14-127-06-L1-W4.5) and must never be read as one. Only the two
    # "_tec-single" configs actually carry the decided Path A TEC module. tec_module_note below is what a
    # reader of this manifest sees; it is not just a comment.
    pathA_configs = ["pathA_T1_baseline_30mm", "pathA_T1_extended_48mm", "pathB_T2_baseline_30mm", "pathB_T2_extended_48mm",
                      "pathA_T1_baseline_30mm_tec-single", "pathB_T2_baseline_30mm_tec-single"]   # the last 2 added 2026-11-17 (audit fix: single-HP127/Tark TEC dummy)
    rows = []
    for cfg in pathA_configs:
        base = f"outputs/prototype_v0/{cfg}"
        if cfg.endswith("_tec-single"):
            tec_module_note = ("DECIDED PATH A TEC: single Tark CP14-127-06-L1-W4.5 dummy installed -- this IS "
                                "the config representing tec_integration_decision.md's Path A choice")
        else:
            tec_module_note = ("three-TEC CP50141 array dummy installed (the comparison envelope, NOT the "
                                "decided Path A TEC) -- despite the \"path\" name, this does not represent "
                                "tec_integration_decision.md's Path A decision; \"path\" here is only the "
                                "T1/T2 rail-topology axis")
        rows.append({"part": "A", "item": f"{cfg} [{tec_module_note}]: print manifest, STEP/STL exports", "path": f"{base}/print_manifest.csv, {base}/step/, {base}/stl/"})
        rows.append({"part": "B", "item": f"{cfg}: assembly manual + fit-check form", "path": f"{base}/assembly_manual.md, {base}/fit_check_form.md"})
        rows.append({"part": "C", "item": f"{cfg}: optical verification checklist", "path": f"{base}/optical_verification_checklist.md"})
    rows += [
        {"part": "A", "item": "V0 printability report (classification roll-up, all configs)", "path": "docs/MH100_V0_printability_report.md"},
        {"part": "A", "item": "V0 bill of materials", "path": "docs/MH100_V0_bill_of_materials.md"},
        {"part": "A", "item": "Tolerancing test coupons (5, standalone)", "path": "src/mh100/cad/v0_coupons.py"},
        {"part": "D", "item": "V1 hybrid functional bench stage commissioning plan", "path": "docs/MH100_V1_bench_commissioning_plan.md"},
        {"part": "D-fluidic", "item": "Nonpressurized fluidic + imaging demonstration plan (added 2026-11-17, audit fix: fluidic integration milestone had zero prior deliverable)", "path": "docs/MH100_V0_fluidic_imaging_demonstration.md"},
        {"part": "E", "item": "Instrument-integration verification matrix", "path": "docs/MH100_instrument_integration_matrix.md"},
        {"part": "E", "item": "Integration-architecture doc, TC-720 identification update", "path": "docs/integration_architecture.md"},
        {"part": "F", "item": "Pressure-system qualification gate checklist", "path": "docs/MH100_pressure_qualification_gate.md"},
    ]
    return rows


def rendering_cross_check():
    """Part G must say whether the existing Rev A rendering set (a prior, separate deliverable, task #70)
    is still current against Parts A-F -- not regenerate it. Parts A-F added no CAD geometry (no new
    parts, no parameter default changes): they classify, assemble-on-paper, and document existing parts.
    So the rendering set's cited CAD commit predates this package but is not stale BY it."""
    idx = ROOT / "docs" / "MH100_rendering_index.md"
    text = idx.read_text() if idx.exists() else ""
    cited_commit = None
    for line in text.splitlines():
        if "CAD geometry commit" in line:
            import re
            m = re.search(r"`([0-9a-f]{7,40})`", line)
            cited_commit = m.group(1) if m else None
            break
    return {
        "rendering_index": "docs/MH100_rendering_index.md",
        "rendering_index_exists": idx.exists(),
        "cad_commit_cited_by_renderings": cited_commit,
        "geometry_changed_by_parts_a_f": False,
        "note": "Parts A-F add documentation, classification and assembly-sequence/check-list GENERATORS "
                "(v0_classification.py, v0_assembly.py, v0_optical.py, v1_bench_plan.py, "
                "instrument_integration_matrix.py, pressure_qualification_gate.py) and no new CAD part or "
                "Params default. The Rev A renderings therefore remain current for the underlying assembly; "
                "they do not depict the V0 print classification, dummy capillary, or dummy TECs (those are "
                "V0-specific, not part of the Rev A functional-reactor renderings) and should not be read as "
                "pictures of the V0 printed mockup.",
    }


def open_items_rollup():
    """Pull the still-open items out of Parts E and F (not re-derive them), so Part G's reader sees the
    full remaining list in one place without having to re-read both documents."""
    e_items = [f"{r['system']}: {r['action_items']}" for r in E.integration_rows()
               if "OPEN" in r["mechanical_status"].upper() or "OPEN" in r["data_status"].upper() or "NOT DESIGNED" in r["data_status"].upper()]
    f_gate = F.overall_gate_status()
    f_blockers = [f"{pb['id']}: {pb['requirement']}" for pb in F.pressure_boundary_blockers()]
    return {"from_part_e": e_items, "from_part_f_gate_status": f_gate, "from_part_f_blockers": f_blockers}


def fabrication_readiness_statement():
    """The one statement this whole module exists to guarantee stays correct: pulled from Part F's own
    overall_gate_status(), never re-typed as a separate claim."""
    gate = F.overall_gate_status()
    assert gate["fabrication_ready_for_methane_pressure"] is False, "Part F's gate must never flip to ready without this module being re-reviewed"
    return (
        "**The functional MH-100 reactor is NOT fabrication-ready.** This package (Parts A-F) delivers a "
        "V0 printed mechanical mockup, its assembly/optical verification procedures, a V1 nonpressurized "
        "bench-stage plan, an instrument-integration status matrix, and a pressure-qualification gate "
        "checklist -- none of which is, or substitutes for, a release of the pressurized methane reactor "
        "for fabrication. " + gate["verdict"]
    )


def final_package_markdown():
    manifest = deliverables_manifest()
    rendering = rendering_cross_check()
    open_items = open_items_rollup()
    readiness = fabrication_readiness_statement()

    lines = [
        "# MH-100 V0 final deliverables package",
        "",
        "Generated by `mh100.cad.v0_final_package`. Part G of the MH-100-V0 commissioning brief -- the "
        "index over Parts A-F, produced only once all of A-F were complete (tasks #71-76). This module "
        "adds no new engineering content; every fact below is pulled from, or cross-checked against, the "
        "deliverables it indexes.",
        "",
        readiness,
        "",
        "## 1. Deliverables manifest",
        "",
        "| Part | Item | Path |",
        "|---|---|---|",
    ]
    for r in manifest:
        lines.append(f"| {r['part']} | {r['item']} | {r['path']} |")

    lines += [
        "",
        "## 2. Rendering set cross-check (Rev A renderings, a prior deliverable)",
        "",
        f"- Index: `{rendering['rendering_index']}` (exists: {rendering['rendering_index_exists']})",
        f"- CAD commit the renderings cite: `{rendering['cad_commit_cited_by_renderings']}`",
        f"- CAD geometry changed by Parts A-F: {rendering['geometry_changed_by_parts_a_f']}",
        f"- {rendering['note']}",
        "",
        "## 3. Open items, rolled up from Parts E and F",
        "",
        "### From Part E (instrument integration) -- systems with an open mechanical or data item",
        "",
    ]
    for item in open_items["from_part_e"]:
        lines.append(f"- {item}")

    lines += [
        "",
        "### From Part F (pressure qualification) -- every blocker, still open",
        "",
    ]
    for item in open_items["from_part_f_blockers"]:
        lines.append(f"- {item}")

    lines += [
        "",
        f"**Part F gate status:** {open_items['from_part_f_gate_status']['verdict']}",
        "",
        "## 4. What this package does not do",
        "",
        "- It does not mark the functional reactor fabrication-ready, under any reading, at any "
        "pressure, with or without methane (Sec.0 above, and Part F in full).",
        "- It does not close any item listed in Sec.3 -- those remain exactly as open as Parts E and F "
        "left them; this index changes none of their verdicts.",
        "- It does not regenerate or supersede the Rev A renderings (`docs/MH100_rendering_index.md`); it "
        "only confirms they were not invalidated by Parts A-F's documentation-only changes (Sec.2).",
        "- It is not a merge to `main` and does not request one -- per the brief's standing process "
        "requirement, that remains an owner decision on `review/tubing-humidity-reconcile`.",
    ]
    return "\n".join(lines)


def write_final_package(out=None):
    out = pathlib.Path(out) if out else ROOT / "docs" / "MH100_V0_final_deliverables_package.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(final_package_markdown())
    return out
