# MH-100 Rev A — Phase 4d: One Support System Isolating the Cooled Cartridge from Every Warm Structure

> **CORRECTION (2026-11-10) — the support-conduction results in sections 1 and 3 are SUPERSEDED historical calculations, preserved unedited.**
> (1) The PEEK spacers carried the HOT block in the CAD of that time, so spacer/fastener/gas-gap/radiation conduction (rows 1–4 of the table, 0.26–0.66 W) was a hot-side loss, not a cold-node load; the "0.67 W / 1.07 W at 17 K" sums and the "total load" column of section 3 are valid only for a rail carried on PEEK in parallel with the TEC (old T2). (2) The TEC power leads attach to the HOT side: the "0.043 W" row is not a cold path (their Joule heat adds to the hot node, `hot_side.py`); PT100 leads are the cold-side leads. (3) Section 2 (cover/frame configurations) and section 4 (stack clearance, 0.06 mm spare) are unaffected, but the 0.06 mm spare is NOT an acceptable or validated margin (decision 2026-11-10): the 50× is provisional.
> Rev A now uses the **T2 cartridge architecture** (kinematic PEEK adjusters, floating liquid cold plate): cold-side load 0.48 W at a 5 °C rail (T1 0.39 W), carriers 0.09 W, focus drop 7 µm, setup repeatability ~10 µm (assumed). See `docs/phase6_architecture.md`.

**PRELIMINARY; conductivities, lead sizes, emissivities and CTEs are ASSUMED where flagged.** Reproduce: `python -m mh100.validation.phase4d_report`. Code: `calculations/structural_paths.py`; tests `tests/test_structural_paths.py`.

## Decision applied (owner, 2026-11-10)
Isolate the cooled cartridge/thermal stack from BOTH the warm structural base and any warm optical/enclosure frame; **one PEEK support system suffices if it is the only solid link**. The microscope stays independently mounted and never rests on the cooled stack. The capillary-to-rail contact is intentionally not insulated. Whether the cover moves thermally with the cooled assembly was evaluated, not assumed (section 2).

## 1. Every path between the cooled assembly and warm structures (ΔT 17 K, PEEK screws) — SUPERSEDED (see correction above; the TEC-lead row is a hot-side path)
| Path | mechanism | G [mW/K] | Q [W] |
|---|---|---|---|
| PEEK spacers (the single support system) | conduction | 5.8 | 0.099 |
| support fasteners (PEEK screws) | conduction | 0.5 | 0.008 |
| gas gap under the stack footprint | conduction | 8.3 | 0.142 |
| radiation under the stack | radiation | 0.9 | 0.015 |
| PT100 leads (3 × 4, AWG36 Cu, assumed) | conduction | 0.6 | 0.010 |
| TEC power leads (2, AWG22 Cu, assumed) | conduction | 2.5 | 0.043 |
| capillary silica + water to warm posts/fittings | conduction | 0.01 | <0.001 |
| cold frame top → warm lid (0.5 mm N₂ gap) | conduction | 8.9 | 0.152 |
| cold cover → lid window (gas gap) | conduction | 1.6 | 0.026 |
| ArmaFlex lateral insulation (6 mm) | conduction | 4.3 | 0.072 |
| frame edges to enclosure gas | convection | 6.2 | 0.105 |
| lid window gasket/seal; purge fittings; feed tubing; microscope | none modelled | 0 | 0 (each with a stated reason: no solid contact to the cold stack, or reaches it only through the capillary; seal not designed) |
Sum ≈ 39.5 mW/K = **0.67 W at 17 K**; the PEEK spacers are only 15 % of it. **With stainless screws the sum is 63 mW/K = 1.07 W.** The only solid structural link from the cooled stack to any warm structure is the spacer set and its screws; everything else is gas, radiation, the capillary or electrical leads. The TEC leads (0.043 W) are a larger bridge than the PT100 leads and should be sized deliberately.

