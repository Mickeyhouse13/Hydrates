# KIMBLE Assembly V2 — Engineering Report

**Status:** PLANNING_ONLY · NONPRESSURIZED (KIMBLE glass): thermal, optical and assembly validation only · fabrication_approved = **false** · methane_pressure_qualified = **false**

V2 keeps the Rev B architecture (water-cooled TEC hot side, removable cold block, independent sleeves, top-limited spring clamp, dry-N₂ lid) and changes only what the design review and the LCPLN50XIR objective require. Inputs: KIMBLE OD 1.9–2.2 mm and ID 1.5–1.8 mm (DWK K1, **unverified**), 2.2 mm sleeve bore, Rev B 1.4 × 12 mm slot.

Drawings: [cross-section](drawings/v2_1_cross_section.png) · [heat transfer](drawings/v2_2_heat_transfer.png) · [optical clearance](drawings/v2_3_optical_clearance.png)

## 1. V2 changes

| Area | Rev B | V2 | Why |
|---|---|---|---|
| Cold block + keeper metal | copper C110 | aluminium 6061-T6 (k 167 vs 390 W/mK) | owner decision; lighter, easier to machine; gradient still negligible |
| Height setting | 2.0 pocket + 0.4 stainless shim | 1.6 pocket sized to the heat sink, **no shim** | water block seats the stack directly; pocket printed to the measured block + TEC |
| Keeper viewing opening | 1.4 × 12 slot | **no slot**: split keeper, two pads either side of the 12 mm observation zone | 1.4 slot limits NA to 0.39; 50× needs 0.65 |
| Groove lip (obs. zone) | square | 0.2 × 45° chamfer, Y −8…+4 | groove edge would clip the NA 0.65 cone |
| Window support | 1.2 printed ledge, 1.5 above keeper | 0.3 metal ledge, 0.5 above keeper (window 1.0 mm lower) | Rev B puts the 50× front 1.21 mm below the window top |
| Window heater | optional | required (~15 mW at 2 °C) | unheated window 9.6 °C < room dew point 11.1 °C |
| Temperature sensing | MP-2444 #1 (+X) | + MP-2444 #2 (−X, mirror) + dummy-capillary calibration | redundancy, lateral gradient, ΔT block→fluid |
| Groove grease | filled | to capillary centreline only (~90 µL / 40 mm) | thermal contact on lower half; grease kept out of view |
| Sleeves | 2.2 bore | optional close-fit inserts sized from measured OD | removes up to 0.15 mm radial play |
| Block alignment | free | Ø2.2 dummy rod through both sleeves during clamping | free block: 6.8 % side-contact risk |
| Springs | unmatched | matched ±5 % set, feeler-checked corner gaps | unmatched range 29.7–40.8 N per spring |

## 2. Residence time (corrected KIMBLE ID, 10 µL/min)

| Region | ID 1.5 mm | ID 1.8 mm |
|---|---|---|
| 40 mm cold block | 424 s (70.69 µL) | 611 s (101.79 µL) |
| 12 mm observation length | 127 s (21.21 µL) | 183 s (30.54 µL) |

The earlier 100 µm TSU figures (1.89 s / 0.57 s) do not apply to the KIMBLE prototype. Mean velocity 0.066–0.094 mm/s.

## 3. Optical clearance

Primary: **Olympus LCPLN50XIR**, 50×, NA 0.65, OFN22, WD 3.76–4.50 mm through glass, collar 0–1.2 mm. WD **3.76 mm used conservatively** pending verification of the objective marking and collar setting. Secondary (literature only): MPlanN 10×, NA 0.25, WD 10.6 mm.

