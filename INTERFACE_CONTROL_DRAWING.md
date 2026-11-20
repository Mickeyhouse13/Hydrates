# MH-100 custom stage interface control plan

Document status: Rev 0 planning baseline, 2026-11-20

Release state: NOT fabrication-ready. Dimensions tagged TBD are intentionally unresolved. No mounting hole, pressure interface, objective clearance, or capillary seat may be released from this document without the listed evidence.

Machine-readable source: `config/custom_stage_interfaces.yaml`, validated by `mh100.cad.custom_stage_interfaces`. Physical values should be captured first in `docs/qualification/templates/custom_stage_interface_measurements.csv`; the registry intentionally blocks a `FINAL_INTERFACE` state while required values are missing or supported only by inadmissible evidence.

## 1. Coordinate system and datums

The revised parametric assembly shall use one stable coordinate system across PlatformV5, the microscope adapter, cartridge, thermal stack, connector brackets, CAD exports, and web metadata.

- X: capillary axis and nominal flow direction, inlet to outlet.
- Y: transverse in the microscope stage plane.
- Z: positive from the microscope mounting plane toward the Raman objective.
- Origin O: intersection of the optical axis and capillary centerline at the nominal Raman focal point.
- Datum A: physical microscope adapter mounting plane.
- Datum B: optical-axis line normal to A through O.
- Datum C: capillary centerline along X through O.
- Datum D: inlet connector reference plane, normal to X.
- Datum E: heat-sink/TEC mounting plane.

```text
Top view (Z+ toward objective)

          connector/tool envelope                   connector/tool envelope
     <-------------------------------- X -------------------------------->
        D     strain relief       thermal/optical zone       strain relief
        |===========[ cartridge / capillary C ]================|
                              + O
                              | B
                    clear optical opening
               +--------------------------------+
               |       PlatformV5 adapter       |
               +--------------------------------+
                              Y

Side view

                 selected Raman objective swept envelope
                                  /\
                                 /  \
                         required collision margin
                          replaceable optical window
                  -------- capillary centerline C --------  Z = 0
                       cartridge + metal cold rail
                     TEC / heater / spreader / sink
Datum A  ================================================= microscope mount
```

PlatformV5's native STL coordinates are not assumed to match this convention. Its rigid transform into A/B/C remains TBD until the physical optical axis and mounting contacts are measured.

## 2. Dimension evidence rules

| Tag | Use |
|---|---|
| MP | Manufacturer-published for an exact identified component; verify revision/part number before release. |
| ED | Existing-digital, measured directly from supplied or repository geometry. |
| EM | Existing-measured physical dimension with traceable method and uncertainty. |
| CALC | Calculated from stated inputs; not a physical measurement. |
| ASM | Assumed design target, kept parameterized. |
| UR | User-reported fit/observation. |

Final mechanical interfaces require EM or exact-part MP evidence. ED and CALC dimensions may drive prototypes and fit coupons only when clearly labeled.

## 3. Microscope mounting and stage footprint

| ID | Interface/dimension | Current value | Class | Release condition |
|---|---|---:|---|---|
| M-001 | PlatformV5 overall STL envelope, X by Y by Z in its native frame | 102 x 135 x 19 mm | ED | Confirm physical printed/machined part envelope with calipers and identify orientation on HORIBA stage. |
| M-002 | PlatformV5 main-component envelope | 102 x 135 x 15.5 mm | ED | Confirm which faces contact the microscope and camera stage. |
| M-003 | Separate PlatformV5 component envelope | 12 x 8 x 8.002 mm | ED | Identify function and assembly position. |
| M-004 | V0.2 mockup base | 120 x 74 x 8 mm | ED | Reference only; not the selected microscope footprint. |
| M-005 | Rev B base plate | 112 x 52 x 2.69 mm | ED/ASM | Reference only; assumed geometry must not overwrite PlatformV5 fit. |
| M-010 | HORIBA stage recess/insert envelope | TBD | EM required | Measure X/Y/Z, corner radii, height limit, payload and full travel envelope. |
| M-011 | Mount-hole/slot center coordinates relative to A/B | TBD | EM required | Record hole diameters, thread, countersink/counterbore, center coordinates and uncertainty. |
| M-012 | Clamp/contact faces and no-go zones | TBD | EM required | Photograph and measure all contacts, clamp sweep, cables and moving-stage limits. |
| M-013 | Optical axis relative to mounting interface | TBD | EM required | Establish with a target/reticle and selected objective, not from a photograph. |
| M-014 | Adapter flatness and allowable tilt | TBD | Requirement | Set from Raman focus repeatability and microscope adjustment range after measurement. |

