# Stage purge controller firmware (Arduino UNO R4 Minima)

**Compiles for the UNO R4 Minima; not yet run on hardware.** CI builds the whole sketch for the board on every pull
request (job *firmware/stage_purge (full sketch, UNO R4 Minima build)*; about 31 % of flash and 32 % of RAM), and tests
the decision logic on a PC (below). Whether the sensors, valve and watchdog behave as intended can only be checked on
the bench.

| File | Role |
|---|---|
| `stage_purge.ino` | I/O: probes, flow sensor, valve pin, settings memory, watchdog, USB line protocol |
| `purge_logic.h/.cpp` | decisions: modes, Auto phases, faults, dew/frost margins. No hardware calls |
| `test/make_vectors.py` | builds `test_vectors.json`/`.h` from the reference model `Controller/purge_logic.py` |
| `test/vector_runner.cpp` | replays the vectors through the C++ logic on a PC |
| `test/test_purge_logic.py` | psychrometrics against published values, and the vectors through the Python model |

Wiring, ratings to verify, and the fault/power-loss/restart table: `docs/stage_humidity/WIRING_IO_MAP.md`.
The Lab Controller side: `Controller/stage_purge.py` (driver and protocol) and the **Stage Purge** page.

## Build and flash

1. Arduino IDE 2: install the board package **Arduino UNO R4 Boards**, and the library **Adafruit MAX31865**
   (it installs Adafruit BusIO).
2. In `stage_purge.ino`, set `BOARD_TAG`, and check `RTD_NOMINAL`/`RTD_REFERENCE` (PT100: 100/430; PT1000:
   1000/4300) and the pin constants against the wiring actually built.
3. Select board *Arduino UNO R4 Minima* and its port, then upload. On first start the settings memory is empty: the
   board reports CONFIG_DEFAULTS and RESTARTED until acknowledged on the Stage Purge page.
4. Copy the board's Device instance path (Device Manager → Ports) into `USB_KEY` in `Controller/stage_purge.py`.

## Tests

```powershell
python -m pytest firmware/stage_purge/test -q
```

The C++ port needs a C++ compiler (CI runs it on every pull request; job *firmware/stage_purge*):

```powershell
g++ -std=c++17 -Wall -Wextra -o vector_runner ../purge_logic.cpp vector_runner.cpp; ./vector_runner
```

The whole sketch is compiled with `arduino-cli` for `arduino:renesas_uno:minima` with the Adafruit MAX31865 library
(CI job *firmware/stage_purge (full sketch, UNO R4 Minima build)*). Compiling proves it builds, not that it works.

Change the logic in both `Controller/purge_logic.py` and `purge_logic.cpp`, add or adjust a scenario in
`test/make_vectors.py`, run it to regenerate the vectors, then run both tests.
