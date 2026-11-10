# Engineering Review (deliverable F) — Phase 1–2 status and gap report

**Phase 2 is not marked complete; Phase 3 preliminary CAD started in parallel at the user's request.** Items below must close first.

| Requirement | Status |
|---|---|
| Calculation package, SI, unit and gauge handling, tests | **Met** (80 tests pass, 1 skip) |
| Reproduce README numbers independently | **Met**; README's 0.72 mW sensible heat not reproduced (0.07–0.37 mW) |
| Reproduce Chen benchmark (main text + ESI) | **Met** within stated tolerances (Re, residence, ΔH, D, M_H, Le lower bound, C_m, eq. 10 extremes); Le upper bound 207 not reproduced |
| Equilibrium model, cited, with experimental validation | **Met**: P2F Klauda–Sandler vs Böttger (bias +0.17 K, max 0.21 K) and Chen (RMSE 0.18 K) |
| CSMGem benchmark | **Not met**: licensed software unavailable |
| Subcooling operating points 30–80 bar × 1–5 K | **Met** (55 points; 8 below 0 °C) |
| Optical clearance model (WD, cone, barrel envelope) | **Preliminary**: WD conflict, nose profile, margin, camera FOV open |
| Window and cooled-length adequacy | **Partly**: quantified vs subcooling and growth; depends on camera FOV and stage envelope |
| Plugging / blockage | **Partly**: Chen's constriction onset (~4 min at 1 K) and geometric ΔP multipliers; no kinetic or recovery model |
| Mass transfer, two-phase ΔP, holdup, flow regime | **Open** (Bretherton and a rough homogeneous estimate with placeholder σ) |
| Humidity/condensation (§8.13) | **Open** |
| Tubing comparison (§3.2) | **Open** |
| Mechanical (Lamé, thermal expansion) | Elastic estimate only, two OD scenarios; not a pressure rating |
| Safety, seals, connectors | **Not started**; no pressure-system approval implied |
| Phase 4 refinement | **Started**: stage-vs-fluid offset, contact strategy, cooling-load budget, clearances, replacement, mechanical, dead volume (`phase4_refinement.md`); thermal inputs are assumed, measurements needed |
| CAD (Phase 3) | **Preliminary assembly built** (34 parts, two OD scenarios, STEP/STL, views, 24 tests): no interference, objective cone and 31 mm envelope clear; see `cad_model.md`. Provisional: groove, fittings, supports, seals, fasteners, wiring, tolerances |

## Items I could not find or confirm (to resolve before Phase 2 is closed)
1. **Finished OD of TSU100375**: the official datasheet does not unambiguously state whether 363 µm includes the 15 µm coating. Needs Molex clarification (scenario A 363 µm finished / 333 µm silica vs B 393 µm finished).
2. **Objective working distance conflict**: Evident-China 4.35–5.09 mm vs Edmund/Evident-EU 3.76–4.50 mm; and the WD-vs-cover curve (only endpoints known). Original Evident dimension drawing and nose profile.
3. **CSMGem** or an equivalent licensed benchmark.
4. **Camera model/sensor and relay magnification** (recorded FOV and µm/pixel).
5. **Water–methane interfacial tension** at 30–80 bar, 5 °C (σ = 0.07 N/m is a placeholder).
6. **Teflon AF grade and conductivity; cited k for fused silica**.
7. **Seal/ferrule/connector pressure ratings** for the coated capillary (none published in the datasheet).
8. **Chen Le upper bound**: needs D at subcooled temperature; low priority.
9. **Cooling-stage thermal contact and purge heat leak** (needs measurement or detailed model); Chen's IR map is the benchmark method.

## New findings from Phase 3 (CAD)
10. 200 mm capillary vs 120 mm base: 40 mm overhang each end (fittings on brackets); strain relief and thermal expansion unanalysed.
11. 30 mm opening gives only 27.6 mm vignetting-free scan at NA 0.65 (1.4 mm frame); 32.4 mm opening needed for 30 mm.
12. With the conservative WD 3.76 mm the lid top is 1.06 mm below the front-lens plane (frame thinned 1.6 -> 1.4 mm to keep the 1.0 mm placeholder margin); the true WD and safe margin are unknown.
13. Total glass in the path 1.0 mm (cover + enclosure window) vs 1.2 mm collar range, capillary wall not counted.

