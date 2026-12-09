"""MH-100 Rev A interface-control port map and TEC electrical-topology analysis.

Run:  PYTHONPATH=src python -m mh100.validation.port_map
Writes docs/interface_control_port_map.md and docs/tec_electrical_topology.md.

Scope (gap-assessment roadmap item 2, Phase 2.1/2.2). This module resolves the parts of the
TEC electrical architecture and the port/connector coordination that need NO new laboratory
measurement and NO invented hardware:

  - the series-vs-parallel topology question (the repo's thermal model already commits to an
    electrically-series / thermally-parallel array; this states the rationale, the external
    lead/jumper count that follows, and the current-balance consequence),
  - the exit-direction port map, every entry VERIFIED against the actual CAD part centroid so
    the document cannot silently drift from the geometry,
  - the +Y-power / -Y-sensor EMI-separation invariant, checked by part role,
  - Joule heating and lead voltage-drop from the VERIFIED CP50141 a.c. resistance.

It deliberately does NOT invent:
  - the TE Technology / Lavolta controller model, output stage or current resolution (UNIDENTIFIED
    in the repo -- a lab/vendor fact, see docs/tec_selection_curves.md),
  - any manufacturer-qualified pressure fitting, ferrule or feedthrough seal (BLOCKED, institutional
    qualification -- see docs/mh100_engineering_gap_assessment.md and docs/rev_a_interface_review.md),
  - connector part numbers or terminal hardware for PW-01/IN-03/IN-03b: now SELECTED, see
    docs/connector_terminal_selection.md (src/mh100/validation/connector_selection.py). Pressure-wetted
    connectors (FL-01…07, IN-01/02) stay out of scope -- institutional qualification, not invented here.

Operating-point numbers are CITED from docs/tec_selection_curves.md / docs/phase7_fluid_temperature_tec.md
rather than recomputed here, so there is a single source of truth for them.
"""
from __future__ import annotations

import dataclasses
import pathlib

from mh100.cad.parameters import Params
from mh100.cad import assembly as A
from mh100.calculations import tec_curves as tcv

ROOT = pathlib.Path(__file__).resolve().parents[3]
DOCS = ROOT / "docs"

# Verified CP50141 ratings (datasheet extraction, config/tec_curves; uncertainty documented in
# docs/tec_selection_curves.md). Pulled live so this file can never disagree with the model.
CP = tcv.RATINGS["CP50141"]

# Published series-array operating point (NOT recomputed here -- single source of truth is the
# phase-7 TEC analysis). docs/tec_selection_curves.md, 3 x CP50141, case C, 20 C coolant.
OP_V, OP_I, OP_P = 1.05, 0.76, 0.80           # V (series total), A, W  -- CITED
OP_CTRL_MA = 0.3                              # module current resolution to hold the rail within 10 mK -- CITED
FULL_RATED_V, FULL_RATED_I = 6.3, 5.0        # 3 x Vmax at Imax (series ceiling), A

# Existing-apparatus controller, IDENTIFIED from the source paper (Chen, Pinho & Hartman, Lab Chip 2017,
# 17, 3051): the apparatus used a "PID controller (TE Technology RS485)" with a "thermistor (TE Technology
# MP-2444)". First identified 2026-11-16 as the TE Technology TC-720 on the strength of the MP-2444 pairing
# -- but REVISED 2026-11-17 (same day): MP-2444 is ALSO a documented thermistor option for TE Technology's
# TC-24-25 family (genuinely RS-485), so the pairing does not disambiguate the two, and this repo's own
# "observed address 99" has NO explanation in the TC-720's addressless USB protocol but an EXACT, named one
# in the TC-24-25 family's manual (Appendix C: 99 is the jumper-set code for adding a controller to an
# RS-485 chain) -- which also matches the paper's own "RS485" wording better than "TC-720" does. This is
# now two real candidates, not one confirmed model; see docs/unresolved_dependencies.md item 24 and
# docs/integration_architecture.md Sec.4. The numbers below are the TC-720's own (its capacity/voltage
# analysis is cited here because it is the one this repo has ratings for); the TC-24-25 family's ratings
# have not been transcribed into this repo.
CONTROLLER = {
    "model": "TE Technology TC-720 (one of two real candidates -- see comment above; USB, not RS-485, per its own manual)",
    "identified_from": "Chen et al., Lab Chip 2017, 17, 3051: 'TE Technology RS485' controller + 'TE Technology MP-2444' thermistor; MP-2444 is a TC-720-compatible thermistor, but also a documented option for the rival TC-24-25-family candidate (see comment above)",
    "max_output_a": 20.0,        # up to 20 A to the TE device (>> Path B's 0.76 A operating / 5 A full rating)
    "supply_v_max": 36.0,        # single/dual supply, >0 V and <=36 V (Path B series ceiling 6.3 V fits)
    "output_mode": "PWM square wave approx 337 Hz with soft start (default); analog signal-level output for true linear control with a programmable linear supply",
    "control_sensor": "thermistor (5k/10k/15k/50k/230k curves); NOT a PT100/RTD input",
}


