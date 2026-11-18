# MH-100 Rev A -- Path B Clamp-Bridge Load Path: Geometric Conflict and Candidate Concepts

No new CAD geometry is added by this document. A prior attempt to draw the clamp bridge caused real CAD interference and was removed; §1 below proves numerically why, so the next attempt starts from a correctly bounded problem instead of repeating it.

## 0. The requirement (CITED from `docs/rev_a_interface_review.md` §3.2, not recomputed here)

| Load path | Rail mid-span movement | Verdict |
|---|---|---|
| Rail ends (simple support, 60 mm span) | 309 um | unacceptable: 5x the 60 um cover clearance |
| Closed loop through the rail thickness, opposite the modules | 0.04 um (compression only) | required |

Total preload 675 N (3 x 225 N/module, Same Sky CP50141 datasheet 1 MPa assembly compression, SOURCED). A rigid bridge needs 17 mm of aluminium section for 10 um deflection, or 8 mm for 100 um -- unless the preload is applied through Belleville springs so bridge deflection is small compared with spring travel.

## 1. The geometric conflict, derived live from Params (not asserted from memory)

The rail is 12 mm wide. The optical retaining frame sits directly on the rail top, from z=-0.013 mm to z=1.387 mm (1.40 mm tall) -- the SAME z-range any "through the rail thickness" bridge foot would need to react into from above. The frame's clear optical aperture is 8 mm wide, centred on the rail: that leaves only two 2.0 mm solid strips (y = 4.0 to 6.0 mm, and the mirror on -Y) as non-aperture rail-top real estate -- everything else at this z-level is either open optical path (can't be blocked) or the capillary groove (only 0.473 mm wide, negligible by comparison but centred exactly where a symmetric bridge foot would naturally want to sit).

TEC module centres: x = (-15.6, 0.0, 15.6). PT100 sensing centres: x = (-22.0, 0.0, 22.0). These overlap in X only at x = (0.0,) -- the CENTRE module only. The two outer modules (x = ±15.6 mm) have no PT100 pocket to route around; the centre module's bridge foot would additionally need to clear the mid PT100 pocket (and the co-located IN-03b control thermistor, `tec_integration_decision.md` §6), which sit on the -Y side of the groove -- so a foot on the +Y solid strip clears both at every module.

The PEEK end carriers (`cartridge.py`) already occupy x = 30 to 38 mm (and the mirror on -X) -- well clear of the TEC/PT100 region in X, so there is no direct collision there. But this is also the load path the review already ruled out: the carriers react the rail at its END FACES, in PEEK, which is precisely the "rail ends, not through the capillary or the PEEK kinematic carriers" combination item 3 forbids. **As currently modelled, if the T2 stack were assembled with no bridge, the 675 N spring-applied preload (`cold_plate_spring_i`, currently a 4 mm-diameter placeholder rated for only 169 N each -- already flagged wrong in `rev_a_interface_review.md` §3.3) has nowhere else to go: it would load the rail in exactly the 309 um end-reacted bending case the review already proved unacceptable.** This is not a new defect introduced anywhere -- it is the as-documented open item, now confirmed structurally rather than just asserted.

## 2. Candidate load-path concepts (NOT drawn; next design step, not decided here)

**Concept A -- local stiffened boss in the frame's existing solid strip.** Thicken the retaining frame locally, only at each TEC x-centre, within the existing solid strip (y = 4.0-6.0 mm) -- never into the clear aperture. Tie-down screws would need to bypass the rail and land in the warm liquid-cold-plate/base structure. Risk: the frame's z-height is already budgeted tightly against the objective's front-lens clearance elsewhere in this repo (some configurations report only fractions of a mm of spare stack height); a boss tall enough for meaningful stiffness (§0: 8-17 mm of aluminium) is likely to compete with that budget for the smallest-working-distance objective configurations, even though it never touches the optical aperture itself. Plausible only where the WD margin allows it; not checked against every objective configuration here.

**Concept B -- side yoke outside the rail footprint.** A U-shaped yoke with legs OUTSIDE the rail's own width (beyond y = ±6 mm, where the lateral insulation currently fills solid out to ±21 mm) rising through a new LOCAL channel cut in the insulation at each TEC x-position -- the same kind of local channel the existing PT100 wiring slots already cut through this same insulation body, so it is not a new category of feature. The yoke's top member crosses ABOVE z_frame_top, never entering the frame's z-range or its optical aperture at all, and presses down on a small shoulder that would need to be machined into the rail's own Y-edge (a new, small rail feature). This fully decouples the structural load path from the optical stack. Needs: the insulation channel, the rail-edge shoulder, and the yoke's own section sized to §0's stiffness numbers -- three small pieces of new geometry, none drawn here, but none competing with the optics either.

**Concept C -- react through the kinematic cartridge instead of the rail (considered, not viable as-is).** `cooling_block.py`'s own T2 comment says the floating cold plate is meant to set rail contact "so the rail position is set by the kinematic cartridge, not the TEC stack" -- worth checking whether this already closes the loop without a bridge. It does not: the cartridge's three ball/cone/vee seats (`cartridge.py`) are POSITIONING features, sized for kinematic location only -- `cartridge.py`'s own docstring states the preload springs' force is "NOT designed" through them. A 3-point kinematic support is, if anything, LESS able to resist a distributed mid-span upward load than the simple 2-end support the review already scored at 309 um -- the T2 architecture does not get this for free.

## 3. What is explicitly NOT resolved here

- **No concept is drawn or decided.** Concept B looks the most structurally clean (zero competition with the optical stack) but needs real CAD attempt, which previously caused interference when tried without first deriving §1's numbers -- that is the gap this document closes, not the geometry itself.
- **Belleville-spring sizing** (vs. the placeholder 4 mm coil spring, already flagged wrong at only 169 N) is untouched; whichever concept is chosen still needs real spring-stack selection.
- **Fastener material/path** (titanium vs stainless heat-leak trade-off, PEEK creep under 675 N) from `rev_a_interface_review.md` §3.3 is unchanged by this analysis.
- **Module thickness matching / per-module compliance** (0.1 mm module-thickness tolerance -> 2% load change per module) from the same section is likewise untouched.

## 4. Verification: the geometric relationships this analysis depends on (frame/aperture/groove widths, TEC/PT100 x-positions, carrier x-range) all still hold against the live CAD parameters.

Not a fabrication release and not a CAD change: this sharpens an open item with live numbers and two viable, undrawn candidate concepts (plus one considered and set aside) -- the owner's or a future session's actual geometry attempt is the next step, done with this conflict mapped out in advance this time.
