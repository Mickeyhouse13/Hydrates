# Hydrates

> **Current source of truth (2026-11-18):** [Design baseline and actual software integration status](docs/design_baseline_and_integration.md). The V0.2 single-TEC, 50x print mockup and the Rev A T2/10x engineering concept are different configurations. Real microscope, thermal, pressure and glass qualifications are NOT granted; the web app is read-only and hardware adapters remain unverified in the lab.

Parametric 3D design, engineering calculations, and simulation of a continuous-flow methane-hydrate microreactor featuring UV-transparent fused-silica capillaries, temperature-controlled cooling, extended optical observation, and in situ Raman spectroscopy.


## V0.2 Bambu Studio print preparation (NONFUNCTIONAL ONLY)

The current 3D-print handoff is version-controlled in
[outputs/prototype_v0_2/BAMBU_HANDOFF](outputs/prototype_v0_2/BAMBU_HANDOFF),
with a complete [GitHub ZIP](outputs/prototype_v0_2/MH100_V02_Bambu_Studio_Handoff.zip).
It is generated reproducibly using [scripts/build_bambu_handoff.py](scripts/build_bambu_handoff.py)
and the [Bambu CI workflow](.github/workflows/bambu-v02-handoff.yml).
[Release gates and print-run instructions](docs/prototype_v0_2/GITHUB_PRINT_HANDOFF.md)
are authoritative: generic unsliced 3MF geometry is NOT a verified Bambu slice, the
printer-specific V0 release is PENDING, and no pressure, methane, TEC preload,
functional cooling, or optical glass retention is authorized.

## MH-100 Rev A at a glance

![MH-100 Rev A complete reactor (CAD render)](outputs/renderings/fig01_assembly_isometric.png)

*Rendered from the committed STEP parts (10x MPlanN primary, T2 cartridge, Scenario A capillary). Provisional design, not fabrication-ready. Interface corrections after the design review (capillary seating, cover clearance, TEC load path, pressure boundary): [docs/rev_a_interface_review.md](docs/rev_a_interface_review.md). Full visual review: [docs/MH100_RevA_3D_Design_Review.pdf](docs/MH100_RevA_3D_Design_Review.pdf); component status: [docs/MH100_component_schedule.md](docs/MH100_component_schedule.md); GLB: `outputs/renderings/MH100_RevA_assembly.glb`.*

| Figure | File |
|---|---|
| 1 Assembly (also lid removed, transparent enclosure, and an unlabeled view `fig01d`) | `outputs/renderings/fig01*.png/.pdf` |
| 2 Exploded, numbered to the component schedule | `outputs/renderings/fig02_exploded_assembly.*` |
| 3 Longitudinal section | `outputs/renderings/fig03_longitudinal_section.*` |
| 4 Transverse section + true-scale capillary inset | `outputs/renderings/fig04_transverse_section.*` |
| 5 Optical integration (10x primary, 50x provisional) | `outputs/renderings/fig05_optical_integration.*` |
| 6 Flow and instrumentation diagram | `outputs/renderings/fig06_system_diagram.*` |

Regenerate everything: `PYTHONPATH=src python -m mh100.viz.build_renderings` (needs CadQuery; `MH100_SS=1` for quick previews). STEP stays authoritative.

**What it looks like.** A 120 x 70 mm base carrying a grooved copper cold rail (60 mm) with a 200 mm removable fused-silica capillary (100 um ID, 333 um silica OD, 363 um coated OD provisional), a 6 mm insulated sealed enclosure and a lid with an objective port (30 x 8 mm preliminary opening); TEC and a liquid-cooled hot-side plate sit under the rail.

**How methane and water enter and leave.** Methane and water are metered separately (historical Chen et al. pumps), meet in a tee, flow +X through the capillary, then through a warm downstream block to the back-pressure regulator and an approved vent (BPR, pumps and vent are outside the CAD; the vent/relief protection is undesigned).

**Where hydrates form.** In the 50 mm cooled length of the capillary lying in the rail groove, under the 30 mm observation opening.

**How the capillary is cooled.** Dry contact with the copper rail (the capillary rests on the groove floor; a thin N2 gas wedge carries the heat; no liquid or grease), cooled by TEC modules whose hot side is rejected to a liquid cold plate. TEC module, pump and chiller are not selected.

**How temperature is measured.** Three PT100s on the rail (inlet, mid = control, outlet) measure RAIL temperature. Fluid temperature = rail + an offset that is predicted (0.14-0.45 K for the capillary seated on the groove floor, depending on the support strategy and the unmeasured contact gap; 2.2 K for the original uniform-film assumption) but not measured: calibration is required.

**How Raman observes nucleation and growth.** A Raman microscope with a 10x MPlanN objective (10.6 mm WD) looks down through the lid window and cover glass at the capillary; video runs in parallel. The 50x objective is provisional only (1.06 mm front-lens margin, not validated); the microscope field of view is unknown.

**How the capillary is removed and replaced.** It is a cartridge on PEEK end carriers seated on three ball-end adjusters (kinematic); lift the lid, release the retaining frame/cover and lift the cartridge out. Clamp and fitting details are undesigned.

**How it improves on the Linkam CAP500 (design intent, not demonstrated).** CAP500 documented limits: controlled length <= 50 mm, OD <= 0.6 mm, 7.8 mm working distance, 0.1 C readout, no pressure rating. Rev A targets higher pressure operation, continuous methane-water flow, and a defined 10.6 mm working-distance optical path.

**Unfinished / unvalidated.** No part is fully modelled (see the schedule). Open fabrication blockers are listed in the interface review (Molex OD and rating, groove/pad/cover-seat drawings, TEC compression path and clamp bridge, cold-plate channels, pressure boundary and relief, enclosure relief and vent, contact calibration, facility safety review). Not modelled: ferrules and pressure seals, cold-plate channels, TEC modules and their compression path, fasteners, wiring and controller, sapphire/transmitted-light path, pumps/BPR/vent, microscope hardware, restrictor vent and relief. Unvalidated: capillary OD and groove, fluid-temperature offset, liquid-film thickness, 50x configuration, pressure rating.


**Physics-driven design (next milestone, no CAD change yet):** [docs/physics_design/00_index.md](docs/physics_design/00_index.md) - requirements matrix, governing equations, geometry optimisation, multiphysics uncertainty, contact / cover / modular cartridge, mixing and operating modes, thermal / TEC justification, pressure-boundary requirements, supplier register and the CAD design-change specification. Regenerate with `PYTHONPATH=src python -m mh100.validation.physics_design`.

