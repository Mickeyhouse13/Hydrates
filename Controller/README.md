# Lab Controller

Python standard library only, Windows. Protocol details are in [PROTOCOLS.md](PROTOCOLS.md).

```powershell
python app.py          # real hardware
python app.py --sim    # simulated devices
python -m unittest -v  # tests, no hardware touched
```

| File | Role |
|---|---|
| `temp_controller.py` | TE Technology TC-36-25 driver |
| `syringe_pump.py` | Harvard PHD ULTRA driver |
| `flow_meter.py` | Bronkhorst ML120 driver |
| `serialport.py` | serial I/O and USB-ID port discovery |
| `app.py` | GUI: Master Control tab plus one tab per device |
| `simulators.py` | fake devices |
| `feed.py` | writes `logs/feed/*.csv` while connected, for the web app |
| `monitor.py` | Lab Monitor tab: the whole web dashboard inside the controller window |
| `start_webapp.ps1` | runs the same web app without the controller window |

Lab Monitor: build `frontend/` once (`npm run build`), then open the **Lab Monitor** tab. It starts the web app,
shows it with Microsoft Edge and ends both when the controller closes. To use a browser instead, run
`.\start_webapp.ps1` and open http://127.0.0.1:8100 (`-Sim` reads the simulated feeds).

Running a driver file directly prints one read-only snapshot.

- Connecting only reads. Actions that change temperature or move fluid ask for confirmation.
- Closing the app does **not** stop the pump or the temperature output.
- The red buttons are software stops, not a safety interlock.
- The USB serial numbers in each driver's `USB_KEY` are specific to this bench.

Command sources: [TC-36-25 RS232 manual](https://tetech.com/files/temperature_controller/TC-36-25_RS232_manual.pdf),
[PHD ULTRA user's guide](https://www.harvardapparatus.com/media/manuals/Product%20Manuals/PHD%20ULTRA%20Manual-70-3xxx_5419-002REV1.0.pdf),
[Bronkhorst 9.17.023](https://products.bronkhorst.com/media/523ddtij/917023-manual-operation-instructions-digital-instruments.pdf).
