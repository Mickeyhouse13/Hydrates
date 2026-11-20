# Standalone modular platform assembly boundary

Decision date: 2026-11-20

Status: controlled architecture requirement. This is not a released fabrication drawing or a physical validation record.

## 1. Design intent

The customized microscope platform is developed as an independent chassis. It mounts to the HORIBA microscope, establishes the optical axis, and provides serviceable receiver interfaces. It must remain structurally complete and mountable when the cooling, TEC, capillary, connector and lid components are removed.

The completed assembly should provide the useful functions of a Linkam CAP500-style capillary stage - compact microscope mounting, centered optical access, capillary support, controlled heating/cooling, service access and condensation management - through separately replaceable parts rather than a single integrated commercial-stage body.

## 2. Platform part: included features

- Verified HORIBA mounting interface and independent structural load path.
- Central optical opening, objective sweep clearance and lower-illumination clearance.
- Preserved receiver gap/holder for the existing 40 x 80 mm water-cooling block.
- Keyed receiver gaps at the capillary inlet and outlet ends for the selected separately printed connector-sleeve variant.
- Datum features for capillary-cartridge alignment.
- Fastener and reaction features for removable clamps, spreader, cartridge and lid.
- Purge enclosure interfaces, cable routing, guards and condensate-management provisions where these belong to the chassis.

## 3. Separate assembly parts: excluded from the platform solid

| Part | Assembly relationship | CAD treatment |
|---|---|---|
| 40 x 80 mm water-cooling block | Purchased part inserted into the preserved original PlatformV5 receiver | Separate COTS reference part only; do not redesign; receiving measurements required |
| Marlow TR060-6.5-40 TEC | Placed on top of the inserted heat sink | Separate COTS reference envelope only; do not redesign |
| Thermal spreader/cold rail | Above the TEC and below/supporting the capillary cartridge as later selected | Separate machined part |
| Printed connector sleeves | Insert into keyed gaps at the capillary inlet and outlet ends; support alignment where the capillary/connector assembly meets | Separate printable service parts; alternative sleeve variants remain replaceable |
| T-junctions, fittings, ferrules and hoses | Supported by removable sleeves/brackets | Separate pressure-wetted vendor parts; never platform material |
| Capillary cartridge | Located by platform datums | Separate replaceable cartridge |
| Optical window and service lid | Retained above the observation region | Separate service parts |
| Clamps, TIM and fasteners | Apply/transfer controlled assembly loads | Separate BOM items |

## 4. Reference stack

From the microscope mounting side toward the capillary/optical region, the intended modular relationship is:

`standalone platform -> inserted 40 x 80 water-cooling block -> purchased Marlow TEC -> removable spreader/cold rail -> capillary cartridge -> window/service lid`

This notation defines assembly order and ownership only. It does not finalize orientation, preload, fastener pattern, stack height or thermal performance.

## 5. Verified document values and unresolved interfaces

### Vendor-published water block

- Body: 40 x 80 x 12 mm nominal.
- Barbed nozzle OD: 9.5 mm nominal.
- Hose compatibility: 7-8 mm ID nominal.
- Missing: dimensional tolerances, overall envelope including barbs, nozzle-center coordinates, mounting pattern, flatness specification and rated coolant pressure.

These are retailer values, not a manufacturer-controlled drawing. They do not authorize a redesign of the purchased heat sink or a catalogue-derived change to the receiver. Preserve the original PlatformV5 receiver geometry, then measure the physical block and confirm its existing fit before that carried-over interface is released.

### Manufacturer-published Marlow TR060-6.5-40

- Ceramic body: 40.13 +/- 0.64 mm square.
- Porch-inclusive envelope: 44.70 +/- 0.64 by 40.13 +/- 0.64 mm.
- Thickness: 4.04 +/- 0.13 mm for -01/-01S, or 3.91 +/- 0.03 mm for the listed lapped/sealed variants.
- The manufacturer recommends uniform clamping to a flat surface with thermal-interface material and a non-condensing environment.

The exact ordering suffix and physical module are not yet identified. The platform therefore reserves a reference/sweep envelope but does not reproduce, modify or structurally absorb the TEC.

## 6. Release conditions

The standalone platform cannot receive final interface dimensions until the HORIBA mounting geometry, optical axis, original PlatformV5 heat-sink holder, actual water block/nozzles, exact Marlow suffix and required clamp/load path are measured. A passing CAD or software test does not demonstrate thermal performance, component fit, fabrication readiness or pressure authorization.
