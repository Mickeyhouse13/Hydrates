# MH-100 Rev A — Engineering Design Basis (Phase 1–2)

Status: **DRAFT — Phase 2 not marked complete** (open items in §8). Pressures absolute; SI internally. Nothing here establishes pressure-system approval.
Reproduce: `PYTHONPATH=src` + `python -m mh100.validation.{rev_a_report,phase2_report}`; equilibrium in the pinned `.venv312` (see `equilibrium_model.md`). Tests: 80 pass, 1 skip (pinned env).

## 0. MH-100 Customization Scope

**MH-100 designs only the microsystem** — the dashed "Microsystem" box in the Chen 2017 P&ID (Figure 2). This comprises: the custom fused-silica capillary reactor (replacing the original silicon-Pyrex chip), the PEEK-supported cooling cartridge, the TEC/thermistor assembly, the inlet transition, and the Raman/optical observation window.

Everything outside the microsystem box is **existing apparatus used as-is**: both Teledyne ISCO 65DM pumps, all valves (pressure relief, check, on/off), the control panel, inline filters, both WIKA A-10 pressure transducers, the Equilibar ZF1SNN8 back-pressure regulator, the waste collection, and all interconnecting tubing. The NI cDAQ-9171, LabVIEW acquisition programme, HORIBA LabRAM HR Evolution, and TE Technology cooling hardware are also existing — MH-100 integrates with them but does not redesign them.

Owner confirmation (2026-11-16): the historical apparatus reported in Chen, Pinho & Hartman (2017) is the existing laboratory setup. See `config/equipment.yaml` for the full provenance-tagged registry.

## 1. Chen, Pinho & Hartman 2017 (main text and ESI both read)
**Apparatus:** silicon microchannels 200×200 µm (Little Things Factory), 1 mm Pyrex lid; mixing 4.5 µL + crystallization 27.7 µL zones (≈692 mm equivalent length, serpentine) separated by through-etch insulation; flow 2–80 µL/min → 0.4–16.1 min (reproduced). TEC TE Technology HP-127-1.4-1.5-74 (65 W max), 1.05 K/s, thermistor MP-2444 + PID, dry-air heat-sink purge. **IR map: temperature distribution across the observation zone 0.1033 K** (ESI Fig S2; zone size not stated). ISCO 65DM pumps, Equilibar ZF1SNN8 BPR, WIKA A-10 transducers (±0.5 %). Raman 532 nm/48 mW, 10×/0.25 NA/10.6 mm WD; camera 2.78 µm/px, 15 fps (rate accuracy 0.20 µm/s). Annular flow (CH₄ core, wall water film). Protocol: ice at 263.15 K → 273.65 K (hydrate from melt, memory effect) → T_eq+1 K → target subcooling (±0.05 K). Propagation rate independent of CH₄ flow; increases with subcooling and pressure.
**Model (main text + ESI S5–S11):** r_t⁻¹ = r_h⁻¹ + r_c⁻¹ with r_h = h′ΔT^2.5/(ρ_HΔH) and r_c = k′k_C/(k′+k_C)·M/(ωρ_H)·C_m; ρ_H 920 kg/m³, ΔH 436.5 kJ/kg, ω 0.13, n = 2.5 fitted, E_a 64.83 kJ/mol, A 3.25×10⁹ m/s, δ_s 0.13 µm. **C_m(P) is not tabulated but follows from Table 2 β_B (ESI S9):** 750, 990, 1232, 1518, 1783, 2033 mol/m³ at 30.0–80.9 bar; the 4 K and 1 K inversions agree within 2 %, and 1518 at 60.8 bar matches the paper's stated ΔC ≈ 1.5×10³.
**Reproduced from the paper's numbers:** residence 0.40/16.10 min; Re 0.67 and 67 (paper 0.7, 69.0); CH₄ mass flow 96 vs 98 µg/min; M_H = √(k′/k_C) matches Table 2 to ≤0.006; D = k_Cδ_s = 0.78–1.08×10⁻⁹ m²/s matches ESI Fig S3 (read by eye); Le = 128 at 80.9 bar matches the lower bound (the 207 upper bound is not reproduced: it presumably uses D at subcooled T); eq. 10 gives 203 µm/s at 80.9 bar, 4 K (published max 196.3), 5.6 µm/s at 30 bar, 1 K (published min 3.1; model high by ~2.5 µm/s, same scale as Fig 8c residuals), 39.5 µm/s at 60.8 bar, 2 K (Fig 6b ~40–45).
**Plugging evidence (ESI Fig S4):** at 59.8 bar, 1.0 K, 20 µL/min CH₄, ΔP rose from 0.02 to 0.09 bar at ≈4 min = onset of constriction. Chen: "extended periods (an order of magnitude longer than the propagation measurement) can lead to constriction."
**Distinct from MH-100:** 5.1× larger cross-section, ~14× longer zone, planar silicon (k ≫ glass), different cooling and objective, annular flow. **The rates are a benchmark, not a prediction.** The h′ values are apparatus dependent (the authors say so).

