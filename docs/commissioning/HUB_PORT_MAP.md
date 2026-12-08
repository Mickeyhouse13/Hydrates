# intpw hub: instrument-to-port map (workstation Noah13, Windows)

Status: **provisional**. Established by unplugging each device in turn and watching which COM port disappeared (operator-reported, 2026-12-08). Nothing has been opened or read yet; no instrument reading has been verified.

| Hub position | Instrument | COM port | Windows identity |
|---|---|---|---|
| 1 | Harvard PHD ULTRA 4400 (water) | COM3 | "USB Serial Device", VID 1FE9 / PID 1103, serial `D401073`, Microsoft class driver |
| 2 | TE TC-36-25 RS485 controller | COM5 | FTDI USB Serial Port, VID 0403 / PID 6001, serial `A7Z6BBEC` |
| 3 | Bronkhorst mini CORI-FLOW | COM4 | FTDI USB Serial Port, VID 0403 / PID 6001, serial `AH06UIQK` |

COM numbers can change when a device is moved to another port (the old TE port, COM9, no longer exists). The serial numbers are stable. If a COM number shifts, re-confirm by serial number before changing the backend configuration. VID 1FE9 / PID 1103 was not found in the public USB ID lists, so the Harvard device's vendor is not asserted here.

## Ownership and configuration
- **TE (COM5):** TE's software owns this port. The backend must not open it and `MH100_LIVE_TE_CONTROLLER_PORT` stays unset. The backend reads TE's saved log (`MH100_LIVE_TE_LOG_PATH`, `_TIME_COL`, `_TEMP_COL`, optional `_SETPOINT_COL`; see `TE_LOG_CONTRACT.md`).
- **Harvard (COM3):** `MH100_LIVE_PHD_PORT=COM3` with an explicit `MH100_LIVE_PHD_BAUD`. The baud rate is read from the pump's own settings, not assumed. The `status` reply layout is still unverified (see `PHD_ULTRA_BENCH_CHECK.md`).
- **Bronkhorst (COM4):** no driver exists. Needed before one is written: exact model code, interface and protocol, the manual's serial-protocol section, the measured line, and the instrument's native units.

## Pending (needs the instruments, not the repository)
| Check | Needs |
|---|---|
| Harvard `status` raw reply vs pump display | pump baud rate, one captured reply with the display visible |
| TE log mapping and fresh rows | an untouched log excerpt and its file path; whether it has a setpoint column |
| Bronkhorst read-only measurement | model code, protocol manual, line and units |
| Each device visible in MH-100, saved with a run, reopened | all of the above |
