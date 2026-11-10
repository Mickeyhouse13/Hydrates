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
CARTRIDGE_T2 = ("cold_rail", "pt100_inlet", "pt100_mid", "pt100_outlet")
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
    t2 = "cartridge_end_inlet" in byname
    cart = CARTRIDGE + tuple(n for n in byname if (t2 and n in CARTRIDGE_T2) or n.startswith("cartridge_"))     # T2: rail, PEEK carriers, adjusters, PT100 sensors lift too
    fixed = [x for x in parts if x.name not in cart and x.name not in REMOVED_FIRST and not x.name.startswith("lid_port_insert_") and x.role != "imaging"]   # imaging envelopes are parked first
    base_top = max((x.bbox()[5] for x in parts if x.name == "base"), default=None)
    out = {}
    for n in cart:
        b = list(byname[n].bbox())
        if n.startswith("cartridge_adjuster_") and base_top is not None:
            b[4] = max(b[4], base_top + 1e-3)                    # ball tips sit in the base seats: the sweep starts at the base top
        b = tuple(b)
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
