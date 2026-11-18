"""Part F of the MH-100-V0 commissioning brief: the pressure-system qualification gate checklist.

This module prescribes NO operating pressure, NO pump limit, NO relief set point, and performs NO new
pressure analysis. Every number and requirement here is cited verbatim from work the project already did
(`docs/physics_design/08_pressure_boundary_blockage_safety.md`, README 9.5) and from the enclosure's own
CAD-level classification (`enclosure.py` docstring). This module's only job is to gate: to state, in one
place, that nothing produced by Parts A-E (the V0 print package, V1 bench plan, instrument-integration
matrix) changes, resolves, or is permitted to be read as resolving, any item in that pre-existing blocker
list -- and to make the enclosure's classification (dry-gas housing, NOT a pressure vessel) an explicit,
checkable gate rather than a buried docstring comment.

If a future reader is tempted to treat V0/V1 completion as "ready for methane" or "ready for pressure,"
this module is what should stop them, by naming exactly what remains BLOCKED and why none of Parts A-E
touches it.
"""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[3]


def enclosure_classification_gate():
    """The one classification fact Part F exists to hold the line on. Sourced from README 9.5 and the
    enclosure CAD module's own docstring -- not re-derived, not loosened, not strengthened here."""
    return {
        "classification": "DRY-GAS HOUSING (dry-N2 purge environmental enclosure), NOT a pressure vessel",
        "source": "README 9.5 ('The enclosure must not be assumed to contain high-pressure methane unless "
                   "independently designed and qualified for that purpose.'); src/mh100/cad/enclosure.py "
                   "docstring ('NOT a pressure containment: it must not be assumed to contain high-pressure "
                   "methane')",
        "what_v0_v1_do_not_change": "Parts A-D (print package, assembly, optical checklist, V1 bench plan) "
                   "never model, test, or imply enclosure pressure capability. The V1 bench stage (Part D) "
                   "is explicitly nonpressurized. Nothing in this repo re-derives an enclosure pressure "
                   "rating; this classification stands exactly as README 9.5 states it.",
        "actual_pressure_boundary": "the capillary + its fittings/unions/tee/pressure tap (see "
                   "docs/physics_design/08_pressure_boundary_blockage_safety.md Sec.1) -- a boundary "
                   "entirely INSIDE the dry-gas housing, never the housing wall itself. The housing's "
                   "feedthroughs (Part B's connector/port work) only need to be dry-gas-tight, not "
                   "pressure-rated for methane.",
    }


def pressure_boundary_blockers():
    """The 8 pre-existing BLOCKER requirements from docs/physics_design/08_pressure_boundary_blockage_safety.md
    Sec.3, cited verbatim (IDs and text), each annotated with whether anything in Parts A-E touched it."""
    return [
        {"id": "PB-01", "requirement": "Obtain the capillary pressure rating (or a qualification test plan) from Molex for the finished OD actually used.",
         "status": "BLOCKER (not obtained)", "touched_by_a_e": "No. The V0 dummy capillary rod (Part A) is explicitly never rated for methane pressure; it is a geometry stand-in only."},
        {"id": "PB-02", "requirement": "Obtain manufacturer ratings and compatible connection designs for every pressure-bearing element (fitting-to-capillary seal, tee, valves, regulator, transducers) at the working fluid (methane + water) and temperature.",
         "status": "BLOCKER (partly sourced; capillary-OD compatibility unverified)", "touched_by_a_e": "No. Part A classifies fitting_inlet/outlet, tee_junction and pressure_tap as BLOCKED -- printed only as clearance envelopes, never as qualified parts (v0_classification.py)."},
        {"id": "PB-03", "requirement": "Define the maximum allowable working pressure of the assembled boundary and set pump limit, trip and relief below it, each independent of the control software.",
         "status": "BLOCKER", "touched_by_a_e": "No. This module deliberately does not define one -- see the module docstring."},
        {"id": "PB-04", "requirement": "Hydrate-blockage, trapped-pressure, locked-liquid expansion, regulator failure and capillary-breakage analyses reviewed by the facility safety authority.",
         "status": "BLOCKER (bounds only in this repo)", "touched_by_a_e": "No. Parts A-E never engage the facility safety-authority review process."},
        {"id": "PB-05", "requirement": "Qualify the assembled boundary (proof / leak test at the facility-approved procedure) independently of component ratings and elastic stress calculations.",
         "status": "BLOCKER", "touched_by_a_e": "No. No proof or leak test of any kind has been run on anything in this repo; Part C's optical checklist is a dry mechanical/optical check only."},
        {"id": "PB-06", "requirement": "Isolation / relief strategy for each operating mode; stopped-flow (mode C) must not run before PB-03..PB-05 are met.",
         "status": "BLOCKER for mode C", "touched_by_a_e": "No. Not addressed."},
        {"id": "PB-07", "requirement": "Enclosure relief path, approved vent, methane detection and glass-fragment containment.",
         "status": "BLOCKER (undesigned)", "touched_by_a_e": "No. The V0/V1 enclosure (Parts A, D) is a dry-gas housing with no relief path, vent, or detection designed -- consistent with its classification (not a pressure vessel), not a substitute for one."},
        {"id": "PB-08", "requirement": "Institutional safety approval before any pressurised operation.",
         "status": "BLOCKER (not requested)", "touched_by_a_e": "No. Not requested anywhere in this repo's history."},
    ]


