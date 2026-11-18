# Engineering Review (deliverable F) — Phase 1–2 status and gap report

**Phase 2 is not marked complete; Phase 3 preliminary CAD started in parallel at the user's request.** Items below must close first.

| Requirement | Status |
|---|---|
| Calculation package, SI, unit and gauge handling, tests | **Met** (re-run 2026-11-15: 337 pass + 7 equilibrium-env skips on Python 3.13 with CadQuery 2.8; the 7 pass with 14 more in a pinned Python 3.12 p2f env, 21/21; see `review_2026-11-15.md`) |
| Reproduce README numbers independently | **Met**; README's 0.72 mW sensible heat not reproduced (0.07–0.37 mW for a 1–5 K pre-cool). Review 2026-11-15: a feed arriving at 22 °C into a 5 °C rail carries 1.24 mW; the 1–5 K basis understates the process term ~3× (no design impact, < 0.3 % of the 0.5–0.93 W cold load) |
| Reproduce Chen benchmark (main text + ESI) | **Met** within stated tolerances (Re, residence, ΔH, D, M_H, Le lower bound, C_m, eq. 10 extremes); Le upper bound 207 not reproduced |
| Equilibrium model, cited, with experimental validation | **Met**: P2F Klauda–Sandler vs Böttger (bias +0.17 K, max 0.21 K) and Chen (RMSE 0.18 K) |
| CSMGem benchmark | **Not met**: licensed software unavailable |
| Subcooling operating points 30–80 bar × 1–5 K | **Met** (55 points; 8 below 0 °C) |
| Optical clearance model (WD, cone, barrel envelope) | **Preliminary**: WD conflict, nose profile, margin, camera FOV open |
| Window and cooled-length adequacy | **Partly**: quantified vs subcooling and growth; depends on camera FOV and stage envelope |
| Plugging / blockage | **Partly**: Chen's constriction onset (~4 min at 1 K) and geometric ΔP multipliers; no kinetic or recovery model |
| Stopped-flow sizing, induction-time sample size, release safety, solubility, gas-side capacitance, detection limits | **Met (model)** 2026-11-16: six modules, `gap_report`; decisions #39–43 raised |
| Mass transfer, two-phase ΔP, holdup, flow regime | **Partly met** 2026-11-15: σ sourced; slug + Bretherton cap ΔP (coefficient corrected), Bretherton slip/holdup functions; mass-transfer coefficient and regime map still open; nothing measured |
| Humidity/condensation (§8.13) | **Met (model)** 2026-11-15: three inventories separated, dew-point margins for the TEC cases, feed frost point, gas-carried water (`humidity_dewpoint.md`); purge/leak sizing already in Phase 4b/6; enclosure dew point not measured |
| Tubing comparison (§3.2) | **Met (model)** 2026-11-15: permeation, Lamé, index, wall resistance, wettability from cited data (`tubing_comparison.md`); Teflon AF tubing excluded, PFA marginal, TSU100375 retained |
| Mechanical (Lamé, thermal expansion) | Elastic estimate only, two OD scenarios; not a pressure rating |
| Safety, seals, connectors | **Not started**; no pressure-system approval implied |
| Phase 4 refinement | **Started**: stage-vs-fluid offset, contact strategy, cooling-load budget, clearances, replacement, mechanical, dead volume (`phase4_refinement.md`); thermal inputs are assumed, measurements needed |
| CAD (Phase 3) | **Preliminary assembly built** (34 parts, two OD scenarios, STEP/STL, views, 24 tests): no interference, objective cone and 31 mm envelope clear; see `cad_model.md`. Provisional: groove, fittings, supports, seals, fasteners, wiring, tolerances |

