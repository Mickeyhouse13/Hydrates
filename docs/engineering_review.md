# Engineering Review (deliverable F) — Phase 1–2 status and gap report

**Phase 2 is not marked complete.** Items below must close first.

| Requirement | Status |
|---|---|
| Calculation package, SI, unit and gauge handling, tests | **Met** (80 tests pass, 1 skip) |
| Reproduce README numbers independently | **Met**; README's 0.72 mW sensible heat not reproduced (0.07–0.37 mW) |
| Reproduce Chen benchmark (main text + ESI) | **Met** within stated tolerances (Re, residence, ΔH, D, M_H, Le lower bound, C_m, eq. 10 extremes); Le upper bound 207 not reproduced |
| Equilibrium model, cited, with experimental validation | **Met**: P2F Klauda–Sandler vs Böttger (bias +0.17 K, max 0.21 K) and Chen (RMSE 0.18 K) |
| CSMGem benchmark | **Not met**: licensed software unavailable |
| Subcooling operating points 30–80 bar × 1–5 K | **Met** (55 points; 8 below 0 °C) |
| Optical clearance model (WD, cone, barrel envelope) | **Preliminary**: WD conflict, nose profile, margin, camera FOV open |
| Window and cooled-length adequacy | **Partly**: quantified vs subcooling and growth; depends on camera FOV and stage envelope |
| Plugging / blockage | **Partly**: Chen's constriction onset (~4 min at 1 K) and geometric ΔP multipliers; no kinetic or recovery model |
| Mass transfer, two-phase ΔP, holdup, flow regime | **Open** (Bretherton and a rough homogeneous estimate with placeholder σ) |
| Humidity/condensation (§8.13) | **Open** |
| Tubing comparison (§3.2) | **Open** |
| Mechanical (Lamé, thermal expansion) | Elastic estimate only, two OD scenarios; not a pressure rating |
| Safety, seals, connectors | **Not started**; no pressure-system approval implied |
| CAD | **Not started** (CadQuery blocked by Application Control) |

## Items I could not find or confirm (to resolve before Phase 2 is closed)
1. **Finished OD of TSU100375**: the official datasheet does not unambiguously state whether 363 µm includes the 15 µm coating. Needs Molex clarification (scenario A 363 µm finished / 333 µm silica vs B 393 µm finished).
2. **Objective working distance conflict**: Evident-China 4.35–5.09 mm vs Edmund/Evident-EU 3.76–4.50 mm; and the WD-vs-cover curve (only endpoints known). Original Evident dimension drawing and nose profile.
3. **CSMGem** or an equivalent licensed benchmark.
4. **Camera model/sensor and relay magnification** (recorded FOV and µm/pixel).
5. **Water–methane interfacial tension** at 30–80 bar, 5 °C (σ = 0.07 N/m is a placeholder).
6. **Teflon AF grade and conductivity; cited k for fused silica**.
7. **Seal/ferrule/connector pressure ratings** for the coated capillary (none published in the datasheet).
8. **Chen Le upper bound**: needs D at subcooled temperature; low priority.
9. **Cooling-stage thermal contact and purge heat leak** (needs measurement or detailed model); Chen's IR map is the benchmark method.
