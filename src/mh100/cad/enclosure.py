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
    shell = box(-ex / 2, ex / 2, -ey / 2, ey / 2, z0, z1).cut(box(-ex / 2 + w, ex / 2 - w, -ey / 2 + w, ey / 2 - w, z0 - 1, z1 + 1))
    slot_top = z1 + 1 if p.enclosure_slot_open_top else min(2.0, z1 - 0.5)   # open-top notch (lid closes it; seal NOT designed) vs closed slot
    shell = shell.cut(box(-ex / 2 - 1, -ex / 2 + w + 1, -2.0, 2.0, -2.0, slot_top))   # capillary pass-through, inlet wall
    shell = shell.cut(box(ex / 2 - w - 1, ex / 2 + 1, -2.0, 2.0, -2.0, slot_top))     # capillary pass-through, outlet wall
    for c in penetrations.shell_cuts(p):                       # strap notch, TEC slot, PT100 cable holes (seals NOT designed)
        shell = shell.cut(c)
    shell = shell.cut(seals.groove(p))                          # lid O-ring groove in the rim
    parts = [Part("enclosure_shell", shell, "enclosure_polymer", "enclosure", transparent=False, provisional=True,
                  notes="walls only; floor is the base; open-top end notches pass the capillary and allow vertical removal; seal across the notch NOT designed (purge leak path)")]
    wx, wy = p.lid_opening_length, p.lid_opening_width   # derived from the objective cone at the lid top
    # MODULAR LID: a fixed lid frame with a standard port, plus a swappable objective-specific port insert that carries the window
    gx, gy = wx + 2.2, wy + 2.2
    px, py = p.lid_port
    px, py = max(px, gx + 0.8 + 2 * p.lid_port_clearance), max(py, gy + 0.8 + 2 * p.lid_port_clearance)    # a large aperture (e.g. the oblique 'full' config) enlarges the port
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