@dataclasses.dataclass(frozen=True)
class Port:
    pid: str            # stable interface ID
    function: str       # what it is
    parts: tuple        # CAD part names that realise it (may be envelopes)
    axis: str           # expected exit direction: +X -X +Y -Y (dominant face the service crosses)
    line_id: str        # cable / line tag
    domain: str         # process | instrument | power | thermal | enclosure
    wetted: bool        # touches the pressurised methane/water boundary
    status: str         # short provenance / open-item note


# Exit axis is asserted against the real centroid sign of the FIRST named part; `against` names
# the coordinate whose sign must match (x for +/-X, y for +/-Y). Process services run out the
# capillary ends (+/-X); TEC power and coolant exit +Y; PT100 rail sensing exits -Y.
REGISTRY = (
    Port("FL-01", "Methane feed inlet", ("methane_feed_stub",), "-X", "CH4-IN", "process", True,
         "pre-mix gas feed; architecture UNRECONCILED (two-ISCO vs MFC, see inlet_transition.md / fluidic_schematic.md); fitting NOT qualified"),
    Port("FL-02", "DI-water feed inlet", ("water_feed_stub",), "-X", "H2O-IN", "process", True,
         "ISCO water pump feed per fluidic_schematic.md (proposal); fitting NOT qualified"),
    Port("FL-03", "Mixing junction", ("tee_junction",), "-X", "MIX", "process", True,
         "tee envelope; dead-volume per startup_dead_volume.md; union/tee NOT qualified"),
    Port("FL-04", "Capillary inlet seal", ("fitting_inlet",), "-X", "CAP-IN", "process", True,
         "capillary-to-manifold seal; ferrule/seal NOT designed (capillary.py); NOT qualified"),
    Port("FL-05", "Capillary outlet seal", ("fitting_outlet",), "+X", "CAP-OUT", "process", True,
         "capillary-to-manifold seal; ferrule/seal NOT designed; NOT qualified"),
    Port("FL-06", "Downstream pressure tap", ("pressure_tap", "pressure_tap_stub"), "+X", "PT-D", "process", True,
         "tap into the outlet line; fitting NOT qualified"),
    Port("FL-07", "Reactor outlet to BPR", ("outlet_stub_to_bpr",), "+X", "OUT-BPR", "process", True,
         "to back-pressure regulator (not modelled); fitting NOT qualified"),
    Port("IN-01", "Upstream pressure transducer", ("pressure_transducer_upstream",), "-X", "P-UP", "instrument", True,
         "process-wetted sensor body at the inlet end; transducer envelope, model per wika_a10_dp_assessment.md (assessment, not selected)"),
    Port("IN-02", "Downstream pressure transducer", ("pressure_transducer_downstream",), "+X", "P-DN", "instrument", True,
         "process-wetted sensor body at the outlet end; differential P = (IN-02 - IN-01) or a dedicated DP cell (wika_a10_dp_assessment.md); NOT selected"),
    Port("IN-03", "Rail PT100 sensing (x3) -- MONITORING", ("pt100_cable_inlet", "pt100_cable_mid", "pt100_cable_outlet", "pt100_terminal_block"),
         "-Y", "RTD-RAIL", "instrument", False,
         "4-wire PT100 x3 along the rail, independent MONITORING channel (tec_integration_decision.md §6, PROVISIONAL): "
         "verifies axial uniformity, is NOT the TC-720 control input. Manganin leads recommended; hole seal NOT designed. "
         "Carrier/capillary-wall temperature sensing is NOT yet in the CAD (open)"),
    Port("IN-03b", "TC-720 control thermistor -- CONTROL", ("pt100_cable_mid",), "-Y", "THERM-CTRL", "instrument", False,
         "co-located with the pt100_cable_mid exit (same -Y wall, shares the EMI-separation invariant); PROVISIONAL "
         "pairing with the existing TC-720 controller (tec_integration_decision.md §6). The probe's OWN envelope is "
         "NOT drawn: the only MP-2444 dimensions found (TC-720 manual Appendix A) are drawing callouts shared across "
         "three thermistor styles with no unambiguous per-model attribution in the extracted text -- not invented here"),
    Port("IN-04", "Humidity / dew-point probe", ("humidity_dewpoint_probe",), "+Y", "RH-DP", "instrument", False,
         "enclosure dew-point monitor (humidity_dewpoint.md); probe at enclosure level (z offset from the power rail); not pressure-wetted"),
    Port("PW-01", "TEC power leads (x2) + terminal", ("tec_lead_1", "tec_lead_2", "tec_terminal_block"), "+Y", "TEC-PWR", "power", False,
         "series-array drive pair; gauge from the Joule/drop sweep; connector SELECTED "
         "(docs/connector_terminal_selection.md); feedthrough seal NOT designed"),
    Port("TH-01", "Coolant supply", ("coolant_line_supply",), "+Y", "COOL-S", "thermal", False,
         "liquid-cooling line envelope; hose/tube, fitting and penetration seal NOT designed"),
    Port("TH-02", "Coolant return", ("coolant_line_return",), "+Y", "COOL-R", "thermal", False,
         "liquid-cooling line envelope; hose/tube, fitting and penetration seal NOT designed"),
    Port("TH-03", "External coolant manifold", ("external_coolant_manifold",), "+Y", "COOL-MAN", "thermal", False,
         "quick-connect manifold ENVELOPE; pump/chiller/radiator and connector NOT selected"),
    Port("EN-01", "Dry-N2 purge supply", ("purge_inlet",), "-Y", "N2-IN", "enclosure", False,
         "enclosure purge against condensation (humidity_dewpoint.md); low-pressure gas; fitting not selected"),
    Port("EN-02", "Purge exhaust", ("purge_outlet",), "+Y", "N2-OUT", "enclosure", False,
         "enclosure purge exhaust; low-pressure; fitting not selected"),
)