| Objective | Case | Unvignetted NA | Limited by | Free distance to window (mm) | Glass in path | FOV |
|---|---|---|---|---|---|---|
| LCPLN50XIR V2 | OD 1.9, centre | 0.665 | groove_lip | 0.687 | 1.2 | 0.44 |
| LCPLN50XIR V2 | OD 1.9, inner_top | 0.855 | groove_lip_chamfer_top | 1.25 | 1.2 | 0.44 |
| LCPLN50XIR V2 | OD 2.2, centre | 0.704 | groove_lip | 0.875 | 1.2 | 0.44 |
| LCPLN50XIR V2 | OD 2.2, inner_top | 0.882 | window_ledge_aperture | 1.55 | 1.2 | 0.44 |
| MPLN10X V2 | OD 1.9, centre | 0.665 | groove_lip | 6.705 | 1.2 | 2.2 |
| MPLN10X V2 | OD 1.9, inner_top | 0.855 | groove_lip_chamfer_top | 7.268 | 1.2 | 2.2 |
| MPLN10X V2 | OD 2.2, centre | 0.704 | groove_lip | 6.893 | 1.2 | 2.2 |
| MPLN10X V2 | OD 2.2, inner_top | 0.882 | window_ledge_aperture | 7.568 | 1.2 | 2.2 |
| LCPLN50XIR **Rev B** | OD 1.9, centre | 0.389 | keeper_aperture_bottom | -1.213 | 1.2 | 0.44 |
| LCPLN50XIR **Rev B** | OD 1.9, inner_top | 0.61 | keeper_aperture_bottom | -0.65 | 1.2 | 0.44 |
| LCPLN50XIR **Rev B** | OD 2.2, centre | 0.421 | keeper_aperture_bottom | -1.025 | 1.2 | 0.44 |
| LCPLN50XIR **Rev B** | OD 2.2, inner_top | 0.722 | window_ledge_aperture | -0.35 | 1.2 | 0.44 |

- V2 passes all LCPLN50XIR cases: NA ≥ 0.665, free distance ≥ 0.687 mm (≥ 0.5 required). Margin is small (0.19 mm worst case): set window height by the hard column stop, not gasket compression, and verify with a focus test.
- Glass in path = 1.0 window + 0.2 wall = **1.2 mm, at the collar limit**. A thicker wall or window exceeds the correction range; a 0.5 mm window is the fallback.
- Objective must descend 22.69 mm below the lid top; barrel Ø must be ≤ 19.0 mm in the low well. **Nose/barrel diameter not assumed — measure.** Lid snout not generated until then.
- **532 nm Raman:** UNVERIFIED: NIR-optimised (IR) objective; 532 nm transmission, coating reflectance and autofluorescence are not established by the IR specifications. Verify independently.
- Model: Air-path cone with focus inside the capillary (conservative: refraction at the cylindrical wall and water only narrows the cone in air). Cylindrical-lens aberration of the capillary not modelled.

## 4. Keeper retention and contact stress

- OD 1.9: lift to solid keeper 0.71 mm (Rev B slot-edge lift 1.018 mm).
- OD 2.2: lift to solid keeper 0.41 mm (Rev B slot-edge lift 0.661 mm).
- Pocket-matched stack (no shim; block + TEC measured, pocket printed ±0.10): min floor 0.241 mm, min top 0.21 mm, P(contact) = 0.0.
- Blind print (nothing measured): min floor 0.066, min top 0.066 mm. TEC swap to a standard −01 without reprinting: min floor -0.008 mm, P(floor contact) = 0.000125 → with no shim, a TEC change needs a pocket reprint.
- Split keeper: the pads stop lift at |ΔY| 6–15 mm; over the 12 mm observation zone the glass is free and fully visible.
- Allowable forced displacement (20 mm fixed-guided span, 7 MPa): **7.2 µm**, force 0.344 N. Hertz at that force on an R0.2 edge over 1 mm: p_max 108 MPa (surface tension est. 21.5 MPa).
- **Verdict:** Keeper is a travel stop, never a clamp: any forced contact above ~7 um bends the glass past 7 MPa and the edge contact stress at that force is already high. Retention relies on clearance (feeler check >= 0.1 mm at assembly), edges broken R0.2, and no preload path through the glass.