Design direction: retain the 102 x 135 mm PlatformV5 fit envelope as the initial adapter boundary, but make the thermal reactor a removable central module. Any outer-envelope change requires an actual microscope collision/travel check.

## 4. Optical opening and objective clearance

| ID | Optical interface/dimension | Current value | Class | Use |
|---|---|---:|---|---|
| O-001 | Olympus MPlanN 10x NA | 0.25 | MP in project record | Primary low-risk clearance model pending installed-objective confirmation. |
| O-002 | Olympus MPlanN 10x working distance | 10.6 mm | MP in project record | Verify exact installed objective and reference surface. |
| O-003 | Available 50x IR objective NA | 0.65 | MP/reported | Optical wavelength suitability for 532 nm Raman remains unverified. |
| O-004 | 50x working-distance sources | 4.35-5.09 mm official range; 3.76-4.50 mm conflicting distributor range | MP conflict | Do not release Z stack until exact model/drawing and physical focus test are obtained. |
| O-005 | Rev A proposed window | 30 x 8 x 0.5 mm | ASM | Starting parameter only. Window material, coatings, Raman background and retention remain open. |
| O-006 | Calculated 10x lid opening | 29.749 x 8.0 mm | CALC | Derived from current parametric model; recompute after actual geometry. |
| O-007 | Calculated provisional 50x lid opening | 33.795 x 8.0 mm | CALC | Derived from unverified 50x WD/nose inputs. |
| O-008 | Existing swappable lid-port target | 40 x 14 mm | ASM | Preferred provisional parameter for a replaceable insert, not a final cut dimension. |
| O-009 | PlatformV5 through-opening | None detected topologically | ED | A real through-opening must be designed if transmitted light/lower access is required. |
| O-010 | Lower condenser/illumination clearance | TBD | EM required | Measure installed lower optics and all stage travel states. |

The final opening shall be computed from:

`clear aperture = union(objective nose swept envelope, excitation/collection cone, camera/illumination cone, sample scan envelope, focus travel) + measured safety margin`.

The available Z budget shall be checked as:

`objective WD - capillary focus depth - window thickness - objective-to-window air gap - tolerance stack - collision margin >= 0`.

The calculation must include refraction through the selected window and capillary wall. A CAD non-interference check alone is not proof of Raman signal or wavelength compatibility.

## 5. Capillary cartridge and support

| ID | Interface/dimension | Current value | Class | Release condition |
|---|---|---:|---|---|
| C-001 | Fused-silica finished OD | 0.363 +/- 0.010 mm | Supplier-confirmed project evidence | Measure actual sample/coating and preserve batch/lot provenance. |
| C-002 | Fused-silica ID | 0.100 +/- 0.004 mm | Supplier-confirmed project evidence | Confirm ordered part and batch. |
| C-003 | Current Rev A groove width | 0.473 mm | CALC/ASM | Validate seating, contact, print/machine capability and glass stress. |
| C-004 | KIMBLE K1 calculated OD range | 1.9-2.2 mm | MP-derived, unverified | Nonpressurized cartridge only after receiving inspection. |
| C-005 | KIMBLE current midpoint groove | 2.25 mm at 2.05 mm OD | CALC/ASM | Does not cover the published maximum. With 0.10 mm radial clearance, 2.40 mm is the calculated max-OD starting point; retention/contact still require design. |
| C-006 | Thermally controlled length target | 50 mm | ASM informed by existing project and CAP500 reference | Validate against heat load, uniformity, Raman scan, and available hardware. |
| C-007 | Capillary centerline relative to A and B | TBD | EM required | Measure PlatformV5/actual cartridge and set with inspection features. |
| C-008 | Cartridge repeatability at C | TBD | Requirement | Establish allowable XYZ/rotation from Raman spot size and focus tolerance. |

Required architecture:

1. Separate keyed cartridges for small fused silica and larger measured nonpressurized glass; no universal groove that relies on crushing or excessive clearance.
2. Two or more supports outside the optical zone with positive axial restraint that does not clamp the observation region.
3. Fine alignment forces applied to the cartridge body, never to bare glass.
4. Fitting torque and tubing loads reacted by external brackets, not by the cartridge or capillary.
5. Replaceable compliant thermal-contact element selected for compatibility and characterized for contact resistance and glass stress.
6. The inlet T-junction, terminal connectors, nuts and ferrules are not integral features of the microscope platform or thermal stage.
7. Connector service modules and the capillary cartridge must be removable and replaceable while the microscope platform remains mounted and its optical/thermal alignment remains undisturbed.

