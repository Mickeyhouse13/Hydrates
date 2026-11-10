# MH-100 Rev A — Engineering Decisions Log

Decisions given by the project owner on 2026-11-09. Concept-level modelling continues; manufacturer-dependent interfaces stay **NON-FABRICATION-READY** until the open items below close. All dimensions remain editable parameters (`src/mh100/cad/parameters.py`, `EnclosureAssumptions`).

| # | Decision | Where implemented | Status |
|---|---|---|---|
| 1 | **Dry contact** between the TSU100375 capillary and the precision-machined groove; no paste or pad in Rev A. Thermal contact conductance treated as uncertain; sensitivity evaluated | `thermal_network.py`, `phase4b_report.py` §5 (Monte Carlo: arc 20–120°, gas film 10–100 µm) | Adopted. Contact conductance unmeasured; groove tolerances NOT finalized |
| 2 | **6 mm closed-cell AF/ArmaFlex**, k = 0.036 W/m·K, on appropriate non-optical external cold surfaces | CAD `insulation_thickness = 6.0` (lateral block y = 42 mm); `K_ARMAFLEX`; `EnclosureAssumptions.insulation_t` follows the CAD parameter | Adopted. Grade, installation geometry, service temperature and vapour-barrier detail to verify. **Cannot be applied to the optical frame top**: stack budget has 0.45 mm spare |
| 3 | **Sealed optical enclosure with dry-N₂ purge**; design case **0.2 sL/min**; maintenance flows 0–0.2 sL/min; **no fixed h**: natural convection and purge-driven convection modelled separately | `enclosure_thermal.py` (Churchill–Chu natural, laminar flat-plate forced, mixed h; purge sensible load; humidity/dew point) | Adopted. Seals and notch seal not designed; leak rate unknown |
| 4 | TSU100375: published OD **363 ± 10 µm**, coating **15 µm** nominal per side. **Finished-OD interpretation unresolved**; do not finalize groove tolerances or fitting dimensions | CAD builds scenarios A and B; features sized from the larger-OD bound and flagged provisional | **Open**: Molex clarification. New product page (part 1068150140) title says "OD 375 µm", table says 363 ± 10. Its net weight (0.198, basis unstated) matches scenario A (0.20–0.21 g/m) better than B (0.24–0.25 g/m) if per metre. **Weak evidence; not a confirmation** |
| 5 | Molex lists **100 kpsi minimum proof test** (100 %, strength). It is not an internal-pressure rating. **Minimum bend radius and pressure-rated connector requirements unresolved** | `phase4b_report.py` §6 (informational only) | **Open**: manufacturer |
| 6 | Olympus LCPLN50XIR specifications used; **camera model and relay optics unknown**: recorded FOV and pixel resolution unresolved | `optics.py`, CAD cone/barrel checks | **Open**: camera, relay |

## Non-fabrication-ready interfaces (flagged in the model and tests)
Groove width/depth and tolerances · fitting bores and ferrule/seal · T-junction/pressure-tap unions · capillary-to-fitting seal · enclosure notch seal and gasket · end-bracket fasteners · TEC and heat-rejection interface · insulation grade/installation · objective nose profile and margin · pressure-rated connectors.

## Open manufacturer or supplier items
1. Molex: finished OD (coating inside or outside the 363 µm), minimum bend radius, any connector/pressure guidance, net-weight basis on the product page.
2. ArmaFlex: confirm grade, k at the operating temperature, service range and installation (adhesive, vapour barrier).
3. Evident/Olympus: front-lens profile, drawing, WD-vs-cover curve.
4. Camera and relay optics.
