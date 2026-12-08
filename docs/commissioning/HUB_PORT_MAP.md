# intpw hub: instrument-to-port map (workstation Noah13, Windows)

Status: **provisional**. Established by unplugging each device in turn and watching which COM port disappeared (operator-reported, 2026-12-08). Nothing has been opened or read yet; no instrument reading has been verified.

| Hub position | Instrument | COM port | Windows identity |
|---|---|---|---|
| 1 | Harvard PHD ULTRA 4400 (water) | COM3 | "USB Serial Device", VID 1FE9 / PID 1103, serial `D401073`, Microsoft class driver |
| 2 | TE TC-36-25 RS485 controller | COM5 | FTDI USB Serial Port, VID 0403 / PID 6001, serial `A7Z6BBEC` |
| 3 | Bronkhorst mini CORI-FLOW | COM4 | FTDI USB Serial Port, VID 0403 / PID 6001, serial `AH06UIQK` |

COM numbers can change when a device is moved to another port (the old TE port, COM9, no longer exists). The serial numbers are stable. If a COM number shifts, re-confirm by serial number before changing the backend configuration. VID 1FE9 / PID 1103 was not found in the public USB ID lists, so the Harvard device's vendor is not asserted here.

## Read from photos (2026-12-08, operator photos; not yet confirmed by a reading)
- **Harvard pump:** Settings screen shows Baud Rate **115200**, Address 0, Remote 0, and "Time and date not set". The cable is in the pump's USB port (the RS-232 DB9 is unused). The back-panel serial label is cut off after "D-40"; Windows reports serial `D401073`, which is consistent but not a full match.
- **Bronkhorst nameplate:** SN `M18212985A`, model code `ML120V00-AAD-CC-0-S`, **5 g/h H2O**, 10 bar (a), 20 degC, 15-24 Vdc. A D-sub connector is fitted. What "AAD" selects (interface option) is not yet decoded; it needs the manual's model-key section (Bronkhorst document 9.17.097) or Bronkhorst support. Full scale is 5 g/h, about 83 uL/min of water (at roughly 1 g/mL), so flows above that cannot be measured by this meter.

## Ownership and configuration
- **TE (COM5):** TE's software owns this port. The backend must not open it and `MH100_LIVE_TE_CONTROLLER_PORT` stays unset. The backend reads TE's saved log (`MH100_LIVE_TE_LOG_PATH`, `_TIME_COL`, `_TEMP_COL`, optional `_SETPOINT_COL`; see `TE_LOG_CONTRACT.md`).
- **Harvard (COM3):** `MH100_LIVE_PHD_PORT=COM3`, `MH100_LIVE_PHD_BAUD=115200` (the pump's displayed setting). The `status` reply layout is still unverified (see `PHD_ULTRA_BENCH_CHECK.md`).
- **Bronkhorst (COM4):** no driver exists. Model code is known (above). Still needed: the decoded interface option, the RS-232 protocol manual (Bronkhorst 9.17.027), the measured line, and the native units shown by the instrument.

## Pending (needs the instruments, not the repository)
| Check | Needs |
|---|---|
| Harvard `status` raw reply vs pump display | one captured reply with the display visible |
| TE log mapping and fresh rows | an untouched log excerpt and its file path; whether it has a setpoint column |
| Bronkhorst read-only measurement | model code, protocol manual, line and units |
| Each device visible in MH-100, saved with a run, reopened | all of the above |