def gate_checklist_rows():
    """The checklist itself: one row per gate item, with a pass/fail-style verdict that is always either
    'OPEN' (matching the underlying blocker) or 'N/A -- not a pressure item'. No row can read PASSED,
    because no pressure qualification work has occurred."""
    rows = []
    for pb in pressure_boundary_blockers():
        rows.append({
            "gate": f"{pb['id']}: {pb['requirement']}",
            "verdict": "OPEN -- " + pb["status"],
            "note": pb["touched_by_a_e"],
        })
    cls = enclosure_classification_gate()
    rows.append({
        "gate": "Enclosure remains classified as a dry-gas housing, not a pressure vessel",
        "verdict": "HOLDS -- classification unchanged by this package",
        "note": cls["what_v0_v1_do_not_change"],
    })
    rows.append({
        "gate": "This package (Parts A-E) prescribes no operating pressure, pump limit, or relief set point",
        "verdict": "HOLDS -- confirmed by inspection of Parts A-E's own outputs",
        "note": "No file under outputs/prototype_v0/ or docs/MH100_V1_bench_commissioning_plan.md or "
                "docs/MH100_instrument_integration_matrix.md states a pressure value for methane "
                "operation; Part D's acceptance criteria are all thermal/electrical/optical, not pressure.",
    })
    return rows


def overall_gate_status():
    rows = gate_checklist_rows()
    open_count = sum(1 for r in rows if r["verdict"].startswith("OPEN"))
    return {
        "total_gates": len(rows),
        "open_gates": open_count,
        "fabrication_ready_for_methane_pressure": False,
        "verdict": ("NOT READY. " if open_count else "") +
                   f"{open_count} of {len(rows)} gates are OPEN (all inherited from "
                   "docs/physics_design/08_pressure_boundary_blockage_safety.md, none newly closed or "
                   "newly opened by this module). The enclosure classification and no-prescribed-pressure "
                   "gates both HOLD.",
    }


def gate_checklist_markdown():
    cls = enclosure_classification_gate()
    blockers = pressure_boundary_blockers()
    rows = gate_checklist_rows()
    overall = overall_gate_status()

    lines = [
        "# MH-100 pressure-system qualification gate checklist",
        "",
        "Generated by `mh100.cad.pressure_qualification_gate`. Part F of the MH-100-V0 commissioning "
        "brief. **This module performs no pressure analysis and prescribes no operating pressure, pump "
        "limit, or relief set point.** It is a gate: a single place that states which pre-existing "
        "pressure-qualification blockers remain open, and confirms that nothing produced in Parts A-E "
        "(the V0 print package, V1 bench plan, instrument-integration matrix) closes, loosens, or should "
        "be read as closing any of them.",
        "",
        "## 1. Enclosure classification (the gate this module exists to hold)",
        "",
        f"**{cls['classification']}**",
        "",
        f"Source: {cls['source']}",
        "",
        f"What Parts A-D do not change: {cls['what_v0_v1_do_not_change']}",
        "",
        f"The actual methane pressure boundary: {cls['actual_pressure_boundary']}",
        "",
        "## 2. Pre-existing pressure-boundary blockers (cited, not re-derived)",
        "",
        "Source: `docs/physics_design/08_pressure_boundary_blockage_safety.md` Sec.3. Every ID, requirement "
        "text, and status below is quoted from that document; this module adds only the right-hand column "
        "confirming Parts A-E did not touch it.",
        "",
        "| ID | Requirement | Status | Touched by Parts A-E? |",
        "|---|---|---|---|",
    ]
    for pb in blockers:
        lines.append(f"| {pb['id']} | {pb['requirement']} | {pb['status']} | {pb['touched_by_a_e']} |")

    lines += [
        "",
        "## 3. Gate checklist",
        "",
        "| Gate | Verdict | Note |",
        "|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| {r['gate']} | {r['verdict']} | {r['note']} |")

    lines += [
        "",
        "## 4. Overall gate status",
        "",
        f"**Fabrication-ready for methane pressure operation: {overall['fabrication_ready_for_methane_pressure']}**",
        "",
        overall["verdict"],
        "",
        "## 5. What this gate explicitly does not do",
        "",
        "- It does not propose a maximum allowable working pressure, pump limit, trip, or relief set "
        "point -- PB-03 stays a facility/engineering decision this module does not make.",
        "- It does not perform or substitute for a proof test, leak test, or facility safety-authority "
        "review -- PB-04/PB-05/PB-08 stay open regardless of how complete the V0/V1 mechanical and "
        "thermal work (Parts A-D) becomes.",
        "- It does not reclassify the enclosure. The dry-gas-housing classification in Sec.1 is a floor, "
        "not a target to design toward relaxing.",
        "- It is not a safety approval of any kind, and does not authorize pressurised operation, methane "
        "use, or hydrate formation at any scale.",
    ]
    return "\n".join(lines)


def write_gate_checklist(out=None):
    out = pathlib.Path(out) if out else ROOT / "docs" / "MH100_pressure_qualification_gate.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(gate_checklist_markdown())
    return out
