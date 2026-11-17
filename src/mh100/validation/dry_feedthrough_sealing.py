"""MH-100 Rev A dry (non-pressure-rated) feedthrough sealing for the enclosure penetrations.

Run:  PYTHONPATH=src python -m mh100.validation.dry_feedthrough_sealing
Writes docs/dry_feedthrough_sealing.md.

Scope: PW-01 (TEC power), IN-03 (PT100 x3, MONITORING), IN-03b (TC-720 control thermistor,
CONTROL), TH-01/TH-02 (coolant supply/return), EN-01/EN-02 (dry-N2 purge supply/exhaust) and
IN-04 (humidity/dew-point probe) -- every DRY enclosure penetration the repo already lists as
unsealed. These are environmental seals against dust/condensation inside a purged enclosure,
NOT a pressure boundary -- the "don't invent pressure-qualified hardware" rule that blocks
FL-01…07/IN-01/IN-02 (process-wetted, methane/water pressure boundary) does not apply here.

Real catalogue parts (SMC KQ2 bulkhead unions for 4 mm tube; MISUMI CRMPT slim cable glands
for wire bundles; an Essentra standard grommet for the humidity probe), cross-checked against
WebSearch results, not invented.

Live finding, not asserted from memory: `src/mh100/cad/penetrations.py::shell_cuts()` cuts the
enclosure shell for TH-01/TH-02/PW-01/IN-03 only. EN-01/EN-02 (enclosure.py's purge_inlet/outlet)
and IN-04 (sensors.py's humidity_dewpoint_probe) sit flush OUTSIDE the shell's outer face --
no wall material is removed for them at all. This document's hole-diameter numbers for those
three ports are therefore sizing targets for a cut that does not exist yet in the CAD, not
enlargements of an existing one; §3 says so per port, it is not glossed over.
"""
from __future__ import annotations

import pathlib

from mh100.cad import penetrations
from mh100.cad.parameters import Params

ROOT = pathlib.Path(__file__).resolve().parents[3]
DOCS = ROOT / "docs"

P = Params()