## 6. Continuous-flow connectors and routing

| ID | Interface/dimension | Current value | Class | Release condition |
|---|---|---:|---|---|
| F-001 | Existing IDEX P-712 nominal tubing interface | 1/16 inch OD (1.5875 mm) | MP | Confirm laboratory part identity/nameplate and mating hardware. |
| F-002 | P-712 port/thread | 1/4-28 flat-bottom; 0.50 mm through-hole | MP | Component specification only; not a glass transition or system rating. |
| F-003 | P-712 swept volume | 2.9 microlitre | MP | Include only after exact assembly is confirmed. |
| F-004 | Current modeled P-712-to-KIMBLE gap | 1.0 mm open gap | ED | Must remain visibly unconnected until a verified commercial transition is selected. |
| F-005 | Fused-silica minimum bend radius in supplier correspondence | 42.1 mm at stated proof/lifetime condition | MP/project evidence | Apply to the exact capillary; route without side load. |
| F-006 | Tool clearance outside enclosure | 10 mm | ASM | Replace with wrench/finger/torque-tool swept envelope from actual fittings. |
| F-007 | Inlet/outlet connector planes relative to D/C | TBD | EM/MP required | Measure existing parts and record nut, ferrule, tube and tool envelopes. |
| F-008 | Reduced printed connector-sleeve insertion body | 12 x 20 x 14.9 mm | ED, owner-supplied STL | Preserve as a separately printable part; do not use the overall STL envelope as the pocket size. |
| F-009 | Full printed connector-sleeve insertion body | 14 x 20 x 14.9 mm | ED, owner-supplied STL | Preserve as a separately printable part; do not use the overall STL envelope as the pocket size. |
| F-010 | Upper sleeve geometry, both variants | 4.2 x 20.005 x 4.2 mm | ED, owner-supplied STL | Verify bore and connector fit physically; the two disconnected-but-touching mesh shells require slicer inspection. |
| F-011 | T-junction and connector service architecture | Separate removable module; platform remains installed | Owner requirement, 2026-11-20 | Demonstrate removal/reinstallation of the complete printed connector sleeve and fittings without replacing the platform or disturbing the optical/thermal core. |
| F-012 | Inlet/outlet platform receiver gaps for printed sleeves | TBD | EM required for final fit | At both capillary connection ends, provide keyed insertion gaps that accept the selected F-008 or F-009 sleeve variant and align its supported connector/capillary path to datum C. Derive clearance from measured prints and fit coupons before modifying the functional platform. |

The service boundary is therefore:

`removable inlet T-junction/connector module -> removable capillary cartridge -> fixed Linkam-inspired optical/thermal stage -> removable outlet connector module`

The supplied connector sleeves are classified as separately printed service parts. At the capillary inlet and outlet ends, their rectangular bodies insert into platform receiver gaps following the original PlatformV5 approach; they are not boolean-merged into the platform. The capillary and connector hardware meet at these removable end modules. The pressure-wetted T-junction/fittings remain separate hardware supported by those sleeves. Pocket clearance, insertion direction, centerline alignment, retention and anti-rotation geometry remain open until the printed sleeves and receiver coupons are physically measured. The pressure-wetted circuit must remain entirely in rated vendor hardware and qualified capillary/fittings. Printed parts may provide guards, labels, strain relief, and non-pressure alignment only.

## 7. TEC, heating, sensing, and condensation