## New findings from Phase 4
14. Dry groove contact gives a fluid-to-rail offset comparable to the 1-2 K subcooling target (0.8-9 K over assumed ranges; 2.2 K at the design point); a conductive filler cuts it to about 0.3 K. A contact strategy is mandatory and conflicts with "no glue" unless a removable pad or paste is used.
15. Cooling load is leak-dominated (0.3-3 W assumed); hydrate heat is under 1 % of it.
16. Stack height budget above the cover is 2.76 mm (WD 3.76 - 1.0 margin - cover top 0.69) with only 0.06 mm to spare; a 3 mm frame, 2 mm lid gap or 3 mm lid breaks the objective clearance.
17. Closed end-wall slots trapped the capillary (fixed with open-top notches; the seal is open).
18. Fitting bores wider than the capillary add 0.18-0.20 uL per mm of open length (45-51 % of the cooled volume per mm).
19. Supplier bend radius and strength unknown; keep one fitting floating (axial constraint).

## New findings from Phase 4b (decisions applied; see decisions_log.md and thermal_phase4b.md)
20. Purge flow barely changes the stage load (0.344 W sealed vs 0.344 W at 0.2 sL/min); forced h is about 35x below natural h. Purge matters for humidity: a sealed enclosure without purge sits at the 11 C room dew point.
21. The frame top (0.5 mm gas gap to the lid) and frame edges dominate the load (0.25 of 0.34 W); the 6 mm ArmaFlex covers only the non-optical stack (0.067 W). Thermally isolating the frame cuts the load to about 0.16 W.
22. Dry contact plus hydrate heat gives a fluid offset above 1 K subcooling in 66 % of Monte Carlo draws and above 2 K in 27 %; contact conductance must be measured.
23. Seal leak rate sets the humidity margin: a leak of 0.05 sL/min needs more than the 0.2 sL/min design purge for a -5 C rail.
24. Molex product page: title says OD 375 um, table says 363 um; net weight 0.198 (unit unstated) fits scenario A (0.20-0.21 g/m) better than B (0.24-0.25 g/m) if per metre. Weak evidence; finished OD stays unconfirmed.

## New findings from Phase 4c (PEEK isolation) and the imaging architecture
25. Stainless fasteners through the PEEK spacers carry 0.41 W at 17 K, four times the PEEK (0.10 W): thermal bridges dominate; plastic screws cut the total isolation conduction from 0.72 W to 0.32 W.
26. The gas gap under the stack footprint (air, 5 mm) carries 0.14 W; filling it with ArmaFlex is worse than air.
27. The earlier 0.34 W budget omitted the support-structure path; with isolation paths the load is 0.70 W (PEEK screws) to 1.10 W (stainless screws).
28. A 5 mm spacer cannot isolate the optical frame (stack budget 0.06 mm spare); lifting the frame a small gap conducts 3-30 times the spacers.
29. The rail top drops about 3.9 um on a 20 K cool-down (about 3 times the 1.3 um depth of focus): refocus after cool-down.
30. Transmitted illumination from below is blocked by the cooled stack. With the real stepped nose (25 mm face) an oblique wide-field view needs 71-73 deg from vertical; the exact converging-cone openings are 19.5 mm (frame) and 46 mm (lid): not practical.
31. The camera, relay optics, illumination and acquisition interfaces of the existing microscope are unknown: no camera is specified; bright-field plus Raman simultaneity is unverified.
33. One PEEK support system is the only solid link between the cooled stack and any warm structure; the modelled paths sum to 0.67 W at 17 K with PEEK screws (1.07 W with stainless); the cover should stay on the cooled assembly (a warm cover 3 mm above the capillary still gives a 1.6 K offset).
34. The real objective nose (Ø25 face at the front plane) means an oblique wide-field view needs 71-73 degrees and a 46 mm lid opening: not practical; wide-field must be time-multiplexed or taken from another port.
35. The objective is corrected for 700-1300 nm; visible imaging and a 532 nm Raman laser are outside that range (UNVERIFIED, laser unknown). Working distance varies 3.76-5.09 mm between sources; with the conservative 3.76 mm only 0.06 mm of stack budget is spare.
32. OpenCV 5.0.0.93 (opencv-python-headless) is installed in `.venv-cad` and pinned; the video-I/O round-trip test passes. The analysis core runs on numpy/scipy and does not need it.
