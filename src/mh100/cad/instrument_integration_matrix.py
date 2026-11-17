"""Part E of the MH-100-V0 commissioning brief: the instrument-integration verification matrix.

This is a cross-cutting status roll-up, not new engineering. Every row's facts are drawn from work
already done: `docs/integration_architecture.md` (software/data integration paths and their action
items), Part C's optical checklist (`v0_optical.py`, mechanical/optical mounting), Part D's bench plan
(`v1_bench_plan.py`, TEC/sensor/wiring), and `docs/tec_integration_decision.md` /
`docs/tec_electrical_topology.md` (controller identification). The matrix's job is to say, for every
instrument MH-100 must integrate with, what is verified, what is open, which Part/doc covers it, and what
it gates -- so Part F (pressure qualification) and Part G (final deliverables) are not the first place a
reader discovers an integration path was never actually checked.
"""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[3]


def integration_rows():
    """One row per instrument/system MH-100 must integrate with. `mechanical_status` and `data_status`
    are kept separate on purpose -- a system can be physically mounted (Part B/C) with its data path
    completely unverified, or vice versa, and collapsing the two would hide exactly that gap."""
    return [
        {
            "system": "HORIBA LabRAM HR Evolution microscope (mount + optical path)",
            "integration_path": "mechanical mount on the instrument stage; reflected illumination through the objective (docs/tec_integration_decision.md Rev A default)",
            "mechanical_status": "OPEN -- UNDETERMINED (corrected 2026-11-17, was wrongly marked a BLOCKER). Part C's `v0_optical.stage_fit_check()` previously compared the V0 base footprint (120x70 mm) directly against the observed `stage_configuration` figure (75x50 mm) and reported a mismatch; that figure is the stage's XY motorized travel range (standard microscope-stage nomenclature), not the physical specimen-plate/insert size, so the comparison was invalid and has been removed. The real question -- does the base fit the actual plate/insert and clamp -- is simply unmeasured.",
            "data_status": "N/A -- this row is the physical mount, not a data path",
            "covered_by": "Part C (docs/MH100_V0 optical checklist, this repo's outputs/prototype_v0/*/optical_verification_checklist.md)",
            "action_items": "Measure the specimen-plate/insert physical dimensions and clamp type on the instrument, or bring the printed V0 base and test-fit it directly -- a 5-minute physical check, not a redesign, unless that check shows an actual mismatch.",
            "gates": "Part E's own remaining rows below assume the instrument can be mounted; until this is physically checked, none of them can be exercised on the real microscope, only read from documentation.",
        },
        {
            "system": "HORIBA LabSpec 6 software (Raman spectra + live video)",
            "integration_path": "File-based (primary): LabSpec 6 exports .txt/.spc to a watched folder; MH-100 RamanAdapter parses and republishes over WebSocket (docs/integration_architecture.md Sec.1)",
            "mechanical_status": "see the microscope-mount row above -- this row is the software path only",
            "data_status": "PARTIALLY ADVANCED (2026-11-17): `backend/mh100_app/adapters/live.py` LiveRaman is no longer a NotImplemented stub -- it now parses the documented .txt (tab-separated wavenumber/intensity) format for real and is unit-tested against synthetic files matching that format (backend/tests/test_live_raman_adapter.py). This closes the 'is the parser code written and tested' question, nothing more: it has NEVER been run against a real LabSpec export, is not wired to an actual auto-export folder on the lab machine, and .spc parsing remains unimplemented (no library decision made). Automation (Script/ActiveX/EzSpec-SDK) is still explicitly deferred and licence-status UNKNOWN.",
            "covered_by": "docs/integration_architecture.md Sec.1; backend/mh100_app/adapters/live.py LiveRaman; backend/tests/test_live_raman_adapter.py",
            "action_items": "Configure LabSpec 6 auto-export to a folder on the lab machine; point `MH100_LIVE_RAMAN_WATCH_DIR` at it; run the now-implemented RamanAdapter file watcher against a REAL exported file (not a synthetic one) and confirm parse + WebSocket delivery end to end. This is a lab verification step, not further coding.",
            "gates": "Protocol C (equilibrium) and any Raman-based hydrate detection depend on this path actually working, not just being designed.",
        },
        {
            "system": "NI cDAQ-9171 / existing LabVIEW programme (T, P, flow telemetry)",
            "integration_path": "Shared file export (Option A, recommended): LabVIEW VI writes CSV/TDMS; MH-100 DAQBridge tails the file (docs/integration_architecture.md Sec.2)",
            "mechanical_status": "N/A -- data path only",
            "data_status": "OPEN. Installed NI modules, existing VI's actual logged channels, and whether the VI source is available for modification are all UNKNOWN (docs/integration_architecture.md Sec.2 action items, none closed).",
            "covered_by": "docs/integration_architecture.md Sec.2",
            "action_items": "Open the cDAQ-9171 chassis and read module labels; identify the VI's current export format (if any); confirm source-code availability before committing to Option A/B/C.",
            "gates": "Part D's PT100-monitoring acceptance criteria (rail-temperature uniformity, Sec.7 of the V1 bench plan) assume PT100 data reaches MH-100 through this path -- it does not yet.",
        },
        {
            "system": "Teledyne ISCO 65DM pumps (methane, DI water)",
            "integration_path": "Read-only RS-232 serial status queries: pressure, flow, volume (docs/integration_architecture.md Sec.3)",
            "mechanical_status": "N/A -- data path only; the pumps are owner-confirmed-reuse hardware, not part of the V0/V1 CAD",
            "data_status": "OPEN. COM ports, exact serial command format, and whether the existing LabVIEW programme already occupies the serial line (requiring a splitter/mediated access) are all UNKNOWN.",
            "covered_by": "docs/integration_architecture.md Sec.3",
            "action_items": "Identify COM ports; verify the RS-232 protocol from the ISCO manual; test a serial read; confirm no port conflict with the existing LabVIEW connection.",
            "gates": "Part F's pressure-qualification work will need live pump telemetry in the dashboard; this path must be closed before Part F can rely on it rather than the pump front panel alone.",
        },
        {
            "system": "TE Technology TC-720 / TC-24-25-family controller (TEC temperature control)",
            "integration_path": "Read-only ASCII hex/checksum packet protocol over serial (docs/integration_architecture.md Sec.4) -- TWO real candidate protocols implemented, selected by LiveTETemperatureController(protocol_family=...): 'tc720' (USB-FTDI, TE Technology's published Appendix B) or 'rs485' (TC-24-25-family, addressed RS-485, Appendix F)",
            "mechanical_status": "see Part D Sec.5 (controller interface) -- the controller itself needs no new mechanical integration; its wiring is covered under Part D's wiring table",
            "data_status": "PARTIALLY RESOLVED 2026-11-17 at the code level, then REVISED the same day. The register-level protocol this row previously called UNKNOWN ('Modbus RTU vs TE Technology proprietary') is neither, but it is also not settled to one family: TE Technology publishes two real candidate protocols for two different controller families it sells, both now implemented and verified byte-for-byte against their own manual's worked examples (backend/tests/test_tc720_protocol.py, backend/tests/test_te_rs485_protocol.py, backend/tests/test_live_te_controller_adapter.py). The first pass identified the TC-720 (USB) and left this repo's own 'observed address 99' note as an unexplained loose end, since the TC-720's protocol has no address field at all. That loose end is explained exactly by the second candidate: the TC-24-25 family's own manual documents '99' as the specific jumper-set (JP1-4/JP1-1) address used to add a new controller to an RS-485 chain -- matching Chen et al. 2017's 'TE Technology RS485' description too. Reads t_rail_c and t_rail_setpoint_c for real under either family; tec_current_a stays deliberately unmapped for both (no verified current-in-amps command exists in either manual).",
            "covered_by": "docs/integration_architecture.md Sec.4 (updated); backend/mh100_app/adapters/tc720_protocol.py; backend/mh100_app/adapters/te_rs485_protocol.py; backend/mh100_app/adapters/live.py LiveTETemperatureController; docs/unresolved_dependencies.md item 24",
            "action_items": "ONE-GLANCE PHYSICAL CHECK (not a lab measurement): read the model number off the physical unit's nameplate, or note whether its rear panel has a USB-B port (TC-720) or an RS-485 screw-terminal/RJ11 port (TC-24-25 family) -- this alone settles which protocol_family to configure. Then run LiveTETemperatureController against the real controller on the real COM port and confirm the parsed t_rail_c/t_rail_setpoint_c values match the controller's own front-panel display -- a lab verification step, not further coding.",
            "gates": "Live rail-temperature display in the MH-100 dashboard depends on this; Part D's sensor-calibration acceptance criterion does NOT depend on it (calibration is a bench measurement against known references, not a software read).",
        },
        {
            "system": "WIKA A-10 pressure transducers (upstream/downstream)",
            "integration_path": "No direct MH-100 connection -- read via the existing LabVIEW path only (docs/integration_architecture.md Sec.5), to avoid a second, conflicting DAQ session",
            "mechanical_status": "N/A -- existing installed hardware, not part of V0/V1 CAD",
            "data_status": "OPEN, same root cause as the LabVIEW row above: output type (4-20 mA vs 0-10 V) and which NI module slot they occupy are UNKNOWN.",
            "covered_by": "docs/integration_architecture.md Sec.5 (explicitly routed through the LabVIEW row, not a separate path)",
            "action_items": "Same as the NI cDAQ-9171 row -- resolving that row's action items resolves this one.",
            "gates": "Part F's pressure-qualification telemetry display depends on this path; it carries NO bearing on Part D's bench-stage acceptance criteria, which are nonpressurized by definition.",
        },
        {
            "system": "V1 bench-stage sensors: PT100 x3 + control thermistor + dew-point probe (NEW in Part D, not an existing-instrument integration)",
            "integration_path": "Wired to the port map (IN-03, IN-03b, IN-04, Part D Sec.3-4); data path into MH-100 is NOT yet designed -- Part D only specifies the sensors and their wiring, not a software adapter",
            "mechanical_status": "OPEN -- the control thermistor's own physical envelope is explicitly not drawn pending a confirmed MP-2444 size (docs/tec_electrical_topology.md Sec.5); the dew-point probe has no shell cut yet (Part D Sec.4 wiring table / docs/dry_feedthrough_sealing.md).",
            "data_status": "NOT DESIGNED. Whether these three sensors feed MH-100 through the same LabVIEW/NI DAQ path as the existing PT100 reads, or need a new adapter, is not decided anywhere in this repo.",
            "covered_by": "Part D Sec.3-4 (sensors and wiring only, no data-adapter design)",
            "action_items": "Decide whether the new sensors share the existing NI cDAQ-9171 path or need a separate acquisition channel; design that adapter once decided; this is new work, not a gap in existing documentation.",
            "gates": "All 6 of Part D's acceptance criteria (Sec.7 of the V1 bench plan) need SOME data path for these sensors -- manual reading with a handheld meter is an acceptable fallback for V1 bench validation, but the dashboard integration this row describes is not required to pass those criteria.",
        },
    ]