**Review 2026-11-15 (branch `review/tubing-humidity-reconcile`):** [docs/review_2026-11-15.md](docs/review_2026-11-15.md) - test run, spot-checks, findings; brief §3.2 closed as a model in [docs/tubing_comparison.md](docs/tubing_comparison.md) (Teflon AF tubing excluded by CH4 permeation, TSU100375 retained) and §8.13 in [docs/humidity_dewpoint.md](docs/humidity_dewpoint.md). Regenerate with `PYTHONPATH=src python -m mh100.validation.tubing_humidity_report`. Follow-up: σ sourced (Yasuda 2016), Bretherton cap term corrected (2×), feed sensible load from room temperature, and capillary routing/length from the Molex bend radius in [docs/capillary_routing.md](docs/capillary_routing.md) (`python -m mh100.validation.routing_report`). 2026-11-16: six further gaps closed by calculation — [stopped flow](docs/stopped_flow.md), [induction-time statistics](docs/induction_statistics.md), [methane release safety](docs/safety_release.md), [solubility](docs/solubility.md), [start-up and gas capacitance](docs/startup_dead_volume.md), [detection limits](docs/detection_limits.md) (`python -m mh100.validation.gap_report`); open items #39–43 record the decisions they raise; a [fluidic schematic](docs/fluidic_schematic.md) (`python -m mh100.validation.fluidic_schematic`) proposes the resolution of #39–41.


# MASTER PROJECT BRIEF
---
# 1. PROJECT OVERVIEW

We are developing a custom continuous-flow microreactor for methane-hydrate formation, crystal-growth observation, and in situ Raman spectroscopy.

The platform will use a UV-transparent fused-silica capillary with an external Teflon AF coating, mounted in a purpose-designed, temperature-controlled optical stage.

Our initial capillary selection is:

**Polymicro TSU100375 — 100 µm inner diameter.**

This first model will establish the baseline architecture. Future designs must support changes in capillary diameter, length, optical-window dimensions, cooling configuration, and operating conditions without rebuilding the entire CAD assembly.

The system will combine useful features from:

1. The thermoelectrically cooled methane-hydrate microreactor developed by Weiqi Chen, Bruno Pinho, and Ryan L. Hartman (2017).
2. The commercial Linkam CAP500 temperature-controlled capillary stage.
3. The modular, replaceable-flow-path reactor architecture demonstrated by Coley et al. (2019).

Our objective is not to reproduce these systems or claim an entirely new hydrate measurement principle. It is to develop a better-engineered and more adaptable apparatus for experiments involving continuous gas–liquid flow, controlled methane-hydrate formation, crystal-growth imaging, and Raman characterization.

**Success must be demonstrated quantitatively**, through design calculations, simulations, optical measurements, and experimental validation.

This is a scientific research instrument, not a commercial product at the present stage.

---

# 2. CENTRAL RESEARCH QUESTION

What reactor dimensions, cooling configuration, fluidic architecture, and optical observation geometry are required to reproducibly investigate methane-hydrate nucleation and crystal growth under controlled pressure, temperature, subcooling, and gas–liquid flow conditions?

The engineering design must answer the following questions quantitatively:

- What capillary dimensions are appropriate?
- How long must the cooled section be?
- What flow rates provide suitable residence times and hydrodynamic conditions?
- What are the expected methane and water velocities?
- How do gas holdup, liquid holdup, and wall wettability affect hydrate formation?
- What cooling power and thermal uniformity are required?
- How much hydrate crystal growth can occur during a specified observation period?
- How large must the accessible observation region be?
- Can our Olympus microscope observe the required growth region?
- What pressure losses and blockage risks arise in a 100 µm capillary?
- What connector and capillary-support designs are mechanically feasible?
- How do we control external humidity and prevent condensation?
- Which published results can validate our models?

Do not answer these questions using assumptions alone. Derive equations, identify necessary property data, calculate parameter ranges, and document uncertainty.

---

# 3. DIRECT INSTRUCTIONS FROM PROF. HARTMAN AND PRESENTATION FEEDBACK

The project was presented and discussed in November 2026. The following requirements summarize the meeting feedback.

## 3.1 Observation window and reactor architecture

The audience raised a significant concern about the Linkam CAP500 observation window.

Methane hydrates may nucleate and propagate outside the instantaneous microscope field of view. If the accessible optical region is too small, important nucleation or growth events may not be observed.

Investigate whether a custom stage can provide a larger accessible observation region while retaining the temperature-control advantages of the CAP500.

Two questions must be answered:

1. Does the CAP500 cool only the microscope observation window or a longer section of capillary?
2. How much capillary can be observed simultaneously or through stage movement?

**Important distinction:** The manufacturer's published CAP500 specification describes temperature control of up to a 50 mm capillary section. The microscope field of view and the physical optical window are separate quantities.

A larger window does not automatically increase the microscope's instantaneous field of view.

Evaluate different imaging approaches, including wide-field imaging, lower-magnification observation, optical scanning, and localized high-magnification Raman characterization.

## 3.2 Tubing selection

Compare:

- Uncoated fused-silica tubing.
- PFA tubing.
- Teflon AF tubing.
- Fused silica externally coated with Teflon AF.

Evaluate:

- Inner-wall wettability and contact angle.
- Optical transmission.
- Raman compatibility.
- Mechanical stiffness and fragility.
- Chemical compatibility with methane and water.
- Gas permeability.
- Heat transfer.
- Wall thickness.
- Pressure integrity.
- Commercial availability.
- Suitability for removable high-pressure connections.

The first design must use TSU100375, but the architecture must support alternative tubing sizes in future revisions.

Do not assume that hydrophilic surfaces always promote the preferred hydrate-growth morphology.

In externally coated Type II silica tubing, the water contacts the silica inner wall, not the external Teflon AF coating.

## 3.3 Reactor design calculations

Prof. Hartman specifically emphasized mathematical calculations.

Determine:

