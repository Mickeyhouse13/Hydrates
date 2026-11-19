# Rev B ECR — existing laboratory T-junction supersedes modeled IDEX P-712

Decision recorded 2026-11-18 from project owner: **use existing laboratory T-junction; remove IDEX P-712 as selected hardware.** Use **manufacturer-published dimensions and their stated tolerances** as the engineering CAD basis for every identified commercial component. The laboratory tee's make/model is not yet identified, so no tee manufacturer drawing can presently be assigned; do not invent it.

## Design instructions
- Preserve gas and water as independent feed streams that meet at a T-junction, but in the **active Rev B assembly** remove the specific IDEX P-712 solid, nuts and assumed port dimensions/connection from the selected-design pathway.
- Until the tee manufacturer/model is identified, substitute a clearly labeled **EXISTING_LAB_TEE — GEOMETRY UNVERIFIED** placeholder in diagrams and CAD; never present it as an interference-cleared, pressure-qualified, fabrication-ready component.
- Supersede P-712-specific port sizes, catalog pressure rating, dead volume, IDEX transition adapter proposals, vendor prices, and dimensions as design assumptions. The reference analyses may remain labeled historical.
- Glass selection remains Rev B KIMBLE 34500-99 borosilicate, nominal OD envelope 1.9–2.2 mm, 100 mm long, based on manufacturer dimensions; receiving inspection is a later acceptance step, not a prerequisite for preliminary CAD. No assertion that the lab tee directly fits it.
- Rev B custom thermal stage is NOT Linkam CAP500. Legacy TSU100375 silica design and V0.2 Bambu dummy mockup must stay distinctly identified.
- Propagate through source-driven CAD, BOM, rendered assemblies, fitting schematic, manifold dead-volume calculation, clearance/interference tests, engineering portal and physical qualification paperwork. Regenerate derived outputs from source, preserving hashes/traceability.

## Manufacturer-first engineering and later receiving inspection
First identify the installed laboratory tee's manufacturer and model (photo/nameplate or lab inventory is sufficient to identify it), then use the **official manufacturer technical drawing** for body envelope, port spacing/orientation, interface dimensions, materials, rated service conditions and tolerances. Do not substitute hand-estimated dimensions when a manufacturer drawing exists. For the selected KIMBLE 34500-99, use the catalog OD envelope **1.9–2.2 mm** and nominal length **100 mm** for initial CAD tolerance sweeps. Upon receiving/assembling physical hardware, inspect relevant as-built dimensions and fit as an acceptance check; these measurements do not prevent preliminary CAD. Establish every manufacturer-supported seal and complete system pressure boundary separately before pressure use.

## Qualification distinction
**Not blocked:** engineering design and institutionally permitted nonhazardous/unpressurized physical measurement and mockup testing. **Blocked:** assertions that unidentified fittings/glass are fit for methane service, any improvised silica/glass pressure proof, methane flow or pressurized operation without qualified system, independent engineering review and written institutional authorization. The N2 environmental housing is not a methane pressure vessel.

## Existing evidence
See `docs/revb/rev_b_decision_report.md`, `docs/revb/thermal_stage_report.md`, `docs/qualification/EVIDENCE_REGISTER.json`, `docs/qualification/QUALIFICATION_ROADMAP.md`. Existing vendor-specific pressure gate PB-01 addresses *legacy* TSU silica and is not a KIMBLE Rev B pressure qualification.

All new physical tests must use real original observations; software CI cannot grant authorization.