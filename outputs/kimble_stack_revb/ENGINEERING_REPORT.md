# KIMBLE Rev B stack: engineering report

Date: 2026-11-20. Branch: `work/custom-linkam-interface-reconciliation`. Builds on commit `3be2c13`; the Rev A cold cap is retained as a superseded record.

**Status: PLANNING_ONLY.** This configuration is not fabrication-approved and not methane-pressure-qualified. The KIMBLE glass configuration is NONPRESSURIZED.

> **Superseded in part by Assembly V2 (2026-11-23):** see [../kimble_stack_v2/ENGINEERING_REPORT_V2.md](../kimble_stack_v2/ENGINEERING_REPORT_V2.md). With the LCPLN50XIR (NA 0.65, WD 3.76 mm conservative), Rev B fails: the 1.4 mm slot limits NA to 0.39 and the objective front would sit 1.21 mm below the window top. V2 changes the keeper aperture (3.0 mm), groove lip, window height and sensing; everything else in this report stands. KIMBLE residence times at 10 µL/min: 424–611 s (40 mm), 127–183 s (12 mm).

None of the values below is a physical measurement (EM). Every number comes from manufacturer or vendor data (MP/VP), existing digital files (ED), user reports (UR), calculations (CALC) or assumptions (ASM). Section 4 lists each assumption.

## 1. Completed work

| Item | Deliverable |
|---|---|
| 1. SI-001 inserts | `platform_v5_si001_PRINT.step/.stl` adds 4 x M3 heat-set holes (dia 4.0 x 7.0) on the rail centrelines at X -20.625/38.625, Y -19/15. The pattern is 59.25 x 34.0 mm, centred on the cold zone. The minimum edge distance is 7.4 mm, there is 8.5 mm of solid below each hole, and the flange sits underneath. `platform_insert_reinforcement_modifier.stl` is a slicer modifier volume: set it to 100 % infill and 6 walls. |
| 2. Spring clamp | Two 6061 clamp bars on four PEEK pads. Four springs (k 5 N/mm, L0 16 mm) bear against washers on rigid M3 M-F hex standoff columns, 30 mm long. Preload is set by geometry, not screw torque: 35.1 N per screw, 140 N total. The spring stays 4.5 mm above solid height. |
| 3. Independent capillary support | The capillary is held only by the tested sleeve bores, with its bottom at z 26.9. It floats in a top-open, grease-filled copper groove (2.6 mm wide) with 0.49 mm nominal floor clearance and 0.41 mm minimum clearance to the keeper. A 2.0 mm V5 floor pocket plus a selectable stainless shim under the water block (0.1 mm steps, nominal 0.4) sets the groove height. TEC thickness is therefore absorbed by the shim, not by the glass. In the CAD, the capillary has zero interference with every part except its sleeve seats. |
| 4. Thermal integration | Stack, bottom to top: water block, grease, TR060-6.5-40-01LS, grease, copper cold block (with MP-2444 bore), keeper. TE Technology controller limits are in section 3.2. |
| 5. Purged lid | `lid_PRINT` (PETG/ASA). It seals on the rails, the V5 end bridge and the block-top strip through a stepped 3 mm foam gasket compressed to 2 mm; the compression is set by the standoffs. Other features: an observation well (narrow section between the bars, wide section above), a dia 12.7 x 1.0 fused-silica window on a 1.2 mm ledge, a window-heater ring seat, a 4 mm N2 inlet, and a vent port leading to a dew-point transmitter. The lid comes off without unloading the TEC. |
| 6. Imaging / Raman | The keeper has a chamfered viewing slot (1.4 x 12 mm). Optical checks are in section 3.3. |
| 7. Documentation | STEP and STL for every part, the assembly STEP, `assembly_render.png`, `assembly_drawing.png` (sections A-A and B-B, stack table, BOM), `bom.csv`, `revb_report.json`, and tests in `tests/test_kimble_stack_revb.py` (16 tests). |
| 8. Analyses | Tolerance stack (Monte Carlo, 20,000 samples), thermal model, window anti-fog, optical clearance, purge/dew point, insert loads, and mesh checks on the printed parts. |

## 2. Assembly and shim procedure (mandatory)

1. Install the heat-set inserts using the slicer modifier region. Seat each insert flush, then check its perpendicularity.
2. Dry-fit the following without grease: the sleeves, the water block with no shim, the TEC and the cold block.
3. Measure the cold-block groove floor relative to the sleeve-bore bottom with a depth or height gauge (±0.02 mm). Choose the shim that gives 0.30-0.50 mm floor clearance.
4. Apply grease, then fit the shim, block, TEC, cold block, MP-2444, the capillary through the sleeves, and the keeper. Check that the capillary rotates freely by hand. If it doesn't, stop and re-shim.
5. Fit the pads, bars, springs, washers and columns. Torque the columns to the stop; preload follows from geometry.
6. Fit the lid. Purge at 0.5 slpm until the vent dew point is at least 5 °C below the planned setpoint, then start cooling.

