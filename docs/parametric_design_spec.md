# Parametric Design Specification (deliverable D) — drives the Phase-3 CAD

Units mm unless stated. Unknown values stay explicit constraints; no guessed supplier dimensions or tolerances.

| Parameter | Rev A value | Status | Driven by / constraint |
|---|---|---|---|
| capillary_id | 0.100 ±0.004 | datasheet | sweep 0.05–0.2; ΔP ∝ d⁻⁴; plugging risk rises as d falls |
| datasheet_od | 0.363 ±0.010 | datasheet | scenario flag below |
| od_includes_coating (scenario A/B) | **unset** | **UNCONFIRMED** | A: silica 0.333 / finished 0.363; B: silica 0.363 / finished 0.393 |
| coating_thickness | 0.015/side | datasheet nominal | — |
| capillary_finished_od | A 0.363 or B 0.393 (±0.010) | **UNCONFIRMED; do not finalize groove, ferrule or seal** | seals, groove |
| capillary_operating_temperature | −65…+125 °C | datasheet | — |
| capillary_total_length | 200 | proposed | seals + T-junction + cooled length |
| cooled_length | 50 | proposed | growth table (design_basis §5) |
| visible_length | **27** (vignetting-free scan through a 30 mm opening; 30 mm scan needs a 32.4 mm opening) | derived | stage travel; ~61 fields at 0.44 mm |
| optical_window_length | 30 (frame opening); lid opening derived 34.1 | proposed | cone clips frame edge at NA 0.65 |
| optical_window_width | 8 (lid derived 8.1) | proposed | opening clears NA 0.65 cone only if features ≤ 4.0 mm above cover |
| optical_cover_thickness | 0.5 | proposed | collar range 0–1.2 mm; WD 4.78 mm (interpolated) |
| objective_wd | 4.35–5.09 (Evident); Edmund 3.76–4.50 | **conflict** | stack height above cover < WD − margin |
| objective_barrel_diameter | 31.0 (max, conservative) | Edmund spec | flat zone (visible_length + 31) × 31 = 61 × 31 mm |
| objective_length | 40.5 (excl. thread) | Edmund spec | — |
| objective_thread | RMS W20.32×0.706 | spec | — |
| objective_nose_profile, safe_margin | **unresolved** | unknown | manufacturer drawing |
| air_gap_capillary_to_cover | 0 (best case) | assumed | cone radius, centreline height |
| capillary_centerline_height | z = 0 reference; base bottom at −23.5 mm; front-lens plane at +4.45 mm (cover top + WD 3.76) | derived (CAD) | lid top +3.39 mm leaves 1.06 mm margin |
| enclosure_slot_open_top | true (notches; seal not designed) | provisional | vertical cartridge removal |
| cover_retention | >= 0.5 mm (placeholder); current 0.90 mm | placeholder | frame holds the cover |
| stack_height_above_cover | <= 2.76 mm (WD 3.76 - 1.0 margin - 0.69); current 2.70 mm | derived | objective clearance |
| groove_contact_strategy | **DRY contact (decision)**; no paste or pad in Rev A | decision; contact conductance unmeasured | thermal_phase4b.md section 5; groove tolerances NOT finalized |
| insulation_thickness | 6 mm closed-cell AF/ArmaFlex, k 0.036 W/m.K (decision), lateral block y = 42 mm | decision; grade/installation to verify | optical frame cannot take it (0.06 mm spare) |
| purge_flow | design 0.2 sL/min dry N2; maintenance 0-0.2 sL/min (decision) | decision | humidity margin set by seal leak rate |
| frame_cold_fraction | 1.0 (bare Al frame); 0.25 if thermally isolated | open design lever | halves the cold load |
| cooling_rail | 60×12×4 | proposed; **narrower than the 31 mm barrel footprint** | keep all taller parts out of the 61×31 zone |
| base | 120×70×8 | proposed | — |
| sensor_positions | PT100 inlet / mid / outlet; differential pressure across capillary | proposed | stage-vs-fluid T; plug detection |
| temperature_uniformity_target | ≲0.1 K benchmark (Chen) | benchmark | measure |
| operating_pressure_bar_abs | 30–80 | published envelope, not a rating | seal qualification |
| subcooling_K | 1–5 | Chen + proposal | `subcooling_operating_points.csv` |
| mount_spacing, enclosure_clearance | open | open | humidity analysis pending |

Rules: finished OD and tolerance regenerate groove and seal geometry; lengths derive from `cooled_length`, `visible_length`, `capillary_*`; no machining tolerances on unvalidated parts.

CAD implementation: `src/mh100/cad/parameters.py` (`Params`, derived z-levels and scan limits); see `docs/cad_model.md`.

Added 2026-11-10:
| Parameter | Value | Status | Note |
|---|---|---|---|
| isolation_n / isolation_size | 4 / 5×5×5 mm PEEK spacers (decision, parametric concept) | decision; grade to verify | `thermal_phase4c.md` |
| fastener_material | stainless (baseline); plastic screws recommended by the analysis | open | 4× thermal bridge |
| imaging_config / oblique_deg | objective (default) / 72° for the optional full oblique camera and LED envelopes | placeholders; the full configuration needs a 46 mm lid opening | `imaging_requirements.md` |
| lid_opening_width | derived 8.0 mm (50× only); 46 mm with the oblique camera/LED | derived | oblique access not practical |
| camera_aperture_r, camera_wd_mm, led_aperture_r | 10 / 60 / 3 mm | placeholders | camera and lens not selected |
| od_scenario | A (coated OD 0.363 mm, silica 0.333 mm) | provisional baseline; written Molex confirmation required | connectors and machining tolerances not finalized |
