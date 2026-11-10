# MH-100 Rev A — Phase 6: T2 architecture proof, TEC and hot-side budgets, transmitted light, cartridge and lid, moisture balance

Decisions applied (owner, 2026-11-10): T2 preferred (PEEK-isolated cooled rail) **subject to the quantitative comparison below**; liquid-cooled hot side; transmitted illumination is a requirement; modular lid with the 10× MPlanN primary and the 50× provisional; removable kinematic cartridge; humidity requirement derived from a moisture balance. Reproduce: `PYTHONPATH=src python -m mh100.validation.phase6_report`; CAD: `python -m mh100.cad.build`. Outputs: `outputs/calculations/{t1_vs_t2_comparison,cold_hot_side_budget,tec_selection_matrix,illumination_options,moisture_requirements}.csv`. Tests: `tests/test_phase6.py`. **Nothing here is fabrication-ready.** ASSUMED inputs are named in each module.

## 1. T1 vs T2 (rail 5 °C unless stated, ΔT 17 K)
| Criterion | T1 (rail on TEC on hot plate) | T2 (rail on PEEK cartridge, TEC thermal only) | Verdict |
|---|---|---|---|
| Cold-side load | 0.39 W (0.46 W at 2 °C) | 0.48 W (0.56 W at 2 °C): carriers add 0.09 W (adjusters 7 mW, 4 mm air gap 23 mW, exposed faces ≤56 mW, an isothermal upper bound) | **T1 better, +22 % for T2** |
| Hot plate → base leak | 0.08 W (hot plate +2 K), 0.16 W (+4 K) | 0 (cold plate floats on springs, warm-to-warm) | T2 better, but a hot-side loss, not cold load |
| Rail-end temperature rise | <0.001 K | **≤0.36 K** (carrier heat enters at the rail ends; fin on the TEC passive conductance) | T1 better; T2 still small beside the ≈2.2 K fluid–rail offset |
| Focus drop on 17 K cool-down | ≈2 µm | **≈7 µm** (PEEK adjuster shortening) = 0.83 DOF at 10× (8.5 µm), ≈5.6 DOF at 50× (1.26 µm) | T1 better; refocus after cool-down needed in both, mandatory at 50× |
| Height set-up repeatability (ASSUMED chains, RSS) | ≈120 µm (TEC thickness and interface tolerance) | ≈10 µm (ball-seat + thread backlash) | **T2 better** |
| Structural | rail carried by the TEC (stiffness unknown, shear-weak) | three PEEK screws, ≈5 N/µm, 0.1 µm under 0.5 N; creep not assessed | T2 better, creep open |
| Parts / assembly | 16 model parts in the stack | 18; spring preload and interface re-seat on every cartridge exchange | T1 simpler |
Stainless adjusters would add **0.36 W** (PEEK screws are essential). **Conclusion:** T2 is not better on cooling load, uniformity or focus drift. It wins on alignment repeatability, decoupling the rail from the TEC thickness chain, and removing the hot-side leak. It is recommended for Rev A *because the optical datum matters more than ~0.1 W*, with these conditions: PEEK (or ceramic) adjusters, ceramic balls, refocus after cool-down, and the creep/tolerance numbers verified. Re-evaluate if the cold-side budget becomes tight.

## 2. Cold-side and hot-side budgets (liquid-cooled hot side)
Design cold load = budget × 1.5 (ASSUMED margin) = **0.84 W** (rail 2 °C, T2). Heat rejection: coolant ΔT 5.4/2.2/1.1/0.5 K at 10/25/50/100 mL/min for Qh 3.8 W (oversized reference); hot-face allowance +5 K over 20 °C coolant needs total R ≤ 1.3 K/W at that Qh (plate-to-coolant 0.25 + interface 0.10 K/W assumed). No pump, chiller, hose, connector or coolant is selected. Wiring gauge and connectors wait for the selected module current (reference 0.5 A, 5.6 V).

## 3. TEC selection matrix (`tec_selection_matrix.csv`) — shortlist only, not a selection
- **Limitation:** manufacturer performance curves were *not* extracted (they are graphics in the PDF datasheets). The matrix uses a linear model fitted to each module's rated Imax/Vmax/Qmax/ΔTmax at the stated Th; it reproduces the rated Qmax within about 5 % (CP040, +5 %) and 1 % (CP049, −0.7 %). Confirm against the manufacturer curves at the real operating point.
- Verified from manufacturer pages: Same Sky CP040-3032 (30×30×3.2, sealed, 4 A, 17.2 V, 40.3 W, ΔTmax 70 K at 27 °C) and CP049-3042-A (30×30×4.2, unsealed, 4.9 A, 9.3 V, 28.6 W, 74 K). Laird ZT4,12,F1,3030,TB and P&N TES1-127030 come from search snippets only and are marked UNVERIFIED.
- Result: all four 30×30 modules are **grossly oversized** for a 0.84 W load at ΔT ≈ 19 K. Each module's back-conduction (K ≈ 0.23–0.38 W/K) consumes almost all pumping: reference two CP040 modules at 20 °C coolant need 2.9 W electrical and reject 3.8 W (COP 0.29); one module 1.5 W / 2.4 W (COP 0.55).
- An area-scaling study (hypothetical module of the CP040 family, `tec_model.area_scaled`) finds the minimum electrical power (≈0.5–0.6 W, Qh ≈ 1.4 W, capacity ≥4× the load) near **0.25–0.125 of the 30×30 area (≈15×15 to 11×11 mm)**. The rail is 12 mm wide, so a row of small modules under the 60 mm rail is the geometry to search for. **Next step:** shortlist 10–15 mm catalogue modules, pull their curves, and rerun. The 60×30 TEC envelope in the CAD is a placeholder.
- Coolant temperature is a lever: 15 °C instead of 25 °C coolant roughly halves Qh for the 30×30 candidates.

