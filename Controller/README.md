# Lab Controller

Python standard library only, Windows. Protocol details are in [PROTOCOLS.md](PROTOCOLS.md).

```powershell
python app.py          # real hardware
python app.py --sim    # simulated devices
python -m unittest -v  # tests, no hardware touched
pythonw keep_running.pyw   # what the desktop icon runs: app.py, restarted if it stops unexpectedly
```

Staying connected:
- On start-up every device is connected. A device that is unplugged, or drops out, is retried after 5 s, then
  10, 20, 40 and every 60 s, until it answers or you press **Disconnect** on its page. Its COM port is looked up
  again by USB id each time, so a re-plugged cable that gets a new COM number is still found.
- `keep_running.pyw` starts `app.py` again if it exits for any reason other than you closing the window. Restarts
  are noted in `logs/restarts.log` and errors in `logs/controller-errors.log`.
- Only one copy can run at a time (one real and one `--sim`), so two programs never fight over the COM ports.
- While it runs, Windows is kept from sleeping, which would drop the USB serial links. The screen can still
  turn off.

| File | Role |
|---|---|
| `temp_controller.py` | TE Technology TC-36-25 driver |
| `syringe_pump.py` | Harvard PHD ULTRA driver |
| `flow_meter.py` | Bronkhorst ML120 driver |
| `stage_purge.py` | stage purge controller (Arduino UNO R4, `firmware/stage_purge`) driver and line protocol |
| `purge_logic.py` | the purge controller's decision logic and dew/frost point maths: the reference model the firmware follows |
| `serialport.py` | serial I/O and USB-ID port discovery |
| `app.py` | the window: grouped sidebar, Master Control and one control page per device |
| `keep_running.pyw` | runs `app.py` and restarts it after an unexpected exit |
| `simulators.py` | fake devices |
| `feed.py` | writes `logs/feed/*.csv` and `*.json` while connected; the local telemetry interface |
| `monitor.py` | shows the MH-100 pages inside the window |
| `start_webapp.ps1` | runs the same web app without the controller window |

MH-100 pages: the Lab Controller is the one place to monitor, record, review and export. Sidebar entries
outside **Control** start the web app, show it with Microsoft Edge inside the window and end both when the
window closes; no separate browser is needed. Before starting it, the controller checks that the built pages
are newer than `frontend/` and rebuilds them if not (`logs/monitor/build.log`); if that fails, a note above the
pages says they may be out of date. The web app never opens a serial port; it reads the feeds, records runs from
them (source **Lab Controller**) and exports them from the Experimental Portal. Port numbers are found from each
device's USB id and can be changed on its page.

The lab record: every run, note, spectrum, image and analysis is kept in `lab_data/` at the repository root. It
is also the web app's own default, and only one app may have it open at a time (two would record the same
runs and LabSpec files twice), so `start_webapp.ps1` refuses to start while the controller is open. `--sim`
records into `logs/monitor-data-sim/` instead, so simulated runs never enter the lab record. Older folders can
be added to it with `python -m mh100_app.merge_data` (from `backend/`): nothing is overwritten, clashing ids get
new ones, and `lab_data/MERGE_REPORT.json` lists every decision.

Stage Purge (stage humidity): its own USB board and COM port. It reads the block surface temperature beside
the capillary, the cover air T/RH and the measured dry-air flow, and switches only the normally closed purge valve.
The TE controller keeps its own sensor, setpoint and loop.
- Modes: Off, Manual low purge, and Auto. Auto stays locked until it is commissioned on the page after the bench
  test passes (`docs/stage_humidity/`). After any restart the valve is closed, the mode is Off and Auto must be
  chosen again.
- The board keeps running its mode if the controller or the USB link goes away. **STOP ALL** leaves the purge as it
  is, because a cold stage must stay dry; **CLOSE PURGE VALVE** on its page closes it.
- "Stage dry" is shown only when every probe reads fresh and no fault stands. Stale or failed probes are faults;
  so is a valve commanded open with no airflow measured.
- Its feed adds the board's own acquisition time, and `logs/feed/purge_events.jsonl` keeps every command, valve
  change, first confirmed flow and fault, with board and host times. Every feed now carries `host_qpc_s` (the
  shared Windows performance counter) and `read_seq` (see `feed.py`).
- Until the board is first plugged in, choose its COM port by hand and fill in `USB_KEY` in `stage_purge.py`.

Running a driver file directly prints one read-only snapshot.

- Connecting only reads. Actions that change temperature or move fluid ask for confirmation.
- Closing the app does **not** stop the pump, the temperature output or the stage purge.
- The red buttons are software stops, not a safety interlock.
- The USB serial numbers in each driver's `USB_KEY` are specific to this bench.

Command sources: [TC-36-25 RS232 manual](https://tetech.com/files/temperature_controller/TC-36-25_RS232_manual.pdf),
[PHD ULTRA user's guide](https://www.harvardapparatus.com/media/manuals/Product%20Manuals/PHD%20ULTRA%20Manual-70-3xxx_5419-002REV1.0.pdf),
[Bronkhorst 9.17.023](https://products.bronkhorst.com/media/523ddtij/917023-manual-operation-instructions-digital-instruments.pdf).
