# MH-100 Rev A -- Dry Feedthrough Sealing (TEC power, rail/control sensing, coolant, purge, humidity probe)

Scope: every DRY enclosure penetration (PW-01, IN-03, IN-03b, TH-01, TH-02, EN-01, EN-02, IN-04). This is environmental sealing against dust and condensation inside a purged enclosure, NOT a pressure boundary -- the process-wetted methane/water ports (FL-01…07, IN-01/02) stay out of scope; that qualification is institutional (`docs/mh100_engineering_gap_assessment.md`, `docs/rev_a_interface_review.md`). TH-03 (external coolant manifold) is outside the enclosure wall entirely and needs no feedthrough seal.

## 1. Selected hardware

| Port | Part | Mounting hole | Rating | Note |
|---|---|---|---|---|
| TH-01 | SMC KQ2E04-00 bulkhead union (4 mm push-in x2, M12x1) | 13 mm | 10 bar, -5..60 C | coolant supply; CAD cut corrected 2026-11-17 to the fitting's real 13 mm mounting hole (was sized from tube clearance only, 5.0 mm) |
| TH-02 | SMC KQ2E04-00 bulkhead union (4 mm push-in x2, M12x1) | 13 mm | 10 bar, -5..60 C | coolant return; CAD cut corrected 2026-11-17 to the fitting's real 13 mm mounting hole (was sized from tube clearance only, 5.0 mm) |
| EN-01 | SMC KQ2E04-00 bulkhead union (4 mm push-in x2, M12x1) | 13 mm | 10 bar, -5..60 C | dry-N2 purge supply; vastly exceeds the low-pressure purge service. CAD cut ADDED 2026-11-17 at the purge_inlet part's existing position (x=-40, -Y wall) -- previously drawn flush with no shell material removed |
| EN-02 | SMC KQ2E04-00 bulkhead union (4 mm push-in x2, M12x1) | 13 mm | 10 bar, -5..60 C | purge exhaust. CAD cut ADDED 2026-11-17 at the purge_outlet part's existing position (x=+40, +Y wall) -- previously drawn flush |
| PW-01 | MISUMI CRMPT-M6-2540 slim cable gland (wire 2.5-4 mm, M6) | 6 mm | wire 2.5-4 mm OD | 2x TEC power leads, bundled. CAD cut CHANGED 2026-11-17 from a rectangular clearance slot to one round 6 mm bundled-gland hole, centred on the two tec_lead_x positions |
| IN-03 | MISUMI CRMPT-M6-2540 slim cable gland (wire 2.5-4 mm, M6) | 6 mm | wire 2.5-4 mm OD | x3 (inlet/mid/outlet); 4-wire PT100 cable OD is assumed closer to a real shielded RTD cable (2.5-4 mm) than the drawn single-conductor placeholder. CAD cut ENLARGED 2026-11-17 from 2.6 mm (tube clearance only) to the selected gland's 6 mm mounting hole |
| IN-03b | MISUMI CRMPT-M4-2025 slim cable gland (wire 2-2.5 mm, M4) | 4 mm | wire 2-2.5 mm OD | control thermistor 2-wire lead; its own envelope is not drawn (tec_integration_decision.md §6) so there is no hole to size against yet -- left unfixed 2026-11-17 on purpose, not overlooked (no real position to cut without inventing geometry) |
| IN-04 | Essentra standard open grommet (snap-in, PVC) | 8 mm | cable/probe 6.0 mm ID, panel thickness 1.0 mm | probe envelope diameter (8.0 mm) used as the sizing reference; exact match to this grommet's hole spec. CAD cut ADDED 2026-11-17 at the humidity_dewpoint_probe part's existing position (x=-40, +Y wall) -- previously drawn flush |

Tube penetrations (TH-01/02, EN-01/02) use the same real part -- an SMC KQ2E04-00 bulkhead union for 4 mm push-in tube, M12x1 thread, rated to 10 bar over -5 to 60 C -- because all four carry a 4 mm-OD tube and the fitting is the same regardless of which gas/liquid is dry-sealed on the far side; its real rating vastly exceeds the near-ambient, low-pressure dry service here. Wire penetrations (PW-01, IN-03, IN-03b) use MISUMI's slim cable-gland family, sized to each bundle's assumed OD. IN-04 uses a simple snap-in grommet, since the probe only needs dust/light-moisture protection, not a compression seal.

## 2. What the CAD currently cuts, and what each part actually needs

| Port | Existing shell cut | Needed for the selected part |
|---|---|---|
| TH-01 | 13.0 mm round | 13 mm round |
| TH-02 | 13.0 mm round | 13 mm round |
| EN-01 | 13.0 mm round | 13 mm round |
| EN-02 | 13.0 mm round | 13 mm round |
| PW-01 | 6.0 mm round | 6 mm round |
| IN-03 | 6.0 mm round | 6 mm round |
| IN-03b | none -- no envelope drawn to cut against | 4 mm round |
| IN-04 | 8.0 mm round | 8 mm round |

**CAD correction applied 2026-11-17 (`src/mh100/cad/penetrations.py::shell_cuts()`): all seven fixable ports now match the selected part exactly.** EN-01, EN-02 and IN-04 previously had NO shell cut at all -- their CAD parts (`purge_inlet`/`purge_outlet` in `enclosure.py`, `humidity_dewpoint_probe` in `sensors.py`) were drawn sitting flush against the OUTER face of the shell; cuts were added at those same real, already-fixed positions (x=-40/+40, mid-cavity z), not invented ones. PW-01 was a rectangular clearance slot; it is now one round 6 mm bundled-gland hole at the two TEC-lead positions' midpoint. IN-03 was sized from tube clearance (2.6 mm); it is now the selected gland's 6 mm mounting hole, at the same x3 positions as before. TH-01/TH-02 were already correct (Phase A). Verified by an independent OCC rebuild of the full part list (58 parts, `thermal_topology='T1', tec_module='HP127_single'`): no new interference introduced by any of these six changes.

## 3. What is explicitly NOT resolved here

- **IN-03b's own envelope:** still not drawn (`tec_integration_decision.md` §6); its gland is selected against an assumed thermistor-lead OD, not a verified one. Left unfixed on purpose: there is no real position to cut a hole at without inventing geometry the repo has not derived.
- **IN-03's cable-OD assumption:** `pt100_wire_d` (1.6 mm) is carried through the CAD as a single-conductor placeholder; a real 4-wire shielded PT100 cable is more likely 2.5-4 mm OD, which is what the selected gland's range assumes. Not reconciled with the CAD constant here.
- **Pressure-wetted ports (FL-01…07, IN-01/02):** untouched -- institutional qualification.

## 4. Verification: 8 ports sized against real catalogue parts; no part is undersized relative to an existing CAD cut.

Not a fabrication release: real BOM pricing/lead-time, the CAD hole changes in §3, and a vendor check on tube/cable OD assumptions are all still open.
