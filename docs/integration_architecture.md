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

## 3. Teledyne ISCO 65DM Pumps (Pressure, Flow, Volume)

### Current State
- Two pumps: methane and deionized water (OWNER_CONFIRMED_REUSE)
- Communication: RS-232 serial (manufacturer spec); installed COM ports **UNKNOWN**
- Max pressure: 10,000 psi / 690 bar

### Integration Path

ISCO pumps support RS-232 serial commands for status queries: current pressure, flow rate, volume dispensed, run/stop state. The protocol is documented in the ISCO manual.

**Read-only monitoring:**
```
MH-100 PumpAdapter → RS-232 serial → query pump status → parse response → TelemetryFrame channels (p_up_bar, q_ch4_sccm, q_h2o_ul_min)
```

**Safety constraint:** MH-100 reads pump status only. It does NOT send flow or pressure setpoint commands. The operator sets flow rates and pressure limits on the pump front panel or through the existing LabVIEW programme.

### Action Items
- [ ] Identify COM ports for each pump
- [ ] Verify RS-232 serial protocol (baud rate, command format) from the ISCO manual
- [ ] Test serial read of pressure/flow/volume from each pump
- [ ] Confirm that the existing LabVIEW programme does not conflict with a second serial connection (if LabVIEW also talks to the pumps, a serial port splitter or mediated access is needed)

## 4. TE Technology Controller (Temperature Control)

### Current State
- Controller: **TE Technology TC-720** — IDENTIFIED 2026-11-16 from the source paper (Chen et al., *Lab
  Chip* 2017, 17, 3051); see `docs/tec_integration_decision.md` item 4 and `docs/tec_electrical_topology.md`.
- Observed: COM9, address 99 (OBSERVED_SOFTWARE_SETTING)
- Setpoint/reading: 10.00 / 9.82 °C (observed)
- **Communication protocol: RESOLVED 2026-11-17.** It is neither Modbus RTU nor an unknown proprietary
  scheme (both guessed at below as of the previous revision) — TE Technology's own TC-720 Instruction
  Manual (drawing #5252, publicly downloadable from www.tetech.com) publishes the actual protocol in its
  Appendix B: an ASCII hex/checksum packet format (`(stx)CCDDDDSS(etx)`) over a USB virtual COM port (the
  controller has an onboard FTDI FT232RL chip) at 230400 baud, no parity, 1 start/stop bit. This is
  consistent with the "COM9" observation above — an FTDI chip is exactly what shows up as a Windows COM
  port over USB. `backend/mh100_app/adapters/tc720_protocol.py` implements this protocol and is verified
  byte-for-byte against the manual's own two worked examples (`backend/tests/test_tc720_protocol.py`).
  **"address 99" does not fit this packet structure** (there is no address/node field — it is a direct
  point-to-point USB link, not a multi-drop bus) and is left here as an unresolved, unexplained observation
  rather than invented away.
- Control-loop note (from `docs/tec_integration_decision.md` §6 / `docs/tec_electrical_topology.md` §5):
  the TC-720 controls on a **thermistor**, not the PT100 array this section's §5 below assumes feeds it —
  see Part E's integration matrix for how this reconciles with the DAQ telemetry path.

### Integration Path

`backend/mh100_app/adapters/live.py` `LiveTETemperatureController` sends the Appendix B query packets and
parses the responses for `t_rail_c` (command `01`, actual/sensed temperature) and `t_rail_setpoint_c`
(command `06`, set-temperature readback). **`tec_current_a` is deliberately NOT implemented**: the
manual's only power-related read (`MANUAL OUTPUT PWM COUNT`) reports a -100%..+100% power-output count,
not a current in amps, and converting one to the other needs the supply voltage and TEC resistance, which
are not verified anywhere in this repo — it stays honestly missing rather than estimated.

```
MH-100 LiveTETemperatureController → USB-FTDI virtual COM port → TC-720 Appendix B packets →
    t_rail_c, t_rail_setpoint_c → TelemetryFrame → WebSocket
```

**Safety constraint:** MH-100 does NOT change the temperature setpoint. The write command (`1c`) exists in
the protocol implementation for completeness (and is tested against the manual's own worked example) but
is never called by the read-only adapter — the operator still sets the setpoint via the controller's own
interface or the TE Technology software, same as every other adapter in this file.

### Action Items
- [x] Identify the controller model — **DONE 2026-11-16** (TC-720)
- [x] Determine the communication protocol — **DONE 2026-11-17**: TE Technology's own published Appendix B
  packet protocol (not Modbus); see above
- [ ] Run `LiveTETemperatureController` against the real controller on the real COM port and confirm the
  parsed `t_rail_c`/`t_rail_setpoint_c` values match the TC-720's own front-panel display — a lab
  verification step, not further coding; the packet protocol itself is already verified against the
  manufacturer's own worked examples
- [ ] Resolve what "address 99" actually refers to, since it does not fit anywhere in the documented
  packet protocol (a different setting entirely? a misread of some other field?) — ask TE Technology or
  re-check the controller's own display if this matters for anything downstream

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

     ┌──────────────────┐
     │ TECAdapter        │
     │ (RS-485 read-only)│
     └────────┬──────────┘
              │
     ┌────────▼──────────┐
     │ TE Tech controller │
     │ (COM9, addr 99)    │
     └────────────────────┘
```

**All adapters are read-only.** No adapter sends control commands to any instrument. The existing LabVIEW programme, LabSpec 6, pump front panels, and TE Technology controller remain the control interfaces.

## 7. Mode Mapping

| Dashboard Mode | RamanAdapter | DAQBridge | PumpAdapter | TECAdapter |
|---|---|---|---|---|
| SIMULATION | Synthetic spectra | Synthetic T/P/flow | Synthetic pump status | Synthetic TEC status |
| REPLAY | Replay from saved .txt/.spc | Replay from saved CSV | Replay from saved log | Replay from saved log |
| LIVE | Watch LabSpec export folder | Read LabVIEW export file | RS-232 serial queries | RS-485 Modbus reads |
