# MH-100 Rev A -- Dry Feedthrough Sealing (TEC power, rail/control sensing, coolant, purge, humidity probe)

Scope: every DRY enclosure penetration (PW-01, IN-03, IN-03b, TH-01, TH-02, EN-01, EN-02, IN-04). This is environmental sealing against dust and condensation inside a purged enclosure, NOT a pressure boundary -- the process-wetted methane/water ports (FL-01…07, IN-01/02) stay out of scope; that qualification is institutional (`docs/mh100_engineering_gap_assessment.md`, `docs/rev_a_interface_review.md`). TH-03 (external coolant manifold) is outside the enclosure wall entirely and needs no feedthrough seal.

## 1. Selected hardware

| Port | Part | Mounting hole | Rating | Note |
|---|---|---|---|---|
| TH-01 | SMC KQ2E04-00 bulkhead union (4 mm push-in x2, M12x1) | 13 mm | 10 bar, -5..60 C | coolant supply; CAD cut corrected 2026-11-17 to the fitting's real 13 mm mounting hole (was sized from tube clearance only, 5.0 mm) |
| TH-02 | SMC KQ2E04-00 bulkhead union (4 mm push-in x2, M12x1) | 13 mm | 10 bar, -5..60 C | coolant return; CAD cut corrected 2026-11-17 to the fitting's real 13 mm mounting hole (was sized from tube clearance only, 5.0 mm) |
| EN-01 | SMC KQ2E04-00 bulkhead union (4 mm push-in x2, M12x1) | 13 mm | 10 bar, -5..60 C | dry-N2 purge supply; vastly exceeds the low-pressure purge service |
| EN-02 | SMC KQ2E04-00 bulkhead union (4 mm push-in x2, M12x1) | 13 mm | 10 bar, -5..60 C | purge exhaust |
| PW-01 | MISUMI CRMPT-M6-2540 slim cable gland (wire 2.5-4 mm, M6) | 6 mm | wire 2.5-4 mm OD | 2x TEC power leads, bundled; existing shell cut is a slot, not a round hole |
| IN-03 | MISUMI CRMPT-M6-2540 slim cable gland (wire 2.5-4 mm, M6) | 6 mm | wire 2.5-4 mm OD | x3 (inlet/mid/outlet); 4-wire PT100 cable OD is assumed closer to a real shielded RTD cable (2.5-4 mm) than the drawn single-conductor placeholder |
| IN-03b | MISUMI CRMPT-M4-2025 slim cable gland (wire 2-2.5 mm, M4) | 4 mm | wire 2-2.5 mm OD | control thermistor 2-wire lead; its own envelope is not drawn (tec_integration_decision.md §6) so there is no hole to size against yet |
| IN-04 | Essentra standard open grommet (snap-in, PVC) | 8 mm | cable/probe 6.0 mm ID, panel thickness 1.0 mm | probe envelope diameter (8.0 mm) used as the sizing reference; exact match to this grommet's hole spec, but no shell cut exists yet to receive it |

Tube penetrations (TH-01/02, EN-01/02) use the same real part -- an SMC KQ2E04-00 bulkhead union for 4 mm push-in tube, M12x1 thread, rated to 10 bar over -5 to 60 C -- because all four carry a 4 mm-OD tube and the fitting is the same regardless of which gas/liquid is dry-sealed on the far side; its real rating vastly exceeds the near-ambient, low-pressure dry service here. Wire penetrations (PW-01, IN-03, IN-03b) use MISUMI's slim cable-gland family, sized to each bundle's assumed OD. IN-04 uses a simple snap-in grommet, since the probe only needs dust/light-moisture protection, not a compression seal.

## 2. What the CAD currently cuts, and what each part actually needs

| Port | Existing shell cut | Needed for the selected part |
|---|---|---|
| TH-01 | 13.0 mm round | 13 mm round |
| TH-02 | 13.0 mm round | 13 mm round |
| EN-01 | none -- sits flush outside the shell | 13 mm round |
| EN-02 | none -- sits flush outside the shell | 13 mm round |
| PW-01 | rectangular slot (not round) | 6 mm round |
| IN-03 | 2.6 mm round | 6 mm round |
| IN-03b | none -- sits flush outside the shell | 4 mm round |
| IN-04 | none -- sits flush outside the shell | 8 mm round |

**Live finding (checked against `src/mh100/cad/penetrations.py::shell_cuts()`, not asserted from memory): EN-01, EN-02 and IN-04 have NO shell cut at all today.** Their CAD parts (`purge_inlet`/`purge_outlet` in `enclosure.py`, `humidity_dewpoint_probe` in `sensors.py`) are drawn sitting flush against the OUTER face of the shell, not through a hole in it -- the prior framing ("every enclosure penetration is drawn as a hole") overstated this for these three. PW-01, IN-03 and TH-01/TH-02 DO have real shell cuts, but every one of them is smaller than the selected part's mounting-hole requirement (PW-01 is also the wrong shape -- a rectangular slot, not round) and would need enlarging/changing to accept it.

## 3. What is explicitly NOT resolved here

- **Cutting or enlarging the shell holes to match §2's "Needed" column:** not done in this document -- a CAD change, deferred so this selection doesn't silently resize geometry other tests/docs already verify against.
- **IN-03b's own envelope:** still not drawn (`tec_integration_decision.md` §6); its gland is selected against an assumed thermistor-lead OD, not a verified one.
- **IN-03's cable-OD assumption:** `pt100_wire_d` (1.6 mm) is carried through the CAD as a single-conductor placeholder; a real 4-wire shielded PT100 cable is more likely 2.5-4 mm OD, which is what the selected gland's range assumes. Not reconciled with the CAD constant here.
- **Pressure-wetted ports (FL-01…07, IN-01/02):** untouched -- institutional qualification.

## 4. Verification: 8 ports sized against real catalogue parts; no part is undersized relative to an existing CAD cut.

Not a fabrication release: real BOM pricing/lead-time, the CAD hole changes in §3, and a vendor check on tube/cable OD assumptions are all still open.
