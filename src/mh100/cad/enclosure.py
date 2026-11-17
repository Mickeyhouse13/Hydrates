"""9.5 Environmental (dry-N2 purge) enclosure: shell, serviceable lid with observation window, purge and sensor ports.

NOT a pressure containment: it must not be assumed to contain high-pressure methane (README 9.5). Seals are omitted.
Lid height is derived so the lid stays below the conservative front-lens plane of the objective.
"""
from .common import Part, box, cyl_y
from . import penetrations, seals


def build(p):
    L, W, _ = p.base
    ex, ey = L - 2 * p.enclosure_inset, W - 2 * p.enclosure_inset
    w = p.enclosure_wall
    z0, z1 = p.z_base_top, p.z_lid_bottom
    # V0.2 fix, 2026-11-17: thicker LOCAL wall in the top rim band only (enclosure_rim_wall > enclosure_wall),
    # so the O-ring groove cut below (seals.groove()) leaves a printable/machinable margin on each side
    # instead of centring in the plain 2.0 mm wall (was 0.4 mm/side). Built as the ORIGINAL plain-wall
    # shell (uniform inset w, unchanged) with a boss RING UNIONED onto it from the inside in the rim band
    # -- not a subtractive step -- because a step built from two abutting cavity cuts sharing an exact
    # coincident Z-face produced persistent degenerate slivers under boolean cut (down to ~0.1 mm,
    # independent of the margins chosen) wherever a later cut's edge passed near that shared face. The
    # boss OVERLAPS z_rim_start downward by 1 mm into material that is already solid there, so the union
    # has no coincident face to begin with.
    wr = p.enclosure_rim_wall
    z_rim_start = z1 - p.enclosure_rim_band_height
    shell = box(-ex / 2, ex / 2, -ey / 2, ey / 2, z0, z1).cut(box(-ex / 2 + w, ex / 2 - w, -ey / 2 + w, ey / 2 - w, z0 - 1, z1 + 1))
    # boss's own top MUST stop at z1 (the shell's real top face) -- extending it further, as a first version
    # of this fix did, silently added a 1 mm protrusion above the lid rim that the mesh check never flagged
    # as such (it just measured a number inside that extra material). Only the INNER cut (the void) is safe
    # to over-extend past z1, since over-cutting a void is harmless.
    boss = box(-ex / 2 + w, ex / 2 - w, -ey / 2 + w, ey / 2 - w, z_rim_start - 1, z1).cut(
        box(-ex / 2 + wr, ex / 2 - wr, -ey / 2 + wr, ey / 2 - wr, z_rim_start - 2, z1 + 2))
    shell = shell.union(boss)
    slot_top = z1 + 1 if p.enclosure_slot_open_top else min(2.0, z1 - 0.5)   # open-top notch (lid closes it; seal NOT designed) vs closed slot
    # V0.2 fix, 2026-11-17: cut to wr (the rim band's thicker local wall, >= w everywhere) rather than w --
    # these notches reach up to slot_top = z1+1, into the rim band, so cutting only to w+1 left a 1 mm
    # sliver of the rim boss's EXTRA thickness un-penetrated (found as a genuine 0.9999 mm-thin wall).
    shell = shell.cut(box(-ex / 2 - 1, -ex / 2 + wr + 1, -2.0, 2.0, -2.0, slot_top))   # capillary pass-through, inlet wall
    shell = shell.cut(box(ex / 2 - wr - 1, ex / 2 + 1, -2.0, 2.0, -2.0, slot_top))     # capillary pass-through, outlet wall
    for c in penetrations.shell_cuts(p):                       # strap notch, TEC slot, PT100 cable holes (seals NOT designed)
        shell = shell.cut(c)
    shell = shell.cut(seals.groove(p))                          # lid O-ring groove in the rim
    parts = [Part("enclosure_shell", shell, "enclosure_polymer", "enclosure", transparent=False, provisional=True,
                  notes="walls only; floor is the base; open-top end notches pass the capillary and allow vertical removal; seal across the notch NOT designed (purge leak path)")]
    wx, wy = p.lid_opening_length, p.lid_opening_width   # derived from the objective cone at the lid top
    # MODULAR LID: a fixed lid frame with a standard port, plus a swappable objective-specific port insert that carries the window
    gx, gy = wx + 2.2, wy + 2.2
    px, py = p.lid_port
    m = p.lid_port_insert_wall_margin   # V0.2 fix, 2026-11-17: was a bare 0.8 -- left only 0.3 mm insert wall around the glass seat for the extended-window 50x config (print-wall-thickness failure)
    px, py = max(px, gx + m + 2 * p.lid_port_clearance), max(py, gy + m + 2 * p.lid_port_clearance)    # a large aperture (e.g. the oblique 'full' config) enlarges the port
    ix_, iy_ = px - 2 * p.lid_port_clearance, py - 2 * p.lid_port_clearance
    lid = box(-ex / 2, ex / 2, -ey / 2, ey / 2, p.z_lid_bottom, p.z_lid_top)
    lid = lid.cut(box(-px / 2, px / 2, -py / 2, py / 2, p.z_lid_bottom - 1, p.z_lid_top + 1))
    parts.append(Part("enclosure_lid", lid, "enclosure_polymer", "enclosure", provisional=True,
                      notes="serviceable lid FRAME with a standard objective port (lid_port); fasteners and gasket omitted; kept below the objective front-lens plane"))
    insert = box(-ix_ / 2, ix_ / 2, -iy_ / 2, iy_ / 2, p.z_lid_bottom, p.z_lid_top)
    insert = insert.cut(box(-wx / 2, wx / 2, -wy / 2, wy / 2, p.z_lid_bottom - 1, p.z_lid_top + 1))
    insert = insert.cut(box(-gx / 2 - 0.1, gx / 2 + 0.1, -gy / 2 - 0.1, gy / 2 + 0.1, p.z_lid_bottom - 1, p.z_lid_bottom + p.enclosure_window_glass))
    parts.append(Part(f"lid_port_insert_{p.objective}", insert, "enclosure_polymer", "enclosure", provisional=True,
                      notes=f"swappable port insert for the {p.objective} objective (aperture from its cone); the {'PRIMARY 10x MPlanN (published WD 10.6 mm; envelope PLACEHOLDER)' if p.objective == '10x' else 'PROVISIONAL 50x LCPLN50XIR: focus, WD, cover correction and interference unvalidated'} variant; retention, port seal and window bond NOT designed"))
    parts.append(Part("enclosure_window", box(-gx / 2, gx / 2, -gy / 2, gy / 2, p.z_lid_bottom, p.z_lid_bottom + p.enclosure_window_glass),
                      "optical_glass", "optical", transparent=True, provisional=True,
                      notes="second glass in the optical path: total glass cover + window must stay <= 1.2 mm collar range"))
    zp = (p.z_base_top + p.z_lid_bottom) / 2
    parts.append(Part("purge_inlet", cyl_y(-ey / 2 - 8.0, -ey / 2, -40.0, zp, 4.0), "tubing", "enclosure", provisional=True,
                      notes="dry-N2 inlet; flow-induced thermal disturbance not yet analysed"))
    parts.append(Part("purge_outlet", cyl_y(ey / 2, ey / 2 + 8.0, 40.0, zp, 4.0), "tubing", "enclosure", provisional=True,
                      notes="purge vent"))
    return parts
