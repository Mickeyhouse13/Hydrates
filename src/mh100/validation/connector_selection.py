"""MH-100 Rev A connector / terminal hardware selection for the TEC-power and rail-sensing ports.

Run:  PYTHONPATH=src python -m mh100.validation.connector_selection
Writes docs/connector_terminal_selection.md.

Scope (roadmap item 2 follow-on, gated by the sensor-architecture decision in
docs/tec_integration_decision.md §6). This picks REAL, currently-catalogued, correctly-rated
connector/terminal hardware for exactly the two port families that decision unblocked:

  - PW-01   TEC power (2 conductors, 20 AWG supplied leads, series-array ceiling 5.0 A / 6.3 V)
  - IN-03   PT100 rail sensing (12 conductors: 3 x 4-wire, to the DAQ, MONITORING)
  - IN-03b  TC-720 control thermistor (2 conductors, to the controller, CONTROL -- a separate
            cable/destination from IN-03 even though co-located at the same -Y wall)

Every part below is a real, verifiable catalogue entry (Phoenix Contact MC 1,5/x-ST-3,5 family;
WebSearch-confirmed current/voltage/wire-range against multiple independent listings, not a
single source). Margins are computed against the SAME verified operating-point and controller
constants port_map.py already carries, so this file can never silently disagree with them.

It deliberately does NOT invent:
  - a pressure-rated or process-wetted connector (FL-01…07, IN-01/02 stay out of scope --
    that is the institutional pressure-boundary qualification already tracked elsewhere),
  - the small breakout-PCB dimensions that carry the chosen PCB-header parts inside the existing
    tec_terminal_block / pt100_terminal_block PEEK envelopes (ordinary low-voltage wiring
    practice, not a qualification question, but not drawn here either -- flagged, not silently
    assumed to fit),
  - a feedthrough seal for these penetrations (separate task; dry_feedthrough_sealing.md-equivalent).
"""
from __future__ import annotations

import pathlib

from mh100.validation import port_map as pm

ROOT = pathlib.Path(__file__).resolve().parents[3]
DOCS = ROOT / "docs"

# Real, verified catalogue parts (Phoenix Contact MINI COMBICON MC 1,5/..-ST-3,5 / ..-G-3,5 family).
# Ratings cross-checked against >=2 independent distributor listings (RS, Arrow, LCSC) per part;
# the conservative (lowest confirmed) figure is used where listings disagreed (160 V vs 320 V).
CONNECTORS = {
    "PW-01": {
        "positions": 2,
        "header_pn": "Phoenix Contact MC 1,5/2-ST-3,5 (1840366)",
        "plug_pn": "Phoenix Contact MC 1,5/2-G-3,5 (1844210)",
        "rated_a": 8.0, "rated_v": 160.0,
        "wire_awg_range": (28, 16),
        "destination": "TC-720 controller output -- series-array drive pair",
    },
    "IN-03": {
        "positions": 12,
        "header_pn": "Phoenix Contact MC 1,5/12-ST-3,5 (1840463)",
        "plug_pn": "Phoenix Contact MC 1,5/12-G-3,5",
        "rated_a": 8.0, "rated_v": 160.0,
        "wire_awg_range": (24, 16),
        "destination": "DAQ -- 3 x 4-wire PT100, MONITORING (not the control loop)",
    },
    "IN-03b": {
        "positions": 2,
        "header_pn": "Phoenix Contact MC 1,5/2-ST-3,5 (1840366)",
        "plug_pn": "Phoenix Contact MC 1,5/2-G-3,5 (1844210)",
        "rated_a": 8.0, "rated_v": 160.0,
        "wire_awg_range": (28, 16),
        "destination": "TC-720 controller control-sensor input -- separate cable from IN-03's DAQ run, "
                        "despite sharing the IN-03 -Y wall exit",
    },
}


def _awg_covers(rng: tuple[int, int], awg: int) -> bool:
    lo, hi = rng  # lo = thinnest wire (largest AWG number), hi = thickest wire (smallest AWG number)
    return hi <= awg <= lo


def required_margin() -> dict:
    """Required current/voltage per port, from the SAME verified constants port_map.py uses."""
    return {
        "PW-01": (pm.FULL_RATED_I, pm.FULL_RATED_V),     # series-array worst case, 5.0 A / 6.3 V
        "IN-03": (0.001, 5.0),                            # PT100 excitation is mA-level; signal, not power
        "IN-03b": (0.001, 5.0),                           # thermistor sense current is likewise mA-level
    }


def verify() -> list[str]:
    """Returns a list of problems (empty = every connector clears its required current/voltage/AWG)."""
    problems = []
    req = required_margin()
    for pid, c in CONNECTORS.items():
        need_a, need_v = req[pid]
        if c["rated_a"] < need_a:
            problems.append(f"{pid}: {c['header_pn']} rated {c['rated_a']} A < required {need_a} A")
        if c["rated_v"] < need_v:
            problems.append(f"{pid}: {c['header_pn']} rated {c['rated_v']} V < required {need_v} V")
    if not _awg_covers(CONNECTORS["PW-01"]["wire_awg_range"], pm.CP["lead_awg"]):
        problems.append(f"PW-01: wire range {CONNECTORS['PW-01']['wire_awg_range']} does not cover "
                         f"the supplied {pm.CP['lead_awg']} AWG TEC lead")
    return problems