Re-check the capillary for free rotation after any TEC or water-block replacement. A -01LS to -01 swap stays clear (section 3.1), but a different water block needs a new measurement.

## 3. Results

### 3.1 Tolerance stack (glass contact and stress)

The ranges assumed are: floor pocket print ±0.10, block thickness ±0.20 (no tolerance published), TIM ±0.02 per bond line, sleeve-bore print ±0.10, and capillary OD 1.9-2.2.

| Case | Min floor clearance (mm) | Min top clearance (mm) | P(contact) | Spring N/screw |
|---|---|---|---|---|
| Blind (nominal shim, no measurement) | 0.066 | 0.055 | 0 | 33.3-36.7 |
| Shimmed (procedure above) | 0.276 | 0.230 | 0 | 34.4-35.7 |
| TEC swap -01LS to -01 without re-shim | 0.055 | 0.198 | 0 | 34.4-37.0 |

- The glass bending stress is 0 in every case: there is no contact. Rev A loaded the glass at 60-140 MPa.
- The water-filled capillary sags 0.0008 mm between the sleeves.

### 3.2 Thermal model

The water is at 15 °C, the room at 22 °C, and the hot-side resistance 0.06 K/W (ASM). The ideal TEC parameters come from datasheet maxima: S 0.0526 V/K, R 1.82 Ω, K 0.505 W/K.

| Setpoint °C | Mode | Load W | I A | V V | P W |
|---|---|---|---|---|---|
| -30 | cool | 2.02 | 2.38 | 6.74 | 16.0 |
| -20 | cool | 1.64 | 1.66 | 4.89 | 8.1 |
| 0 | cool | 0.87 | 0.62 | 1.91 | 1.2 |
| 4 | cool | 0.71 | 0.45 | 1.39 | 0.6 |
| 25 | heat | 0.12 | 0.32 | 1.11 | 0.4 |
| 40 | heat | 0.73 | 0.77 | 2.72 | 2.1 |
| 50 | heat | 1.13 | 1.04 | 3.73 | 3.9 |

- The model's minimum is -49 °C at 5.5 A with 15 °C water, and -45 °C with 22 °C water.
- These are ideal-model limits. Plan on -30 °C until measured.
- Controller settings: bipolar PID (no ON/OFF), current limit 5.5 A, voltage limit 15 V, MP-2444 curve configured.
- Heating limit: 40 °C with PLA parts near the cap, or 50 °C if the lid and V5 are printed in PETG or ASA.
- Sensor-to-sample offset: the MP-2444 bore (dia 2.5 x 18.1 mm, entering from the +X face at Y -2.0, z 27.46) ends 0.6 mm of copper from the groove wall. Its tip is 1.9 mm from the capillary axis, directly beside the viewed sample. The sample is coupled through a 0.3-0.5 mm grease gap. Confirm that the MP-2444 probe is at least 18.1 mm long and that its diameter is at most 2.5 mm (UR). Calibrate with an ice-melt reference and a known hydrate dissociation point.

### 3.3 Optics

- **Focus and working distance:** the focus is at the capillary centre (z 27.9). With the window top at 34.2, the objective needs a working distance of at least 6.5 mm, including the 0.31 mm focal shift from the window.
- **Objective envelope:** the nose must be at most 19 mm in diameter over its last 2 mm, and at most 37 mm above that.
- **Aperture:** the 1.4 mm slot passes NA 0.40 unvignetted across the capillary. That is about 0.65 of the Raman collection of an NA 0.5 objective. The 9 mm ledge aperture passes NA 0.74.
- **Slot trade (all widths still retain the capillary):**

  | Slot width (mm) | Unvignetted NA |
  |---|---|
  | 1.2 | 0.35 |
  | 1.4 | 0.40 |
  | 1.6 | 0.45 |
  | 1.8 | 0.49 |

- **Recommendation:** widen the slot to 1.6-1.8 mm once the objective is selected (O-010).
- **Not modelled:** refraction by the cylindrical capillary wall. A Raman test on a reference liquid is required.

### 3.4 Window anti-fog

- At a -20 °C cold block, the window reaches 7.4 °C in the conservative case and 19.7 °C with the ledge conducting. The room dew point is 11.1 °C, so the window can fog without heating.
- The window heater ring is specified at 0.25-0.5 W; the conservative requirement is 0.02 W.

### 3.5 Humidity (purge)

Purge is dry N2 at 5 ppmv. The leak paths are the foam gasket, the 0.25 mm side slits along the block, and the sealed notches.

