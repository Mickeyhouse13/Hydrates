# MH-100 Rev A — Phase 4b Thermal Sensitivity (dry contact, 6 mm ArmaFlex, purged enclosure)

**PRELIMINARY. Boundary inputs are assumed where flagged** (shell k 0.2 W/m·K, wall 2 mm, emissivity 0.9, leak rates, glass k, cold-surface temperatures). Correlations are textbook (Churchill–Chu, laminar flat plate); their use at 1–60 mm length scales is a limitation. Not modelled: purge-inlet jet impingement, gas stratification, adsorbed moisture and permeation through seals, TEC performance. Reproduce: `PYTHONPATH=src python -m mh100.validation.phase4b_report` (outputs in `outputs/calculations/thermal_*.csv`, `enclosure_dewpoint.csv`, plots in `outputs/plots/`). Tests: `tests/test_enclosure_thermal.py` (12).

## 1. Purge flow: natural vs purge-driven convection (rail 5 °C)
- Natural h on the 1.6 mm frame edge ≈ 24 W/m²K (conduction-limited at that scale). Purge-driven h at 0.2 sL/min (gas speed 1.7 mm/s through the enclosure section) ≈ 0.66 W/m²K, about 35× smaller. The mixed value is natural-dominated at every flow from 0 to 0.2 sL/min.
- Cold load: **0.344 W sealed → 0.344 W at 0.2 sL/min**. The purge adds only 6–10 mW of sensible load into the gas node. **Purge flow barely changes the stage load**; it matters for humidity.
- Breakdown at 0.2 sL/min: frame top (0.5 mm gas gap to the lid) 0.152 W, frame sides 0.100 W, insulated stack 0.067 W, cover/window 0.025 W.

## 2. Insulation thickness (ArmaFlex, k 0.036)
Load vs thickness on the non-optical stack (bare frame): 0 mm 0.428 W, 1.5 mm 0.391, 3 mm 0.369, **6 mm 0.344**, 10 mm 0.327, 20 mm 0.308 W. Going from 0 to 6 mm saves 0.084 W; going beyond 6 mm saves only 0.017 W per extra 4 mm. **What remains is the optical frame, which cannot take insulation** (only 0.45 mm of stack budget is spare). Design lever: a thermally isolated frame (PEEK or spacers so the frame sits at 25 % of the rail's cold exposure) cuts the total from 0.344 W to **0.158 W** at 6 mm.

## 3. Enclosure leakage and condensation
- Room air 22 °C, 50 % RH has a dew point of 11.1 °C. **A sealed enclosure without purge (or with a leak and no purge) sits at that dew point: any surface below 11 °C condenses or frosts.** Purge is mandatory.
- At 0.2 sL/min the enclosure dew point (well mixed, leak 0.002 sL/min) is −40 °C; 0.01 sL/min of purge already gives −12 °C. A leak of 0.01 sL/min gives −25 °C at 0.2 sL/min; **a leak of 0.05 sL/min gives only −10 °C, which fails for a −5 °C rail.**
- Minimum purge for a dew point 5 K below the coldest exposed surface: leak 0.002 → 0.009 sL/min (rail −5 °C); leak 0.01 → 0.042; **leak 0.05 → 0.208 sL/min (more than the design flow)**. Maintenance flows of 0.01–0.05 sL/min are adequate only if the seal leak is ≲0.002–0.01 sL/min. Seal quality, not purge flow, sets the margin.
- Shell/lid conductivity 0.05–1.0 W/m·K changes the load by only 0.319–0.352 W.

## 4. Cold-block temperature
Load rises about 21 mW per K of rail cooling: 0.28 W at +8 °C, 0.45 W at 0 °C, 0.62 W at −8 °C. Dew margin at 0.2 sL/min stays 32–48 K. Hydrate heat (3.9 mW) is under 1.5 % of the load throughout. TEC requirement (not a selection): Qc comfortably above ≈0.6–1.0 W at a hot-cold difference of ~30–35 K (the earlier 0.3–3 W range narrowed once h came from correlations).

## 5. Dry-contact uncertainty (Monte Carlo, scenario A, 20,000 draws)
Heat gain through the optical stack is **38 mW/m**, not the earlier assumed-h estimate of 146 mW/m (gas gaps to the lid window and the outside surface control it). Fluid-minus-rail offset:

| subcooling | gain only P5 / P50 / P95 | exceeds subcooling | + hydrate heat (3.89 mW, upper bound) P5 / P50 / P95 | exceeds subcooling |
|---|---|---|---|---|
| 1 K | 0.12 / 0.41 / 1.31 K | 11 % | 0.40 / 1.31 / 4.17 K | **66 %** |
| 2 K | 0.13 / 0.43 / 1.42 K | 1 % | 0.41 / 1.32 / 4.32 K | **27 %** |
| 5 K | 0.16 / 0.51 / 1.63 K | 0 % | 0.43 / 1.41 / 4.49 K | 3 % |

At 1–2 K subcooling, a dry contact combined with the hydrate's own heat can erase the driving force at the contact location in a large fraction of the assumed contact space. With no conductive filler, the design must be verified by measuring contact (e.g. stage vs a thermocouple or fluid-temperature surrogate) before low-subcooling experiments. Dry-contact conductance remains the controlling unmeasured quantity.

## 6. Mechanical note (informational)
At the 100 kpsi (689 MPa) proof stress the elastic bend radius would be 17.6 mm (scenario A) or 19.2 mm (B); at R = 50 mm the surface stress is 35–38 % of proof. Proof testing is a tensile strength screen, not an allowable for bending, fatigue or internal pressure. Minimum bend radius and pressure-rated connector remain unresolved.

## 7. New design levers found
Thermally isolate the optical frame (halves the load); enlarge the frame–lid gap only within the stack budget (0.06 mm spare); seal quality (leak ≲0.002–0.01 sL/min); measure contact conductance; keep the rail at or above −5 °C unless dew margin and ice are managed.