- Capillary internal volume.
- Total and cooled reactor length.
- Gas and liquid flow rates.
- Actual volumetric gas flow at operating pressure.
- Residence time.
- Superficial velocities.
- Actual phase velocities and liquid holdup.
- Reynolds and capillary numbers.
- Single-phase and two-phase pressure drop.
- Heat-transfer requirements.
- Temperature gradients.
- Methane-hydrate equilibrium and subcooling.
- Methane transport and hydrate-growth timescales.
- Required observation length.
- Optical resolution.
- Mechanical stress and differential thermal expansion.

These calculations must govern the CAD geometry.

## 3.4 Hydrate formation and crystallization

Investigate:

- Methane-hydrate nucleation.
- Crystal-growth rates and morphology.
- Propagation along gas–liquid interfaces.
- Influence of pressure and subcooling.
- Effects of heat transfer and mass transfer.
- The impact of wall wettability.
- Hydrate accumulation and capillary plugging.
- Growth at approximately 5 K subcooling as a proposed additional experimental condition.

Use the published work by Weiqi Chen and colleagues as a primary benchmark.

## 3.5 Hydrodynamics

Investigate:

- Gas–liquid flow regimes.
- Gas and liquid superficial velocities.
- Slip velocity.
- Bubble and slug lengths.
- Liquid film thickness.
- Liquid holdup.
- Interfacial area.
- Methane dissolution and diffusion.
- Effects of pressure and temperature on flow behavior.

The design must allow useful optical measurements both before and after hydrate formation.

## 3.6 Experimental characterization

The proposed apparatus should support:

- Bright-field or high-speed microscopy.
- In situ Raman spectroscopy.
- Hydrate crystal-growth imaging.
- Growth-front tracking.
- Liquid-holdup measurements.
- Temperature measurements.
- Differential-pressure measurements.
- Humidity/dew-point measurements.
- Gas and water flow-rate measurements.
- Hydrate induction-time measurements.
- Flow-regime characterization.

Distinguish between required first-generation measurements and optional future capabilities.

---

# 4. PUBLISHED SCIENTIFIC FOUNDATION

Use published and independently accessible references. Do not invent unpublished lab apparatus details, dimensions, operating procedures, or instrument configurations.

## 4.1 Primary benchmark: Chen, Pinho and Hartman (2017)

**Paper:** Flash crystallization kinetics of methane (sI) hydrate in a thermoelectrically-cooled microreactor.

**Authors:** Weiqi Chen, Bruno Pinho, Ryan L. Hartman.

**Journal:** Lab on a Chip, 2017, 17, 3051–3060.

**DOI:** 10.1039/C7LC00645D

**URL:**&#x20;