AXIS_COORD = {"+X": ("x", +1), "-X": ("x", -1), "+Y": ("y", +1), "-Y": ("y", -1)}


def _centroids(p=None):
    p = p or Params.for_objective("10x")
    parts = {x.name: x for x in A.build_parts(p)}
    return parts


def verify(parts):
    """Each registry entry's declared exit axis must match the real centroid sign of its first part.
    Returns a list of (pid, part, problem) -- empty means the document matches the geometry."""
    problems = []
    for port in REGISTRY:
        first = port.parts[0]
        if first not in parts:
            problems.append((port.pid, first, "part not in assembly"))
            continue
        coord, sign = AXIS_COORD[port.axis]
        c = parts[first].wp.val().Center()
        val = getattr(c, coord)
        # dominant axis: the service crosses the enclosure on this face, so the centroid must be
        # clearly on that side (> 5 mm) and on the correct sign.
        if val * sign <= 5.0:
            problems.append((port.pid, first, f"centroid {coord}={val:.1f} does not match declared exit {port.axis}"))
    return problems


def emi_separation(parts):
    """The reason for the +Y-power / -Y-sensor convention: keep TEC drive current away from PT100 mV
    sensing. Checked by role, which is why the tec_lead role had to be corrected to 'power'.
    Returns (power_y, sensor_y, separation_mm, ok)."""
    power_y = [parts[n].wp.val().Center().y for n in ("tec_lead_1", "tec_lead_2", "tec_terminal_block") if n in parts]
    pt100 = [n for n in parts if n.startswith("pt100_cable") or n == "pt100_terminal_block"]
    sensor_y = [parts[n].wp.val().Center().y for n in pt100]
    ok = bool(power_y) and bool(sensor_y) and min(power_y) > 0 and max(sensor_y) < 0
    sep = (min(power_y) - max(sensor_y)) if (power_y and sensor_y) else float("nan")
    return power_y, sensor_y, sep, ok