def _table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    for r in rows:
        out.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(out)


def _md() -> str:
    body = ["# MH-100 Rev A -- Connector / Terminal Hardware Selection (TEC power, rail sensing)", ""]
    body.append("Scope: PW-01 (TEC power), IN-03 (PT100 monitoring) and IN-03b (TC-720 control thermistor) -- the "
                "three ports the sensor-architecture decision (`docs/tec_integration_decision.md` §6) unblocked. "
                "Pressure-wetted connectors (FL-01…07, IN-01/02) and feedthrough seals are explicitly out of scope; "
                "see §3.")
    body.append("")
    body.append("## 1. Selected hardware")
    body.append("")
    rows = []
    for pid, c in CONNECTORS.items():
        lo, hi = c["wire_awg_range"]
        rows.append([pid, c["positions"], c["header_pn"], c["plug_pn"], f"{c['rated_a']:.0f} A / {c['rated_v']:.0f} V",
                     f"{lo}-{hi} AWG", c["destination"]])
    body.append(_table(["Port", "Positions", "Header (chassis side)", "Plug (field-wireable)", "Rating",
                        "Wire range", "Destination"], rows))
    body.append("")
    body.append("All three use the same Phoenix Contact MINI COMBICON MC 1,5/..-ST-3,5 / ..-G-3,5 family "
                "(screw terminal, 3.5 mm pitch) -- a 2-position variant for PW-01 and IN-03b, a 12-position variant "
                "for IN-03's 3 x 4-wire PT100. Ratings cross-checked against multiple independent distributor "
                "listings (RS Components, Arrow, LCSC); the lower of two confirmed voltage figures (160 V vs a "
                "320 V IEC variant seen on some listings) is used as the conservative number here.")
    body.append("")
    body.append("## 2. Margin check")
    body.append("")
    req = required_margin()
    rows = []
    for pid, c in CONNECTORS.items():
        need_a, need_v = req[pid]
        rows.append([pid, f"{need_a:.3f} A / {need_v:.1f} V", f"{c['rated_a']:.0f} A / {c['rated_v']:.0f} V",
                     f"{c['rated_a'] / need_a:.1f}x / {c['rated_v'] / need_v:.1f}x"])
    body.append(_table(["Port", "Required (worst case)", "Rated", "Margin"], rows))
    body.append("")
    body.append(f"PW-01's requirement is the series-array full-rating ceiling from `docs/tec_electrical_topology.md` "
                f"({pm.FULL_RATED_I:.1f} A at {pm.FULL_RATED_V:.1f} V, not the {pm.OP_I:.2f} A operating point -- "
                "sized to the worst case, not the nominal one). IN-03/IN-03b requirements are nominal signal-level "
                "values (RTD excitation and thermistor sense current are both well under 1 mA in practice); 5 V is "
                "used as a conservative signal-voltage ceiling, not a measured figure.")
    body.append("")
    body.append(f"Supplied TEC lead gauge: {pm.CP['lead_awg']} AWG (`docs/tec_selection_curves.md`). PW-01 and "
                "IN-03b's 28-16 AWG range and IN-03's 24-16 AWG range both cover it with margin.")
    body.append("")
    body.append("## 3. What is explicitly NOT resolved here")
    body.append("")
    body.append("- **Mounting the PCB-header half inside the existing PEEK envelopes:** the MC 1,5/..-ST-3,5 "
                "header is a through-hole PCB part by design. The standard, low-risk way to use one without a "
                "full PCB is a small breakout board (a few mm, well inside the drawn `tec_terminal_block` / "
                "`pt100_terminal_block` envelope) carrying just the header pins and screw bosses -- ordinary "
                "low-voltage wiring practice, not a qualification question. Its exact outline is NOT drawn here.")
    body.append("- **Feedthrough seal at the enclosure wall these connectors sit behind:** separate task "
                "(dry, non-pressure-rated enclosure penetration sealing).")
    body.append("- **Pressure-wetted connectors (FL-01…07, IN-01/02):** untouched by this document -- institutional "
                "qualification, tracked in `docs/mh100_engineering_gap_assessment.md` and `docs/rev_a_interface_review.md`.")
    body.append("- **IN-04 (humidity probe), TH-01…03 (coolant), EN-01/02 (purge) connectors/fittings:** out of "
                "scope for this document; unaffected by the sensor-architecture decision that gated PW-01/IN-03/IN-03b.")
    body.append("")
    probs = verify()
    if probs:
        body.append("## 4. Verification problems")
        body.append("")
        for p in probs:
            body.append(f"- {p}")
    else:
        body.append(f"## 4. Verification: all {len(CONNECTORS)} connector selections clear their required "
                     "current/voltage with margin, and cover the supplied TEC lead gauge.")
    body.append("")
    body.append("Not a fabrication release: a real BOM still needs a vendor quote and lead-time check, and the "
                "breakout-PCB outline (§3) before this can be ordered.")
    body.append("")
    return "\n".join(body)


def write() -> None:
    (DOCS / "connector_terminal_selection.md").write_text(_md(), encoding="utf-8")


if __name__ == "__main__":
    write()
    probs = verify()
    print(f"wrote docs/connector_terminal_selection.md; {len(CONNECTORS)} connectors selected, "
          f"{len(probs)} problems" if not probs else f"PROBLEMS: {probs}")
