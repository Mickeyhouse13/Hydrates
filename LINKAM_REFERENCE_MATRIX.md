# Linkam reference comparison for the custom MH-100 stage

Review date: 2026-11-20

Purpose: extract transferable architecture from Linkam CAP500, THMS600, and THMS600-PS while preventing commercial-stage dimensions from being silently copied into the custom HORIBA stage.

## 1. Evidence classes

| Class | Meaning |
|---|---|
| MANUFACTURER-PUBLISHED | A current or historical Linkam document states the value. It is a specification for the named Linkam product, not a measurement of our hardware. |
| EXISTING-DIGITAL | Directly measured from an existing repository or supplied CAD/STL artifact. It is not yet a physical measurement. |
| EXISTING-MEASURED | A physical measurement with method, instrument, uncertainty, operator, and date. None has yet been supplied for the microscope interface. |
| CALCULATED | Derived from stated inputs and equations; validity follows the inputs. |
| ASSUMED | A design target or placeholder requiring verification. |
| USER-REPORTED | A fit or observation reported by the owner without a documented measurement record. |

Only EXISTING-MEASURED dimensions may close final microscope mounting interfaces. Manufacturer-published component dimensions may close a purchased-component envelope only after the exact model/revision is confirmed.

## 2. Source register

| Source | Revision/date | Provenance |
|---|---|---|
| Attached `Linkam CAP500 stage.pdf` | Linkam brochure v1.11, 2026 | SHA-256 `E83D482B578B9F83C8A7DE2C4EF43072FC2611C47A395913DC0F69F7D54C998E` |
| Attached `Linkam CAP500 stage user guide.pdf` | CAP500 User Guide v1.0, 2011-01-24 | SHA-256 `B155403667CD869625FD06A370398C014D61EFBD3D47173A50058F12FC58D2C2`; historical only |
| Linkam CAP500 product page | Checked 2026-11-20 | https://www.linkam.co.uk/cap500 |
| Linkam THMS600 product page | Checked 2026-11-20 | https://www.linkam.co.uk/thms600 |
| Linkam THMS600 specifications | Checked 2026-11-20 | https://www.linkam.co.uk/thms600-specifications |
| Linkam THMS600-PS specifications | Checked 2026-11-20 | https://www.linkam.co.uk/thms600-ps-specifications |
| Linkam general stage support | Checked 2026-11-20 | https://www.linkam.co.uk/support/stages/general |

Linkam states that product specifications may change without notice. The exact commercial generation must therefore be named whenever a published value is used.

## 3. Manufacturer reference matrix

| Feature | CAP500 current brochure (2026) | CAP500 product page | CAP500 historical guide (2011) | THMS600 current | THMS600-PS current | Custom-stage interpretation |
|---|---|---|---|---|---|---|
| Primary architecture | Flow-through capillary in compact thermal block with XY manipulation | Same | Sliding capillary holder, hinged/removable lid, silver block | Suspended silver heating/cooling block, side loading, lid/window | Pressure chamber variant | Borrow modular carrier, compact metal thermal core, service lid, and independent alignment. Do not copy the pressure chamber. |
| Temperature range | Below -195 to 500 C | Below -195 to 500 C | -196 to 500 C | Below -195 to 600 C | -100 to 500 C at 14 bar; below -192 to 600 C at 1 bar | Reference only. Our range must come from the selected TEC/heater, heat load, sensors, and measured prototype. |
| Rate/stability | 0.01-50 C/min; stability below 0.1 C | Accurate readings to 0.1 C stated | 0.1-50 C/min; T95 stability better than 0.1 C | Up to 150 C/min heating, 100 C/min cooling; stability below 0.01 C | Up to 150 C/min; stability below 0.1 C | Do not use as our performance claim. Use as a test-design benchmark for ramp, overshoot, mapping, and stability. |
| Controlled length/sample area | Up to 50 mm capillary section | Up to 50 mm | 50 mm silver block | 22 mm diameter sample area | 24.5 mm diameter sample area | Retain a parameterized 50 mm thermal-zone target only as an ASSUMED project requirement until heat-load and optical needs are frozen. |
| Translation | 25 mm X, 3.5 mm Y | XY mechanism; page does not publish travel in extracted text | 25 mm total capillary movement | 16 mm XY | 16 mm XY | Borrow fine alignment and sample scanning. Our required travel follows Raman mapping and camera FOV, not Linkam travel. |
| Capillary channel/size | Page 2 says 1.0 mm diameter channel and OD up to 1.6 mm; technical table also says 1/16 and 1/8 inch standard | 1 x 1 mm square channel; OD up to 0.6 mm | Describes a 1 x 1 mm-wide, 0.6 mm-deep channel | Not a capillary stage | Not a capillary stage | Published CAP500 values conflict and cannot dimension our cartridge. Use supplier specification plus measured capillary batch. |
| Objective working distance | 7.8 mm | 7.8 mm | Not stated in extracted guide | 4.8 mm | Minimum 8.7 mm | Reference only. Final Z stack must use the actual HORIBA objective, focus travel, window, capillary, and collision envelope. |
| Condenser working distance | 12.0 mm | 12.0 mm | Not stated | Extensions available | Minimum 14.5 mm | Reference only. Measure installed lower optics/illumination. |
| Light/observation aperture | Central lid opening; no dimension in brochure table | Not dimensioned | 16 mm coverslip over heater aperture | 2.0 mm diameter light aperture; 0.5 mm lid window | Not stated in extracted specifications | Borrow thin removable optical window and controlled aperture. Size our opening from ray/collision analysis and transmitted-light needs. |
| Capillary alignment | XY mechanism and rotating insert for two sizes | XY mechanism | Heater-block height adjusted with two screws until tube lies flat | XY sample manipulation | XY sample manipulation | Use a removable cartridge with hard datums and adjustment acting on the cartridge, never directly loading glass. |
| Lid/service access | Illustrated large lid | Not specified in text | Hinged, magnet-held, removable lid; removable heater cover | Side loading without removing lid; ultra-thin window | Pressure-chamber architecture | Use a removable non-pressure service lid with replaceable optical insert and access to cartridge fasteners/connectors. |
| Cooling/heating block | Silver block; body water cooling above 300 C | Silver block | Silver block; body water cooling for prolonged work above 300 C | Direct coolant injection into silver block; body water cooling above 300 C | Direct coolant injection into conductive block | Borrow a high-conductivity metal core and separate body/heat rejection path. Our implementation is TEC plus heater and must be independently modeled/tested. |
| Condensation control | Quick-release purge ports | Purging supported | O-ring-sealed purge volume; warm recycled nitrogen swept over lid window | Gas valves for atmospheric control | Not a transferable pressure feature | Use dry-N2 purge, dew-point sensing, warm-window strategy, drainage, and interlock logic. The purge enclosure is never the methane pressure boundary. |
| Control/data | T96 with LinkPad or NEXUS; data logging and images | NEXUS or LinkPad | T95 controller | NEXUS/LinkPad | NEXUS/LinkPad | Borrow profiles, synchronized imaging, provenance, and monitoring. Existing MH-100 web software remains read-only to hardware until authorization/interlocks exist. |
| Published body footprint | Not published in reviewed CAP500 sources | Not published | Not dimensioned | Not published in reviewed specifications | 135 x 92 x 25.1 mm | The THMS600-PS footprint is not a CAP500 dimension and not our mounting template. |

