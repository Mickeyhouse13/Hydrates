"""Part A item 6: tolerancing test coupons for the interfaces the authoritative CAD has explicitly left
undesigned everywhere (schedule.py: "fasteners omitted", "clamp fasteners... undesigned", "retention...NOT
designed", "thread, lock and range undesigned"). These are standalone calibration aids, generated here, NOT
part of the authoritative assembly and NOT a claim that any of this geometry is the final fastening/retention
design -- they exist so the V0 print can empirically pick working clearances before anything is committed to
drawings. Every coupon is parametric from the live Params so its reference dimensions track the real design
(the port-insert and cartridge-seat coupons are literally scaled copies of the authoritative apertures), but
the clearance LADDERS themselves are standard DfAM practice values, not derived from any CAD source.
"""
from __future__ import annotations

import pathlib

import cadquery as cq

from .common import Part, box, cyl_z
from .parameters import Params

ROOT = pathlib.Path(__file__).resolve().parents[3]
OUT = ROOT / "outputs" / "prototype_v0" / "coupons"

# M-size -> (clearance-hole dia, tap/snug-hole dia) mm, standard reference values (not from this repo's CAD)
SCREW_LADDER = {"M2": (2.4, 1.8), "M2.5": (2.9, 2.2), "M3": (3.4, 2.6), "M4": (4.5, 3.4)}


def coupon_screw_ladder():
    """A4) flat plate with graduated clearance + tap/snug holes for M2-M4 -- establishes real screw-hole
    tolerances before any part in the assembly (base, brackets, lid, terminal blocks, ...) commits to one;
    none of those parts currently have a fastener scheme at all."""
    n = len(SCREW_LADDER)
    pitch = 18.0
    L, W, Tk = n * pitch + 10.0, 40.0, 5.0
    wp = box(-L / 2, L / 2, -W / 2, W / 2, 0, Tk)
    for i, (label, (dc, dt)) in enumerate(SCREW_LADDER.items()):
        x = -L / 2 + 10.0 + i * pitch
        wp = wp.cut(cyl_z(-1, Tk + 1, x, 10.0, dc))      # clearance hole, +Y row
        wp = wp.cut(cyl_z(-1, Tk + 1, x, -10.0, dt))     # tap/snug hole, -Y row
    notes = ("+Y row = clearance holes, -Y row = tap/snug holes, left to right: " +
             ", ".join(f"{k} (clr {v[0]}mm / tap {v[1]}mm)" for k, v in SCREW_LADDER.items()) +
             ". Mark which pair actually seats its screw snugly; that becomes the hole size for base/brackets/"
             "lid/terminal-block fasteners, none of which have a fastener scheme in the authoritative CAD yet.")
    return Part("coupon_screw_ladder", wp, "peek", "reference", provisional=True, notes=notes)


def coupon_snap_fit(thicknesses=(1.0, 1.5, 2.0)):
    """A6) a candidate cantilever-snap lid/frame retention scheme at 3 tab thicknesses, purely for
    empirical calibration -- the authoritative lid/frame/shell have NO fastening or snap feature at all
    (schedule.py: 'clip/clamping... undesigned'). This is explicitly a proposal to test, not an extracted
    feature of the real design."""
    base_w, base_h, base_t = 50.0, 16.0, 4.0
    wp = box(-base_w / 2, base_w / 2, -base_h / 2, base_h / 2, 0, base_t)
    tab_l, tab_w, lip = 12.0, 8.0, 1.2
    for i, t in enumerate(thicknesses):
        x0 = -base_w / 2 + 6.0 + i * (base_w - 12.0) / (len(thicknesses) - 1) - tab_w / 2
        tab = box(x0, x0 + tab_w, -tab_l, 0, base_t, base_t + t)
        hook = box(x0, x0 + tab_w, -tab_l, -tab_l + 3.0, base_t + t, base_t + t + lip)
        wp = wp.union(tab).union(hook)
    notes = (f"cantilever snap tabs at thickness {', '.join(f'{t}mm' for t in thicknesses)}, left to right. "
             "EXPERIMENTAL -- the authoritative enclosure_lid/enclosure_shell/retaining_frame have no snap or "
             "clip feature at all; this proposes one for empirical test before anything is cut into those parts. "
             "Mate against a printed socket coupon (not included: cut a matching slot in a scrap panel) and "
             "record which thickness gives a positive click without yielding on repeated cycles.")
    return Part("coupon_snap_fit", wp, "peek", "reference", provisional=True, notes=notes)


