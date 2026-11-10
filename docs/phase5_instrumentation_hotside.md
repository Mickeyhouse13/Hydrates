# Phase 5 — Published instrumentation, 10× vs 50×, hot side, TEC/PT100 routing, lid seal

Numbers come from `src/mh100/validation/{objectives_report,phase5_report}.py` (outputs in `outputs/calculations/`). Everything marked ASSUMED/PLACEHOLDER is not verified.

## 1. CORRECTION to Phase 4c/4d (thermal topology)
The PEEK spacers sit under the HOT heat block (rail → TEC → heat block → spacers → base). Phase 4c/4d counted their conduction, the fasteners, the gas gap and radiation under the stack as a **cold-node load**, and labelled the TEC leads a 0.043 W cold path. That was wrong for the CAD as built.
- `cooling_budget.breakdown(topology="T1")` (default, CAD as built): those paths are **hot-side losses** (`hot_side_support_leak_W`), not cold load; cold total ≈ 0.3–0.5 W independent of fastener material. TEC leads attach hot (Joule heat to the hot node); PT100 leads attach cold (manganin recommended).
- `topology="T2"` (rail carried on PEEK from warm structure) keeps the old accounting. Which topology is built is an open decision. Phase 4c/4d support-conduction claims hold only for T2.

## 2. Equipment registry (`config/equipment.yaml`, `mh100.equipment`)
Provenance classes: CONFIRMED_CURRENT (Olympus LCPLN50XIR only) vs PUBLISHED_HISTORICAL_APPARATUS (Chen/Pinho/Hartman 2017: LabRAM HR Evolution, 532 nm, 48 mW reported source, MPlanN 10×/0.25/WD 10.6, ISCO 65DM ×2, Equilibar ZF1SNN8, WIKA A-10 ×2). `validate()` rejects history promoted to current and filled unknowns. Unknown (null): installed Raman/laser/sample power, camera, relay, illumination, Raman API, trigger/sync, simultaneous video+Raman, whether historical hardware is installed.

## 3. Optics: 10× primary vs 50× secondary
- 10× (WD 10.6, NA 0.25) is the primary historical Raman and initial wide-field reference; 50× is a separate high-magnification option, **not** assumed compatible with the 532 nm path.
- Stack: 50× is the binding constraint (spare ≈0.06 mm at WD 3.76); 10× frees ≈6.9 mm and tolerates focus drift. 10× envelope is a PLACEHOLDER cylinder (Ø31 assumed) until the MPlanN drawing/OFN is known.
- Plate aberration (1 mm silica-like, n 1.46, 532 nm): W040 0.33 λ at NA 0.25 vs >40× larger at NA 0.65 — the 50× needs window-thickness correction/collar; 10× tolerates it.
- `Params.for_objective("10x"|"50x")`; both build with no interference.

## 4. Laser power
48 mW is the reported SOURCE power. Sample power = source × filters × objective × windows × other, all unknown → `sample_power_mw` returns None with the reason. Windows-only Fresnel bound 0.867 (≤41.6 mW) is an upper bound, not an estimate. Heating ΔT = f·P/(4πka) needs an unknown absorbed fraction f; sweep in `raman_heating_sweep.csv`. 532 nm is published evidence, not confirmation.

## 5. Hot side, TEC and PT100 routing
Qh = Qc(1 + 1/COP); sink must be outside the sealed enclosure (forced air/liquid for Qh ≈ 0.8–1.7 W). Provisional CAD: hot-side strap (0.71 K/W before contact), external sink block, TEC leads ×2 (Cu, Ø1.6 slot), PT100 cables ×3, terminal blocks. TEC lead gauge undecided (module current unknown); optimum cold-end lead area in `hot_side.py`.

## 6. Lid seal
Flush O-ring groove + gasket loop (no stack-height cost) and split silicone notch plugs (liftable). Budget: lid perimeter gap ≲35 µm total for a −20 °C dew point at 0.2 sL/min. Plugged annulus diffusion ≈0.7 % of budget; unplugged notches (31 mm²) cannot hold overpressure (0.021 Pa) → plugs required. Penetration seals, material, compression NOT designed; do not fabricate.

## 7. Mounting for imaging/Raman
Provisions are geometric only (open lid window, objective clearance). No camera or Raman interface is specified or assumed.

## Open items
Molex finished OD; camera/relay/illumination/Raman API/sync; historical hardware installed?; laser wavelength and sample power; MPlanN envelope; T1 vs T2 decision; TEC selection and lead gauge; sink design; dual-profile lid insert for 10×/50×; cartridge alignment features; CSMGem comparison.