## 4. Conflicts that block direct dimensional reuse

1. The 2026 CAP500 brochure says OD up to 1.6 mm, yet its technical table says standard 1/8-inch capillaries (3.175 mm OD), which cannot both describe the same unmodified channel.
2. The same brochure describes a 1.0 mm diameter channel, while the current product page describes a 1 x 1 mm channel and OD up to 0.6 mm.
3. The 2011 guide describes a different channel geometry and a T95/LNP95-era product. It is architectural history, not proof for a 2026 unit.
4. The THMS600-PS 135 x 92 x 25.1 mm footprint applies only to that pressure-stage body. It must not be relabeled as CAP500 or custom-stage geometry.
5. Commercial temperature stability, rates, and pressure capability are system-level Linkam claims. They do not transfer to the MH-100 TEC, heater, window, glass, or pressure circuit.

Required resolution: if a CAP500 generation is to be physically interfaced, obtain its serial/model revision and manufacturer drawing. For the custom stage, dimension around the actual microscope, PlatformV5 interface, selected capillary, fittings, and thermal hardware instead.

## 5. Architecture to borrow

The intended result is CAP500-like at the assembled-system level, not a one-piece copy. The standalone platform supplies the microscope mount, optical opening and reusable receiver interfaces. The purchased water-cooling block inserted into the preserved original receiver, purchased Marlow TEC, thermal spreader, capillary cartridge, printed connector sleeves, fluid fittings and optical lid remain separate service parts. Neither purchased thermal component is redesigned. The completed modular assembly should provide compact capillary observation, thermal control, service access and condensation management while preserving independent replacement and separate pressure-boundary qualification.

| Linkam principle | Custom implementation direction | Verification needed |
|---|---|---|
| Removable sample/capillary carrier | Separate, keyed cartridges for supplier-confirmed 0.363 mm fused silica and for a measured larger nonpressurized glass tube | Cartridge repeatability, retention force, no glass stress, optical-axis repeatability |
| Compact conductive thermal block | Machined copper/aluminium cold rail and spreaders with independently selected TEC, heater, and hot-side sink | Heat-load model, preload, electrical isolation, mapping, transient/stability test |
| XY sample positioning | Fine adjustment of the supported cartridge plus microscope travel compatibility | Required travel from Raman mapping/FOV; backlash/repeatability |
| Thin optical window and central aperture | Replaceable Raman-compatible window/insert and a true through-opening sized by ray and collision envelopes | Objective wavelength compatibility, WD, focus travel, transmitted-light clearance, condensation |
| External connectors | Rated fittings anchored to a rigid external bracket, with torque reaction and strain relief isolated from the capillary | Vendor drawings, tool access, bend radius, dead volume, leak/pressure qualification |
| Purged environmental chamber | Non-pressure dry-N2 enclosure, monitored dew point, window sweep, drainage | Leak/purge test, dew-point margin, sensor calibration, electrical safety |
| Controller plus synchronized observations | Existing FastAPI/React provenance, experiment records, Raman/image capture, mode labels | On-instrument read-only commissioning, time synchronization, calibration, independent interlocks |

## 6. Explicit non-transfer decisions

- Do not copy CAP500 or THMS600 mounting-hole positions from photographs.
- Do not use THMS600-PS pressure capability, relief design, or footprint to justify MH-100 pressure service.
- Do not claim Linkam temperature stability/rate for the custom TEC system.
- Do not select capillary groove geometry from conflicting CAP500 literature.
- Do not treat the Linkam purge enclosure as analogous to a methane pressure vessel.
- Do not make the web application an actuator path until hardware interlocks, roles, authorization, and institutional review are documented.
