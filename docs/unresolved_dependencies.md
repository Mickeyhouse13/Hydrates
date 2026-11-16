# MH-100 Rev A — Unresolved dependencies register (updated 2026-11-10, Phase 6)

Status: OPEN = waiting on an external fact; DECISION = a design choice not yet made; TRACKED = known limit of an analysis. Nothing marked OPEN may be filled with assumed hardware.

| # | Item | Type | What is known | What closes it | Blocks |
|---|---|---|---|---|---|
| 1 | Molex TSU100375 finished OD, coating tolerance | **CLOSED 2026-11-15** (Molex written reply) | 363 ± 10 µm includes the coating; glass target OD 333 µm (tolerance not stated; coating tolerance not stated) | — | groove, ferrule, bore and seal now need only design, not supplier data |
| 2 | Minimum bend radius, compatible pressure-sealing method | **PARTLY CLOSED 2026-11-15**: bend radius 42.1 mm (40 kpsi, lifetime; Molex) | sealing method and assembly pressure rating still OPEN; 100 kpsi proof test is a flaw screen, not a rating | fitting supplier + qualification test | fittings, pressure rating (routing now unblocked) |
| 3 | Installed live-video camera (model, sensor, pixel size), relay magnification | OPEN (lab) | HORIBA standard config has a USB colour camera (manufacturer reference only) | label/manual of the installed system | FOV, µm/px, Nyquist |
| 4 | Bright-field / transmitted illumination hardware, condenser NA and distance | OPEN (lab) | Abbe condenser in the HORIBA standard config (reference only) | identify the installed condenser | slot/aperture sizing (Phase 6 §4) |
| 5 | Raman/video synchronisation, camera trigger, simultaneous acquisition | OPEN (lab) | manual supports mode switching only; simultaneity UNVERIFIED | test on the installed system | acquisition architecture |
| 6 | LabSpec 6 automation: Script/ActiveX licence and availability; Python control | OPEN (HORIBA) | VBS scripting and ActiveX documented; Python only for the separate EzSpec-SDK; Python control of LabSpec 6 NOT documented | ask HORIBA; test | any scripted acquisition |
| 7 | Whether the historical Raman system is installed; installed laser wavelength and power at the sample | OPEN (lab) | published 532 nm, 48 mW source (Chen 2017) only | label + power meter | laser heating, 50× compatibility |
| 8 | Olympus MPlanN dimension drawing and OFN | OPEN (Evident) | WD 10.6 mm, NA 0.25 published; envelope is a Ø31 placeholder | manufacturer drawing | barrel clearance, lid port |
| 9 | Independent equilibrium validation (CSMGem) | OPEN | P2F Klauda–Sandler validated vs Böttger 2016 and Chen 2017 | CSMGem comparison | "verified" status of predictions |
| 10 | TEC selection: manufacturer **performance curves** | PARTLY CLOSED (TEC curve milestone) | Same Sky CP50141/CP35147/CP20151 curves extracted from the official PDFs (`config/tec_curves`, `docs/tec_selection_curves.md`); CP20151 curves disagree with its own table (70 vs 66 K); design cases partly below the lowest drawn current (20 % of Imax) and below the 27 °C curve set; Tark curves remain graphic | bench I–V–Q map at 0.2–1.5 A, Th 15–27 °C; written Same Sky clarification for CP20151 | TEC, lead gauge, connector, controller |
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
| 21 | TEC curves digitised for the 15×15 candidates | CLOSED 2026-11-10 (see #10); remaining mounting/preload design is #28 | curves extracted from the official PDFs | — | — |
| 22 | Hot-side cold plate resistance at 25–100 mL/min; plate under 40 mm; coolant loop (pump, chiller/radiator, fittings) | OPEN (vendor/measurement) | Koolance PLT-UN40F 0.044 K/W only at 5 L/min; no other vendor datasheet found | vendor curve or measurement; smaller plate search | hot-side design |
| 23 | Observed LabSpec 6 configuration: physical status of the 532/633/785 nm lasers, power at the sample, camera behind the video controls | OPEN (lab) | software drop-down only; `x50_Nir` selected with 532 nm displayed (not evidence of suitability) | physical identification, power meter | laser configuration, 50×/785 candidate |
| 24 | TE Technology controller model, sensor type, TEC rating, protocol; Lavolta BPS-305 function | OPEN (lab) | observed software screen (10.00 / 9.82 °C, address 99, COM9, −0.8 %); BPS-305 nominal 0–30 V, 0–5 A | label/manual; trace the wiring | reuse of existing thermal hardware |
| 25 | Optical validation of 50×/785 nm: focus, cover correction collar, transmission, interference | OPEN (physical test) | x50_Nir range 700–1300 nm contains 785 and its 1016.8 nm Stokes line; 532/633 nm outside | physical checks | 50× lid insert |
| 26 | Vent and seal design: restrictor vent, penetration seals (all unsealed in the CAD: 83 mm²), plug clearances | DECISION | Pe-based requirements: ≥72/36/23 µm clearance at 5/20/50 Pa; vent C 6.9e-7/1.5e-7/4.6e-8 m³/s/Pa | design + leak test | enclosure drawings |
| 27 | Supplier-backed items not yet researched: PT100 sensors, PEEK stock, sapphire windows, capillary fittings, video cameras | OPEN | none | research with datasheets | BOM completeness |

## Added in the TEC curve milestone (2026-11-10)
| # | Item | Type | What is known | What closes it | Blocks |
|---|---|---|---|---|---|
| 28 | **TEC compression/mounting load path:** the datasheets state assembly compression 1 MPa (225 N per 15×15 mm module; 675–900 N for 3–4 modules) | OPEN (design + manufacturer) | Phase 6 springs (Ø4 × 5 mm) cannot supply it; T2 carries the cartridge by gravity on PEEK adjusters (≈5 N/µm, creep); a hold-down path is both a thermal bridge and a focus datum; the table column of the 1 MPa entry is ambiguous | Same Sky confirmation of the minimum compression with/without interface material; a designed load path | T2 benefit, springs, adjusters, TEC sign-off |
| 29 | Current resolution/stability of the module drive: 0.02–0.08 K per mA at the operating points (≈ 0.3 mA for 10 mK, 3 × CP50141) | OPEN (controller) | TE Technology controller model/resolution unidentified; role of the Lavolta BPS-305 unverified | identify the controller output stage; measure current noise and rail-temperature noise | temperature-stability claims |
| 30 | Coolant temperature stability: ≈ 0.3–0.5 W of module power and ≈ 1 K of hot-face temperature per 5 K of coolant | OPEN (design) | coolant source and plate-to-coolant resistance at 25–100 mL/min unknown (see #22) | chiller/loop selection and measurement | hot-side design |
| 31 | Measured cold-side load: design values 0.51–0.93 W (1.5 × the budget at each rail temperature; 0.84 W was the 2 °C value, not the bound for the coldest case) | OPEN (measurement) | all budget inputs assumed; no calorimetry | calorimetric measurement | TEC sizing margin |
| 32 | Rail geometry for the module layout: 3–4 abutting 15×15 mm modules meet a 0.05 K visible-axial criterion on the 12×4 mm rail; 1–2 modules need a thicker rail (≈ 9.4 / 4.6 mm) | DECISION | criterion chosen here (5 % of a 1 K step) | owner decision on the uniformity requirement and rail thickness | CAD rail, TEC envelope |

## Added in the 2026-11-15 review
| # | Item | Type | What is known | What closes it | Blocks |
|---|---|---|---|---|---|
| 33 | In-capillary water contact angle of the TSU silica bore after the chosen cleaning protocol | OPEN (measurement) | glass capillary 41° → 5° after O₂ plasma (arXiv:1202.6582); fused-silica value at P, T under CH₄ not found | measure (meniscus angle in the capillary) | wettability claims, film/holdup interpretation |
| 34 | Methane hydrate film lateral growth rate on a gas–water interface at 2.5–10 K (Kitamura & Mori 2013) | OPEN (literature, paywalled) | abstract only; reviews report initial rates of hundreds of µm/s (NOAA review citing Freer 2001); Chen 2017 3.1–196.3 µm/s remains the benchmark | obtain the paper's data table | 5 K growth extrapolation check |
| 35 | Measured enclosure dew point under purge | OPEN (measurement) | requirement ≤ −5 °C for case C (`humidity_dewpoint.md`); model in `moisture_balance.py` | hygrometer in the enclosure | optics at rail ≈ 0 °C |

| 36 | PEEK carrier temperature (sets how much hydrate-capable capillary lies outside the view, ≈ carrier + 1 mm per side) | OPEN (measurement) | wall returns to ambient within 10 mm (fin model, h_o assumed) | thermocouple on a carrier | induction-time bias |
| 37 | Outlet cold tail at higher liquid flows: fluid stays below T_eq for 1.4–7 cm past the rail at 20–80 µL/min | DECISION | `capillary_routing.md` §4; negligible at ≤ 5 µL/min | cap Q_l, or heat the outlet span on the capillary | plugging outside the view |
| 38 | Fitting choice sets engagement length and L_min (≈ 164 mm with assumed clearances; 200 mm retained) | DECISION | `capillary_routing.md` §5 | fitting selection (Inner-Lok rating query to Molex pending) | final cut length |

| 39 | Gas-feed architecture | **PROPOSED 2026-11-16** (`fluidic_schematic.md`): regulator → MFC (0.014–0.7 sccm, PN100) → NC shut-off → check → 0.25 mm × 0.3 m line → tee; BPR (zero-flow) sets P; ISCO water only | owner acceptance; vendor confirmation of MFC wide-open flow and BPR pilot resolution | all operation, safety |
| 40 | Release safety | **PROPOSED 2026-11-16**: with the schematic's 14.7 µL gas volume at pressure a full vent is 26 % of the enclosure LFL and a wide-open MFC (0.7 sccm) is 13× below the purge-dilutable leak; trips A–D and relief at 88 bar defined | lab safety review; CH₄ sensor and extraction confirmed | first methane run |
| 41 | Stopped-flow at constant pressure | **PROPOSED 2026-11-16**: V-1 closed, BPR at zero flow, ISCO water pump in constant-pressure mode makes up 7 nL per covered bubble (1.8 % of the charge) instead of a 0.28 K loss | protocol acceptance; ISCO constant-pressure stability at nL displacement | subcooling accuracy |
| 42 | Campaign size: ≈ 150 runs per condition for a ±20 % mean induction time; memory-effect reset protocol | DECISION | `induction_statistics.md` | choose precision target; define water renewal / reset hold | schedule, cartridge cycle life |
| 43 | ΔP trip level and pump pressure limit as run-termination logic | DECISION | `detection_limits.md`: onset is optical; ΔP is binary plug detection | control logic | run automation |

No fabrication-ready drawings will be issued until the mechanical, optical, thermal and pressure acceptance criteria are satisfied.