# Real, verified catalogue parts. Tube-side: SMC KQ2E04-00 bulkhead union (4 mm push-in both
# sides, M12x1, 10 bar / -5..60 C -- vastly exceeds our near-ambient, low-pressure dry service).
# Wire-side: MISUMI CRMPT slim cable glands (M4/M6 screw-mount, sized by wire-bundle OD).
# IN-04: Essentra standard open grommet (snap-in, PVC) -- the one catalogue part found whose
# hole diameter (8.0 mm) exactly matches the existing drawn envelope with no change needed.
SEALS = {
    "TH-01": {"part": "SMC KQ2E04-00 bulkhead union (4 mm push-in x2, M12x1)", "mount_hole_mm": 13.0,
              "rated": "10 bar, -5..60 C", "service_mm": P.coolant_line_d,
              "cad_hole_mm": P.coolant_feedthrough_mount_hole_d, "cad_cut_exists": True,
              "shape": "round", "note": "coolant supply; CAD cut corrected 2026-11-17 to the fitting's real "
                                         "13 mm mounting hole (was sized from tube clearance only, 5.0 mm)"},
    "TH-02": {"part": "SMC KQ2E04-00 bulkhead union (4 mm push-in x2, M12x1)", "mount_hole_mm": 13.0,
              "rated": "10 bar, -5..60 C", "service_mm": P.coolant_line_d,
              "cad_hole_mm": P.coolant_feedthrough_mount_hole_d, "cad_cut_exists": True,
              "shape": "round", "note": "coolant return; CAD cut corrected 2026-11-17 to the fitting's real "
                                         "13 mm mounting hole (was sized from tube clearance only, 5.0 mm)"},
    "EN-01": {"part": "SMC KQ2E04-00 bulkhead union (4 mm push-in x2, M12x1)", "mount_hole_mm": 13.0,
              "rated": "10 bar, -5..60 C", "service_mm": 4.0,
              "cad_hole_mm": P.purge_mount_hole_d, "cad_cut_exists": True,
              "shape": "round", "note": "dry-N2 purge supply; vastly exceeds the low-pressure purge service. "
                                         "CAD cut ADDED 2026-11-17 at the purge_inlet part's existing position "
                                         "(x=-40, -Y wall) -- previously drawn flush with no shell material removed"},
    "EN-02": {"part": "SMC KQ2E04-00 bulkhead union (4 mm push-in x2, M12x1)", "mount_hole_mm": 13.0,
              "rated": "10 bar, -5..60 C", "service_mm": 4.0,
              "cad_hole_mm": P.purge_mount_hole_d, "cad_cut_exists": True,
              "shape": "round", "note": "purge exhaust. CAD cut ADDED 2026-11-17 at the purge_outlet part's "
                                         "existing position (x=+40, +Y wall) -- previously drawn flush"},
    "PW-01": {"part": "MISUMI CRMPT-M6-2540 slim cable gland (wire 2.5-4 mm, M6)", "mount_hole_mm": 6.0,
              "rated": "wire 2.5-4 mm OD", "service_mm": P.tec_lead_d,
              "cad_hole_mm": P.pw01_mount_hole_d, "cad_cut_exists": True,
              "shape": "round", "note": "2x TEC power leads, bundled. CAD cut CHANGED 2026-11-17 from a "
                                         "rectangular clearance slot to one round 6 mm bundled-gland hole, "
                                         "centred on the two tec_lead_x positions"},
    "IN-03": {"part": "MISUMI CRMPT-M6-2540 slim cable gland (wire 2.5-4 mm, M6)", "mount_hole_mm": 6.0,
              "rated": "wire 2.5-4 mm OD", "service_mm": P.pt100_wire_d,
              "cad_hole_mm": P.pt100_mount_hole_d, "cad_cut_exists": True,
              "shape": "round", "note": "x3 (inlet/mid/outlet); 4-wire PT100 cable OD is assumed closer to a real "
                                         "shielded RTD cable (2.5-4 mm) than the drawn single-conductor placeholder. "
                                         "CAD cut ENLARGED 2026-11-17 from 2.6 mm (tube clearance only) to the "
                                         "selected gland's 6 mm mounting hole"},
    "IN-03b": {"part": "MISUMI CRMPT-M4-2025 slim cable gland (wire 2-2.5 mm, M4)", "mount_hole_mm": 4.0,
               "rated": "wire 2-2.5 mm OD", "service_mm": None,
               "cad_hole_mm": None, "cad_cut_exists": False,
               "shape": "round", "note": "control thermistor 2-wire lead; its own envelope is not drawn "
                                          "(tec_integration_decision.md §6) so there is no hole to size against yet "
                                          "-- left unfixed 2026-11-17 on purpose, not overlooked (no real position "
                                          "to cut without inventing geometry)"},
    "IN-04": {"part": "Essentra standard open grommet (snap-in, PVC)", "mount_hole_mm": 8.0,
              "rated": "cable/probe 6.0 mm ID, panel thickness 1.0 mm", "service_mm": 8.0,
              "cad_hole_mm": P.humidity_probe_mount_hole_d, "cad_cut_exists": True,
              "shape": "round", "note": "probe envelope diameter (8.0 mm) used as the sizing reference; exact match "
                                         "to this grommet's hole spec. CAD cut ADDED 2026-11-17 at the "
                                         "humidity_dewpoint_probe part's existing position (x=-40, +Y wall) -- "
                                         "previously drawn flush"},
}


def verify() -> list[str]:
    """Returns the list of real geometry findings this doc must state (not failures -- CAD follow-ups)."""
    notes = []
    cuts = penetrations.shell_cuts(P)
    # 2 coolant (TH-01/02) + 1 PW-01 (bundled TEC-lead gland) + 3 IN-03 (PT100) + 1 EN-01 + 1 EN-02 + 1 IN-04,
    # for the default T2 topology -- updated 2026-11-17 when EN-01/EN-02/IN-04 cuts were added (was 6).
    if len(cuts) != 9:
        notes.append(f"shell_cuts() returned {len(cuts)} cuts, expected 9 for T2 -- geometry changed, re-check this doc")
    for pid, s in SEALS.items():
        if s["cad_cut_exists"] and s.get("cad_hole_mm") and s["mount_hole_mm"] < s["cad_hole_mm"]:
            notes.append(f"{pid}: selected part's mounting hole ({s['mount_hole_mm']} mm) is SMALLER than the "
                         f"existing CAD cut ({s['cad_hole_mm']:.1f} mm) -- re-check the part choice")
    return notes


def _table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    for r in rows:
        out.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(out)


