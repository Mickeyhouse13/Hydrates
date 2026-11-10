# MH-100 Rev A — Unresolved dependencies register (updated 2026-11-10, Phase 6)

Status: OPEN = waiting on an external fact; DECISION = a design choice not yet made; TRACKED = known limit of an analysis. Nothing marked OPEN may be filled with assumed hardware.

| # | Item | Type | What is known | What closes it | Blocks |
|---|---|---|---|---|---|
| 1 | Molex TSU100375 finished OD (363 ± 10 µm provisional), coating tolerance | OPEN (supplier) | table + Polymicro drawing support 363 coated; no written confirmation | written Molex confirmation | groove, ferrules, bores, seals |
| 2 | Minimum bend radius, compatible pressure-sealing method | OPEN (supplier) | none; 100 kpsi proof test is not a pressure rating | Molex / fitting supplier | fittings, routing, pressure rating |
| 3 | Installed live-video camera (model, sensor, pixel size), relay magnification | OPEN (lab) | HORIBA standard config has a USB colour camera (manufacturer reference only) | label/manual of the installed system | FOV, µm/px, Nyquist |
| 4 | Bright-field / transmitted illumination hardware, condenser NA and distance | OPEN (lab) | Abbe condenser in the HORIBA standard config (reference only) | identify the installed condenser | slot/aperture sizing (Phase 6 §4) |
| 5 | Raman/video synchronisation, camera trigger, simultaneous acquisition | OPEN (lab) | manual supports mode switching only; simultaneity UNVERIFIED | test on the installed system | acquisition architecture |
| 6 | LabSpec 6 automation: Script/ActiveX licence and availability; Python control | OPEN (HORIBA) | VBS scripting and ActiveX documented; Python only for the separate EzSpec-SDK; Python control of LabSpec 6 NOT documented | ask HORIBA; test | any scripted acquisition |
| 7 | Whether the historical Raman system is installed; installed laser wavelength and power at the sample | OPEN (lab) | published 532 nm, 48 mW source (Chen 2017) only | label + power meter | laser heating, 50× compatibility |
| 8 | Olympus MPlanN dimension drawing and OFN | OPEN (Evident) | WD 10.6 mm, NA 0.25 published; envelope is a Ø31 placeholder | manufacturer drawing | barrel clearance, lid port |
| 9 | Independent equilibrium validation (CSMGem) | OPEN | P2F Klauda–Sandler validated vs Böttger 2016 and Chen 2017 | CSMGem comparison | "verified" status of predictions |
| 10 | TEC selection: manufacturer **performance curves** | TRACKED | rated points for 4 candidates; linear model; curves not extracted; two candidates UNVERIFIED snippets | pull datasheet curves for 10–15 mm modules and rerun the matrix | TEC, lead gauge, connector, controller |
| 11 | Wiring gauge, connectors, heat-rejection hardware (pump, chiller/radiator, cold-plate channels, thermal interfaces) | DECISION | requirements follow the TEC; coolant ΔT/flow table done | after #10 | electrical/hot-side drawings |
| 12 | T2 confirmation: PEEK creep, adjuster tolerance chain, ball/seat repeatability, carrier heat gain (isothermal bound) | TRACKED | T2 costs +22 % cold load and ≈7 µm focus drop (Phase 6 §1) | measurement | freezing T2 |
| 13 | Transmitted-light architecture (O1 ledge slot vs O2 sapphire insert, split TEC) | DECISION | O2 sound, O1 doubles the contact offset; no CAD change yet | thermal architecture decision + condenser data (#4) | any slot in the TEC/plate |
| 14 | 50× objective: focus, WD, cover correction, interference, 532 nm suitability | OPEN (physical test) | 0.06 mm spare clearance is NOT acceptable/validated | physical checks | 50× lid insert |
| 15 | Seals: gasket compression/material, notch plugs, penetration seals, vent/overpressure layout | DECISION | moisture balance gives allowable gaps (308 µm outflow / 66 µm diffusion-only at −20 °C) with assumed D, RH, purge ppmv | leakage test, material selection | enclosure drawings |
| 16 | Dry-contact conductance, fluid–rail offset (≈2.2 K calculated) | OPEN (measurement) | Monte Carlo, ASSUMED 50 µm film | measurement | subcooling accuracy |
| 17 | Cartridge details: clamp fasteners, adjuster thread/lock/range, spring rate and preload, carrier–rail joint | DECISION | geometry concept only | detailed design after #1, #10 | fabrication drawings |

## Added in Phase 7 (2026-11-10)
| # | Item | Type | What is known | What closes it | Blocks |
|---|---|---|---|---|---|
| 18 | Fluid–rail offset: contact seating (wedge 0.3–1.0 K vs uniform-film 2.2 K model) | OPEN (measurement) | both are models; Monte Carlo 0.34 ± 0.08 K with ASSUMED distributions | in-situ calibration (ice melting point; hydrate dissociation at known P) | any subcooling claim below ±0.5 K |
| 19 | Subcooling uncertainty inputs: transducer range/accuracy actually installed, PT100 calibration, TE Technology controller regulation | OPEN (lab) | published WIKA 207 bar/±0.5 % (historical); controller regulation assumed 0.10 K; observed 0.18 K setpoint-to-reading gap is one sample | identify and characterise | 1 K subcooling work |
| 20 | Equilibrium model bias (P2F +0.17 K vs Böttger, −0.02 K vs Chen) | TRACKED | sign unsettled; kept as uncertainty | CSMGem / own dissociation data | subcooling accuracy |
| 21 | TEC curves digitised for the 15×15 candidates (Same Sky cp50.pdf / cp35.pdf / cp20.pdf) and mounting/preload design | OPEN (owner/vendor) | ratings from manufacturer pages; Tark curves only as graphs (endpoints read by eye) | supply curve tables or machine-readable PDFs | TEC selection |
| 22 | Hot-side cold plate resistance at 25–100 mL/min; plate under 40 mm; coolant loop (pump, chiller/radiator, fittings) | OPEN (vendor/measurement) | Koolance PLT-UN40F 0.044 K/W only at 5 L/min; no other vendor datasheet found | vendor curve or measurement; smaller plate search | hot-side design |
| 23 | Observed LabSpec 6 configuration: physical status of the 532/633/785 nm lasers, power at the sample, camera behind the video controls | OPEN (lab) | software drop-down only; `x50_Nir` selected with 532 nm displayed (not evidence of suitability) | physical identification, power meter | laser configuration, 50×/785 candidate |
| 24 | TE Technology controller model, sensor type, TEC rating, protocol; Lavolta BPS-305 function | OPEN (lab) | observed software screen (10.00 / 9.82 °C, address 99, COM9, −0.8 %); BPS-305 nominal 0–30 V, 0–5 A | label/manual; trace the wiring | reuse of existing thermal hardware |
| 25 | Optical validation of 50×/785 nm: focus, cover correction collar, transmission, interference | OPEN (physical test) | x50_Nir range 700–1300 nm contains 785 and its 1016.8 nm Stokes line; 532/633 nm outside | physical checks | 50× lid insert |
| 26 | Vent and seal design: restrictor vent, penetration seals (all unsealed in the CAD: 83 mm²), plug clearances | DECISION | Pe-based requirements: ≥72/36/23 µm clearance at 5/20/50 Pa; vent C 6.9e-7/1.5e-7/4.6e-8 m³/s/Pa | design + leak test | enclosure drawings |
| 27 | Supplier-backed items not yet researched: PT100 sensors, PEEK stock, sapphire windows, capillary fittings, video cameras | OPEN | none | research with datasheets | BOM completeness |

No fabrication-ready drawings will be issued until the mechanical, optical, thermal and pressure acceptance criteria are satisfied.
