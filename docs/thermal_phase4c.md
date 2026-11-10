# MH-100 Rev A — Phase 4c: Thermal Isolation of the Cooled Assembly (PEEK spacers)

> **CORRECTION (2026-11-10) — sections 1–4 below are SUPERSEDED historical calculations, kept unedited for the record.**
> In the CAD as built then (T1: rail → TEC → heat block → PEEK spacers → base) the spacers, their screws, the gas gap and the radiation under the stack join the **hot** block to the base. They are **hot-side losses, not cold-node load**; the tables below counted them as cold load. They apply only to an arrangement in which the *rail* is carried on PEEK from a warm structure in parallel with the TEC (the old "T2" accounting, `cooling_budget.breakdown(topology="T2")`).
> Corrected cold-side loads at 5 °C rail, purge 0.2 sL/min: **T1 0.39 W** (independent of fastener material; was 0.70–1.10 W), **T2 cartridge (Rev A preferred, Phase 6) 0.48 W**. The hot-side leak of T1 is 0.08 W at a hot plate 2 K above the base. Current numbers: `docs/phase6_architecture.md`, `outputs/calculations/t1_vs_t2_comparison.csv`. The focus-drift statement in section 3 (3.9 µm) described spacer shortening in the wrong place: T1 gives about 2 µm (hot side near ambient), the T2 cartridge about 7 µm.

**PRELIMINARY. All conductivities, moduli, CTEs, emissivities and wire sizes are ASSUMED** except the user baselines (PEEK k 0.29 W/m·K, four 5×5×5 mm spacers, ΔT 17 K). Reproduce: `python -m mh100.validation.phase4c_report`. Code: `calculations/isolation_supports.py`, `cooling_budget.py`, CAD `cooling_block.py`. Tests: `tests/test_isolation.py` (10) and CAD tests.

**Interpretation to confirm:** the spacers separate the cooled assembly (cold rail + TEC + heat-rejection block) from the structural base. The optical retaining frame is a different lever (section 5).

## 1. Parallel conduction paths at ΔT = 17 K (4 × 5×5×5 mm PEEK) — SUPERSEDED (hot-side paths in T1; see correction above)
| Path | G [mW/K] | Q [W] | share |
|---|---|---|---|
| PEEK spacers (k 0.29) | 5.8 | **0.099** (the user's illustrative 0.10 W) | 14 % |
| **M2 stainless fasteners through the spacers** (k 15, A 2 mm² ASSUMED) | 24.0 | **0.408** | 57 % |
| Gas gap under the 18 cm² stack footprint (air, 5 mm) | 8.3 | 0.142 | 20 % |
| Radiation across the gap (ε_eff 0.1) | 0.9 | 0.015 | 2 % |
| Wiring (3 PT100 × 4 AWG36 leads + 2 TEC AWG22 leads, Cu, 100 mm; ASSUMED) | 3.1 | 0.053 | 7 % |
| **Total** | **42.1** | **0.716** | |
**The fasteners are a thermal bridge four times larger than the PEEK itself.** The capillary's own conduction (3×10⁻⁵ W/K) and the gas path are minor or fixed by geometry.

## 2. Sensitivity (`outputs/calculations/isolation_sensitivity.csv`, total at 17 K)
- Spacer side 3/5/8/10 mm: 0.66/0.72/0.86/0.98 W. Length 3/5/8/12/20 mm: 1.15/0.72/0.47/0.34/0.23 W (gas-gap and spacers both fall with length). Number 3/4/6/8: 0.59/0.72/0.96/1.21 W.
- Fastener material stainless/titanium/PEEK/nylon/none: 0.72/0.49/0.32/0.31/0.31 W: **plastic screws remove most of the bridge.**
- Filling the gap with ArmaFlex (k 0.036) is **worse** than air (0.0245): 0.78 vs 0.72 W. PEEK k 0.25–0.35: 0.70–0.74 W.
- The cooled assembly's bottom face sees an air gap over the whole footprint; the spacer count and size matter less than the fastener material and the gap length.

## 3. Stiffness and optical alignment
Four 5×5×5 mm PEEK spacers: axial 7.2×10⁷ N/m, lateral 2.6×10⁷ N/m; a 5 N clamp load moves the assembly 0.07 µm and a 1 N side pull 0.04 µm: **stiffness is ample**. Creep and thermal cycling of PEEK are not assessed (grade-dependent). **Focus drift:** the rail top drops about 3.9 µm on a 20 K cool-down (spacer shortening 2.3 µm + rail + TEC contraction, CTE assumed), about 3 × the 1.3 µm depth of focus of the 50×/0.65. **Refocus is required after cool-down**; drift grows with spacer length (3.0 µm at 3 mm, 7.2 µm at 12 mm). Fixed alignment between the capillary/cover and the optical datum is therefore not maintained across temperature.

## 4. Cooling load by mechanism (dry contact, 6 mm ArmaFlex, structure at 22 °C; `outputs/calculations/cooling_load_by_mechanism.csv`) — SUPERSEDED (support terms counted as cold load; corrected totals in the banner above)
Rail 5 °C, purge 0.2 sL/min (W):
| Case | conduction | convection | radiation | purge enthalpy | process | **total** |
|---|---|---|---|---|---|---|
| stainless screws, bare frame | 0.878 | 0.168 | 0.043 | 0.005 | 0.004 | **1.10** |
| PEEK screws | 0.478 | 0.168 | 0.043 | 0.005 | 0.004 | **0.70** |
| PEEK screws + isolated frame (25 % cold) | 0.364 | 0.095 | 0.035 | 0.003 | 0.004 | **0.50** |
Conduction splits into supports (0.30–0.70 W) and gas gaps at the frame/cover (0.06–0.18 W). Process heat (hydrate upper bound 3.9 mW + feed sensible 0.4 mW) is under 1 %. **Correction:** the Phase 4b budget (0.34 W) contained no conduction path through the support structure; the totals above supersede it. Best case at a −5 °C rail: 0.80 W.

## 5. Isolating the optical frame from the rail does not fit the optical stack
A 5 mm spacer under the frame would raise the lid by 5 mm; only 0.06 mm of stack budget is spare. Lifting the frame by a small gap instead does not isolate: gas conduction across the 6.9 cm² rail strip is 172, 57, 38 and 17 mW/K for 0.1, 0.3, 0.45 and 1 mm gaps, i.e. 3–30 × the four PEEK spacers. The cover must be retained without the frame covering the cold rail (clip-retained cover, frame beside the rail), or the frame accepted as cold.

## 6. CAD (configurable)
`isolation_n` (0–8), `isolation_size` (a, b, L), `isolation_inset`, `fastener_d`, `fastener_embed`, `fastener_material` (stainless, titanium, peek, nylon, none). The 2 mm insulation plate is replaced by spacers and screws with a 5 mm air gap; blind holes in the heat block and base; the optical stack is unchanged. No interference for n = 3–8, any fastener material, 8×8×3 spacers, or isolation off. **Not designed:** the hot-side heat path from the heat-rejection block to a sink (isolating the assembly from the base removes the base as a heat path); fastener preload and washers; hold-down of the ArmaFlex.