| Purge (slpm) | Overpressure (Pa) | Enclosure dew point (°C) |
|---|---|---|
| 0.1 | 1.8 | -30 |
| 0.2 | 3.6 | -37 |
| 0.5 | 9.0 | -46.5 |
| 1.0 | 17.9 | -54 |

- At 0.5 slpm, the purge-down to a -40 °C dew point takes about 73 s.
- Operating rule: the enclosure dew point must be at or below the setpoint minus 5 °C.

### 3.6 Inserts and printable parts

- **Insert load:** 45 N per insert (spring plus gasket share). The ASM pull-out is about 400 N, a margin of about 8.9. The clamp bars deflect 0.005 mm.
- **Platform mesh:** the platform STL is watertight.
- **Lid mesh:** the lid STL is watertight, with a minimum wall of 1.2 mm (3 x 0.4 mm perimeters).
- **Build volume:** both printed parts fit the PLACEHOLDER 256 mm build volume. A real printer profile and a slicer preview are still required.

## 4. Measured vs assumed

| Value | Class | Needed to close |
|---|---|---|
| V5 geometry, sleeve bore dia 2.2 at +17.0 mm | ED + UR (fit-tested) | F-012 EM record |
| Water block 40 x 80 x 12, nozzle OD 9.5, nozzle spacing ~27.5 | VP / UR photo | T-006: block thickness, nozzle spacing and protrusion |
| TEC 3.91 ± 0.03, Imax 6.5 A, Vmax 15.8 V, ΔTmax 76 °C | MP | Confirm the received suffix is -01LS |
| KIMBLE OD 1.9-2.2, ID ≥ 1.5 | MP (K1 interpretation, unverified) | Receiving inspection (`docs/revb/kimble_receiving_inspection.md`) |
| Insert hole 4.0 x 7.0, pull-out ~400 N | ASM | Vendor datasheet plus a pull test on a printed coupon |
| Preload 140 N total | ASM | Compare with the Marlow TEC Installation Guide (not in the repo) |
| Spring k 5 N/mm, L0 16, solid 4.5 | ASM | Select a catalogue part, then recompute |
| MP-2444 diameter 2.5 mm | ASM | TE Technology datasheet |
| Controller model, current/voltage, polarity reversal, thermistor curve | UR (model unknown) | Read the controller nameplate and configuration before energising |
| Grease k 3 W/mK, ε copper 0.3, h_N2 4 W/m²K, hot-side 0.06 K/W | ASM | Thermal test (cool-down curve) |
| Objective WD, NA, nose envelope | open (O-010) | Objective selection plus a collision check |
| Purge 5 ppmv N2, gasket effective gap 20 µm | ASM | Dew-point transmitter reading at the vent |

## 5. Unresolved risks

1. **Changes to the tested V5:** the inserts and floor pocket alter a fit-tested part. A coupon print and fit check are required before printing the full platform.
2. **Printed-part creep:** constant 140 N preload goes through printed rails. PLA creep is likely; PETG or ASA plus springs reduce, but do not eliminate, the risk.
3. **Optics:** the 1.4 mm slot limits NA to 0.40 and costs Raman signal. Wall refraction and the objective envelope are unverified.
4. **Window fogging:** the window can fog without the heater. The heater supply and control are not yet designed.
5. **Purge leak paths:** the gasket leak and the block side-slit paths are estimates.
6. **Unknown controller:** a wrong current or voltage limit, or a wrong thermistor curve, can damage the TEC or overshoot the setpoint.
7. **Pressure:** the KIMBLE glass, the printed platform and the inserts are not a pressure boundary. Methane hydrate work requires a separately qualified pressure-rated cartridge on SI-001.
8. **Thermal model:** the model is idealised, so the low-temperature limit is optimistic.

## 6. Remaining validation

1. Coupon print with the inserts: pull-out and torque-out tests, plus a fit check of the floor pocket with the real block.
2. Measurements to close T-006, F-012, C-007, M-010…M-013 and O-010/O-011.
3. Dry-stack measurement and shim selection; confirm the capillary rotates freely.
4. Pre-energising checklist for the controller: model, limits, polarity reversal and thermistor curve.
5. Thermal tests: cool-down to -20/-30 °C at 0.5 slpm purge, then heating to 40 °C. Log current, voltage, the MP-2444 reading and the vent dew point.
6. Calibrate the sample temperature against the sensor (ice melt and a reference hydrate).
7. Optical tests: brightfield and Raman through the window and slot with the selected objective; compare NA and signal against an open-sample reference.
8. Condensation test: hold at the minimum setpoint for 2 h and inspect the window and the cold block.
9. A separate pressure-rated cartridge design and qualification on SI-001 before any methane work.