## Items I could not find or confirm (to resolve before Phase 2 is closed)
1. ~~**Finished OD of TSU100375**~~ **CLOSED 2026-11-15 (Molex: 363 ± 10 µm includes coating; bend radius 42.1 mm).** Original note: the official datasheet does not unambiguously state whether 363 µm includes the 15 µm coating. Needs Molex clarification (scenario A 363 µm finished / 333 µm silica vs B 393 µm finished).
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
25. **[SUPERSEDED 2026-11-10 — wrong node]** Stainless fasteners through the PEEK spacers carry 0.41 W at 17 K, four times the PEEK (0.10 W): thermal bridges dominate; plastic screws cut the total isolation conduction from 0.72 W to 0.32 W. *Correction:* these spacers sat under the HOT block (T1); the paths are hot-side losses (0.08 W at a hot plate 2 K above the base), not cold load. The bridge argument stands only where the rail itself is carried on a support: in the Rev A T2 cartridge a stainless adjuster set would add 0.36 W, a PEEK set 8 mW.
26. **[SUPERSEDED 2026-11-10 — wrong node]** The gas gap under the stack footprint (air, 5 mm) carries 0.14 W; filling it with ArmaFlex is worse than air. *Correction:* hot-side in T1; in the T2 cartridge the relevant gap is the 4 mm carrier-to-base air gap, 27 mW at 17 K.
27. **[SUPERSEDED 2026-11-10 — wrong node]** The earlier 0.34 W budget omitted the support-structure path; with isolation paths the load is 0.70 W (PEEK screws) to 1.10 W (stainless screws). *Correction:* cold-side load at 5 °C rail is 0.39 W for T1 and 0.48 W for the T2 cartridge (0.46 / 0.56 W at 2 °C); the +0.05 W against the Phase 4b figure (0.34 W) was not itemised (PT100 leads contribute 10 mW; the rest of the difference is not attributed).
28. A 5 mm spacer cannot isolate the optical frame (stack budget 0.06 mm spare); lifting the frame a small gap conducts 3-30 times the spacers.
29. The rail top drops about 3.9 um on a 20 K cool-down (about 3 times the 1.3 um depth of focus): refocus after cool-down.
30. Transmitted illumination from below is blocked by the cooled stack. With the real stepped nose (25 mm face) an oblique wide-field view needs 71-73 deg from vertical; the exact converging-cone openings are 19.5 mm (frame) and 46 mm (lid): not practical.
31. The camera, relay optics, illumination and acquisition interfaces of the existing microscope are unknown: no camera is specified; bright-field plus Raman simultaneity is unverified.
33. **[PARTLY SUPERSEDED 2026-11-10]** One PEEK support system is the only solid link between the cooled stack and any warm structure; the modelled paths sum to 0.67 W at 17 K with PEEK screws (1.07 W with stainless); the cover should stay on the cooled assembly (a warm cover 3 mm above the capillary still gives a 1.6 K offset). *Correction:* the 0.67 / 1.07 W sums counted hot-side paths and the TEC leads as cold load (see 25–27). The cover recommendation is unchanged.
34. The real objective nose (Ø25 face at the front plane) means an oblique wide-field view needs 71-73 degrees and a 46 mm lid opening: not practical; wide-field must be time-multiplexed or taken from another port.
35. The objective is corrected for 700-1300 nm; visible imaging and a 532 nm Raman laser are outside that range (UNVERIFIED, laser unknown). Working distance varies 3.76-5.09 mm between sources; with the conservative 3.76 mm only 0.06 mm of stack budget is spare.
32. OpenCV 5.0.0.93 (opencv-python-headless) is installed in `.venv-cad` and pinned; the video-I/O round-trip test passes. The analysis core runs on numpy/scipy and does not need it.