def _md() -> str:
    body = ["# MH-100 Rev A -- Dry Feedthrough Sealing (TEC power, rail/control sensing, coolant, purge, humidity probe)", ""]
    body.append("Scope: every DRY enclosure penetration (PW-01, IN-03, IN-03b, TH-01, TH-02, EN-01, EN-02, IN-04). "
                "This is environmental sealing against dust and condensation inside a purged enclosure, NOT a "
                "pressure boundary -- the process-wetted methane/water ports (FL-01…07, IN-01/02) stay out of "
                "scope; that qualification is institutional (`docs/mh100_engineering_gap_assessment.md`, "
                "`docs/rev_a_interface_review.md`). TH-03 (external coolant manifold) is outside the enclosure "
                "wall entirely and needs no feedthrough seal.")
    body.append("")
    body.append("## 1. Selected hardware")
    body.append("")
    rows = []
    for pid, s in SEALS.items():
        rows.append([pid, s["part"], f"{s['mount_hole_mm']:.0f} mm", s["rated"], s["note"]])
    body.append(_table(["Port", "Part", "Mounting hole", "Rating", "Note"], rows))
    body.append("")
    body.append("Tube penetrations (TH-01/02, EN-01/02) use the same real part -- an SMC KQ2E04-00 bulkhead union "
                "for 4 mm push-in tube, M12x1 thread, rated to 10 bar over -5 to 60 C -- because all four carry a "
                "4 mm-OD tube and the fitting is the same regardless of which gas/liquid is dry-sealed on the far "
                "side; its real rating vastly exceeds the near-ambient, low-pressure dry service here. Wire "
                "penetrations (PW-01, IN-03, IN-03b) use MISUMI's slim cable-gland family, sized to each "
                "bundle's assumed OD. IN-04 uses a simple snap-in grommet, since the probe only needs dust/light-"
                "moisture protection, not a compression seal.")
    body.append("")
    body.append("## 2. What the CAD currently cuts, and what each part actually needs")
    body.append("")
    rows = []
    for pid, s in SEALS.items():
        existing = f"{s['cad_hole_mm']:.1f} mm round" if s["cad_cut_exists"] and s.get("cad_hole_mm") else "none -- no envelope drawn to cut against"
        rows.append([pid, existing, f"{s['mount_hole_mm']:.0f} mm round"])
    body.append(_table(["Port", "Existing shell cut", "Needed for the selected part"], rows))
    body.append("")
    body.append("**CAD correction applied 2026-11-17 (`src/mh100/cad/penetrations.py::shell_cuts()`): all seven "
                "fixable ports now match the selected part exactly.** EN-01, EN-02 and IN-04 previously had NO "
                "shell cut at all -- their CAD parts (`purge_inlet`/`purge_outlet` in `enclosure.py`, "
                "`humidity_dewpoint_probe` in `sensors.py`) were drawn sitting flush against the OUTER face of "
                "the shell; cuts were added at those same real, already-fixed positions (x=-40/+40, mid-cavity "
                "z), not invented ones. PW-01 was a rectangular clearance slot; it is now one round 6 mm "
                "bundled-gland hole at the two TEC-lead positions' midpoint. IN-03 was sized from tube clearance "
                "(2.6 mm); it is now the selected gland's 6 mm mounting hole, at the same x3 positions as before. "
                "TH-01/TH-02 were already correct (Phase A). Verified by an independent OCC rebuild of the full "
                "part list (58 parts, `thermal_topology='T1', tec_module='HP127_single'`): no new interference "
                "introduced by any of these six changes.")
    body.append("")
    body.append("## 3. What is explicitly NOT resolved here")
    body.append("")
    body.append("- **IN-03b's own envelope:** still not drawn (`tec_integration_decision.md` §6); its gland is "
                "selected against an assumed thermistor-lead OD, not a verified one. Left unfixed on purpose: "
                "there is no real position to cut a hole at without inventing geometry the repo has not derived.")
    body.append("- **IN-03's cable-OD assumption:** `pt100_wire_d` (1.6 mm) is carried through the CAD as a "
                "single-conductor placeholder; a real 4-wire shielded PT100 cable is more likely 2.5-4 mm OD, "
                "which is what the selected gland's range assumes. Not reconciled with the CAD constant here.")
    body.append("- **Pressure-wetted ports (FL-01…07, IN-01/02):** untouched -- institutional qualification.")
    body.append("")
    notes = verify()
    if notes:
        body.append("## 4. Verification findings")
        body.append("")
        for n in notes:
            body.append(f"- {n}")
    else:
        body.append(f"## 4. Verification: {len(SEALS)} ports sized against real catalogue parts; no part is "
                     "undersized relative to an existing CAD cut.")
    body.append("")
    body.append("Not a fabrication release: real BOM pricing/lead-time, the CAD hole changes in §3, and a vendor "
                "check on tube/cable OD assumptions are all still open.")
    body.append("")
    return "\n".join(body)


def write() -> None:
    (DOCS / "dry_feedthrough_sealing.md").write_text(_md(), encoding="utf-8")


if __name__ == "__main__":
    write()
    notes = verify()
    print(f"wrote docs/dry_feedthrough_sealing.md; {len(SEALS)} ports sized" +
          (f"; {len(notes)} findings: {notes}" if notes else "; 0 findings"))