def series_leads(n_modules):
    """External lead and internal jumper count for N modules wired electrically in series.
    Series: a single current loop -> 2 external leads, (N-1) internal jumpers, regardless of N.
    (Parallel would need up to 2N external leads and per-branch current balancing.)"""
    return {"external_leads": 2, "internal_jumpers": max(0, n_modules - 1)}


def joule_per_module(current_a):
    """I^2 * R_ac per module, from the VERIFIED a.c. resistance (0.31 ohm, CP50141)."""
    return current_a ** 2 * CP["r_ac_ohm"]


# ---------------- document emission ----------------

def _table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def _mm(v):
    """Whole-mm coordinate text. A centroid on a symmetry plane comes out of OCP as +/-1e-15 depending on the
    platform, which ":.0f" renders as "0" or "-0" -- normalise so the generated doc is identical on Linux CI and Windows."""
    s = f"{v:.0f}"
    return "0" if s == "-0" else s


def _port_map_md(parts):
    problems = verify(parts)
    power_y, sensor_y, sep, ok = emi_separation(parts)
    rows = []
    for port in REGISTRY:
        c = parts[port.parts[0]].wp.val().Center()
        rows.append([port.pid, port.function, ", ".join(port.parts), port.axis,
                     f"({_mm(c.x)},{_mm(c.y)},{_mm(c.z)})", port.line_id, port.domain,
                     "wetted" if port.wetted else "dry", port.status])
    body = []
    body.append("# MH-100 Rev A — Interface-Control Port Map (PRELIMINARY)")
    body.append("")
    body.append("_Generated by `src/mh100/validation/port_map.py`. Every port's exit direction is "
                "verified against the actual CAD part centroid, so this table cannot drift from the geometry. "
                "**Not a fabrication release.** No pressure fitting, ferrule, feedthrough seal or connector below "
                "is manufacturer-qualified; each is an envelope or an open item._")
    body.append("")
    body.append("## 1. Exit-direction convention")
    body.append("")
    body.append("The enclosure faces are assigned by service type so that incompatible services do not share a wall:")
    body.append("")
    body.append("- **Process / fluidic (±X):** the capillary runs along X, so every wetted service (feeds, mixing, "
                "capillary seals, pressure taps, outlet) exits an X end. Keeps the high-pressure boundary on one axis.")
    body.append("- **TEC power + coolant (+Y):** the hot-side strap/plate faces +Y, so TEC drive leads and the coolant "
                "lines leave together on +Y, near the heat they serve and away from the sensing side.")
    body.append("- **PT100 rail sensing (−Y):** the rail temperature sensors exit −Y, the opposite wall from the TEC "
                "drive current.")
    body.append("")
    body.append(f"**EMI separation (checked by role):** TEC power leads at y≈{min(power_y):+.1f} mm; PT100 sensing at "
                f"y≈{max(sensor_y):+.1f} mm → **{sep:.0f} mm apart, opposite walls** "
                f"({'OK' if ok else 'VIOLATED'}). This check relies on the `tec_lead`/`tec_terminal` parts being tagged "
                "`role='power'` (corrected 2026-11-16 from a `'sensor'` mislabel); otherwise a role-based separation "
                "check would wrongly count the drive leads as sensing.")
    body.append("")
    body.append("> Nuance: the pressure transducers (IN-01/IN-02) are process-wetted instrument bodies co-located at the "
                "±X capillary ends, not on the ±Y instrument wall. Their low-level signal cabling should be routed to the "
                "−Y sensor side, away from the +Y TEC power, once the transducers are selected.")
    body.append("")
    body.append("## 2. Port register")
    body.append("")
    body.append(_table(["ID", "Function", "CAD part(s)", "Exit", "centroid (mm)", "Line/cable", "Domain", "Boundary", "Status / open item"], rows))
    body.append("")
    body.append("## 3. Verification")
    body.append("")
    if problems:
        body.append("**Geometry mismatch — the map disagrees with the CAD:**")
        body.append("")
        body.append(_table(["ID", "Part", "Problem"], [[a, b, c] for a, b, c in problems]))
    else:
        body.append(f"All {len(REGISTRY)} ports verified: each declared exit direction matches its CAD part centroid, "
                    "and the TEC-power / PT100-sensing separation holds.")
    body.append("")
    body.append("## 4. What is explicitly NOT resolved here")
    body.append("")
    body.append("- **Pressure-wetted fittings (FL-01…FL-07, IN-01/02):** no ferrule, union, tap or transducer below is "
                "manufacturer-qualified for the service pressure. Selection and qualification are institutional "
                "(`docs/mh100_engineering_gap_assessment.md` §2 pressure boundary; `docs/rev_a_interface_review.md`).")
    body.append("- **Feedthrough / penetration seals (PW-01, IN-03, IN-03b, TH-01/02, EN-01/02, IN-04):** hardware "
                "SELECTED, see `docs/dry_feedthrough_sealing.md` -- which also corrects an overstatement here: "
                "EN-01, EN-02 and IN-04 have NO shell cut in the CAD at all (their parts sit flush outside the "
                "shell), not \"drawn as a hole\" as this bullet previously claimed; PW-01/IN-03 do have cuts, but "
                "undersized or the wrong shape for the selected part; TH-01/TH-02's cuts were undersized too until "
                "the 2026-11-17 fix (coolant_feedthrough_mount_hole_d in parameters.py) widened them to the "
                "selected fitting's real 13 mm mounting hole -- those two now match. None of this is a pressure "
                "seal; none is sealed yet.")
    body.append("- **Connectors and terminal hardware for PW-01/IN-03/IN-03b:** SELECTED, see "
                "`docs/connector_terminal_selection.md` -- real catalogue parts with a computed current/voltage/AWG "
                "margin check. The breakout-PCB outline that carries them inside the existing PEEK envelopes is "
                "not drawn there either.")
    body.append("- **Gas-delivery architecture (FL-01/02):** the two-ISCO vs MFC question is unresolved by owner "
                "decision; the two feed stubs are placeholders, not a committed scheme.")
    body.append("- **Carrier / capillary-wall temperature sensing:** required by the mission's instrumentation list but "
                "not yet represented in the CAD — an open interface.")
    body.append("")
    return "\n".join(body) + "\n"


