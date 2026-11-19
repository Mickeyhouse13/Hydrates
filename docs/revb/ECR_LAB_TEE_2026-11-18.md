# Rev B ECR — existing laboratory T-junction supersedes modeled IDEX P-712

Decision recorded 2026-11-18 from project owner: **use existing laboratory T-junction; remove IDEX P-712 as selected hardware.** The laboratory tee's make/model, ports, dimensions, ratings and mating fittings have **not** been supplied or verified. Do not invent them.

## Design instructions
- Preserve gas and water as independent feed streams that meet at a T-junction, but in the **active Rev B assembly** remove the specific IDEX P-712 solid, nuts and assumed port dimensions/connection from the selected-design pathway.
- Until measured, substitute a clearly labeled **EXISTING_LAB_TEE — GEOMETRY UNVERIFIED** placeholder in diagrams and CAD; never present it as an interference-cleared, pressure-qualified, fabrication-ready component.
- Supersede P-712-specific port sizes, catalog pressure rating, dead volume, IDEX transition adapter proposals, vendor prices, and dimensions as design assumptions. The reference analyses may remain labeled historical.
- Glass selection remains Rev B KIMBLE 34500-99 borosilicate, nominal OD envelope 1.9–2.2 mm, 100 mm long, subject to receipt measurements. No assertion that the lab tee directly fits it.
- Rev B custom thermal stage is NOT Linkam CAP500. Legacy TSU100375 silica design and V0.2 Bambu dummy mockup must stay distinctly identified.
- Propagate through source-driven CAD, BOM, rendered assemblies, fitting schematic, manifold dead-volume calculation, clearance/interference tests, engineering portal and physical qualification paperwork. Regenerate derived outputs from source, preserving hashes/traceability.

## Required physical survey
Identify and photograph lab tee with scale; measure actual body envelope, port spacing, port directions, thread/ferrule standards, nominal compatible tube OD, wetted materials, manufacturer/model/part number, manufacturer service ratings/temperature limits and external tubing transition(s). Record instrument IDs, uncertainty and pictures. Establish individual seal designs and actual as-built pressure boundary before any pressure qualification.

## Qualification distinction
**Not blocked:** engineering design and institutionally permitted nonhazardous/unpressurized physical measurement and mockup testing. **Blocked:** assertions that unidentified fittings/glass are fit for methane service, any improvised silica/glass pressure proof, methane flow or pressurized operation without qualified system, independent engineering review and written institutional authorization. The N2 environmental housing is not a methane pressure vessel.

## Existing evidence
See `docs/revb/rev_b_decision_report.md`, `docs/revb/thermal_stage_report.md`, `docs/qualification/EVIDENCE_REGISTER.json`, `docs/qualification/QUALIFICATION_ROADMAP.md`. Existing vendor-specific pressure gate PB-01 addresses *legacy* TSU silica and is not a KIMBLE Rev B pressure qualification.

All new physical tests must use real original observations; software CI cannot grant authorization.