[https://doi.org/10.1039/C7LC00645D](https://doi.org/10.1039/C7LC00645D)

The authors investigated methane-hydrate crystallization using a thermoelectrically cooled microreactor with in situ Raman spectroscopy.

Published operating and measured ranges:

| Parameter                | Published range |
| ------------------------ | --------------- |
| Operating pressure       | 30.0–80.9 bar   |
| Subcooling               | 1.0–4.0 K       |
| Reynolds number          | 0.7–68.9        |
| Hydrate propagation rate | 3.1–196.3 µm/s  |

The study analyzed combined limitations associated with heat transfer, mass transfer, and crystallization kinetics.

### Required work

Read the main publication and its Supporting Information.

Extract the original experimental geometry, flow conditions, reactor material, cooling arrangement, Raman characterization method, temperature measurement method, and mathematical models wherever these details are explicitly published.

Reproduce selected calculations and results before applying the models to our proposed capillary.

Do not assume that the original microreactor was a TSU100375 capillary or a CAP500.

Our design must distinguish between Chen's documented apparatus and our proposed modifications.

## 4.2 Additional Hartman-lab publications

Review relevant published studies, including:

**Chen and Hartman (2018)**
Methane hydrate intrinsic dissociation kinetics measured in a microfluidic system by means of in situ Raman spectroscopy.
Energy & Fuels, 32, 11761–11771.

**Pinho et al. (2017)**
Confined methane–water interfacial layers and thickness measurements using in situ Raman spectroscopy.
Lab on a Chip, 17, 3883–3890.

These publications may provide additional precedent for interfacial measurements, phase behavior, Raman methods, and quantitative analysis.

Do not attribute results to these papers without checking their original contents.

## 4.3 Linkam CAP500 benchmark

**Equipment:** Linkam CAP500 temperature-controlled capillary stage.

Manufacturer information:

[https://linkamscientific.squarespace.com/cap500](https://linkamscientific.squarespace.com/cap500)

Verified advertised characteristics include:

- Controlled temperature over a capillary section up to 50 mm.
- Compatibility with capillary outside diameters up to 0.6 mm in the standard configuration.
- A capillary channel in the temperature-controlled stage.
- Optical observation with microscopy, including Raman-compatible configurations.
- Temperature readout resolution reported to 0.1°C.
- Capillary positioning for observation at different locations.
- Subambient operation using an appropriate cooling system.

Do not interpret controller resolution as actual sample-temperature accuracy.

Do not interpret CAP500 pressure-capable applications as a pressure rating for our Polymicro tubing and connectors.

Manufacturer and reseller documents sometimes differ in reported stage details. Verify the exact manual/version before finalizing dimensions.

### Features to borrow

- Controlled cold region.
- Compact optical access.
- Stable capillary positioning.
- Replaceable capillary concept.
- Purged environmental enclosure.
- Temperature sensor integration.
- Microscope-compatible geometry.

### Features to improve

- Longer accessible optical observation region.
- More flexible interchangeable capillary design.
- Independent gas and water feeds.
- Better characterization of actual capillary-fluid temperature.
- Quantified axial temperature uniformity.
- Space for differential-pressure monitoring.
- Improved access to connectors and serviceable components.

## 4.4 Coley et al. (2019)

**Paper:** A robotic platform for flow synthesis of organic compounds informed by AI planning.

**Journal:** Science, 365, eaax1566.

**DOI:** 10.1126/science.aax1566

Relevant Supporting Information:

- Section S2.7: Process Modules.
- Figure S21: Reactor/process-module architecture.
- Figure S22: Flow paths and module connections.
- Section S2.8: Process Module Film Inserts.
- Figure S23: Replaceable inserts and tubing configurations.

The paper demonstrates a useful principle: reusable supporting hardware with interchangeable fluid-contacting components.

We are adapting this mechanical and modular principle, not reproducing the AI synthesis-planning or robotic automation platform.

## 4.5 Humidity-control precedent

**Source:** Improvements to Microfluidic System for Study of CO₂ Hydrates, Colorado School of Mines, 2024 poster.

[https://www.mines.edu/undergraduate-research/wp-content/uploads/sites/130/2024/10/jason.pdf](https://www.mines.edu/undergraduate-research/wp-content/uploads/sites/130/2024/10/jason.pdf)

The study documented condensation and ice on a cooled microfluidic chip that interfered with optical characterization.

A custom humidity-controlled enclosure reduced condensation and enabled clearer observation at lower temperatures, with the poster reporting operation down to approximately −15°C.

The work also highlights the possibility that dry-gas flow near the chip changes heat transfer.

### Engineering response

Include a separate dry-nitrogen-purged environmental enclosure.

Measure or estimate dew point.

Avoid treating external enclosure humidity as equivalent to humidity in the pressurized methane feed.

Determine whether purge-induced thermal disturbances could affect the observed reactor temperature.

Treat the poster as preliminary research evidence, not as proof that our design will eliminate condensation.

---

# 5. SELECTED CAPILLARY: TSU100375

**Manufacturer:** Molex / Polymicro Technologies
**Series:** TSU
**Selected model:** TSU100375
**Candidate material number:** 1068150140; verify exact supplier/catalog identifier before purchasing.

The capillary consists of synthetic fused silica with an external deep-UV-transparent Teflon AF fluoropolymer coating.

Published TSU tubing specification:

| Parameter              | Value                                |
| ---------------------- | ------------------------------------ |
| Internal diameter      | 100 ± 4 µm                           |
| Bare fused-silica OD   | 363 ± 10 µm                          |
| Coating thickness      | 15 µm nominal per side               |
| Coating type           | Teflon AF fluoropolymer              |
| Inner wetted surface   | Fused silica                         |
| Optical characteristic | Deep-UV-transparent external coating |

**Critical dimensional note**

The product code TSU100375 should not be treated as sufficient evidence of the finished outside diameter.

The available older TSU technical sheet reports 363 µm bare silica OD and nominal 15 µm coating thickness per side.

The resulting arithmetic gives:

D_finished = 363 + 2(15) = 393 µm nominal.

There may be differences between nominal product naming and published coating dimensions. Obtain the manufacturer's current finished-diameter specification and tolerance before designing the capillary groove or compression seals.

Do not silently substitute 375 µm for 393 µm.

Do not assume that the coating is specifically Teflon AF 2400. The available series description identifies Teflon AF but does not establish the exact formulation.

Do not assume a published pressure rating for the complete capillary-and-fitting assembly.

### Initial ordering configuration discussed

- Product series: TSU.
- ID: 100 µm.
- Tubing length: 200 mm per piece.
- Product type: Cut pieces.
- Both ends: Precision cleave.
- Windowed section: No.
- Packaging: Manufacturer recommended.
- Preliminary annual consumption estimate: 10–20 pieces.

This is the proposed purchasing configuration, not confirmation that those pieces have been ordered or delivered.

---

# 6. INITIAL REACTOR PARAMETERS — MH-100 REV A

The following values are inputs for the first parametric design. They must not be represented as finalized, experimentally validated dimensions.

| Parameter                          | Initial value                   | Status                                                               |
| ---------------------------------- | ------------------------------- | -------------------------------------------------------------------- |
| Capillary ID                       | 100 µm                          | Supplier specification                                               |
| Bare silica OD                     | 363 µm nominal                  | Supplier specification                                               |
| Coating thickness                  | 15 µm/side nominal              | Supplier specification                                               |
| Calculated finished OD             | 393 µm                          | Derived; manufacturer confirmation required                          |
| Total capillary length             | 200 mm                          | Proposed                                                             |
| Actively cooled length             | 50 mm                           | Proposed, based on CAP500 benchmark                                  |
| Accessible optical opening         | 30 × 8 mm                       | Preliminary engineering hypothesis                                   |
| Optical cover thickness            | 0.5 mm                          | Proposed, requires optical verification                              |
| Cooling rail                       | 60 × 12 × 4 mm                  | Proposed CAD starting geometry                                       |
| Structural base                    | 120 × 70 × 8 mm                 | Proposed CAD starting envelope                                       |
| Initial pressure reference         | 50 bar absolute                 | Illustrative calculation state                                       |
| Pressure sensitivity range         | 30–80 bar                       | Based on Chen's published research envelope; not an equipment rating |
| Methane feed example               | 0.1 sccm                        | Assumed design case                                                  |
| Water feed example                 | 1 µL/min                        | Assumed design case                                                  |
| Representative fluid temperature   | 5°C                             | Assumed calculation case                                             |
| Desired subcooling study           | 1–5 K                           | Published benchmark plus proposed extension                          |
| Raman objective                    | Olympus LCPLN50XIR, 50×/0.65 NA | Identified from lab photographs                                      |
| Objective field number             | OFN 22                          | Identified from objective markings                                   |
| Maximum nominal object field       | 0.44 mm                         | Derived                                                              |
| Camera model                       | Unknown                         | Must identify                                                        |
| Optical adapter magnification      | Unknown                         | Must identify                                                        |
| Cooling power                      | Unknown                         | Must calculate                                                       |
| Actual capillary-fluid temperature | Unknown                         | Must model and validate                                              |
| Maximum permitted pressure         | Unknown                         | Requires qualified assembly                                          |
| Capillary seal design              | Undetermined                    | Engineering task                                                     |

Where a proposed value is not quantitatively justified yet, preserve it as a parameter rather than hard-coding it into fixed geometry.

---

# 7. INITIAL FLUIDIC ARCHITECTURE

The intended experimental flow path is:

Methane cylinder/regulator → methane flow controller → check/isolation components → upstream T-junction.

Water reservoir → metering pump → check/isolation components → same T-junction.

T-junction → removable fused-silica capillary mounted in the cooled optical stage → pressure monitoring → temperature-controlled downstream section → back-pressure regulator → separator/collection → approved vent.

### Requirements

1. Independent gas and water flow control.
2. Mixing close to the capillary inlet.
3. Low-dead-volume upstream T-junction.
4. Two open ends on the capillary for continuous flow.
5. Removable and replaceable capillary assembly.
6. Pressure measurements at useful upstream and downstream positions.
7. Control of downstream temperature to reduce hydrate plugging outside the intended observation region.
8. Pressure-rated isolation and protection appropriate to credible blockage scenarios.
9. High-pressure gas containment and institutional safety review.
10. No pressure-bearing design based solely on connector appearance or vendor fitting nominal ratings.

### Commercial mixer candidates previously identified

- IDEX P-888 MicroTee: 360 µm nominal tubing ports; approximately 150 µm bore and 29 nL internal volume.
- IDEX UH-750 MicroTee: 360 µm nominal tubing ports; approximately 250 µm bore and 84 nL volume.
- IDEX UH-753 Adapting MicroTee: connects 1/16-inch and 360 µm tubing formats.
- IDEX M-540A static mixing tee: 1/16-inch tubing connections and larger internal volume.

These are candidate products, not confirmed compatible components.

Do not specify one as the final connector until the TSU finished OD, coating behavior, pressure requirements, ferrule sealing method, and manufacturer compatibility are verified.

A 360 µm fitting must not be assumed to safely seal nominally 393 µm coated tubing.

---

# 8. REQUIRED ENGINEERING CALCULATIONS

The following calculations are mandatory before finalizing the CAD geometry.

For every calculation, provide:

1. Governing equation.
2. Assumptions.
3. Parameter definitions.
4. Units.
5. Source of material properties.
6. Numerical solution.
7. Sensitivity analysis.
8. Uncertainty or limitations.
9. Design implications.
10. Unit tests or independent verification.

## 8.1 Geometry and capillary volume

For a circular capillary:

A = πd²/4

V = AL

For d = 100 µm:

A = 7.854 × 10⁻⁹ m².

Calculated volumes:

| Length | Internal volume |
| ------ | --------------- |
| 10 mm  | 0.07854 µL      |
| 25 mm  | 0.19635 µL      |
| 50 mm  | 0.39270 µL      |
| 100 mm | 0.78540 µL      |
| 200 mm | 1.57080 µL      |

Calculate uncertainty from the specified ID tolerance.

## 8.2 Methane compressibility and gas-flow conversion

Convert standard gas flow to actual reactor volumetric flow.

Q_g,r = Q_g,std × (P_std/P_r) × (T_r/T_std) × (Z_r/Z_std).

Do not compare standard gas flow directly with liquid flow at reactor conditions.

For a preliminary example:

- Methane: 0.1 standard cm³/min.
- Standard conditions: 0°C and 1 atm.
- Pressure: 50 bar absolute.
- Temperature: 5°C.
- Assumed methane Z: 0.90.
- Water: 1 µL/min.

The estimated methane volumetric flow is approximately 1.86 µL/min at the reactor.

Total nominal volumetric flow ≈ 2.86 µL/min.

Replace the assumed Z factor with a validated methane property model.

## 8.3 Nominal residence time

τ_nominal = V/Q_total.

For the illustrative 50 mm zone and example flow:

τ_nominal ≈ 8.25 s.

This is a nominal homogeneous-flow estimate.

Actual gas and liquid residence times require slip velocity and phase-holdup information.

Perform sweeps over methane flow, water flow, pressure, temperature, capillary ID and cooled length.

## 8.4 Hydrodynamics

Calculate:

j_g = Q_g/A.

j_l = Q_l/A.

j_total = j_g + j_l.

Then calculate:

- Reynolds number.
- Capillary number.
- Weber number when relevant.
- Bond number when relevant.
- Hydraulic diameter.
- Two-phase gas/liquid fraction.
- Liquid holdup.
- Bubble velocity.
- Slug length.
- Liquid-film thickness.
- Interfacial area.

Do not equate no-slip gas fraction with experimentally measured phase holdup.

Distinguish superficial velocity from actual phase velocity.

## 8.5 Single-phase and two-phase pressure loss

For laminar single-phase flow:

ΔP = 128µLQ/(πd⁴).

For the example water stream, with µ = 1.5 mPa·s, L = 50 mm and Q = 1 µL/min:

ΔP ≈ 5.09 mbar.

This is a liquid-only reference calculation.

Develop an appropriate two-phase pressure-drop analysis separately.

Include inlet/outlet losses, fittings, bends, and changes induced by hydrate growth.

Analyze the strong d⁻⁴ sensitivity to reduced hydraulic diameter.

## 8.6 Methane–water stoichiometry

For structure-I methane hydrate, ideal full cage occupancy corresponds to:

CH₄·5.75H₂O.

Use this to estimate methane and water supply requirements.

Distinguish stoichiometric maximum conversion from actual growth or kinetic conversion.

Calculate methane feed availability relative to the water feed for each design condition.

## 8.7 Hydrate equilibrium and subcooling

Define:

ΔT_sub = T_eq(P,composition) − T_fluid.

Obtain T_eq from a verified methane-hydrate phase-equilibrium model or published dataset.

Evaluate 1, 2, 3, 4 and 5 K subcooling cases.

Do not assume that 5 K subcooling means 5°C absolute temperature.

Evaluate changes in pressure and corresponding changes in hydrate equilibrium temperature.

## 8.8 Heat-transfer calculations

Model:

- Gas and water sensible-heat removal.
- Heat of methane-hydrate formation.
- External heat leakage.
- Capillary-wall conduction.
- Thermal contact resistance.
- Cooling-block conduction.
- Axial temperature gradients.
- Cooling-system capacity.
- Thermal equilibration times.
- Transient heat released during crystallization.

For a cylindrical wall:

R_cond = ln(r_o/r_i)/(2πkL).

Use separate regions for silica and external Teflon AF.

Do not assume full-circumference thermal contact when the capillary is resting in a support groove.

The model must distinguish stage temperature from actual fluid temperature.

Evaluate both steady-state and transient temperature distributions.

For the preliminary example, earlier estimates gave process sensible cooling near 0.72 mW and an upper-bound hydrate-formation contribution near 4 mW. These exclude heat leakage and must be recomputed from verified property inputs before selecting cooling hardware.

Do not size a Peltier cooler from these values alone.

## 8.9 Mass transfer

Calculate or estimate:

- Dissolved methane availability.
- Methane diffusivity.
- Liquid diffusion length.
- Diffusion timescale.
- Gas–liquid interfacial area.
- Liquid-side mass-transfer coefficient.
- Volumetric mass-transfer coefficient where justified.
- Relationship between transport and crystal-growth timescales.

A first-order diffusion timescale is:

t_D \~ δ²/D.

Do not assume the diffusion length is equal to the capillary radius.

Use measured liquid films or validated hydrodynamic models wherever possible.

## 8.10 Crystal-growth kinetics

Use Chen et al.'s published propagation-rate range as the initial benchmark:

3.1–196.3 µm/s.

Calculate:

L_growth = v_growth × t.

At the fastest published rate:

| Recording time | Propagation distance |
| -------------- | -------------------- |
| 10 s           | 1.963 mm             |
| 30 s           | 5.889 mm             |
| 60 s           | 11.778 mm            |
| 120 s          | 23.556 mm            |

These distances support investigating a larger accessible observation region.

They do not establish the precise window dimensions without considering the imaging method, field of view, nucleation location and whether growth is unidirectional or bidirectional.

## 8.11 Optical field of view

Known microscope objective:

Olympus LCPLN50XIR.

- Magnification: 50×.
- NA: 0.65.
- OFN: 22.

Maximum nominal object field:

FOV = OFN/M = 22/50 = 0.44 mm.

The actual recorded camera field remains unknown.

Identify camera sensor dimensions and optical relay magnification before calculating recorded FOV and micrometers per pixel.

Evaluate:

- Physical window dimensions.
- Objective working distance.
- Cover-glass thickness.
- Correction-collar range.
- Optical clearance cone.
- Camera FOV.
- Pixel resolution.
- Stage translation range.
- Wide-field versus high-magnification imaging.

A 30 mm optical opening does not imply a 30 mm camera FOV.

## 8.12 Mechanical integrity

Calculate preliminary:

- Capillary wall thickness.
- Thick-walled cylinder stresses.
- Thermal expansion mismatch.
- Mechanical displacement of supports.
- Effects of bending and axial constraint.
- Potential stress concentrations at supports and connectors.

Use appropriate engineering models.

The ideal Lamé hoop-stress calculation is only an elastic stress estimate. It does not establish the allowable working pressure of brittle fused silica.

Do not assign a maximum safe methane pressure without supplier data and formal pressure-boundary qualification.

The final design must address blockage and trapped-pressure scenarios.

## 8.13 Humidity and condensation

Distinguish:

- External humidity in the optical enclosure.
- Water vapor content in the methane supply.
- Liquid water delivered by the pump.

Calculate dew point and compare it with the coldest exposed optical or structural surface.

Use an independent dry-N₂ purge and evaluate the thermal disturbance caused by purge flow.

Do not assume humidity control is automatically solved by adding a gas inlet.

---

# 9. PROPOSED 3D REACTOR ARCHITECTURE

Model a custom optical cooling platform with the following separate components.

## 9.1 Structural base

Preliminary size: 120 × 70 × 8 mm.

Purpose:

- Structural support.
- Microscope-stage mounting interface.
- Alignment reference for optical components.
- Support for insulation and thermal-control hardware.

This size is a preliminary CAD envelope, not a manufacturer-derived requirement.

## 9.2 Cooling block

Initial reference size: 60 × 12 × 4 mm.

Target cooled capillary length: 50 mm.

Evaluate thermoelectric cooling with appropriate heat rejection, inspired by Chen's published approach.

Do not select the exact Peltier module until thermal loads and temperature gradients have been calculated.

## 9.3 Optical observation window

Preliminary accessible opening: 30 × 8 mm.

Purpose:

- Expose a longer section of the capillary to microscope observation.
- Permit observations at multiple axial positions.
- Accommodate high-magnification Raman measurements.
- Potentially support wide-field imaging.

Design the window as a parameter, not a fixed feature.

Investigate how opening size affects thermal contact, temperature uniformity, heat loss, working distance and mechanical stiffness.

## 9.4 Removable capillary cartridge

Initial tube length: 200 mm.

The cartridge must permit two-ended flow.

Requirements:

- Repeatable capillary positioning.
- Replaceable tubing.
- Optical access to the central capillary section.
- Controlled thermal contact.
- Protection from excessive bending and point loads.
- Accessible inlet and outlet interfaces.
- Accommodation of thermal expansion.

Do not glue the entire capillary length rigidly to an aluminum block.

## 9.5 Environmental enclosure

Include:

- Transparent observation region.
- Dry-N₂ purge inlet.
- Purge outlet.
- Dew-point or humidity sensor provision.
- Appropriate seals.
- Serviceable cover.
- Microscope-objective clearance.

The enclosure must not be assumed to contain high-pressure methane unless independently designed and qualified for that purpose.

## 9.6 Thermal system

Include separate CAD components for:

- Cold block.
- Thermoelectric module or alternate cooling source.
- Heat-rejection interface.
- Thermal insulation.
- Temperature sensors.
- Wiring clearance.
- Thermal mounting elements.

## 9.7 Fluidic system

Represent:

- Methane supply.
- Water supply.
- T-junction.
- Capillary inlet.
- Capillary outlet.
- Pressure-monitoring locations.
- Warm downstream section.
- BPR.
- Collection/vent interface.

The external gas supply, pump, and BPR may be represented as simplified reference geometry in the initial 3D model. Their detailed internal mechanisms are not the focus of Rev A.

---

# 10. PARAMETRIC CAD REQUIREMENTS

Use Python-based parametric CAD development.

**Recommended primary framework:** CadQuery.

The first version must generate real CAD solids rather than only a rendered illustration.

All important dimensions must be independently adjustable.

Suggested parameters:

- capillary_id
- silica_od
- coating_thickness
- capillary_finished_od
- capillary_total_length
- cooled_length
- visible_length
- optical_window_width
- optical_window_length
- optical_cover_thickness
- cooling_block_length
- cooling_block_width
- cooling_block_thickness
- base_length
- base_width
- base_thickness
- objective_working_distance
- capillary_centerline_height
- sensor_positions
- mount_spacing
- enclosure_clearance

The code must allow future capillary ID changes without manually rebuilding all parts.

For mechanical interfaces involving supplier dimensions, allow unknown values to remain explicit constraints instead of substituting guessed values.

### CAD quality requirements

- Valid, non-self-intersecting solid bodies.
- Realistic relative component scale.
- Separate components and assemblies.
- No unintended part interference.
- Clear assembly hierarchy.
- Reproducible geometry generation.
- Parameter-driven regeneration.
- Defined coordinate system.
- Named surfaces and components where practical.
- Technical documentation for all significant design choices.

Do not generate final machining tolerances for parts that have not been dimensionally validated.

---

# 11. SOFTWARE AND REPOSITORY ARCHITECTURE

Use a clean, testable engineering project structure.

Suggested repository:

```text
methane-hydrate-microreactor/
│
├── README.md
├── pyproject.toml
├── LICENSE
│
├── docs/
│   ├── project_brief.md
│   ├── meeting_feedback.md
│   ├── design_basis.md
│   ├── assumptions_register.md
│   ├── literature_register.md
│   ├── equations_and_models.md
│   ├── safety_requirements.md
│   └── design_decisions.md
│
├── config/
│   ├── rev_a.yaml
│   ├── materials.yaml
│   └── equipment.yaml
│
├── src/
│   └── mh100/
│       ├── calculations/
│       │   ├── geometry.py
│       │   ├── fluids.py
│       │   ├── residence_time.py
│       │   ├── hydrodynamics.py
│       │   ├── pressure_drop.py
│       │   ├── equilibrium.py
│       │   ├── mass_transfer.py
│       │   ├── heat_transfer.py
│       │   ├── crystal_growth.py
│       │   ├── optics.py
│       │   └── mechanical.py
│       │
│       ├── cad/
│       │   ├── parameters.py
│       │   ├── base.py
│       │   ├── cooling_block.py
│       │   ├── capillary.py
│       │   ├── optical_window.py
│       │   ├── enclosure.py
│       │   ├── supports.py
│       │   ├── sensors.py
│       │   └── assembly.py
│       │
│       └── validation/
│
├── tests/
│   ├── test_geometry.py
│   ├── test_flow.py
│   ├── test_thermal.py
│   ├── test_optics.py
│   ├── test_mechanics.py
│   └── test_cad.py
│
├── notebooks/
│   ├── reactor_sizing.ipynb
│   ├── flow_sensitivity.ipynb
│   ├── thermal_design.ipynb
│   └── optical_design.ipynb
│
├── outputs/
│   ├── calculations/
│   ├── plots/
│   ├── cad/
│   │   ├── step/
│   │   └── stl/
│   └── reports/
│
└── references/
    └── README.md
```

Adjust this architecture where justified, but maintain separation between engineering equations, CAD geometry, inputs, outputs and validation.

Avoid storing unauthorized copies of copyrighted papers in the public repository. Use DOIs and bibliographic references.

---

# 12. REQUIRED CALCULATION ENGINE

The code must support reproducible engineering calculations.

### Requirements

1. Use SI units internally.
2. Accept convenient laboratory units at input.
3. Explicitly convert all units.
4. Prevent confusion between gauge and absolute pressure.
5. Identify standard gas-flow reference conditions.
6. Track all assumed and verified material properties.
7. Preserve source citations and uncertainty.
8. Use validated physical-property libraries when appropriate.
9. Include dimensional consistency checks.
10. Produce numerical tables and sensitivity plots.
11. Reject physically impossible parameter combinations.
12. Avoid reporting unjustified precision.
13. Include automated tests.

Parameter sweeps must include:

- Capillary IDs.
- Capillary lengths.
- Methane and water feed rates.
- Pressure.
- Temperature.
- Subcooling.
- Growth rates.
- Observation times.
- Window geometry.

Any property models, such as CoolProp, must be checked for applicability to the relevant methane–water conditions. A pure-methane equation of state alone does not predict methane-hydrate equilibrium.

---

# 13. DESIGN VALIDATION AND SCIENTIFIC INTEGRITY

Every engineering parameter must be categorized as one of:

- Published measurement.
- Manufacturer specification.
- Calculated result.
- Engineering assumption.
- Experimental measurement.
- Unknown requiring verification.

A number should never appear as a verified specification merely because it was used in an earlier calculation.

### Required traceability

For each significant calculation, record:

- Source document.
- Source location or equation number.
- Original equation.
- Assumptions and modifications.
- Input data.
- Output.
- Unit check.
- Validation evidence.
- Relevance to CAD geometry.

### Numerical validation

Where possible:

- Compare with published Chen et al. results.
- Compare analytical equations with numerical solutions.
- Verify asymptotic behavior.
- Use independent calculations for critical values.
- Test parameter limits and edge cases.
- Evaluate sensitivity to uncertain data.

### Model hierarchy

Start with analytical and reduced-order models.

Move to more detailed thermal or fluid simulations only when simpler models cannot resolve the design decision.

Do not confuse numerical simulation with experimental validation.

### Safety

This system is intended for pressurized methane and hydrate-forming conditions.

No calculation or 3D model may be treated as approval to construct, pressurize or operate it.

Full pressure-boundary qualification, appropriate safeguards and laboratory safety authorization are required before methane experiments.

---

# 14. PHASED EXECUTION PLAN

## Phase 1 — Literature and design-basis verification

Review the published sources and Supporting Information.

Produce:

- Verified literature register.
- Equipment specification register.
- Material-property register.
- Assumptions register.
- Rev A design-basis document.
- List of unresolved technical constraints.

Reconcile conflicting supplier dimensions rather than silently selecting one.

## Phase 2 — Mathematical reactor design

Implement and test:

- Geometry and volume calculations.
- Gas-flow conversions.
- Residence time.
- Hydrodynamics.
- Pressure drop.
- Methane supply and hydrate stoichiometry.
- Heat-transfer requirements.
- Phase equilibrium and subcooling.
- Crystal-growth observation requirements.
- Optical field of view.
- Mechanical and thermal-expansion calculations.

Produce engineering plots and parameter sweeps.

This is the primary scientific milestone.

## Phase 3 — Preliminary 3D modeling

Create a parametric assembly using the calculated geometry.

Model:

- Base.
- Cooling block.
- Optical cover.
- Capillary cartridge.
- Capillary support.
- Thermal insulation.
- Purge enclosure.
- Sensor locations.
- Simplified fluidic connections.

Generate isometric, plan, sectional, and exploded views.

Use distinct materials and transparent optical components in visualization.

## Phase 4 — Engineering model refinement

Evaluate:

- Component interference.
- Objective and camera clearances.
- Capillary routing.
- Assembly and replacement.
- Temperature distribution.
- Thermal-contact strategy.
- Sensitivity to dimensions.
- Mechanical constraints.
- Fluidic connections.
- Maintenance and cleaning.

Revise the CAD model based on calculations.

## Phase 5 — Interoperable engineering outputs

Export:

- STEP assemblies.
- Individual STEP parts.
- STL visualization files.
- Dimension schedules.
- Exploded views.
- Parameter tables.
- Preliminary bill of materials.
- Calculation report.

Only after engineering review should we prepare final Autodesk-compatible production drawings.

## Phase 6 — Prototype validation planning

Develop a laboratory validation program covering:

- Dimensional inspection.
- Optical calibration.
- Stage-temperature calibration.
- Fluid-temperature estimation.
- Thermal uniformity.
- Purge performance.
- Non-hazardous flow visualization.
- Connector compatibility.
- Pressure-system qualification.
- Repeatability.
- Approved methane-hydrate experiments.

---

# 15. INITIAL ACCEPTANCE CRITERIA

Before accepting the first parametric 3D design, confirm:

- All principal dimensions are parameterized.
- The selected capillary is represented at its correct nominal scale.
- The capillary remains removable.
- The cold section and visible section are separately defined.
- The microscope objective has adequate modeled working clearance.
- The optical opening is accessible from above.
- The thermal support geometry is physically plausible.
- The capillary is not unrealistically clamped or bent.
- The inlet and outlet can be routed without interfering with the microscope.
- A dry purge path is represented.
- Sensor placements are included.
- The assembly exports successfully to STEP.
- The model passes geometry and interference tests.
- Every critical dimension has an engineering rationale.
- Unknown manufacturer dimensions remain explicitly unresolved.
- No unsupported pressure rating is claimed.

---

# 16. REQUIRED INITIAL DELIVERABLES FROM CLAUDE

The first development milestone must produce:

**A. Engineering Design Basis**

A written document containing verified specifications, assumptions, unknown parameters and design targets.

**B. Mathematical Model**

A tested Python-based reactor calculation package with equations, unit conversions and numerical verification.

**C. Initial Design Calculations**

Reproducible results for the 100 µm ID, 50 mm cooled-length configuration, including uncertainty and flow-rate sensitivities.

**D. Parametric Design Specification**

A parameter table defining which dimensions will control the first CAD model.

**E. Preliminary CAD Assembly**

After the mathematics is verified, generate the actual 3D stage components and complete assembly.

**F. Engineering Review Report**

Summarize which requirements are met, which remain unresolved, and what prevents fabrication or experimental use.

---

# 17. NON-NEGOTIABLE DEVELOPMENT PRINCIPLES

1. **Engineering first.** All major dimensions must follow from calculations or explicitly documented design assumptions.

2. **Published evidence.** Use Chen, Pinho and Hartman (2017), relevant published hydrate studies, manufacturer documents and established engineering references. Do not invent unpublished Hartman-lab apparatus details.

3. **Parameter-driven design.** The 100 µm capillary is the initial configuration, not a permanent limitation.

4. **Optical and thermal integration.** A larger window is useful only if suitable temperature control and microscope access are maintained.

5. **Quantitative uncertainty.** Do not present an assumed methane property, material dimension or thermal resistance as an experimentally verified value.

6. **Scientific measurement capability.** The stage must ultimately support observations of hydrate growth, hydrodynamics and transport phenomena, not merely accommodate a capillary.

7. **Mechanical realism.** Account for brittle silica, connector compatibility, thermal expansion and maintenance.

8. **Safety.** No part of the numerical model establishes pressure-system approval.

9. **Version control.** Preserve reproducible revisions of equations, parameters, CAD geometry and decisions.

10. **Incremental execution.** Complete and validate each milestone before treating the next as final.

---

# 18. FIRST INSTRUCTION TO EXECUTE

Begin with **MH-100 Rev A — Phase 1 and Phase 2**.

Inspect the repository and establish the project structure without overwriting unrelated files.

Retrieve and review the published Chen–Pinho–Hartman paper and its Supporting Information, the Linkam CAP500 documentation, and Polymicro TSU material specifications.

Create the source-backed design basis and assumptions register.

Implement the mathematical reactor-sizing model, beginning with the 100 µm ID TSU capillary and a nominal 50 mm cooled length.

Reproduce the preliminary volume, nominal residence-time, velocity, pressure-loss, growth-distance and optical-field calculations independently. Identify any numerical discrepancies and correct them transparently.

Then conduct sensitivity analyses to determine whether the preliminary 30 × 8 mm optical opening, 50 mm cooling length, and proposed supporting geometry meet the research objectives.

**Do not treat preliminary 3D visual appeal as a substitute for engineering validation.**

Once the calculation package and design constraints are established, begin the parametric 3D assembly in Python/CadQuery.

The intended final result is a scientifically defensible, modular, microscope-compatible methane-hydrate reactor design supported by quantitative calculations, published evidence, and editable engineering geometry.

**End of master project brief.**


## Assembly V3 — XRR1 direct-mount concept (2026-11-25)

The ongoing KIMBLE Rev B work is on `work/custom-linkam-interface-reconciliation`;
the nonpressurized XRR1 adapter proposal and checks are being reviewed on
`design/v3-xrr1-direct-mount`. See
[docs/assembly_v3_xrr1_direct_mount.md](docs/assembly_v3_xrr1_direct_mount.md).
V3 retains the tested PlatformV5 receiver and removable sleeves, while
eliminating Hammond 1550Z106 from the new design. The preferred V3 path is a surgical modification of the **square underside mounting region of the existing V2 main body**, retaining the elongated chiller receiver. A separate adapter is fallback only. A new print-fit generator (`scripts/build_platform_v3_xrr1.py`) uses the V2 STEP and models three provisional locating-boss diameters, with no screw holes. The real direct mounting requires verified **imperial XRR1** hole geometry and microscope measurements before fabrication files can be released. V3 is planning-only, not pressure qualified.

### Assembly V3 humidity cover experiments

The low-profile enclosure trial files are in
[outputs/kimble_stack_v3/humidity_case](outputs/kimble_stack_v3/humidity_case)
and generated with [scripts/build_humidity_case_v3.py](scripts/build_humidity_case_v3.py).
Options A (one-piece), **B (two-piece service lid, preferred fit trial)** and
C (deeper objective recess) have separate STEP/STL files and an evidence manifest.
These use the existing Rev B lid geometry and V2 window carrier reference, leaving
the V2 main body / elongated chiller receiver untouched. None is yet qualified
for nitrogen purge sealing, objective clearance, live cooling, or pressurization.
See [docs/humidity_case_v3.md](docs/humidity_case_v3.md).