## New findings from Phase 6 (T2 architecture, TEC, transmitted light, moisture balance)
36. **T2 (PEEK cartridge) vs T1 quantified:** T2 adds 0.09 W (+22 %) to the 0.39 W cold load, a rail-end rise up to 0.36 K and ~7 µm of focus drop (0.83 DOF at 10×, 5.6 DOF at 50×), but cuts set-up height scatter from ~120 to ~10 µm (ASSUMED chains). T2 is not better on every criterion.
37. Stainless adjusters would add 0.36 W to the cold node; PEEK adjusters 8 mW: the adjuster material is a first-order design choice.
38. Every 30×30 mm TEC candidate is oversized for a 0.84 W design load at ~19 K: the module spends nearly all pumping on its own back-conduction (COP 0.29–0.55). Area scaling puts the optimum near 11–15 mm modules (electrical ~0.5–0.6 W, Qh ~1.4 W). Selection waits for manufacturer curves.
39. Transmitted light needs stack openings of 2.1 / 3.9 / 7.0 / 13.7 mm (rail / TEC / plate / base) for a 0.25-NA condenser and 45 mm at the base for 0.65 NA; a bare slot wide enough for the cone cannot carry the 0.363 mm capillary. A sapphire insert keeps the 2.2 K contact offset; an edge-contact slot doubles it to 4.4 K.
41. **The 2.2 K fluid–rail offset is an artefact of an assumed uniform 50 µm gas film** (the 55 µm groove side clearance reused under the capillary). A wedge model of a capillary lying on the groove bottom gives 0.33–0.70 K (1.05 K if floating), Monte Carlo 0.34 ± 0.08 K; the wall resistance dominates. Both are unmeasured models; the offset has no pressure dependence and depends on the enclosure h_amb (0.26–0.77 K for 5–30 W/m²K) and on the flow rate through the thermal-entrance length (3.2 K at 25 mm for 100 µL/min).
42. Setting the rail to the target fluid temperature under-delivers subcooling by 0.36 K (wedge) to 2.2 K (Phase 4 model). With the fluid kept ≥ 0 °C, 5 K subcooling needs ≥ 43 bar. Expanded subcooling uncertainty (k = 2) is ±0.5 to ±0.63 K, dominated by the equilibrium model, the pressure reading and the controller: 1 K is not resolved, 3–5 K are.
43. The Phase 6 "0.36 K rail gradient" was an end rise above a passive-conductance sink, not a gradient. With active extraction the end-to-centre rise is 0.03 K (full-length module) to 0.18 K (one 15 mm module); the variation across the visible 27 mm is 0.007–0.094 K. Marginal only for 1 K work.
44. Rated-parameter TEC model error against the Tark figure is +8 % (ΔT 0) to −2 % (60 K); against the Same Sky ratings it is +16–25 % at Qmax. Single 15×15 modules need 0.2–0.75 W electrical for the design cases versus 0.5–2.2 W for the 40×40 module. Manufacturer curves for the Same Sky parts have not been digitised.
45. Every penetration in the CAD is unsealed (83 mm²). Tight seals overpressurise without a restrictor vent; a vent holding 5–50 Pa needs C_vent 4.6×10⁻⁸–6.9×10⁻⁷ m³/s/Pa and gives −31 to −64 °C dew points. A 300 µm lid gap collapses the overpressure to 0.15 Pa.
46. The LabSpec 6 observations (532/633/785 nm options, `x50_Nir` selected, Synapse BiDD) and the TE Technology software values are recorded as software observations only; the x50_Nir range (700–1300 nm) contains 785 nm and its 1016.8 nm Stokes line but not 532 nm or 633 nm excitation.
40. The 35 µm lid-gap figure was a diffusion-only number under particular assumptions; a moisture balance gives 308 µm (outflow through the gap) to 66 µm (diffusion-only) at −20 °C / 0.2 sL/min, and shows the vent layout (an unplugged 31 mm² notch) matters more than the gap.

## New findings from the TEC curve milestone
47. The manufacturer curves of CP50141 and CP35147 reproduce their rated Q_max, ΔT_max and V_max at 27 and 50 °C; the CP20151 curves reach Q = 0 at 70/77 K against a table value of 66/72 K and give Q_max(50 °C) 4.20 W against 4.0 W (unreconciled).
48. The curves are drawn at 5 currents (20–100 % of I_max) and Th = 27, 50 °C only; the design cases need 0.05–0.35 × I_max per module and a 15–26 °C hot side, so most operating points are extrapolated (spread ≤ 0.12 W). A constant-α/R/K model does not describe these curves (residuals up to 0.4 W).
49. The rated-point screening of Phase 7 was within about 10 % of the curve-based currents and powers; the ranking conclusions stand, the final numbers do not.
50. The design load at the coldest case (30 bar, 1 K, rail −0.1 °C) is 0.93 W, not 0.84 W; the 1.5× margin covers every assumed-input variant except stainless adjusters (1.09×).
51. One or two 15×15 mm modules give 0.057–0.117 K variation across the visible length on the 12×4 mm rail; three or four give 0.024 / 0.007 K. A thicker rail helps (∝ 1/(k A)).
52. Control sensitivity is 0.02–0.08 K per mA of module current: temperature stability to 10 mK needs about 0.1–0.3 mA current resolution and noise; coolant temperature moves the module power by 0.3–0.5 W per 5 K.
53. **Assembly compression of 1 MPa (225 N per module) is incompatible with the Phase 6 spring envelope and with a gravity-seated kinematic cartridge**: the compression load path (and its thermal-bridge and focus-datum consequences) must be designed before the T2 repeatability benefit can be claimed.

