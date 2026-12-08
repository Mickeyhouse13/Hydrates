# MH-100 — Integration Architecture: Existing Instruments → MH-100 Backend

Status: **DRAFT** (2026-11-16). Covers tasks 4–6 from the design-basis correction.

## 0. Principle

MH-100 integrates with the existing laboratory instruments. It does not replace LabVIEW, LabSpec 6, or the TE Technology controller. The web dashboard provides a unified view; the existing software and hardware remain the primary control path.

**Safety boundary:** The MH-100 web application does NOT send control commands that bypass existing laboratory safety controls. Pump setpoints, pressure limits, and emergency stops remain on the physical instruments and their existing controllers. The web app reads telemetry and displays status.

## 1. LabSpec 6 / HORIBA LabRAM HR Evolution (Raman)

### Current State
- Software: LabSpec 6 installed (OBSERVED_SOFTWARE_SETTING)
- Detector: Synapse BiDD (observed), possibly Synapse EM CCD (published)
- Laser: 532 nm selected (observed); 633 nm and 785 nm also available in software
- Objective: x50_Nir selected (observed); 10× MPlanN is the published benchmark
- Video: live video acquisition controls visible in LabSpec

### Integration Path: File-Based (Primary)

LabSpec 6 exports spectra as `.txt` (tab-separated wavenumber/intensity) or `.spc` (Thermo Galactic format). The MH-100 backend watches an export directory for new files.

```
LabSpec 6 → saves .txt/.spc to shared folder → MH-100 file watcher → parse → RamanSpectrum → WebSocket
```

**Implementation:**
1. Configure LabSpec 6 to auto-export after each acquisition to a designated folder
2. MH-100 `RamanAdapter` (backend/mh100_app/adapters/) watches the folder with `watchdog` or polling
3. On new file: parse wavenumber/intensity, timestamp from file metadata, send as `RamanSpectrum`
4. The dashboard displays spectra in the Raman page; hydrate peak detection runs in the backend

**Advantages:** No licence needed. No API dependency. Works with any LabSpec version that can save files. The operator controls LabSpec normally.

**Limitations:** Latency = acquisition time + file save time + poll interval. Not suitable for rapid automated sequences. Manual trigger of each acquisition.

### Integration Path: Automation (Secondary, Deferred)