| ID | Thermal interface/dimension | Current value | Class | Release condition |
|---|---|---:|---|---|
| T-001 | Tark CP14-127-06-L1-W4.5 CAD envelope | 40 x 40 x 3.81 mm | MP/candidate | Verify the actual installed module and datasheet; reconcile older 62 x 62 mm equipment entry. |
| T-002 | Rev B cold rail | 96 x 12 x 5.4 mm nominal solid extent before groove | ED/ASM | Redesign around PlatformV5 and actual thermal contact; machine metal, do not infer performance from print. |
| T-003 | Current Rev B hot-side estimate | About 2.21 W under stated assumptions | CALC | Recompute with final loads, ambient, heater mode, contact resistance and selected sink/fan. |
| T-004 | PT100 count/location in Rev B | Three envelopes at X -30, 0, +30 mm | ASM | Select actual sensors, attachment, calibration, wiring and reference thermometer plan. |
| T-005 | Purge/dew-point operating margin | TBD | Requirement | Define from measured lab humidity, minimum surface temperature, leakage and purge gas certificate. |
| T-006 | Existing heat-sink receiver gap/holder and mounting plane E | TBD; preserve PlatformV5 feature for the same heat sink | Owner requirement + EM required | Do not resize, relocate or replace the original gap/holder. Measure the actual heat sink and PlatformV5 receiver, record coordinates/clearance/preload/load path, and verify reuse by physical fit. |
| T-007 | Purchased water-cooling block body | 40 x 80 x 12 mm nominal | VP, retailer listing | Purchased reference component only; do not redesign it. Keep the original PlatformV5 receiver geometry, and use this envelope only for reconciliation until receiving inspection. Tolerances, overall nozzle envelope, nozzle centers and mounting pattern are not supplied. |
| T-008 | Water-block barbs and hose | 9.5 mm nominal barb OD; 7-8 mm hose ID | VP, retailer listing | Measure the actual block and include hose bend/clamp/tool sweeps outside microscope travel. |
| T-009 | Marlow TR060 ceramic body | 40.13 +/- 0.64 mm square; porch envelope 44.70 +/- 0.64 x 40.13 +/- 0.64 mm | MP | Reference envelope only. Do not redesign or fuse into platform CAD; identify exact ordering suffix. |
| T-010 | Marlow TR060 thickness | 4.04 +/- 0.13 mm for -01/-01S; 3.91 +/- 0.03 mm for lapped/sealed variants listed | MP | Exact installed suffix required before final stack height and clamp travel. |

Thermal module boundaries:

- Metal thermal core: cold rail, spreader, heater interface, TEC faces, hot spreader and heat sink.
- Printed/modular structure: microscope adapter, guards, service lid, cable/strain relief, insulation retainers, and cartridge handles.
- Protected reused interface: the original PlatformV5 heat-sink gap/holder for the same existing heat sink; carry it into the revised stage as controlled reference geometry and verify it physically before release.
- Standalone platform: microscope mounting structure, top-side optical clearance (top-lit; no through-opening), heat-sink receiver, connector-sleeve gaps and removable-clamp reaction features only. It remains a complete mountable part when all accessories are removed.
- Separate stack assembled onto the platform: purchased 40 x 80 water-cooling block inserted into the preserved original receiver, purchased Marlow TEC on top, removable spreader/capillary cartridge, service lid/window, hoses and clamps. Neither the heat sink nor the TEC is redesigned as a custom platform feature.
- Dry-N2 enclosure: non-pressure volume with purge inlet/outlet, measured dew point, warm-window option, and drainage/condensate inspection.
- Electrical protection: independent current/temperature limits, sensor fault detection, overtemperature protection, and safe state external to the web app.

## 8. Software/data interface

The stage revision shall be represented in every experiment record with:

- CAD source commit and assembly revision.
- Platform/cartridge ID and capillary part/lot/measured OD.
- Objective ID, wavelength, calibration, and window ID.
- Sensor IDs/calibration dates and channel provenance.
- TEC/heater/controller/heat-sink IDs.
- Current qualification-gate states.

Existing read-only channels are retained. Proposed additions are `t_window_c`, `t_ambient_c`, `rh_ambient_pct`, `tec_voltage_v`, `heater_power_w`, `coolant_out_c`, `objective_id`, `cartridge_id`, `stage_revision`, and `qualification_state`. They are data/provenance fields, not command endpoints.

## 9. Physical measurements required before dimensional freeze

1. HORIBA table/recess/clamps: X/Y/Z, hole/slot coordinates, threads, corner radii, flatness, stage travel, cable/no-go envelopes.
2. Optical axis and selected objectives: exact model, nose profile, WD reference plane, focus travel, safe collision margin, 532 nm suitability, FOV and camera calibration.
3. Lower illumination/condenser envelope and working distance.
4. PlatformV5: contact faces, all interface features, capillary axis, heat-sink plane, connector planes, and the identity of the separate 12 x 8 x 8 mm component.
5. Capillary and connectors: actual OD/ID/coating, support points, fitting part numbers, tool envelope, torque reaction, tube bend radii.
6. TEC/hot side: exact module, cold/hot plates, flatness, mounting pattern, preload, sink/fan and coolant routing.

Record these in a revisioned measurement sheet with instrument, resolution/uncertainty, operator, date, photographs, and raw values. Until then, the final hole map and centerline Z remain TBD by design.
