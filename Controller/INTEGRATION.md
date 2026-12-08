# Bringing the cloud-session features together with Controller

Reviewed 2026-12-08 against `origin/main` (PRs 39-46) and `origin/claude/hub-port-map` (unmerged).

## What the cloud work added (web app, `backend/mh100_app`, all read-only)

| Feature | Where on `origin/main` | Reuse in Controller |
|---|---|---|
| Harvard pump monitor | `adapters/phd_ultra*.py` | stale flagging, reconnect backoff, receipt time |
| Bronkhorst reader | `adapters/bronkhorst*.py` | read allow-list, unit check before publishing flow |
| TE temperature log reader | `adapters/te_log.py` | the way to feed the web app without a second port owner |
| Channel names, run record, CSV export | portal and run package | use the same channel names in Controller logs |
| Pump/flow cards, saved-run views | `frontend/` | no change needed |
| ISCO CO2 pump, reactor pressure | channels only, no driver | future devices |

## Findings: both cloud serial adapters fail on this bench

Their parsers were run against replies captured from the real instruments.

| Adapter | Problem | Fix |
|---|---|---|
| `phd_ultra_protocol.py` | rejects every `status` reply: it assumes numeric flags, the pump sends six characters (`i..TI.`) | parse as in `syringe_pump.py` |
| `bronkhorst_protocol.py` | rejects serial and model replies (length byte `00` = null-terminated). Identity is read first, so no flow is ever published | accept length 0 |

Other points that are out of date there:

- The TE unit answers on RS232 framing at 115200, address 00. The notes say RS485, COM9, address 99, and
  `te_rs485_protocol.py` assumes 9600 and x10 scaling.
- Pending items now answered: Bronkhorst identity, unit and live reading; raw pump `status` reply.
- The web adapters need `pyserial`, which is not installed on this PC.

## Decision needed: who owns the ports

Only one program can open a COM port. The cloud notes say the web app never sends run, stop or setpoint
commands, and that TE's software owns the temperature port. Controller does both.

Recommended: **Controller is the only program that opens the ports; the web app stays read-only and reads
Controller's log files.** One owner, and control stays out of the browser. It means TE's software is not run
alongside it.

## Status

Done on `claude/controller-integration` (the findings above describe the code before these fixes):

- Both parsers fixed, with captured replies as test fixtures.
- Controller writes one feed per device, with identity, port and settings beside it.
- A `LAB_CONTROLLER` source records, reopens and exports runs from those feeds.
- One window with a sidebar; Hydrodynamics and Thermal & Pressure show the controller's readbacks.
- Checked end to end with simulated devices (2026-12-08).

Remaining:

- Repeat the end-to-end check with the real instruments, including the pump while it is running.
- Overview and P-T Trajectory show no rail temperature or pressure: no verified source supplies them.
- `claude/webapp-browser` conflicts with main in `main.py`, `stage_api.py` and several frontend files.
- Add future devices (ISCO, pressure DAQ) as one driver file plus one GUI tab each.