## 5. Lateral alignment and close-fit inserts

- Free block (±0.2 lateral ASM): P(side contact) = 6.8 %, min side clearance -0.099 mm.
- Dummy-rod jig (±0.05): P = 0.0 %, min 0.052 mm.
- Inserts: Fit inserts only if measured radial play > 0.05 mm. Inserts are bottom-referenced, so they raise the capillary by the insert wall: re-check floor/top clearance (reprint the pocket if needed). Wall 0.14 mm at OD 1.9; none needed at OD 2.2.

## 6. Thermal gradients aluminium block → glass → fluid

Block setpoint 2.0 °C; window held at 14.09 °C (dew point 11.09 °C + 3; heater 14 mW; unheated 9.71 °C).

| OD/ID | Interface | G' (W/m·K) | Heat in (W/m) | T_fluid − T_block (K) |
|---|---|---|---|---|
| 1.9/1.5 | grease_ok_k0.7 | 2.77 | 0.332 | 0.12 |
| 1.9/1.5 | grease_k3.0 | 4.83 | 0.332 | 0.069 |
| 1.9/1.5 | void_air | 0.31 | 0.332 | 1.068 |
| 2.2/1.8 | grease_ok_k0.7 | 3.36 | 0.421 | 0.125 |
| 2.2/1.8 | grease_k3.0 | 5.31 | 0.421 | 0.079 |
| 2.2/1.8 | void_air | 0.43 | 0.421 | 0.98 |

With continuous grease the fluid runs ~0.1 K warm of the block; a void or dry groove raises this to ~1 K, comparable to Wenqi's 1-4 K subcooling. Hence the dummy-capillary calibration before any hydrate run. Aluminium gradient between thermistor tip and groove: 2.2 mK. Block thermal mass 15.9 J/K.

## 7. Thermal equilibration

- ID 1.5: 99 % within 1.16 mm of the block edge; step 99 % in 15.3 s; block edge → observation zone 148 s.
- ID 1.8: 99 % within 0.95 mm of the block edge; step 99 % in 17.5 s; block edge → observation zone 214 s.
- Fluid reaches block temperature within ~1 mm of entering the block and within ~15 s of a step; it spends >2 min in the block before reaching the observation zone.

## 8. Crystal displacement through the observation region (10 µL/min, single-phase nominal)

| Objective | ID | FOV (mm) | u mean / centre (mm/s) | FOV transit centre / mean (s) | 12 mm transit (s) | Growth front across FOV (s) | Max Q to hold a free crystal 30 s (µL/min) |
|---|---|---|---|---|---|---|---|
| LCPLN50XIR | 1.5 | 0.44 | 0.0943 / 0.1886 | 2.3 / 4.7 | 127 | 2.8–142 | 0.78 |
| LCPLN50XIR | 1.8 | 0.44 | 0.0655 / 0.131 | 3.4 / 6.7 | 183 | 2.8–142 | 1.12 |
| MPLN10X | 1.5 | 2.2 | 0.0943 / 0.1886 | 11.7 / 23.3 | 127 | 14.1–710 | 3.89 |
| MPLN10X | 1.8 | 2.2 | 0.0655 / 0.131 | 16.8 / 33.6 | 183 | 14.1–710 | 5.6 |

Wall-attached crystals stay put; free crystals leave the 50× field in 2–7 s at 10 µL/min. For 50× kinetics use stop-flow, ≤ 0.8 µL/min, or stage tracking; the 10× field (2.2 mm) tolerates ~4–5 µL/min. Propagation rates from Wenqi's notes (3.1–156.3 µm/s) must be verified against the paper. Gas–liquid flow changes these velocities.

## 9. Peltier clamp

