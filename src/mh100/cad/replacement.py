"""Phase 4: assembly / replacement feasibility of the capillary cartridge (capillary + two fitting blocks).

Procedure modelled (fasteners, seals and tubing unions omitted):
  1. remove enclosure lid + lid window, 2. remove retaining frame + cover, 3. disconnect the fittings from the T-junction and
  pressure tap (butt faces; unions not designed), 4. lift the cartridge straight up.
Step 4 is checked as a vertical sweep of each cartridge piece (its bounding box extruded up by `lift`) against every part that
remains in place. A clear sweep is necessary, not sufficient (hand access, tool clearance and seal release are not modelled).
"""
from __future__ import annotations

import cadquery as cq

from .common import overlap_volume, box
from .assembly import INTERFERENCE_TOL_MM3

CARTRIDGE = ("capillary_silica", "capillary_coating", "fitting_inlet", "fitting_outlet")
REMOVED_FIRST = ("enclosure_lid", "enclosure_window", "retaining_frame", "optical_cover", "notch_seal_upper_inlet", "notch_seal_upper_outlet")
SEQUENCE = [
    "Park the objective, wide-field camera and LED bar clear of the window (imaging envelopes are not in the lift path)",
    "Remove enclosure lid and lid window (fasteners/gasket not designed)",
    "Remove retaining frame and optical cover",
    "Disconnect inlet fitting from T-junction and outlet fitting from pressure tap (unions not designed)",
    "Lift the cartridge (capillary + 2 fitting blocks) vertically out of rail groove, posts, shell slots and brackets",
]


def lift_sweep(parts, lift=40.0):
    """Return {cartridge piece: {blocking part: overlap mm3}} for a straight vertical lift."""
    byname = {x.name: x for x in parts}
    fixed = [x for x in parts if x.name not in CARTRIDGE and x.name not in REMOVED_FIRST and x.role != "imaging"]   # imaging envelopes are parked first
    out = {}
    for n in CARTRIDGE:
        b = byname[n].bbox()
        sweep = box(b[0], b[1], b[2], b[3], b[4], b[5] + lift)
        blockers = {}
        for f in fixed:
            fb = f.bbox()
            if fb[1] <= b[0] or fb[0] >= b[1] or fb[3] <= b[2] or fb[2] >= b[3] or fb[5] <= b[4]:
                continue
            v = overlap_volume(sweep, f.wp)
            if v > INTERFERENCE_TOL_MM3:
                blockers[f.name] = v
        if blockers:
            out[n] = blockers
    return out
