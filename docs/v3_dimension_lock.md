# Assembly V3 — dimension lock and source confidence

**Date:** 2026-11-30. **Status:** DRY-FIT / CAD review only, NONPRESSURIZED.

This document applies the owner's instruction to follow the actual dimensions already in the Hydrates repository. No measured dimension is invented from a photo.

| Interface | Dimensional baseline | Grounding / limitation |
|---|---|---|
| Thorlabs XRR1 rotor | Ø81.0 mm; platform 23.0 mm above base datum | Published nominal stage specification, NOT a mating cavity diameter |
| XRR1 surrounding base | 110 × 91 mm | Published nominal dimensions; not used as printed-body fastener pattern |
| XRR1 mounting holes | **UNKNOWN in verified imperial geometry** | Obtain imperial XRR1 STEP/drawing, inspect screw engagement and orientation |
| Printed V3 main body | X 102 × Y 135 × Z 21 mm | Existing V3 fit-body STL bounding box, including 2 mm trial boss |
| Existing elongated receiver | Preserve V2 body exactly | Previous physical trial accepted; no change authorized |
| V3 XRR1 trial spigot | Ø78.5 / Ø79.5 / Ø80.5 mm, 2 mm projection | PROVISIONAL test diameters; Ø79.5 mm is first-fit trial, not recommended final machining |
| V3-B humidity outer | 78 × 83 mm | Model bounding box |
| V3-B humidity lower | z17.5..40.0; nominal 22.5 mm | Lower STL cut at provisional z40 |
| V3-B humidity upper | z40.0..55.0; nominal 15 mm | Upper STL model |
| **Humidity total height** | **37.5 mm** | Model top z55 minus bottom z17.5. NOT reduced from Rev B |
| V2 optical window | z31.31..32.31 mm | Preserve exactly unless new ray-trace and bench clearance verify change |
| Capillary observation zone | 12 mm | V2 split keeper/open zone; do not recreate Rev B 1.4 mm slot restriction |
| Purchased hot-side block | 40 × 80 × 12 mm | Reference/purchased unit, NOT merged into printable chassis |
| Cold block | 40 × 40 × 4.1 mm, 2.6 mm groove | Separate V2 machined aluminum component, not printable operating part |
| Inlet/outlet sleeve bore | Ø2.2 mm | Existing Rev B sleeve models and holders preserved |
| Glass capillary | OD 1.9..2.2 mm, ID 1.5..1.8 mm | Unverified interpretation; measure actual glass |

## Height engineering conclusion

The current two-part enclosure **still occupies 37.5 mm** even though the central objective well was recessed. The existing stack requires clamp/top standoff clearance up to about z45.5, with the original nominal roof underside at z52. A reduced outer roof without redesigning those load paths is not justified. Until physical objective/turret sweeps and spring-stop checks are available, **retain z55 and the 37.5 mm enclosure envelope**, not a fabricated 25- or 30-mm target. Future height reduction must be supported by an explicit sectioned collision study, a lid fastener redesign, and a window-height preservation check.

## XRR1 mating distinction

The microscope cavity fits the *stationary XRR1 body*. The printed green square region must mount to **the rotating XRR1 disc**, not the square outer casing or the microscope cavity. Its Ø81 platform size is not itself evidence that a concentric printed boss at Ø79.5 will register or fasten. The present Ø79.5 boss remains optional for a no-load fit test only.

**Do not cut mounting holes from XRR1/M metric drawings into the owner's imperial XRR1 body.** Measure or import the exact imperial model first. Require fastener load spreading, engagement and full-hose-rotation clearance. No glass, purchased TEC, aluminum water block, or capillary is unioned into the printed V3 chassis.

## Printer acceptance

Print-fit samples can be trialed off-system, but final STL approval requires Bambu slicing and actual dimensions, fit and clearance evidence. The V3-B split cover currently lacks positive fasteners, a compressive gasket gland and a verified purge path. It is not a sealed humidity enclosure or a pressure vessel.