## 2. Should the optical cover move thermally with the cooled assembly? (rail ≈ 4.6 °C, dry contact, hydrate 3.9 mW)
| Configuration | frame/cover load | capillary heat gain | fluid offset |
|---|---|---|---|
| **A: cold cover + cold frame (cooled with the assembly)** | 0.28 W | 40 mW/m | **1.45 K** |
| B: warm frame (gap 0.30 / 0.45 mm to the rail), cold cover on a clip | 0.38 / 0.26 W | 40 mW/m | 1.45 K |
| C: warm cover 0.1 / 0.5 / 1 / 3 mm above the capillary | 0.03 W | 1582 / 317 / 158 / 53 mW/m | **20.5 / 4.9 / 2.9 / 1.6 K** |
**Keep the cover on the cooled assembly (A) and isolate the warm lid/enclosure from it by gas gaps with no solid contact.** A warm cover near the capillary overwhelms the dry contact (even 3 mm gives a 1.6 K offset); a warm frame (B) trades its edge exposure for a frame-to-rail gas bridge of similar size, so it gains almost nothing and needs a cold clip. Open: the lid window seal against the purge leak, and the stack budget (see section 4).

## 3. Insulation configurations: load, deflection, expansion, optical stability — "support conduction" and "total load" columns SUPERSEDED (hot-side in T1)
| Configuration | support conduction (17 K) | total load (rail 5 °C) | axial 5 N | lateral 1 N | focus drop, 20 K | in DOF (0.65 µm) |
|---|---|---|---|---|---|---|
| 4× 5×5×5 PEEK, stainless screws | 0.66 W | 1.04 W | 0.07 µm | 0.04 µm | 3.9 µm | 6.0 |
| 4× 5×5×5 PEEK, PEEK screws | 0.26 W | 0.64 W | 0.07 µm | 0.04 µm | 3.9 µm | 6.0 |
| 4× 5×5×12 PEEK, PEEK screws | 0.12 W | 0.50 W | 0.17 µm | 0.09 µm | 7.2 µm | 11.1 |
| 4× 8×8×5 PEEK, PEEK screws | 0.40 W | 0.78 W | 0.03 µm | 0.02 µm | 3.9 µm | 6.0 |
| 8× 5×5×5 PEEK, PEEK screws | 0.36 W | 0.74 W | 0.03 µm | 0.02 µm | 3.9 µm | 6.0 |
Stiffness and deflection are negligible in every case; the real trade is **conduction versus focus stability**: longer spacers cut the load but add focus drift (about 0.05 µm per mm of spacer length per K of mean spacer temperature). Every configuration drops the focus by several depths of field on a 20 K cool-down (manufacturer DOF 0.65 µm), so **refocus after cool-down is mandatory**. Lateral thermal expansion of the Cu rail is 20 µm along the groove (the capillary slides) and 4 µm across, about 5 % of the 0.44 mm field. Recommended starting point: 4 spacers, **plastic fasteners**, length chosen after the thermal budget closes.

## 4. Stack clearance with the conservative working distance
WD models (collar mm → WD mm): guide at 1100 nm 0 → 4.5, 0.6 → 4.3, 1.2 → 4.1; Evident/Edmund glass 0 → 4.5, 1.2 → 3.76; regional listing 0 → 5.09, 1.2 → 4.35; at 1.0 mm of glass in the path: 4.17 / 3.88 / 4.47 mm. The conservative 3.76 mm reference places the front plane at +4.45 mm (alternative: WD + glass = +4.76 mm; both unvalidated; an air gap sits between the two glasses). With the lid at +3.39 mm the margin is 1.06 mm against the 1.0 mm placeholder (frame thinned from 1.6 to 1.4 mm), leaving **0.06 mm** spare: no spacer under the optical frame, no insulation on the frame top, and no thicker lid or gap is possible. The objective is corrected for 700–1300 nm; visible imaging and a 532 nm laser are unverified.