## 2. TSU100375 (official Molex datasheet 987651-3471, 2016.03; material 106815-0140)
ID 100±4 µm; OD 363±10 µm; coating 15 µm nominal per side; −65 to +125 °C; radial transmission >90 % at 214 nm; abrasion resistance low to medium; no pressure rating. The datasheet drawing appears to label OD as the coated outside diameter, but it is not unambiguous. **Update 2026-11-15 — Molex confirmed in writing: 363 ± 10 µm includes the coating (scenario A), glass target OD 333 µm, minimum bend radius 42.1 mm (40 kpsi, lifetime); 100 kpsi proof test is a flaw screen. Groove, ferrule and seal still need design (no pressure rating).**

| Scenario | silica OD | finished OD | wall | Lamé hoop factor |
|---|---|---|---|---|
| A: 363 µm is the coated OD | 333 µm | 363±10 µm | 116 µm | 1.198 |
| B: 363 µm is bare silica (README) | 363 µm | 393±10 µm | 132 µm | 1.164 |

## 3. Design case (100 µm ID, 50 mm, 50 bar abs, 5 °C, 0.1 sccm CH₄, 1 µL/min water) — reproduced
| Quantity | README | Recomputed |
|---|---|---|
| Volume | 0.3927 µL | 0.3927 µL (0.362–0.425; ID tol. ±8 %) |
| Z(CH₄) | 0.90 assumed | 0.891 CoolProp |
| Q_CH₄,r | 1.86 µL/min | 1.862 (Z=0.90) / 1.844 |
| τ nominal | 8.25 s | 8.23 / 8.28 s |
| ΔP liquid | 5.09 mbar | 5.09 (µ=1.5 mPa·s) / 5.13; ID tol. +18/−15 % |
| Re liquid / gas, j_total | – | 0.14 / 1.3; 6.0 mm/s |
| Stoichiometry | – | water:CH₄ 12.4:1 vs 5.75 → methane-limited; max water conversion 46 % |
| Hydrate heat, full conversion | ~4 mW | 3.89 mW (52.2 kJ/mol CH₄, from Chen's 436.5 kJ/kg) |
| Sensible heat, 1–5 K | 0.72 mW est. | 0.07–0.37 mW (README figure not reproduced) |
| Radial wall ΔT at 4 mW | – | 16–22 mK (full contact; k_AF assumed) |

## 4. Equilibrium and subcooling (primary: P2F Klauda–Sandler)
Checked against Böttger 2016 (13 points: bias +0.17 K, RMSE 0.17 K, max 0.21 K) and Chen 2017 (6 points: RMSE 0.18 K); CSMGem not available. T_eq: 30 bar 1.34 °C; 50 bar 6.56 °C; 80 bar 11.07 °C. **5 °C at 50 bar is 1.57 K subcooling.** 5 K needs 1.57 °C at 50 bar and −3.66 °C at 30 bar; 8 of 55 points (30–80 bar × 1–5 K) are below 0 °C. Model subcooling is ~0.2 K larger than if referenced to Böttger's data. Details: `equilibrium_model.md`.

## 5. Growth, observation time, plugging
- Chen eq. 10 at 49.5 bar with C_m = 1224: 6.5, 33, 77, 124 µm/s at 1–4 K; 165 µm/s at 5 K (**extrapolated outside the fitted 1–4 K**). A front crosses 30 mm in 77 min, 15 min, 6.5 min, 4.0 min (1–4 K) and 3.0 min (5 K). At low subcooling the limit is recording time and moving the field, not window length.
- **Plugging is the main risk for the 100 µm bore.** A uniform wall film (Chen: "tens of µm") of 10/20/30 µm multiplies Hagen–Poiseuille ΔP by 2.4/7.7/39 in the 100 µm bore vs 1.5/2.4/4.2 in Chen's 200 µm channel (geometric illustration only). Chen already saw constriction at ~4 min at 1 K. ΔP is negligible only before constriction; the design needs a differential-pressure transducer and a plug-recovery strategy.
- ΔP ∝ d⁻⁴ (50 µm 82 mbar, 200 µm 0.32 mbar); τ ∝ d²L (2.1–33 s over 50–200 µm). 540-case sweep: `outputs/calculations/rev_a_sweep.csv`.
- Thermal uniformity benchmark: Chen reached 0.10 K across his observation zone. For MH-100 axial uniformity along 50 mm must be measured; ≲0.1 K is the benchmark, not a requirement.

## 6. Optical clearance (Olympus LCPLN50XIR, user-supplied specs; preliminary)
50×, NA 0.65, OFN 22 mm, object field 0.44 mm; WD 4.35–5.09 mm (glass, Evident official) vs 3.76–4.50 mm in the Edmund/Evident-EU listing (**conflict kept open**); cover correction 0–1.2 mm; barrel Ø ≤ 31.0 mm, length 40.5 mm, RMS thread W20.32×0.706 (Edmund).
- WD at 0.5 mm cover ≈ 4.78 mm (**linear interpolation of endpoints, assumption**).
- Cone (air cone from focus, conservative, ignores refraction): radius 0.58–0.60 mm at the cover top, 4.67–4.69 mm at the front lens (needs a 9.3–9.4 mm clear diameter there). **An 8 mm opening clears the cone only for features ≤ 4.0 mm above the cover** (air gap 0 assumed best case). Top plate or frame should be flush with the cover, not raised.
- Collision envelope (31 mm cylinder): scanning the 30 mm visible length sweeps 61 × 31 mm. Everything inside must stay below the front-lens plane (≤ 4.35 mm above the cover, minus an unknown margin). The 60 × 12 mm rail, clamps, sensors, tube fittings and enclosure walls beside the window violate this if taller than that; the base (120 × 70 mm) is large enough, the rail is not wide enough alone.
- Unresolved: nose/front-lens profile, mechanical drawing, safe margin, WD-vs-cover curve, camera FOV, relay optics.

## 7. Answers to README §2 questions (status)
Capillary 100 µm ID: workable for ΔP, Re; plugging risk is the open issue. Cooled length 50 mm: enough for ≥3–4 K subcooling in < 7 min; at 1–2 K needs 15–77 min or tiling. Flow: τ 2–33 s over the ID sweep. Cooling power: hydrate heat ≤ ~4 mW; hardware not sized (heat leak unknown). Observation: 0.44 mm field, ~68 fields over 30 mm; camera FOV unknown. Olympus can image the field, but the barrel envelope constrains the stage. Humidity: analysed 2026-11-15 (`humidity_dewpoint.md`): purge required in 30/36 room × case combinations; feed moisture and gas-carried water negligible.

## 8. Open items (block marking Phase 2 complete or fabrication)
Molex finished OD and bend radius (CLOSED 2026-11-15: 363 ± 10 µm coated, 42.1 mm); CSMGem comparison; objective mechanical drawing and WD conflict; camera and relay optics; interfacial tension (σ is a placeholder); k_AF grade and cited k values; groove-contact and purge heat-leak model; two-phase ΔP and holdup model (annular and slug); humidity/dew-point (§8.13, model done 2026-11-15, measurement open); tubing comparison (§3.2, model done 2026-11-15: TSU retained, Teflon AF tubing excluded by permeation); seal/connector qualification and pressure rating; blockage/trapped-pressure safety analysis; CadQuery blocked by Application Control.
