# MH-100 stage purge controller: wiring and I/O map

**Status: DRAFT. Parts not bought; nothing here has been wired, powered or tested.** Each row marked VERIFY must be
checked against the datasheet of the exact part bought before it is connected. Update this file to the parts actually
used, and record who checked it and when (see [Sign-off](#sign-off)).

Firmware: `firmware/stage_purge/stage_purge.ino`. Lab Controller driver: `Controller/stage_purge.py`.

## Architecture

```
Windows PC (Lab Controller) ── existing TE serial ── TE Technology TC-36-25 ── thermistor + Peltier (unchanged)
          │
          └── USB serial, its own COM port ── Arduino UNO R4 Minima
                                                ├─ SPI D10–D13 ── MAX31865 ── PT100 (3-wire) on the block beside the capillary
                                                ├─ I²C SDA/SCL ── SHT45 cover air T/RH, inside the cover near the outlet
                                                ├─ A0 ─────────── Omron purge flow sensor, analog output
                                                └─ D7 ─────────── MOSFET valve driver IN ── normally closed 12 V valve
                         separate fused 12 V DC supply ── driver V+ / valve, return to driver
```

The TE controller keeps its own sensor, setpoint and control loop. The purge controller only switches the valve.
It never commands the TE controller, the chiller, the pumps or process CO₂.

## Pin map (UNO R4 Minima)

| Pin | Signal | Connected to | Notes |
|---|---|---|---|
| D13 | SPI SCK | MAX31865 CLK | |
| D12 | SPI CIPO | MAX31865 SDO | |
| D11 | SPI COPI | MAX31865 SDI | |
| D10 | CS, block surface RTD | MAX31865 #1 CS | Required probe (s1). |
| D9 | CS, surface 2 RTD | MAX31865 #2 CS | Optional. `surfaces_fitted` ≥ 2. Used as the sample-location probe in the bench test. |
| D8 | CS, surface 3 RTD | MAX31865 #3 CS | Optional. `surfaces_fitted` = 3. |
| A4 / SDA | I²C data | SHT45 SDA | Cover probe at 0x44. Use a 3.3 V/5 V-safe breakout (with level shifting or 5 V tolerance). VERIFY |
| A5 / SCL | I²C clock | SHT45 SCL | |
| A0 | Flow, 0–5 V | Omron sensor Vout | VERIFY the output range (D6F analog types: 1.0 V at zero flow, 5.0 V full scale) and whether the output is linear. |
| D7 | Valve command | MOSFET driver IN | Fit a **10 kΩ pull-down** from IN to GND, so the valve stays closed while the board resets and its pins float. |
| 5V / GND | Sensor supply | MAX31865 and SHT45 breakouts VIN/GND | |
| GND | Common return | Driver GND, flow sensor GND, 12 V supply return | One common ground. Keep the valve current out of the sensor returns. |
| USB-C | Power and data | Lab PC | The board runs from USB. 12 V does not feed VIN in this design. |

The optional **room T/RH probe** gives the room dew point that ends the warm-up purge automatically. The Minima has one
I²C bus and the cover SHT45 uses 0x44, so the room probe must be an SHT4x variant at **0x45**, or the two must go
behind an I²C multiplexer (which needs a firmware change). Without a room probe, the operator confirms the end of
the warm-up purge (Stage Purge page → *End warm-up purge*).

## Power

| Item | Proposal | VERIFY before wiring |
|---|---|---|
| Valve supply | Separate 12 V DC supply, inline fuse sized to the valve (e.g. 1 A slow for a ≤ 5 W coil) | Supply rating ≥ 1.5 × coil current; fuse rating; polarity. |
| Valve | 12 V DC **normally closed** 2/2 solenoid, ≤ 5 W | Rated for the regulated dry-air pressure at the valve inlet. Port size and fitting. NC confirmed with the coil unpowered. |
| Driver | Logic-level N-MOSFET module with flyback diode | Gate threshold fully on at 5 V; drain current ≥ 3 × coil current; a flyback diode across the coil. |
| Flow sensor | Omron purge flow sensor (D6F series, analog) | Supply range: some D6F analog models need 10.8–26.4 V, not 5 V. If so, power it from the 12 V supply and share its ground with the Arduino. Check the full-scale flow against the planned purge flow. |
| RTD | PT100 class A thin-film, 3-wire, on an Adafruit MAX31865 board with a 430 Ω reference | Board jumpers set for 3-wire. For a PT1000 board, change `RTD_NOMINAL`/`RTD_REFERENCE` in the sketch to 1000/4300. |

Never power the valve from the Arduino's 5 V pin.

## Pneumatics

Regulated dry-air line → filter → needle-valve restrictor (sets the low purge flow) → NC solenoid → flow sensor →
lid-side diffuser → cover → open vent opposite the diffuser. The airflow is directed away from the capillary and the
viewing area.

Process CO₂, the water feed and the chiller coolant are separate circuits. **First test: unpressurized dummy run,
with process CO₂ isolated.**

## Probe locations

Record where each probe actually sits, and update it on the Lab Controller's Stage Purge page. The locations are
saved with every reading and run.

| Probe | Location | Fitted | Offset check |
|---|---|---|---|
| s1 block surface temperature | On the block surface, beside the capillary, clamped with thermal paste | | Ice point: ____ °C on ____ |
| s2 surface (optional) | Sample location, independent of the TE loop's thermistor | | |
| s3 surface (optional) | | | |
| Cover air T/RH (SHT45) | Inside the cover, near the outlet, out of the direct jet | | |
| Room T/RH (optional) | Room air, away from the dry-air outlet | | |
| Purge flow | In the dry-air line after the solenoid | | Zero reading with the valve closed: ____ V |

## Behaviour on faults, power loss and restart (design: to be confirmed on the bench)

| Event | Valve | Mode afterwards | Shown as |
|---|---|---|---|
| Power loss | Closes: NC valve, coil unpowered | Mode OFF on power return | `restart` event, RESTARTED fault until acknowledged |
| Board reset or watchdog (loop stalled > 4 s) | Closes: pin floats and the pull-down holds IN low | OFF; Auto stays disarmed until the restart is acknowledged and Auto is chosen again | RESTARTED fault |
| USB unplugged / Lab Controller closed | Unchanged: the board keeps running its current mode | Unchanged | `host_lost` after `host_timeout_s`, cleared at the next command |
| Probe stale or failed | Manual: as commanded. Auto: purge held open | Unchanged | Fault per probe; "dry" not shown |
| Valve commanded, no flow measured | As commanded | Unchanged | NO_FLOW fault after `t_confirm_s` |
| Flow measured with the valve closed | Closed | Unchanged | FLOW_WHEN_CLOSED fault (leak or a stuck valve) |
| Settings memory empty or corrupt | Closed | OFF, Auto not commissioned | CONFIG_DEFAULTS fault |

A dead valve coil cannot be seen directly: this driver has no current sense. It shows up as a NO_FLOW fault.

## Sign-off

The bench steps and acceptance criteria are in `BENCH_PROCEDURE.md`.

| Check | Who | Date |
|---|---|---|
| Parts and ratings verified against datasheets | | |
| Wiring checked against this map, before power | | |
| Valve closed with the board unpowered and during a reset | | |
| Probe offsets recorded | | |
| Bench steps 1–4 passed (`BENCH_PROCEDURE.md`), report signed | | |
| Auto commissioned on the board (firmware version: ___) | | |
