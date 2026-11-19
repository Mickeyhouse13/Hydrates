# MH-100 Rev B — engineering integration inventory

**Status:** design review only; not fabrication or pressurized-operation approval.
**Baseline:** KIMBLE KIMAX 34500-99 manufacturer K1, 100 mm long, ID 1.5–1.8 mm, nominal wall 0.20 mm; calculated OD 1.9–2.2 mm, design midpoint 2.05 mm. Prior silica design retained independently.
**Mixer:** IDEX P-712 PEEK Tee, 0.50 mm bore, 1/16-in nominal tubing ports. COTS connection is *illustrative*, not a selected seal.

## Source-to-artifact map

| Item | Authoritative source | Current status |
|---|---|---|
| Rev B stage geometry | `src/mh100/cad/revb_stage.py` | Initial parametric OCC design; overlap/fit regression added, not physically validated |
| Stage thermal calculation | `src/mh100/calculations/revb_thermal.py` | Analytical, sensitivity/boundary assumptions; cooling calculation only |
| Heating requirement screen | `src/mh100/calculations/revb_heating.py` | Newly implemented parameterized energy/loss estimate; no heater/controls/safety hardware designed |
| Capillary fluidics | `src/mh100/calculations/revb_fluidics.py` | Liquid-only reference at K1 bounds; gas-liquid not qualified |
| Stage report | `docs/revb/thermal_stage_report.md` | Model numbers, not instrument results |
| Connection assessment | `docs/revb/glass_peek_connection_assessment.md` | Vendor fittings not selected, seal unverified |
| COTS visualization | `cots_connection_transition` | Reference-only, not a purchasable BOM line |
| Laboratory monitor | `frontend/`, `backend/` | Local single-operator simulation/replay/read-only monitoring; not internet hardened |
| Engineering portal | `engineering-portal/index.html` | Static read-only review; no hardware endpoints |

## BOM / integration matrix (selection versus envelope)

| Item | Status | CAD representation | Outstanding requirement |
|---|---|---|---|
| KIMBLE 34500-99 tube | Commercial item selected | Glass tube at 2.05 mm calculated OD midpoint | Receiving inspection; no methane-pressure rating |
| IDEX P-712 Tee | Commercial item selected | Provisional exterior envelope | Manufacturer outline / purchased mating hardware |
| Glass connection | **NOT SELECTED** | Illustrative COTS transition | Matched dimensioned seal and approved assembly |
| Tark CP14-127-06 TEC | Catalog family selected | 40 × 40 × 3.81 mm envelope | Check exact module, mounting and preload against datasheet |
| Copper cold rail and spreader | Proposed custom parts | Parametric solids | Interference, machining and thermal interface validation |
| Hot-side spreader + finned sink | Proposed layout | Illustrative finned solid | Choose commercial fan/sink; verify airflow, Rtheta and attachment |
| PT100 x3 | Instrument envelopes | Approximate sensor solids | Actual sensor form, attachment and calibration |
| PEEK cartridge + insulation | Proposed parts | Parametric envelopes | Glass retention, creep, condensation, tolerances, thermal contact |
| Optical window / microscope | Proposed interface | Optical window envelope | Physical objective fit and usable Raman/illumination path |
| Heater / heating mode | **NOT DESIGNED / QUALIFIED** | No dedicated heater in Rev B stage | Heating load, controller, overshoot and safety interlock design |

## Additional CAD and heat-transfer review findings

1. The earlier PEEK cartridge and cold rail had bulk-overlapping initial Z extents. Source geometry was changed to seat PEEK at the copper rail's top face; the new boundary still needs executed solid-intersection and assembly-clearance tests across the OD range.
2. The nominal glass tube and its supporting cartridge use an oversized relief. CAD no-interpenetration does **not** imply retained glass, reliable thermal contact, or assembly compliance.
3. The reported 2.21 W TEC hot-side heat and 1.357 K/W allowable sink resistance use **assumed** 22 °C ambient and 25 °C sink target. The finned heatsink shape is not a sourced commercial device and cannot substantiate forced-air performance; recalculate for actual mounting/fan conditions and worst-case heat loads.
4. The thermal model does not establish active heating-mode capability. Heating/cooling claims should remain separate.
5. The optical objective clearance estimate is analytical only. Window thickness, objective front lens, focus travel, and instrument clearance need actual checks.
6. The 0.50 mm Tee hole cannot be treated as the outer sealing diameter for the approximately 2 mm OD glass.

## Gate states

- Software review portal: **IMPLEMENTED** when its source is committed; **DEPLOYED** only with a ready and checked deployment.
- Geometry source: **IMPLEMENTED**; printed and assembled fit **PENDING**.
- Bambu Studio slicing and calibration coupon: **PENDING**.
- Optical microscope fit and Raman clearance: **PENDING**.
- TEC mounting, heating, hot-side rejection, insulation and condensation: **PENDING**.
- COTS glass sealing, methane pressure qualification and institutional authorization: **BLOCKED**.

## Next accepted tests

CAD: execute `tests/test_revb_stage_clearance.py` (and full CAD suite), then check broad-phase and boolean overlaps in thermal stack, sensors, frame/window, glass and cooling envelope.
Thermal: run cooling load over ambient, contact and OD uncertainty; choose a real heat sink with manufacturer resistance and airflow, then design physical TEC preload and warming mode.
Fluidics: obtain selected commercial fittings; only then calculate confirmed adapter dead volume and pressure-drop consequences.
Production: verify browser navigation, static data provenance, security exposure and that *no* lab commands are reachable from the review portal.