- Nominal 35.05 N per spring, 140.2 N total (87.1 kPa on the TEC); margin to solid 4.49 mm; stop: rigid M3 hex standoff columns (geometry sets preload).
- Unmatched springs (k ±10 %, free length ±0.3, column ±0.1 ASM): 29.7–40.8 N (ratio 1.37). Matched ±5 %: 33.3–36.8 N.
- Measure each spring force at the installed length (8.99 mm) on a scale; fit a set within +/-5 %. Verify 4 corner gaps between bar and pad with feeler gauges after assembly (equal within 0.05 mm).
- Open: TEC mounting pressure target still to be confirmed against the Marlow installation guide.

## 10. Dummy-capillary calibration procedure

1. Dummy capillary: same KIMBLE lot as the experiment, water-filled, with a 0.25 mm sheathed T-type thermocouple (or bare-bead 0.08 mm) sealed in at the observation-zone centre (Y = -2.0). Thermocouple calibrated at 0 C (stirred ice bath) and one other point against a reference thermometer.
2. Assemble exactly as for experiments: same grease, fill to the centreline, same keeper, lid closed, purge on and enclosure dew point at least 5 C below the lowest setpoint.
3. Setpoints (T_block from MP-2444 #1): 20, 15, 10, 5, 2, 0, -2, -5 C, then back up. Hold until both thermistors and the thermocouple drift < 0.02 K/min; log 5 min.
4. Repeat at 0 and 10 uL/min water flow, and with the window heater on/off.
5. Record dT = T_capillary - T_block and T2 - T1 (lateral). Fit dT(T_block, Q). Accept if fit residual < 0.1 K and up/down hysteresis < 0.1 K.
6. Optical cross-check without the thermocouple: ice melting in the water-filled capillary at a 0.1 K/min ramp; the observed melt onset must agree with the corrected T_capillary within 0.2 K.
7. Use the fitted dT to convert setpoint to fluid temperature for every subcooling value reported.
8. Repeat after any re-greasing, capillary change, TEC change or pocket reprint.

## 11. Changed-part CAD

- `cold_block_v2`: volume 6018.91 mm³, valid = True — step/cold_block_v2.step, stl/cold_block_v2.stl
- `keeper_v2`: volume 199.97 mm³, valid = True — step/keeper_v2.step, stl/keeper_v2.stl
- `window_carrier_v2`: volume 183.04 mm³, valid = True — step/window_carrier_v2.step, stl/window_carrier_v2.stl
- `platform_v2`: volume 133336.83 mm³, valid = True — step/platform_v2.step, stl/platform_v2.stl
- Only parts changed by V2 are exported (cold block and keeper in aluminium 6061-T6; split keeper; platform pocket 1.6 mm, no shim). Lid snout geometry is NOT generated: its bore depends on the LCPLN50XIR nose/barrel diameter, which must be measured. All other parts = Rev B files.

## 12. Gates and required evidence

- **Pressure:** BLOCKED: capillary rating, fittings, containment, relief, pressure measurement and institutional approval all outstanding (see pressure_qualification_gate.py). Wenqi's 30-80.9 bar is far outside this configuration.
- **Reserved interfaces:** Future pressure-rated tubing, fittings, gas-liquid mixer and pressure transducer are envelope reservations only; no part of V2 is a pressure boundary.
- Required before fabrication approval:
  - Measured KIMBLE OD/ID (micrometer, 5 positions, 3 capillaries)
  - LCPLN50XIR model marking, collar setting and nose/barrel diameter
  - LCPLN50XIR 532 nm transmission / suitability for Raman, verified independently
  - Dry-fit feeler checks: floor, top and side clearances >= 0.1 mm
  - Dummy-capillary calibration dT(T_block, Q) per the procedure
  - Water block + TEC thickness measured before the platform is printed (pocket depth set to suit, no shim)
  - Aluminium keeper taps: M2 thread engagement >= 2.5 d or helical inserts
  - Spring set matched within +/-5 % and TEC pressure target confirmed against Marlow guidance

Nothing in this report approves fabrication, methane use or pressurized operation.
