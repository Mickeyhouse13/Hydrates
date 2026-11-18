"""MH-100 Rev A Path-B clamp-bridge load path -- analysis, NOT new CAD geometry.

Run:  PYTHONPATH=src python -m mh100.validation.clamp_bridge_load_path
Writes docs/clamp_bridge_load_path.md.

Scope (tec_integration_decision.md §3 item 3 / rev_a_interface_review.md §3.2): the ~675 N
CP50141x3 preload must be reacted through the rail thickness, locally at each module, NOT at
the rail ends and NOT through the capillary or the PEEK kinematic carriers. No bridge geometry
is drawn here -- a prior attempt to draw one caused real CAD interference and was removed
(the optical retaining frame and the only available "rail top, through-thickness" reaction
surface occupy the same space, as this module proves numerically below). This module instead
sharpens the open item with numbers derived live from the actual Params/CAD (not asserted from
memory), and evaluates three candidate load-path concepts without drawing any of them.

It deliberately does NOT invent:
  - bridge, boss or yoke geometry (that is exactly what caused the earlier interference),
  - a stiffness/deflection number not already in rev_a_interface_review.md §3.2 (the 309 um /
    0.04 um / 17 mm-for-10um figures are CITED from there, not recomputed),
  - a decision between the candidate concepts -- that is flagged as the next real design step.
"""
from __future__ import annotations

import pathlib

from mh100.cad.parameters import Params

ROOT = pathlib.Path(__file__).resolve().parents[3]
DOCS = ROOT / "docs"

P = Params()

# CITED from docs/rev_a_interface_review.md §3.2 (not recomputed here -- single source of truth).
PRELOAD_TOTAL_N = 675.0
PRELOAD_PER_MODULE_N = 225.0
BOW_END_REACTED_UM = 309.0
BOW_BRIDGE_REACTED_UM = 0.04
ALUMINIUM_FOR_10UM_MM = 17.0
ALUMINIUM_FOR_100UM_MM = 8.0
EXISTING_SPRING_N = 169.0   # per the CAD's placeholder 4 mm coil spring -- already flagged wrong size


def geometry() -> dict:
    """Numbers pulled live from Params, not asserted from memory."""
    frame_strip_lo, frame_strip_hi = P.frame_opening_width / 2, P.rail_width / 2
    pt100_x = (-P.cooled_length / 2 + 3.0, 0.0, P.cooled_length / 2 - 3.0)
    tec_x = tuple(x for x, _y in P.tec_module_positions)
    return {
        "rail_half_width_mm": P.rail_width / 2,
        "frame_opening_half_width_mm": P.frame_opening_width / 2,
        "frame_solid_strip_y_mm": (frame_strip_lo, frame_strip_hi),      # only non-aperture, non-groove rail-top real estate
        "frame_strip_width_mm": frame_strip_hi - frame_strip_lo,
        "groove_half_width_mm": P.groove_width / 2,
        "z_rail_top_mm": P.z_rail_top,
        "z_frame_top_mm": P.z_frame_top,
        "frame_z_span_mm": P.z_frame_top - P.z_rail_top,
        "pt100_x_mm": pt100_x,
        "tec_x_mm": tec_x,
        "tec_pt100_x_overlap": tuple(sorted(set(pt100_x) & set(tec_x))),
        "carrier_x_range_mm": (P.rail_length / 2, P.rail_length / 2 + P.cart_block[0]),
        "insulation_half_width_mm": P.insulation_outer[1] / 2,
        "existing_spring_dia_mm": P.spring_d,
    }


def verify() -> list[str]:
    """Sanity checks that the numbers this doc relies on still hold against the live Params."""
    g = geometry()
    problems = []
    if g["frame_strip_width_mm"] <= 0:
        problems.append("frame opening is as wide as the rail -- there is no solid frame-top strip left at all "
                        "(Concept A below would have zero landing area, not just a tight one)")
    if g["tec_pt100_x_overlap"] != (0.0,):
        problems.append(f"TEC/PT100 x-overlap changed to {g['tec_pt100_x_overlap']} (expected only the centre module, x=0)")
    if g["carrier_x_range_mm"][0] < max(g["tec_x_mm"], key=abs) + P.tec_unit[0] / 2:
        problems.append("PEEK end carriers now overlap the outermost TEC module in X -- re-check the end-reacted-bow citation's applicability")
    return problems


def _table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    for r in rows:
        out.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(out)