def _electrical_md(parts):
    leads = series_leads(3)
    j_op = joule_per_module(OP_I)
    j_full = joule_per_module(FULL_RATED_I)
    body = []
    body.append("# MH-100 Rev A — TEC Electrical Topology (PRELIMINARY)")
    body.append("")
    body.append("_Generated by `src/mh100/validation/port_map.py`. Resolves the electrical-topology open item "
                "(`docs/tec_integration_decision.md` §3 item 4) for the provisionally-selected Path B (3 × Same Sky "
                "CP50141). Verified ratings are read live from `config/tec_curves`; the operating point is cited, not "
                "recomputed. **Not a fabrication release; the controller is unverified.**_")
    body.append("")
    body.append("## 1. Topology decision: electrically series, thermally parallel")
    body.append("")
    body.append("The repo's thermal model (`src/mh100/calculations/tec_model.py`, `operating_point`) already commits to "
                "an **electrically-series, thermally-parallel** array, and the selection analysis is built on it. Stated "
                "explicitly as the Path B electrical baseline, with its consequences:")
    body.append("")
    body.append("- **Current balance (the deciding reason):** in series every module carries the *same* current by "
                "construction, so the three modules pump matched heat with no per-branch balancing hardware. A parallel "
                "arrangement would split current by each module's resistance and could drive the axial-uniformity "
                "criterion (≤0.05 K, `docs/physics_design/07_thermal_tec_configuration.md`) out of spec if the three "
                "a.c. resistances differ.")
    body.append("- **Lead count:** series is a single current loop → "
                f"**{leads['external_leads']} external leads + {leads['internal_jumpers']} internal jumpers** between "
                "the three modules. This is what the 2-lead CAD envelope (`tec_lead_1`, `tec_lead_2`) represents; the "
                "two inter-module jumpers live inside the +Y hot-side region and are not separate penetrations.")
    body.append("- **Trade-off:** series means the supply voltage is the sum across modules (below), and one open "
                "module breaks the whole string — acceptable for three modules on a bench prototype.")
    body.append("")
    body.append("## 2. Verified module ratings (CP50141)")
    body.append("")
    body.append(_table(["Quantity", "Value", "Source"], [
        ["I_max", f"{CP['imax']:.1f} A", "datasheet extraction (config/tec_curves)"],
        ["V_max", f"{CP['vmax']:.1f} V", "datasheet extraction"],
        ["Q_max (27 / 50 °C)", f"{CP['qmax'][27]:.1f} / {CP['qmax'][50]:.1f} W", "datasheet extraction"],
        ["ΔT_max (27 / 50 °C)", f"{CP['dtmax'][27]:.0f} / {CP['dtmax'][50]:.0f} K", "datasheet extraction"],
        ["R_ac", f"{CP['r_ac_ohm']:.2f} Ω", "datasheet extraction"],
        ["Supplied lead", f"{CP['lead_awg']} AWG, 100 ± 5 mm", "manufacturer (docs/tec_selection_curves.md)"],
    ]))
    body.append("")
    body.append("## 3. Operating point and electrical envelope")
    body.append("")
    body.append("Cited from `docs/tec_selection_curves.md` / `docs/phase7_fluid_temperature_tec.md` (single source of "
                "truth; not recomputed here):")
    body.append("")
    body.append(_table(["Quantity", "Value", "Note"], [
        ["Series operating point", f"≈ {OP_V:.2f} V, {OP_I:.2f} A, {OP_P:.2f} W", "3 × CP50141, case C, 20 °C coolant"],
        ["Series full-rating ceiling", f"{FULL_RATED_V:.1f} V @ {FULL_RATED_I:.1f} A", "3 × V_max at I_max (soft-start must stay below I_max)"],
        ["Joule heat / module @ operating I", f"{j_op:.3f} W", f"I²·R_ac at {OP_I:.2f} A (adds to hot-side load)"],
        ["Joule heat / module @ I_max", f"{j_full:.2f} W", f"I²·R_ac at {FULL_RATED_I:.1f} A (worst case)"],
        ["Control resolution", f"≈ {OP_CTRL_MA:.1f} mA", "to hold the rail within 10 mK (control-sensitivity column)"],
    ]))
    body.append("")
    body.append("The operating point is **low-voltage, sub-ampere** — far below the full-rating ceiling — so lead "
                f"voltage drop and Joule heat are small ({j_op:.3f} W/module at the operating current). The demanding "
                f"requirement is not power but **current stability/resolution (≈{OP_CTRL_MA:.1f} mA)**: the rail "
                "temperature is that sensitive to drive current.")
    body.append("")
    body.append("## 4. Controller — IDENTIFIED (2026-11-16), then REVISED to two real candidates (2026-11-17)")
    body.append("")
    body.append(f"The existing-apparatus controller was first identified as the **{CONTROLLER['model']}**, from the "
                f"source paper ({CONTROLLER['identified_from']}). **That identification is now rivaled by an equally "
                "real second candidate:** TE Technology's TC-24-25 family is genuinely RS-485, and its own manual "
                "documents \"99\" as the specific jumper-set address used when adding a new controller to an RS-485 "
                "chain — exactly matching this repo's own \"observed address 99\" note, which has NO explanation in "
                "the TC-720's addressless, point-to-point USB protocol. MP-2444 (the thermistor the source paper "
                "names) is a documented option for BOTH families, so it cannot disambiguate them. **Settled by a "
                "one-glance physical check** (the unit's nameplate, or USB-B vs RS-485 port on its rear panel), not a "
                "lab measurement — see docs/unresolved_dependencies.md item 24. Both protocols are implemented and "
                "tested (2026-11-17, `backend/mh100_app/adapters/tc720_protocol.py` and `te_rs485_protocol.py`, both "
                "verified against their own manual's worked examples); `LiveTETemperatureController(protocol_family=...)` "
                "switches between them. The table below uses the TC-720's own ratings (the family this repo has "
                "numbers for) against Path B, and against Path A's real module (corrected 2026-11-17: Tark "
                "CP14-127-06-L1-W4.5, 6.0 A / 13.9 V, not the previously-assumed HP-127-1.4-1.5-74); the TC-24-25 "
                "family's ratings have not been transcribed into this repo:")
    body.append("")
    body.append(_table(["Requirement", "TC-720", "Verdict"], [
        ["Output current", f"up to {CONTROLLER['max_output_a']:.0f} A to the TE device", f"OK — ≫ Path B {OP_I:.2f} A operating / {FULL_RATED_I:.0f} A full; ≫ Path A's 6.0 A"],
        ["Supply / voltage", f"single or dual supply, ≤{CONTROLLER['supply_v_max']:.0f} V", f"OK — Path B series ceiling {FULL_RATED_V:.1f} V fits; Path A's 13.9 V fits"],
        ["Bidirectional", "bipolar H-bridge (heat/cool)", "OK — needed for a cooling stage"],
        ["Fine current control", "PWM ≈337 Hz by default; **analog output → linear control with a programmable linear supply**", f"the ≈{OP_CTRL_MA:.1f} mA / 10 mK requirement is reachable only in the **linear mode** (analog output + linear supply, e.g. the Lavolta BPS-305, 0-5 A nominal): Path A's real module needs only 0.40-0.85 A at its design loads (`tec_model.py`), ~6x inside the BPS-305's rating — not a constraint, despite the module's 6.0 A absolute-max rating being the wrong number to compare it against), not default PWM"],
        ["Control sensor", CONTROLLER["control_sensor"], "**MISMATCH with the repo's PT100 rail design — see below**"],
    ]))
    body.append("")
    body.append("So capacity, voltage and bidirectional drive are not constraints for either path, and the BPS-305's "
                "nominal rating comfortably covers Path A's actual operating current. Two things are now specific, "
                "not open-ended: (i) to meet the 10 mK rail stability the controller must run in its **analog-output "
                "linear mode** driving a programmable linear supply — its default 337 Hz PWM is a duty-cycle "
                "paradigm, not a "
                f"≈{OP_CTRL_MA:.1f} mA-resolved current; (ii) the TC-720 **controls on a thermistor, not a PT100**.")
    body.append("")
    body.append("**Residual (genuinely needs the lab, not invented):** the end-to-end rail stability actually achieved "
                "in linear mode with a given supply and sensor — the repo does not claim ±0.05 K / 10 mK until "
                "measured. **Residual that is a one-glance physical check, not a lab measurement:** which of the two "
                "controller candidates is actually installed.")
    body.append("")
    body.append("## 5. Control-sensor reconciliation (thermistor vs PT100) — ADOPTED PROVISIONALLY 2026-11-16")
    body.append("")
    body.append("The port map specifies **PT100** rail sensing (IN-03), but the existing TC-720 controls on a "
                "**thermistor** (the paper used the MP-2444) — not automatically the same sensor. "
                "`docs/tec_integration_decision.md` §6 adopts, provisionally and reversibly (same standing as the "
                "Path B TEC selection): a **TC-720-compatible thermistor is the control input** (port IN-03b, "
                "co-located with the PT100-mid exit), and **PT100 ×3 (IN-03) stays as an independent monitoring "
                "channel** rather than the control loop — chosen because a single-point thermistor cannot itself "
                "verify the ≤0.05 K axial-uniformity criterion that the 3-point PT100 array already provides, and "
                "because it reuses the existing controller rather than sourcing a PT100-input replacement. "
                "**Reversible:** choosing PT100 as the control input instead means replacing the TC-720. The control "
                "thermistor's own physical envelope is NOT drawn (§4) pending a confirmed, unambiguous MP-2444 size.")
    body.append("")
    body.append("## 6. Remaining non-controller open items (unchanged)")
    body.append("")
    body.append("- **Lead gauge / connector / terminal:** the supplied 20 AWG, 100 mm leads set a starting point, but "
                "the external connector, terminal block and strain relief are undecided (CAD envelopes only).")
    body.append("- **Feedthrough sealing:** the +Y power penetration is an unsealed hole in the model.")
    body.append("- **Preload load path:** the ~675 N (3 × ~225 N) assembly preload magnitude is SOURCED from the Same "
                "Sky CP50141 datasheet (1 MPa assembly compression); what remains open is its **clamp-bridge reaction "
                "path** (`docs/tec_integration_decision.md` §3) — unrelated to wiring but required before any TEC release.")
    body.append("")
    return "\n".join(body) + "\n"


def write():
    parts = _centroids()
    problems = verify(parts)
    if problems:
        raise SystemExit(f"port map does not match CAD geometry: {problems}")
    # newline="\n": the tests compare these byte-for-byte; without it Windows writes CRLF.
    (DOCS / "interface_control_port_map.md").write_text(_port_map_md(parts), encoding="utf-8", newline="\n")
    (DOCS / "tec_electrical_topology.md").write_text(_electrical_md(parts), encoding="utf-8", newline="\n")
    print("wrote docs/interface_control_port_map.md and docs/tec_electrical_topology.md")
    _, _, sep, ok = emi_separation(parts)
    print(f"EMI separation: {sep:.0f} mm, ok={ok}; {len(REGISTRY)} ports verified against geometry")


if __name__ == "__main__":
    write()
