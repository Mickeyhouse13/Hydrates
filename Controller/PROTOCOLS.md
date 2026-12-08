# Lab hardware serial protocols

Probed 2026-12-08 on this PC with read-only queries. All ports 8N1. COM numbers can change; match on USB ID.

| Port | Device | USB ID / serial | Baud |
|---|---|---|---|
| COM3 | Harvard Apparatus PHD ULTRA syringe pump, fw 3.0.2 | `VID_1FE9&PID_1103` / D401073 | any (USB CDC; use 115200) |
| COM4 | Bronkhorst mini CORI-FLOW `ML120V00-AAD-CC-0-S`, s/n M18212985A | FTDI `0403:6001` / AH06UIQK | 38400 |
| COM5 | TE Technology temperature controller (TC-36-25 family packet format) | FTDI `0403:6001` / A7Z6BBEC | 115200 |

## Syringe pump (COM3)

ASCII. Send `cmd\r`, reply is `\n...\r\n:` where the trailing `:` is the idle prompt.
Send a bare `\r` on connect to flush partial input.

| Query | Reply seen |
|---|---|
| `version` | firmware, address 0, serial |
| `diameter` | `14.5670 mm` |
| `svolume` | `10 ml` |
| `irate` | `0.25 ml/min` |
| `ivolume` | `0 ul` |
| `ttime` / `tvolume` | `00:02:00` / `Target volume not set` |
| `force` | `100%` |
| `status` | `4166666666 0 0 i..TI.` = rate (fL/s), time (ms), volume (fL), flags |

Write/run commands: not tested. Take them from the PHD ULTRA manual.

## Flow meter (COM4)

Bronkhorst ProPar ASCII: `:LL NN CC data\r\n` (hex text), node `80`, command `04` = read.

| Value | Request | Decoding / reading |
|---|---|---|
| measure | `:06800401210120` | int16, 32000 = 100 %, above 41942 is negative |
| setpoint | `:06800401210121` | int16, 0 |
| fmeasure | `:06800421412140` | float32, -0.059 g/h |
| capacity | `:068004014D014D` | float32, 5.0 |
| unit | `:078004017F017F07` | string, `g/h` |
| fluid | `:07800401710171` `0A` | string, `H2O` |
| model | `:0780047162716200` | string |
| serial | `:0780047163716300` | string |

## Temperature controller (COM5)

Query `*AA CC DDDDDDDD SS\r` (no spaces), reply `*DDDDDDDD SS ^`.
`SS` = sum of the ASCII bytes of the body mod 256. Data is signed 32-bit hex.
Only address `00` answered. Example: `*00010000000041\r` -> `*ffffff32c9^`.

| CC | Meaning (inferred) | Raw read |
|---|---|---|
| `01` | control sensor temperature | -206 (-2.06 °C) |
| `02` | output power, ±511 = ±100 % | 511 |
| `03`, `50` | setpoint | -700 (-7.00 °C) |
| `05` | alarm bits | 0x20 (sensor 2 open) |
| `06` | sensor 2 temperature | -6069 (nothing connected) |

The TC-36-25 RS232 manual (Rev. K) matches these codes and the ×100 scaling, and the
unit reports °C. Write codes are in `temp_controller.py`.

## Write tests (2026-12-08)

Each current value was written back and accepted: temperature setpoint (-7.00 °C), pump
infuse rate (0.25 ml/min), flow setpoint (0). No value was changed, so the effect of a new
value, pump run/stop, output on/off, totalizer and control-mode commands remain untested
on the hardware.

`backend/mh100_app/adapters/te_rs485_protocol.py` has the same framing but assumes
9600 baud and ×10 scaling, neither of which matches this unit.