HORIBA documents "Script and ActiveX" (in-application VBS scripting and ActiveX/COM components) and EzSpec-SDK (Python/C++/C#/LabVIEW). Whether these are licensed and usable on the installed system is **UNKNOWN**.

**Action items:**
- [ ] Ask HORIBA whether the installed LabSpec 6 licence includes Script/ActiveX
- [ ] If available: test COM bridge from Python (`win32com.client`) to trigger acquisition, set parameters, read spectra
- [ ] EzSpec-SDK targets spectrometers/detectors directly (iHR, Synapse) — may bypass LabSpec; licence required

**Do not implement automation until file-based integration is working and validated.**

## 2. LabVIEW / NI cDAQ-9171 (Temperature, Pressure, Flow Telemetry)

### Current State
- Hardware: National Instruments cDAQ-9171 USB chassis (OWNER_CONFIRMED_REUSE)
- Installed modules: **UNKNOWN** — need to open the chassis and read labels
- Software: Existing LabVIEW acquisition programme (OWNER_CONFIRMED_REUSE)
- What it reads: assumed T, P, possibly flow — but actual channels are **UNKNOWN**

### Integration Path: LabVIEW Data Export (Primary)

The existing LabVIEW programme already acquires sensor data. The simplest integration is to have it export data that MH-100 can read.

**Option A — Shared CSV/TDMS file:**
```
LabVIEW VI → writes CSV or TDMS to shared folder → MH-100 file reader → parse → TelemetryFrame → WebSocket
```
Modify the existing VI to append rows to a CSV (or TDMS) file with timestamp, temperature, pressure columns. MH-100 tails the file. Latency: ~1 s (file write interval).

**Option B — Network Shared Variables:**
```
LabVIEW VI → publishes Shared Variables (NI-PSP) → MH-100 reads via nidaqmx or NI network API
```
Lower latency but requires NI network infrastructure and Python `nidaqmx` package.

**Option C — TCP/UDP socket:**
```
LabVIEW VI → sends JSON/CSV over TCP → MH-100 socket listener → parse → TelemetryFrame → WebSocket
```
Add a TCP Write block to the existing VI. MH-100 listens on a port. Cleanest real-time path but requires modifying the VI.

### Recommendation
**Start with Option A (shared file).** Minimal change to the existing VI (add a "Write to Measurement File" express VI if not already present). MH-100 can read it. Move to Option C if real-time latency < 1 s is needed.

### Action Items
- [ ] Identify what the existing LabVIEW programme reads and logs
- [ ] Open the cDAQ-9171 chassis and identify installed NI modules (model numbers)
- [ ] Determine the data export format the existing VI uses (if any)
- [ ] Determine whether the VI source code is available for modification

## 3. Teledyne ISCO CO₂ Feed Pump (Pressure, Flow, Volume)

**Correction (photos of the installed equipment):** the ISCO is the **CO₂ feed pump**, with a D-Series pump controller.
Earlier text here and in `channels.py` assumed two ISCO 65DM pumps for methane and water; that is not supported.
The pump-head model and how the controller connects to a PC are **unconfirmed**.

### Current State
- Channels exist (`isco_co2_pressure_bar`, `isco_co2_rate_ul_min`, `isco_co2_volume_ul`); **no driver**, so they report missing.
- Pump pressure is the pump's own read-back and is never mixed with reactor pressure (`p_up_bar`/`p_down_bar`).
- The water pump is a separate instrument: see the Harvard PHD ULTRA 4400 monitor (`docs/commissioning/PHD_ULTRA_BENCH_CHECK.md`).

### Safety constraint
MH-100 reads status only. It does NOT send flow or pressure setpoint commands.

### Action Items
- [ ] Confirm the controller model and its PC connection (RS-232/USB/other), and whether existing software already uses it
- [ ] Obtain Teledyne's documented read-only query set for that controller; do not guess commands
- [ ] Confirm what the volume readback means (remaining vs dispensed) and the pressure basis (gauge vs absolute)
- [ ] Bench-compare readings with the controller display before marking anything verified

## 4. TE Technology Controller (Temperature Control)

### Current State
- Controller: **TE Technology TC-720 OR a TC-24-25-family RS-485 unit** — the TC-720 was IDENTIFIED
  2026-11-16 from the source paper (Chen et al., *Lab Chip* 2017, 17, 3051); a second, equally real
  candidate was added 2026-11-17 once the "address 99" observation below turned out to have a specific
  documented meaning the TC-720 cannot explain. See `docs/tec_integration_decision.md` item 4 and
  `docs/tec_electrical_topology.md`.
- Observed: COM9, address 99 (OBSERVED_SOFTWARE_SETTING)
- Setpoint/reading: 10.00 / 9.82 °C (observed)
- **Communication protocol: TWO REAL CANDIDATES implemented 2026-11-17, not one resolved protocol.**
  Neither Modbus RTU nor an unknown proprietary scheme (both guessed at in an earlier revision of this
  section) — TE Technology publishes real, documented protocols for both candidate families:
  - **TC-720** (`backend/mh100_app/adapters/tc720_protocol.py`): Instruction Manual Appendix B, ASCII
    hex/checksum packets (`(stx)CCDDDDSS(etx)`) over a USB virtual COM port (onboard FTDI FT232RL chip) at
    230400 baud, no parity, 1 start/stop bit. No address field — point-to-point.
  - **TC-24-25 family** (`backend/mh100_app/adapters/te_rs485_protocol.py`): Operation Manual Appendix F,
    the same checksum algorithm but an ADDRESSED packet (`(stx)AACCDDDDDDDDSS(etx)`) over RS-485 at 9600
    baud. Appendix C of that manual documents address **99** as the specific jumper-set (JP1-4/JP1-1) code
    used "to set-up [a] newly added controller to the serial link" — 00 is the universal/broadcast address,
    01-98 are individual chain members.
  Both are verified byte-for-byte against their own manual's worked examples
  (`backend/tests/test_tc720_protocol.py`, `backend/tests/test_te_rs485_protocol.py`). The "COM9"
  observation is consistent with either (an FTDI USB-serial chip shows up as a Windows COM port whether
  it's driving USB-direct or a USB-to-RS485 converter) and so does not disambiguate them — but the
  **address-99 observation does**: it has no explanation at all in the TC-720's addressless protocol, and
  an exact, specific, named explanation in the TC-24-25 family's. This is why the family is no longer
  treated as settled on the TC-720 alone. **What would settle it outright without a lab measurement:**
  reading the model number off the physical unit's nameplate, or noting whether its rear panel has a
  USB-B port (TC-720) or an RS-485 screw-terminal/RJ11 port (TC-24-25 family) — a one-glance physical
  check, not a regulation-performance test.
- Control-loop note (from `docs/tec_integration_decision.md` §6 / `docs/tec_electrical_topology.md` §5):
  either candidate controls on a **thermistor**, not the PT100 array this section's §5 below assumes feeds
  it — see Part E's integration matrix for how this reconciles with the DAQ telemetry path.

### Integration Path

`backend/mh100_app/adapters/live.py` `LiveTETemperatureController(protocol_family=...)` sends the
appropriate family's query packets and parses the responses for `t_rail_c` (actual/sensed temperature) and
`t_rail_setpoint_c` (set-temperature readback), under whichever family the operator configures. Defaults to
`"tc720"`; pass `"rs485"` once the physical check above says so. **`tec_current_a` is deliberately NOT
implemented for either family**: the TC-720 manual's only power-related read (`MANUAL OUTPUT PWM COUNT`)
reports a -100%..+100% power-output count, not a current in amps, and the TC-24-25 family's full command
table has not been transcribed into this repo at all — converting one to the other would need the supply
voltage and TEC resistance, which are not verified anywhere in this repo, so it stays honestly missing
rather than estimated.

```
MH-100 LiveTETemperatureController(protocol_family) → USB (tc720) or RS-485 (rs485) virtual COM port →
    family-specific ASCII/checksum packets → t_rail_c, t_rail_setpoint_c → TelemetryFrame → WebSocket
```

**Safety constraint:** MH-100 does NOT change the temperature setpoint. A write-command encoder exists in
both protocol implementations for completeness (and is tested against each manual's own worked example)
but is never called by the read-only adapter — the operator still sets the setpoint via the controller's
own interface or the TE Technology software, same as every other adapter in this file.

### Action Items
- [x] Identify the controller model — **PARTIALLY DONE, then REVISED 2026-11-17**: narrowed to two real
  candidates (TC-720 or TC-24-25 family), not one confirmed model — see above
- [x] Determine the communication protocol — **DONE for both candidates 2026-11-17**: TE Technology's own
  published protocols for each family, both implemented and tested; which one applies to the physical unit
  is not yet confirmed
- [ ] **ONE-GLANCE PHYSICAL CHECK, not a lab measurement:** read the model number off the physical unit's
  nameplate, or note USB-B vs RS-485 port on its rear panel, and configure
  `LiveTETemperatureController(protocol_family=...)` accordingly
- [ ] Run `LiveTETemperatureController` against the real controller on the real COM port (with the
  confirmed `protocol_family`) and confirm the parsed `t_rail_c`/`t_rail_setpoint_c` values match the
  controller's own front-panel display — a lab verification step, not further coding; the packet protocols
  themselves are already verified against each manufacturer's own worked examples

## 5. WIKA A-10 Pressure Transducers

### Current State
- Two transducers: upstream and downstream (OWNER_CONFIRMED_REUSE)
- Range: 207 bar reported (likely 250 bar variant)
- Output: 4–20 mA or 0–10 V — **installed type UNKNOWN**
- Connection to NI DAQ: **UNKNOWN** (which module slot?)

### Integration Path

The WIKA A-10 transducers are analog sensors. They connect to an NI analog input module in the cDAQ-9171. The existing LabVIEW programme likely already reads them.

```
WIKA A-10 → 4-20 mA or 0-10 V → NI AI module → LabVIEW → (shared file or Shared Variable) → MH-100
```

MH-100 gets pressure data **through the LabVIEW integration path** (§2 above), not by reading the NI module directly. This avoids conflicting with the existing LabVIEW programme's DAQ session.

### Action Items
- [ ] Confirm the output type (4–20 mA or 0–10 V) from the transducer labels
- [ ] Identify which NI module they connect to
- [ ] Confirm the LabVIEW programme reads and logs both pressures

## 6. Summary: Integration Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                     MH-100 Web Dashboard                            │
│  (React frontend ← WebSocket ← FastAPI backend)                    │
└──────────────────────────────┬──────────────────────────────────────┘
                               │
              ┌────────────────┼────────────────────┐
              │                │                    │
     ┌────────▼────────┐ ┌────▼──────┐  ┌──────────▼──────────┐
     │ RamanAdapter     │ │ DAQBridge │  │ PumpAdapter          │
     │ (file watcher)   │ │ (file/TCP)│  │ (RS-232 read-only)   │
     └────────┬─────────┘ └────┬──────┘  └──────────┬───────────┘
              │                │                    │
     ┌────────▼────────┐ ┌────▼──────────────┐ ┌───▼──────────────┐
     │ LabSpec 6        │ │ LabVIEW VI        │ │ ISCO 65DM pumps  │
     │ (export folder)  │ │ (cDAQ-9171)       │ │ (serial ports)   │
     └─────────────────┘ │  ├─ WIKA A-10 ×2  │ └──────────────────┘
                          │  ├─ MP-2444 therm │
                          │  └─ (other NI AI) │
                          └───────────────────┘

     ┌───────────────────────────┐
     │ TECAdapter                 │
     │ (USB or RS-485, read-only, │
     │  family set by operator)   │
     └────────────┬────────────────┘
                  │
     ┌────────────▼──────────────┐
     │ TE Tech TC-720 OR          │
     │ TC-24-25-family controller │
     │ (COM9, addr 99)            │
     └─────────────────────────────┘
```

**All adapters are read-only.** No adapter sends control commands to any instrument. The existing LabVIEW programme, LabSpec 6, pump front panels, and TE Technology controller remain the control interfaces.

## 7. Mode Mapping

| Dashboard Mode | RamanAdapter | DAQBridge | PumpAdapter | TECAdapter |
|---|---|---|---|---|
| SIMULATION | Synthetic spectra | Synthetic T/P/flow | Synthetic pump status | Synthetic TEC status |
| REPLAY | Replay from saved .txt/.spc | Replay from saved CSV | Replay from saved log | Replay from saved log |
| LIVE | Watch LabSpec export folder | Read LabVIEW export file | RS-232 serial queries | USB or RS-485 ASCII/checksum packet reads (family set by operator; see Sec.4), NOT Modbus |


## Read-only LabVIEW CSV bridge implementation (added 2026-11-18)

An opt-in file adapter (`LiveLabviewCsvBridge`, `backend/mh100_app/adapters/live.py`) reads a LabVIEW CSV export at `MH100_LIVE_DAQ_CSV_PATH`. The CSV must have an `t_s` column and one or more **canonical** MH-100 channel columns, e.g. `t_rail_c,p_up_bar,p_down_bar,q_h2o_ul_min`. The adapter reads only; it never accesses the DAQ session or sends commands to NI hardware, the pumps, or any controller. The existing LabVIEW software remains the primary data-acquisition owner. Missing/nonfinite values remain missing, and a file older than 5 s is tagged stale. The embedded `t_s` is validated but is not yet synchronized to camera/Raman acquisition clocks; a separate real-instrument clock-alignment experiment is still required.

The adapter has synthetic CSV unit tests; these are not evidence that the installed LabVIEW VI exports the required headers or that the NI modules are correctly configured. Until a real observed export is inspected, the integration matrix remains **PARTIAL/UNVERIFIED**. Without `MH100_LIVE_DAQ_CSV_PATH`, the DAQ adapter stays explicitly disconnected and does not substitute simulated values in LIVE mode.