## 4. Transmitted illumination (`illumination_options.csv`)
The condenser cone converges on the capillary, so the stack needs openings of 2.1 / 3.9 / 7.0 / 13.7 mm at the rail underside / TEC underside / hot plate underside / base underside for a **0.25-NA** condenser (10× match), 6.9 / 12.9 / 23.1 / 45.4 mm for **0.65** (50× match: impractical), 0.8 / 1.5 / 2.7 / 5.3 mm for a stopped-down 0.10. Condenser type, NA and distance are UNKNOWN.
| Option | Optical access | Fluid–rail offset | Other effects |
|---|---|---|---|
| O0 continuous dry-contact rail | none | 2.19 K | baseline |
| O1 0.30 mm ledge slot, flared below, split TEC | yes (ledge limits NA to 0.54) | **4.37 K** (contact arc 60° → 30°, ASSUMED) | TEC active area −13 %; air across the gap +5 mW; two strips cooled by separate modules |
| O2 sapphire optical insert (2 mm × 1 mm), split TEC | yes (sapphire aberration at 50×) | 2.19 K (+0.003 K) | same TEC split; sapphire–copper joint is a design item (k 32 W/m·K ASSUMED) |
| O3 rail slot only, TEC unchanged | none (light stops at the TEC) | 4.37 K | pays the penalty, gains nothing |
A slot wide enough to pass the cone cannot carry the 0.363 mm capillary, so a bare slot works only as a narrow ledge. **O2 is the thermally and mechanically sound route; O1 doubles the contact offset.** Either needs the TEC split into modules either side of a gap, which fits the small-module finding. **The CAD keeps a continuous rail**: no slot through the TEC or hot-side plate until this architecture is confirmed.

## 5. Cartridge and modular lid (CAD, T2 default, 59 parts, no interference, lift sweep clear)
- Cartridge: rail + two PEEK end carriers (8×14 mm, butted to the rail ends) + three ball-end PEEK adjusters on a **cone / vee / flat** set in the base (90° seats, 1.2 mm deep, vee aimed at the cone). Rail, carriers, adjusters and PT100 sensors lift out with the capillary; the TEC and the spring-loaded liquid cold plate stay. PT100 pockets are open-top slots. Parameters `cart_*`, `spring_d`, `coolant_*`.
- Liquid cold plate (60×30×6 mm envelope, floating on four springs) with two coolant lines and an external manifold envelope replace the strap/sink; `Params(thermal_topology="T1")` still builds the old arrangement for comparison.
- Modular lid: a fixed frame with a standard 40×14 mm port plus a swappable `lid_port_insert_{10x|50x}` carrying the window. **10× primary:** 7.9 mm margin to the front plane, no cone/barrel hits (envelope is a placeholder). **50× provisional:** builds clean, but the 1.06 mm margin (0.06 mm spare) is NOT accepted as validated; focus, WD, cover correction and interference need physical checks. Both are built by `mh100.cad.build` (the 50× outputs are tagged `_50x_provisional`).
- Not designed: groove, ferrules, pressure seals, clamp fasteners, spring rate/preload, adjuster thread and lock, port insert retention and seal. Stale STEP/STL files of removed T1/50× parts (isolation_*, heat_rejection_block, hot_side_strap, external_sink_block, objective_50x_envelope_scenario*) remain in `outputs/cad` from earlier commits and are not part of the current build.

## 6. Lid sealing and humidity (`moisture_requirements.csv`) — the "35 µm" is withdrawn as a requirement
A well-mixed moisture balance with outflow Péclet number Pe = h²Δp/(12 μ D) (independent of path length) replaces the fixed gap limit. For 22 °C, 50 % RH room, 5 ppmv purge gas (ASSUMED), 2 mm path, 0.364 m perimeter, 0.2 sL/min:
- Target −20 °C dew point: max uniform lid gap **308 µm** if the purge leaves through the gap (overpressure ≈4 Pa at 100 µm, Pe ≈ 8) versus **66 µm** in the diffusion-only bound (purge leaves by a separate vent). The earlier 35 µm was a diffusion-only number at other assumptions; the allowable gap depends on the airflow layout, not on a physical constant. −40 °C: 169 µm vs 7 µm; room RH 30 %/80 %: 386/260 µm (outflow) and 117/40 µm (diffusion-only).
- **Layout matters more than gap:** a 31 mm² unplugged notch steals the outflow (dew point −16 °C even with a 100 µm lid gap) while the same flow through the gap gives −60 °C. Design the vent so the outflow passes the largest leak, or plug the notches.
- Purge gas moisture sets a floor: 1000 ppmv cannot reach −20 °C. Purge-down from room air to −20 °C takes ≈100 s (τ = V/Q ≈ 39 s for ≈142 cm³).
- Not included: moisture desorbing from the foam/polymer, permeation through ArmaFlex, pressure fluctuations, convection, time dependence beyond the dilution constant. Gasket compression, material and final seal dimensions stay provisional.

## 7. Open items → `docs/unresolved_dependencies.md`
