# MH-100 Rev A -- Connector / Terminal Hardware Selection (TEC power, rail sensing)

Scope: PW-01 (TEC power), IN-03 (PT100 monitoring) and IN-03b (TC-720 control thermistor) -- the three ports the sensor-architecture decision (`docs/tec_integration_decision.md` §6) unblocked. Pressure-wetted connectors (FL-01…07, IN-01/02) and feedthrough seals are explicitly out of scope; see §3.

## 1. Selected hardware

| Port | Positions | Header (chassis side) | Plug (field-wireable) | Rating | Wire range | Destination |
|---|---|---|---|---|---|---|
| PW-01 | 2 | Phoenix Contact MC 1,5/2-ST-3,5 (1840366) | Phoenix Contact MC 1,5/2-G-3,5 (1844210) | 8 A / 160 V | 28-16 AWG | TC-720 controller output -- series-array drive pair |
| IN-03 | 12 | Phoenix Contact MC 1,5/12-ST-3,5 (1840463) | Phoenix Contact MC 1,5/12-G-3,5 | 8 A / 160 V | 24-16 AWG | DAQ -- 3 x 4-wire PT100, MONITORING (not the control loop) |
| IN-03b | 2 | Phoenix Contact MC 1,5/2-ST-3,5 (1840366) | Phoenix Contact MC 1,5/2-G-3,5 (1844210) | 8 A / 160 V | 28-16 AWG | TC-720 controller control-sensor input -- separate cable from IN-03's DAQ run, despite sharing the IN-03 -Y wall exit |

All three use the same Phoenix Contact MINI COMBICON MC 1,5/..-ST-3,5 / ..-G-3,5 family (screw terminal, 3.5 mm pitch) -- a 2-position variant for PW-01 and IN-03b, a 12-position variant for IN-03's 3 x 4-wire PT100. Ratings cross-checked against multiple independent distributor listings (RS Components, Arrow, LCSC); the lower of two confirmed voltage figures (160 V vs a 320 V IEC variant seen on some listings) is used as the conservative number here.

## 2. Margin check

| Port | Required (worst case) | Rated | Margin |
|---|---|---|---|
| PW-01 | 5.000 A / 6.3 V | 8 A / 160 V | 1.6x / 25.4x |
| IN-03 | 0.001 A / 5.0 V | 8 A / 160 V | 8000.0x / 32.0x |
| IN-03b | 0.001 A / 5.0 V | 8 A / 160 V | 8000.0x / 32.0x |

PW-01's requirement is the series-array full-rating ceiling from `docs/tec_electrical_topology.md` (5.0 A at 6.3 V, not the 0.76 A operating point -- sized to the worst case, not the nominal one). IN-03/IN-03b requirements are nominal signal-level values (RTD excitation and thermistor sense current are both well under 1 mA in practice); 5 V is used as a conservative signal-voltage ceiling, not a measured figure.

Supplied TEC lead gauge: 20 AWG (`docs/tec_selection_curves.md`). PW-01 and IN-03b's 28-16 AWG range and IN-03's 24-16 AWG range both cover it with margin.

## 3. What is explicitly NOT resolved here

- **Mounting the PCB-header half inside the existing PEEK envelopes:** the MC 1,5/..-ST-3,5 header is a through-hole PCB part by design. The standard, low-risk way to use one without a full PCB is a small breakout board (a few mm, well inside the drawn `tec_terminal_block` / `pt100_terminal_block` envelope) carrying just the header pins and screw bosses -- ordinary low-voltage wiring practice, not a qualification question. Its exact outline is NOT drawn here.
- **Feedthrough seal at the enclosure wall these connectors sit behind:** separate task (dry, non-pressure-rated enclosure penetration sealing).
- **Pressure-wetted connectors (FL-01…07, IN-01/02):** untouched by this document -- institutional qualification, tracked in `docs/mh100_engineering_gap_assessment.md` and `docs/rev_a_interface_review.md`.
- **IN-04 (humidity probe), TH-01…03 (coolant), EN-01/02 (purge) connectors/fittings:** out of scope for this document; unaffected by the sensor-architecture decision that gated PW-01/IN-03/IN-03b.

## 4. Verification: all 3 connector selections clear their required current/voltage with margin, and cover the supplied TEC lead gauge.

Not a fabrication release: a real BOM still needs a vendor quote and lead-time check, and the breakout-PCB outline (§3) before this can be ordered.