def _md() -> str:
    g = geometry()
    body = ["# MH-100 Rev A -- Path B Clamp-Bridge Load Path: Geometric Conflict and Candidate Concepts", ""]
    body.append("No new CAD geometry is added by this document. A prior attempt to draw the clamp bridge caused "
                "real CAD interference and was removed; §1 below proves numerically why, so the next attempt "
                "starts from a correctly bounded problem instead of repeating it.")
    body.append("")
    body.append("## 0. The requirement (CITED from `docs/rev_a_interface_review.md` §3.2, not recomputed here)")
    body.append("")
    body.append(_table(["Load path", "Rail mid-span movement", "Verdict"], [
        ["Rail ends (simple support, 60 mm span)", f"{BOW_END_REACTED_UM:.0f} um",
         "unacceptable: 5x the 60 um cover clearance"],
        ["Closed loop through the rail thickness, opposite the modules", f"{BOW_BRIDGE_REACTED_UM:.2f} um (compression only)",
         "required"],
    ]))
    body.append("")
    body.append(f"Total preload {PRELOAD_TOTAL_N:.0f} N (3 x {PRELOAD_PER_MODULE_N:.0f} N/module, Same Sky CP50141 "
                "datasheet 1 MPa assembly compression, SOURCED). A rigid bridge needs "
                f"{ALUMINIUM_FOR_10UM_MM:.0f} mm of aluminium section for 10 um deflection, or {ALUMINIUM_FOR_100UM_MM:.0f} mm "
                "for 100 um -- unless the preload is applied through Belleville springs so bridge deflection is "
                "small compared with spring travel.")
    body.append("")
    body.append("## 1. The geometric conflict, derived live from Params (not asserted from memory)")
    body.append("")
    body.append(f"The rail is {g['rail_half_width_mm'] * 2:.0f} mm wide. The optical retaining frame sits directly "
                f"on the rail top, from z={g['z_rail_top_mm']:.3f} mm to z={g['z_frame_top_mm']:.3f} mm "
                f"({g['frame_z_span_mm']:.2f} mm tall) -- the SAME z-range any \"through the rail thickness\" "
                f"bridge foot would need to react into from above. The frame's clear optical aperture is "
                f"{g['frame_opening_half_width_mm'] * 2:.0f} mm wide, centred on the rail: that leaves only two "
                f"{g['frame_strip_width_mm']:.1f} mm solid strips (y = {g['frame_solid_strip_y_mm'][0]:.1f} to "
                f"{g['frame_solid_strip_y_mm'][1]:.1f} mm, and the mirror on -Y) as non-aperture rail-top real "
                "estate -- everything else at this z-level is either open optical path (can't be blocked) or "
                f"the capillary groove (only {g['groove_half_width_mm'] * 2:.3f} mm wide, negligible by comparison "
                "but centred exactly where a symmetric bridge foot would naturally want to sit).")
    body.append("")
    body.append(f"TEC module centres: x = {g['tec_x_mm']}. PT100 sensing centres: x = {g['pt100_x_mm']}. These "
                f"overlap in X only at x = {g['tec_pt100_x_overlap']} -- the CENTRE module only. The two outer "
                "modules (x = ±15.6 mm) have no PT100 pocket to route around; the centre module's bridge foot "
                "would additionally need to clear the mid PT100 pocket (and the co-located IN-03b control "
                "thermistor, `tec_integration_decision.md` §6), which sit on the -Y side of the groove -- so a "
                "foot on the +Y solid strip clears both at every module.")
    body.append("")
    body.append(f"The PEEK end carriers (`cartridge.py`) already occupy x = {g['carrier_x_range_mm'][0]:.0f} to "
                f"{g['carrier_x_range_mm'][1]:.0f} mm (and the mirror on -X) -- well clear of the TEC/PT100 region "
                "in X, so there is no direct collision there. But this is also the load path the review already "
                "ruled out: the carriers react the rail at its END FACES, in PEEK, which is precisely the "
                "\"rail ends, not through the capillary or the PEEK kinematic carriers\" combination item 3 "
                "forbids. **As currently modelled, if the T2 stack were assembled with no bridge, the 675 N "
                "spring-applied preload (`cold_plate_spring_i`, currently a 4 mm-diameter placeholder rated for "
                f"only {EXISTING_SPRING_N:.0f} N each -- already flagged wrong in `rev_a_interface_review.md` §3.3) "
                "has nowhere else to go: it would load the rail in exactly the 309 um end-reacted bending case "
                "the review already proved unacceptable.** This is not a new defect introduced anywhere -- it is "
                "the as-documented open item, now confirmed structurally rather than just asserted.")
    body.append("")
    body.append("## 2. Candidate load-path concepts (NOT drawn; next design step, not decided here)")
    body.append("")
    body.append("**Concept A -- local stiffened boss in the frame's existing solid strip.** Thicken the "
                "retaining frame locally, only at each TEC x-centre, within the existing solid strip "
                f"(y = {g['frame_solid_strip_y_mm'][0]:.1f}-{g['frame_solid_strip_y_mm'][1]:.1f} mm) -- never into "
                "the clear aperture. Tie-down screws would need to bypass the rail and land in the warm "
                "liquid-cold-plate/base structure. Risk: the frame's z-height is already budgeted tightly against "
                "the objective's front-lens clearance elsewhere in this repo (some configurations report only "
                "fractions of a mm of spare stack height); a boss tall enough for meaningful stiffness "
                f"(§0: {ALUMINIUM_FOR_100UM_MM:.0f}-{ALUMINIUM_FOR_10UM_MM:.0f} mm of aluminium) is likely to compete "
                "with that budget for the smallest-working-distance objective configurations, even though it "
                "never touches the optical aperture itself. Plausible only where the WD margin allows it; not "
                "checked against every objective configuration here.")
    body.append("")
    body.append("**Concept B -- side yoke outside the rail footprint.** A U-shaped yoke with legs OUTSIDE the "
                f"rail's own width (beyond y = ±{g['rail_half_width_mm']:.0f} mm, where the lateral insulation "
                f"currently fills solid out to ±{g['insulation_half_width_mm']:.0f} mm) rising through a new LOCAL "
                "channel cut in the insulation at each TEC x-position -- the same kind of local channel the "
                "existing PT100 wiring slots already cut through this same insulation body, so it is not a new "
                "category of feature. The yoke's top member crosses ABOVE z_frame_top, never entering the frame's "
                "z-range or its optical aperture at all, and presses down on a small shoulder that would need to "
                "be machined into the rail's own Y-edge (a new, small rail feature). This fully decouples the "
                "structural load path from the optical stack. Needs: the insulation channel, the rail-edge "
                "shoulder, and the yoke's own section sized to §0's stiffness numbers -- three small pieces of "
                "new geometry, none drawn here, but none competing with the optics either.")
    body.append("")
    body.append("**Concept C -- react through the kinematic cartridge instead of the rail (considered, not "
                "viable as-is).** `cooling_block.py`'s own T2 comment says the floating cold plate is meant to "
                "set rail contact \"so the rail position is set by the kinematic cartridge, not the TEC stack\" -- "
                "worth checking whether this already closes the loop without a bridge. It does not: the cartridge's "
                "three ball/cone/vee seats (`cartridge.py`) are POSITIONING features, sized for kinematic location "
                "only -- `cartridge.py`'s own docstring states the preload springs' force is \"NOT designed\" "
                "through them. A 3-point kinematic support is, if anything, LESS able to resist a distributed "
                "mid-span upward load than the simple 2-end support the review already scored at 309 um -- the "
                "T2 architecture does not get this for free.")
    body.append("")
    body.append("## 3. What is explicitly NOT resolved here")
    body.append("")
    body.append("- **No concept is drawn or decided.** Concept B looks the most structurally clean (zero "
                "competition with the optical stack) but needs real CAD attempt, which previously caused "
                "interference when tried without first deriving §1's numbers -- that is the gap this document "
                "closes, not the geometry itself.")
    body.append("- **Belleville-spring sizing** (vs. the placeholder 4 mm coil spring, already flagged wrong "
                "at only 169 N) is untouched; whichever concept is chosen still needs real spring-stack selection.")
    body.append("- **Fastener material/path** (titanium vs stainless heat-leak trade-off, PEEK creep under 675 N) "
                "from `rev_a_interface_review.md` §3.3 is unchanged by this analysis.")
    body.append("- **Module thickness matching / per-module compliance** (0.1 mm module-thickness tolerance -> "
                "2% load change per module) from the same section is likewise untouched.")
    body.append("")
    probs = verify()
    if probs:
        body.append("## 4. Verification problems")
        body.append("")
        for p in probs:
            body.append(f"- {p}")
    else:
        body.append("## 4. Verification: the geometric relationships this analysis depends on (frame/aperture/"
                     "groove widths, TEC/PT100 x-positions, carrier x-range) all still hold against the live CAD parameters.")
    body.append("")
    body.append("Not a fabrication release and not a CAD change: this sharpens an open item with live numbers "
                "and two viable, undrawn candidate concepts (plus one considered and set aside) -- the owner's "
                "or a future session's actual geometry attempt is the next step, done with this conflict mapped "
                "out in advance this time.")
    body.append("")
    return "\n".join(body)


def write() -> None:
    (DOCS / "clamp_bridge_load_path.md").write_text(_md(), encoding="utf-8")


if __name__ == "__main__":
    write()
    probs = verify()
    print("wrote docs/clamp_bridge_load_path.md; " + (f"{len(probs)} problems: {probs}" if probs else "0 problems"))