def summary_counts():
    rows = integration_rows()
    def _status_bucket(s):
        s = s.upper()
        if s.startswith("N/A"):
            return "n_a"
        if "OPEN" in s or "NOT DESIGNED" in s:
            return "open"
        if "PARTIALLY" in s:
            return "partial"
        return "other"
    mech = [_status_bucket(r["mechanical_status"]) for r in rows]
    data = [_status_bucket(r["data_status"]) for r in rows]
    return {
        "total_systems": len(rows),
        "mechanical_open": mech.count("open"),
        "data_open": data.count("open"),
        "data_partial": data.count("partial"),
    }


def matrix_markdown():
    rows = integration_rows()
    counts = summary_counts()
    lines = [
        "# MH-100 instrument-integration verification matrix",
        "",
        "Generated by `mh100.cad.instrument_integration_matrix`. Part E of the MH-100-V0 commissioning "
        "brief. This is a status roll-up across work already done in Parts A-D and "
        "`docs/integration_architecture.md` -- it verifies nothing new by itself; it exists so every "
        "integration path's actual status is visible in one place before Part F (pressure qualification) "
        "or Part G (final deliverables) builds on an assumption that something here was checked when it "
        "was only designed.",
        "",
        f"**Summary:** {counts['total_systems']} systems tracked. "
        f"{counts['mechanical_open']} have an OPEN mechanical/physical item. "
        f"{counts['data_open']} have an OPEN data-integration item "
        f"({counts['data_partial']} more are PARTIALLY resolved).",
        "",
        "| System | Integration path | Mechanical status | Data status | Covered by | Gates |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['system']} | {r['integration_path']} | {r['mechanical_status']} | {r['data_status']} | "
            f"{r['covered_by']} | {r['gates']} |"
        )

    lines += [
        "",
        "## Action items by system",
        "",
    ]
    for r in rows:
        lines.append(f"- **{r['system']}:** {r['action_items']}")

    lines += [
        "",
        "## What this matrix does not do",
        "",
        "- It does not perform any of the listed verifications itself -- every OPEN item stays OPEN until "
        "the actual lab/vendor action happens.",
        "- It does not re-decide anything Parts A-D or `docs/tec_integration_decision.md` already decided "
        "(e.g. Path A for V1's TEC, the TC-720 controller, the thermistor/PT100 sensor split) -- those "
        "stand as recorded.",
        "- It does not substitute for Part F's pressure-system qualification gate: every row above "
        "concerns sensing, software, and mounting integration, never the methane pressure boundary.",
        "- The microscope-mount row's gating effect on every other mechanical-integration row is real: "
        "until the base is physically test-fit (a measurement, not a redesign -- see Sec.0's corrected "
        "stage-fit check), no other row in this matrix can be verified on the actual instrument, only "
        "read from its documentation.",
    ]
    return "\n".join(lines)


def write_matrix(out=None):
    out = pathlib.Path(out) if out else ROOT / "docs" / "MH100_instrument_integration_matrix.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(matrix_markdown())
    return out
