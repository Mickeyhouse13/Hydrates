# MH-100 Path A: Independent first-pass 40×40 TEC / narrow rail geometry

**Status: CONCEPT ONLY — not a full MH-100 CAD integration, not fit-tested on the microscope, not dimensioned for machining, not a load-bearing/pressure-rated assembly.** Independently created on 2026-11-17 for engineering review against the GitHub `review/tubing-humidity-reconcile` branch at commit `f571422`.

## Proposed mechanical solution

Replace the old standalone 60 × 12 × 4 mm copper capillary rail with a **single machined, monolithic copper T-rail**: the original rail profile and groove sit atop a **60 × 50 × 3 mm lower spreader**. The 40 × 40 × 3.81 mm Tark CP14-127-06-L1-W4.5 module touches the *entire* underside of the spreader; its hot face meets a preliminary 60 × 50 × 6 mm metal hot plate.

The nominal upper rail top and capillary axis are unchanged. The added 3 mm spreader thickness shifts the TEC, hot plate, supports and microscope mounting stack downward by 3 mm relative to the capillary. That shift needs optical-stage fit verification and a revised base/height drawing.

Four **candidate M2** clearance holes are in the lateral 60 × 50 spreader flange at (x,y) = (±27.0, ±22.5) mm. These are **location concepts only**, *not* selected tensile fasteners/spring washers or validated TEC preload. Do not bolt the hot/cold plates together until vendor assembly pressure, flatness, preload distribution, thermal-bridge heat leak, structural stress, and coolant-line routing are evaluated.

### CAD artifacts

- `01_copper_T_spreader.step` / `.stl`: copper part model (STL only for a **nonfunctional printed shape mockup**)
- `02_Tark_TEC_ENVELOPE_ONLY.step` / `.stl`: conceptual 40 × 40 × 3.81 mm module envelope
- `03_hot_plate_ENVELOPE_ONLY.step` / `.stl`: hot-plate *solid block only*, no coolant channels
- `04_capillary_ENVELOPE_NOT_FOR_PRINT.step`: real 100 µm-ID glass capillary envelope
- `MH100_PathA_exploratory_assembly.step`: independent 4-body assembly, no cable/coolant, not a repo drop-in
- `mh100_pathA_coldspreader.py`: editable CadQuery source
- `geometry_check.json`: nominal geometry clearance check

### Checked facts about this concept

- Nominal 4-body solids have valid boundary representations and zero *positive-volume* intersections in the independent geometry (surface contact is intentional).
- The four candidate fastener through-holes are clear of the central 40 × 40 TEC footprint.
- The nominal edge ligament beyond a hypothetical 4 mm OD washer is **only 0.5 mm** on the narrow side; that is too little to release without proper mechanical design. The real washer size, hole tolerances and clamping load remain TBD.
- Existing 3 PT100 pocket positions can be retained in the raised rail geometry; cable routing still requires actual 3D assembly inspection.
- Bare 50 mm cold spreader fits nominally inside the current 62 mm internal enclosure width with 6 mm clearance each side; this uses up ALL 6 mm/side of the currently planned lateral insulation and leaves no manufacturing/service margin. **Either modify the enclosure/insulation or use Path A initially as an unsealed bench stage**.
- Using a simplified axial conduction model with 0.84 W uniform load over the 50 mm cooled rail, k(Cu) = 390 W/(m K), and exposed cooled ends 5 mm beyond the module, gives about **0.011 K** per end from the overhang alone. Through-plane Cu drop across 3 mm over 40 × 40 contact is about **0.004 K**. These are only isolated resistance terms, **not a verified ≤0.05 K axial-uniformity prediction**.
- Four 2 mm-diameter stainless screws spanning 8 mm and 20 K have an estimated conductive bypass ≈0.47 W (titanium ≈0.21 W), BEFORE washer and contact conduction. This can be significant relative to ≈0.84 W cold load; a low-thermal-bridge fastening strategy is required.

### Before this can become a real CAD design

1. Verify the actual microscope stage mounting footprint and focus-height envelope; check 3 mm stack shift against true 10× and 50× objective and window clearance.
2. Decide Path A **T1 (direct closed sandwich)** versus T2 (kinematic removable cartridge). This concept is explicitly T1; mixing it with T2's independent spring-loaded cold plate would overconstrain the assembly.
3. Re-select enclosure/insulation width and cooling hot plate shape; add real coolant channels/ports and hose strain relief. Existing `heat_block=(60,30,6)` is 10 mm narrower than the **actual 40 mm TEC**, so it cannot support its full hot face as drawn.
4. Obtain the module-specific recommended clamp pressure / maximum bending and mount instructions. Develop compliant load distribution and strength verification for the 4 candidate bolt sites.
5. Model fastener head/washer, controls thermistor, three RTDs, cable routing, the cooling connector locations at x ≈ -26/-16, and their 3D keep-outs. The negative-Y cable and positive-Y coolant paths require fully coupled assembly checks.
6. Run structural FEA for 3–6 mm spreader thickness, contact pressure distribution, deflection and temperature-field FEA including fastener conduction; no user operating conditions or hardware should be frozen from isolated calculations.
7. Compare resulting time-response and axial-rail temperature against existing `src/mh100/design/axial_thermal.py` and test physically with a real copper rail/TEC at safe nonpressurized conditions.
8. No methane-pressure operation from this conceptual design.

This model is intentionally limited to the **interposer/TEC core**. It does **not** replace the full repo CAD and is NOT a fabrication-release STEP.