def coupon_port_insert_fit(p: Params, deltas=(-0.2, -0.1, 0.0, 0.1, 0.2)):
    """A6/A9) a scaled-down slice of the real lid_port / lid_port_insert_10x rectangular press-fit, at a
    ladder of per-side clearances around the current p.lid_port_clearance -- that single assumed clearance
    value drives the one-size insert fit in the full assembly and has never been empirically checked."""
    px, py = p.lid_port
    seg = min(px, 60.0), min(py, 20.0)       # a manageable coupon slice, not the full port
    nominal = p.lid_port_clearance
    pitch = seg[0] + 6.0
    L = len(deltas) * pitch
    socket = box(-L / 2, L / 2, -seg[1] / 2 - 4, seg[1] / 2 + 4, 0, 8.0)
    plug_group = []
    for i, d in enumerate(deltas):
        c = nominal + d
        x0 = -L / 2 + 3.0 + i * pitch
        socket = socket.cut(box(x0, x0 + seg[0], -seg[1] / 2, seg[1] / 2, -1, 9.0))
        px_plug, py_plug = seg[0] - 2 * c, seg[1] - 2 * c
        if px_plug > 0.5 and py_plug > 0.5:
            plug_group.append(box(x0 + c, x0 + seg[0] - c, -py_plug / 2, py_plug / 2, 9.0, 9.0 + 6.0))
    plugs = plug_group[0]
    for pl in plug_group[1:]:
        plugs = plugs.union(pl)
    notes = (f"socket (port) with {len(deltas)} pockets at per-side clearance {nominal:.2f}+{{"
             + ", ".join(f"{d:+.1f}" for d in deltas) + "}} mm around the authoritative lid_port_clearance; "
             f"separately-printed plug ladder (port-insert stand-in) to try in each pocket. Pick the pocket that "
             f"gives the intended fit (slide vs. press, per the real insert's retention need -- currently "
             f"'retention and port seal undesigned', schedule.py) and use that clearance for lid_port_clearance.")
    return [Part("coupon_port_fit_socket", socket, "enclosure_polymer", "reference", provisional=True, notes=notes),
            Part("coupon_port_fit_plugs", plugs, "enclosure_polymer", "reference", provisional=True, notes="see coupon_port_fit_socket")]


def coupon_cartridge_kinematic(p: Params, ball_deltas=(-0.3, -0.15, 0.0, 0.15, 0.3)):
    """A6) a scaled kinematic cone-seat coupon at a ladder of ball/seat clearances around p.cart_ball_r and
    p.cart_seat_depth -- the removable-cartridge adjuster seat (cartridge_adjuster_*) has 'thread, lock and
    range undesigned; ceramic balls assumed' (schedule.py); this lets the actual seating repeatability be
    checked on the bench before the cartridge-removal sequence (Figure 14) is trusted with real hardware."""
    r0, d0 = p.cart_ball_r, p.cart_seat_depth
    pitch = 2 * (r0 + max(ball_deltas)) + 8.0
    L = len(ball_deltas) * pitch
    plate_t = d0 + 6.0
    wp = box(-L / 2, L / 2, -pitch / 2 + 2, pitch / 2 - 2, 0, plate_t)
    for i, dr in enumerate(ball_deltas):
        d = d0 + dr
        x = -L / 2 + pitch / 2 + i * pitch
        cone = cq.Solid.makeCone(0.0, d + 0.2, d + 0.2, pnt=cq.Vector(x, 0, plate_t - d), dir=cq.Vector(0, 0, 1))
        wp = wp.cut(cq.Workplane("XY").add(cone))
    notes = (f"5 cone seats at depth {d0}+{{" + ", ".join(f"{d:+.2f}" for d in ball_deltas) + "}} mm around "
             f"the authoritative cart_seat_depth, nominal ball radius {r0:.2f} mm (ceramic ball ASSUMED, not "
             f"sourced). Press a {2 * r0:.2f} mm ball into each seat and record which gives repeatable, wobble-"
             f"free kinematic location -- the full cartridge-adjuster geometry (3x) currently has no validated "
             f"seat depth, thread, lock or ball source.")
    return Part("coupon_cartridge_kinematic", wp, "peek", "reference", provisional=True, notes=notes)


def all_coupons(p: Params):
    return [coupon_screw_ladder(), coupon_snap_fit()] + coupon_port_insert_fit(p) + [coupon_cartridge_kinematic(p)]


def export_coupons(p: Params = None, out=OUT):
    p = p or Params.for_objective("10x", od_scenario="A")
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for part in all_coupons(p):
        cq.exporters.export(part.wp, str(out / f"{part.name}.stl"), tolerance=0.01, angularTolerance=0.1)
        cq.exporters.export(part.wp, str(out / f"{part.name}.step"))
        rows.append({"name": part.name, "notes": part.notes})
    return rows
