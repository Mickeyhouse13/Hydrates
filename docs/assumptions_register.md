# Assumptions Register

| ID | Assumption | Value | Status | Action to close |
|---|---|---|---|---|
| A1 | Operating pressure (absolute) | 50 bar | assumed | sweep 30–80 bar |
| A2 | Fluid temperature | 5 °C = **1.57 K subcooling at 50 bar, not 5 K** | assumed | pick T from subcooling table |
| A3 | CH₄ feed, std. 0 °C/1 atm | 0.1 sccm | assumed | confirm MFC reference T |
| A4 | Water feed | 1 µL/min | assumed | — |
| A5 | CH₄ Z | CoolProp 0.891 | model | ignores water/hydrate |
| A6 | Interfacial tension | **0.0667 N/m at 50 bar, 5 °C** (σ = 0.07338 − 1.332×10⁻³·P[MPa] − 6.46×10⁻⁵·(T − 278.15)) | **SOURCED 2026-11-15**: weighted fit to Yasuda, Mori & Ohmura 2016 (57 pts, rms 0.7 mN/m); hydrate-region states are an extrapolation of the hydrate-free interface | — |
| A7 | k fused silica | 1.4 W/m·K | textbook, unsourced | cite |
| A8 | k Teflon AF | 0.1–0.25 W/m·K | assumed range | grade unknown; cite |
| A9 | Full-circumference wall contact | — | best case | groove contact partial |
| A10 | TSU finished OD (ACTIVE) | 363 ± 10 µm finished coated OD; coating 15 µm/side (tolerance unspecified); silica OD 333 µm and silica wall 116.5 µm DERIVED; ID 100 ± 4 µm | **SUPPLIER-CONFIRMED** 2026-11-15 (Molex written reply to the owner): 363 ± 10 µm includes the coating; glass target OD 333 µm; min. bend radius 42.1 mm (40 kpsi, lifetime); 100 kpsi proof test is a flaw screen, ≠ allowable or internal-pressure rating | sealing method; pressure rating of the assembly; glass-OD tolerance |
| A10-sup | SUPERSEDED interpretation (preserved, NOT active) | 363 µm = bare silica → finished 393 µm (silica 363) | Removed from the active Rev A configuration; kept only as the legacy `od_scenario="B"` sensitivity switch | — |
| A11 | Hydration number 5.75 | ideal | P2F gives 6.0–6.2 at 30–80 bar | — |
| A12 | Chen rates 3.1–196.3 µm/s | published | silicon chip, annular flow; apparatus dependent | not transferable |
| A13 | Equilibrium model | P2F Klauda–Sandler, pure CH₄/water | checked vs Böttger (+0.17 K) and Chen; CSMGem open | CSMGem |
| A14 | Heat of formation | 436.5 kJ/kg = 52.2 kJ/mol CH₄ | cited via Chen/ESI (Sloan & Koh) | read primary |
| A15 | Homogeneous two-phase ΔP | — | superseded by slug friction + Bretherton cap term (3.58 (3Ca)^(2/3) σ/r, corrected 2026-11-15) in `design/study.hydro` | measured ΔP vs bubble count |
| A16 | C_m for Chen eq. 10 | from Table 2 β_B (ESI S9) | **closed**: 4 K/1 K agree within 2 %; matches stated ΔC at 60 bar | — |
| A17 | Objective WD | 4.35–5.09 mm (Evident official); Edmund 3.76–4.50 conflicts | open conflict | official drawing |
| A18 | WD at 0.5 mm cover | 4.78 mm | linear interpolation of endpoints | WD-vs-cover curve |
| A19 | Cone geometry | air cone from focus, zero air gap | conservative | refraction model if needed |
| A20 | Barrel envelope | Ø31.0 mm cylinder, 40.5 mm long | Edmund spec; nose profile unknown | manufacturer drawing |
| A21 | Wall-film blockage | uniform film 10–30 µm | geometric illustration only | measure |
| A22 | Chen Le upper bound 207 | not reproduced | D at subcooled T presumed | note only |
| A23 | Enclosure gas h_amb | 5–30 W/m²K (design 10) | ASSUMED | measure/model purge flow |
| A24 | Groove contact: arc 30–120° (design 60°), film 50 µm, dry N₂ k 0.024 | ASSUMED | measure contact; select paste/pad |
| A25 | Thermal paste/pad k | 1–3 W/m·K | ASSUMED, unsourced | cite product |
| A26 | Insulation k | 0.03–0.25 W/m·K | ASSUMED (material not selected) | select material |
| A27 | Cold-side heat-leak areas | 17.1 cm² exposed + 12.1 cm² x 7 mm insulation | from CAD envelope | refine with real parts |
| A28 | Cu 390, Al 200 W/m·K; densities, cp; E_silica 73 GPa; CTEs | textbook, unsourced | cite |
| A29 | Cover-retention minimum | 0.5 mm | placeholder | mechanical design |
| A30 | Enclosure end notches | open-top, unsealed | provisional | notch seal design |
| A31 | Insulation: 6 mm ArmaFlex, k 0.036 W/m.K (supersedes A26) | DECISION (user) | grade and installation to verify | confirm |
| A32 | Enclosure heat transfer from correlations, not a fixed h (supersedes A23): Churchill-Chu natural, laminar flat-plate forced, outside natural plus radiation | model | textbook correlations at small scales | measure |
| A33 | Shell k 0.2 W/m.K, wall 2 mm, lid 1.5 mm, emissivity 0.9, glass k 1.4 | ASSUMED | select materials |
| A34 | Leak ingress equivalent 0.0005-0.05 sL/min of 22 C, 50 % RH air; well mixed; no adsorption or seal diffusion | ASSUMED | seal design and leak test |
| A35 | Frame cold fraction 1.0 (bare Al frame at rail temperature) or 0.25 (isolated) | ASSUMED | frame design |
| A36 | Product-page net weight 0.198 read as g/m; silica 2200 kg/m3, Teflon AF 1600-2200 kg/m3 | ASSUMED | Molex clarification |
| A37 | PEEK k 0.29 W/m.K (decision); E 3.6 GPa, CTE 47e-6/K, nu 0.4 | baseline / ASSUMED | grade to verify |
| A38 | Fasteners: M2 stress area 2 mm2; stainless k 15, titanium 6.7, PEEK 0.29, nylon 0.25 W/m.K | ASSUMED | fastener selection |
| A39 | Wiring: 3 PT100 x 4 AWG36 + 2 TEC AWG22 copper leads, 100 mm | ASSUMED | wiring design |
| A40 | Structure at ambient (22 C) for the support-path load; emissivities 0.1 (frame), 0.9 (lid), 0.8 glass | ASSUMED | measure |
| A41 | Objective nose profile unknown: conservative 31 mm cylinder vs hypothetical 25 deg cone for oblique access | UNKNOWN | manufacturer drawing |
| A42 | Camera aperture 10 mm at 60 mm WD, oblique angle 72 deg, LED beam 3 mm at 45 mm | placeholders | camera/lens selection |
| A43 | 10x objective OFN 22 mm for FOV arithmetic only | ASSUMED | datasheet |
| A44 | Example sensor 1920x1200, 3.45 um pixel, 8 bit (data budget only) | EXAMPLE, not a selection | camera identification |
| A45 | TEC modelled from rated Imax/Vmax/Qmax/dTmax (linear model) | APPROXIMATE | curves not extracted; two candidates UNVERIFIED snippets; manufacturer curves |
| A46 | Hot-face to coolant resistance 0.35 K/W (interface 0.10 + plate 0.25); cold-face interface 0.10 K/W | ASSUMED | cold plate and interface design |
| A47 | Design margin 1.5 on the cold-side budget | ASSUMED | measured load |
| A48 | T1/T2 alignment tolerance chains (TEC ±0.1 mm, interface ±0.05 mm; ball-seat 3 µm, thread backlash 10 µm) | ASSUMED | datasheets / measurement |
| A49 | Carrier exposed-face heat gain as an isothermal-cold upper bound, h 3 W/m²K | UPPER BOUND | model of the PEEK carrier temperature |
| A50 | Ledge-slot contact arc 30° total (two edge lines); sapphire k 32 W/m·K | ASSUMED | contact test; sapphire grade/orientation |
| A51 | Condenser NA (0.10 / 0.25 / 0.65), field ≈ 0 across the capillary | PARAMETER; installed condenser UNKNOWN | identify the condenser |
| A53 | Wedge contact model: capillary lies on the flat groove bottom, δ0 lognormal (median 2 µm, σ_ln 0.8), seating ± side clearance, k_AF U(0.10, 0.25), h_amb U(5, 15); circumferential wall conduction and solid contact ignored | ASSUMED (conservative) | measurement of the offset |
| A54 | Bore convection laminar Nu 4.36, k_w 0.6 W/m·K; no gas slug | ASSUMED | flow regime |
| A55 | Subcooling uncertainty: controller 0.10 K, transducer ±0.5 % of 207 bar, PT100 class A, uniform bounds | ASSUMED | characterisation |
| A56 | Rail profile: 0.4 W distributed gain uniform along the rail, 43 mW per end (carrier upper bound), extraction uniform over the module span | ASSUMED | measurement |
| A57 | Module interface resistances scale as 1/area (0.4 K/W at 15×15); plate-to-coolant 0.25 K/W | ASSUMED | cold plate and interface design |
| A52 | Moisture balance: D 2.5e-5 m²/s, room 22 °C 50 % RH, purge gas 5 ppmv H₂O, lid path 2 mm, Δp cap 200 Pa, notch duct approximated as square | ASSUMED | leak test, gas certificate |
| A58 | Module interface resistance 0.4 K/W per 15×15 mm module (cold and hot), plate-to-coolant 0.10 K/W, coolant rise 1/(2 ṁ c_p) | ASSUMED | cold-plate and interface design |
| A59 | Cold mass 20 J/K (rail 9.9 + frame/cover ≈ 5 + carriers/sensors ≈ 5) for the module time constant and cool-down | ASSUMED | mass of the final assembly |
| A60 | Axial-uniformity criterion: ≤ 0.05 K across the visible 27 mm (5 % of a 1 K step) | CRITERION chosen here | owner requirement |
| A61 | 'Assembly compression 1 MPa' read as the recommended assembly pressure (table column ambiguous) | INTERPRETATION | Same Sky confirmation |
| A62 | CH₄ permeation through dense fused silica | 0 (negligible) | textbook, not quantified | none needed for the tubing decision (`tubing_comparison.md`) |
| A63 | PFA CH₄ permeability | 0.77–5.4 Barrer | BOUNDED: upper = measured O₂ (MIT test report); lower = O₂ × vendor N₂/O₂, CH₄ ≈ N₂ ASSUMED | measured CH₄ value only if PFA is ever used |
| A64 | Teflon AF1600 CH₄ permeability | 145 Barrer | ESTIMATED: AF2400 derived value × datasheet N₂ ratio | not needed: AF2400 alone excludes AF tubing |
| A65 | Water–gas enhancement factor | 1 | ASSUMED (lower bound on water carried by the gas) | not needed: result is 10⁻⁵ of the feed |
| A66 | Fused silica refractive index | 1.458 (n_D) | textbook, unsourced | cite with A7 |
| A67 | Room states for the dew-point margin | 20–25 °C, 30–70 % RH | ASSUMED lab envelope | measure the lab |
| A68 | Hypothetical PFA (1/16 in × 100 µm) and Teflon AF (100/200 µm) tube sizes | — | HYPOTHETICAL; availability not checked | only if a polymer tube is reconsidered |
| A69 | Outside coefficient on the free capillary span | 20–40 W/m²K | ASSUMED (natural convection + radiation, 0.36 mm cylinder) | `capillary_routing.md` fin and cold-tail lengths scale as h^-1/2 and h^-1 |
| A70 | Tool clearance beyond the enclosure wall; fitting engagement | 10 mm; 14 mm (Rev A placeholder) | ASSUMED | fitting selection |
| A71 | Feeds arrive at room temperature | 22 °C | MODELLED (free span ≥ 5 fin lengths, `capillary_routing.md` §4) | replaces the 1–5 K pre-cool basis (review R1) |
| A72 | CH₄ partial molar volume in water v∞ | 35 cm³/mol | ASSUMED (literature order 32–37) | Böttger's own value if the paper is read |
| A73 | Solubility at 278 K | extrapolated 5 K below the Böttger isotherms along 1/T | MODEL (rel. rms 5 % on the data) | Chapoy et al. 2004 low-T data (275–313 K) would close it |
| A74 | Initial hydrate film thickness and bubble length for stopped-flow sizing | 10 µm; 0.71 mm | from Li 2013 (≥ 3 K) and Garstecki scaling | video measurement |
| A75 | Induction-time distribution | exponential (memoryless), independent runs | ASSUMED; Weibull CV sensitivity given | measured distribution per condition |
| A76 | Enclosure gas volume; purge 0.2 sL/min; LFL 4.4 % | ≈ 0.12 L | ESTIMATE from Phase 4b purge cross-section | CAD or measurement |
| A77 | Choked-flow discharge coefficient of a sheared 100 µm bore | 0.6–0.8; capillary friction ignored (upper bound) | ASSUMED | not needed: any plausible value gives seconds to the LFL |
| A78 | Gas-side volumes at pressure (lines, pump cylinder) | 0.8 µL – 65 mL cases | ILLUSTRATIVE; real schematic not yet drawn | fluidic schematic |
| A79 | Hydrate–water optical contrast; minimum detectable film = 3 px or Rayleigh | — | ASSUMED detection rule | test images of a known film |
| A80 | Gas volume at pressure downstream of MFC-1 | 14.7 µL (0.25 mm ID × 0.3 m) plus component internals (not yet counted) | SCHEMATIC ASSUMPTION | component internal volumes once selected |
| A81 | MFC-1 wide-open flow ≤ a few × 0.7 sccm | — | ASSUMED (valve Cv not published on the catalogue page) | vendor |
