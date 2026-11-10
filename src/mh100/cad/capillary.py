"""9.4 / 9.7 Removable capillary cartridge and simplified fluidic connections.

The capillary is two solids (fused-silica tube, Teflon AF coating) of the chosen OD scenario. End fitting blocks with bores,
the inlet T-junction, reference tubing stubs, a pressure-tap block and a warm downstream block are SIMPLIFIED, PROVISIONAL
geometry: seal/ferrule design is undetermined and the finished OD is unconfirmed (README sec. 7).
"""
from .common import Part, box, cyl_x, cyl_y, tube_x


def build(p):
    parts = []
    half = p.capillary_total_length / 2
    nominal_finished = p.finished_od
    parts.append(Part("capillary_silica", tube_x(-half, half, 0, 0, p.silica_od, p.capillary_id), "fused_silica", "fluidic",
                      transparent=True, notes=f"scenario {p.od_scenario} (PROVISIONAL): silica OD {p.silica_od*1e3:.0f} um, ID {p.capillary_id*1e3:.0f} um, wall {p.silica_wall*1e3:.1f} um"))
    parts.append(Part("capillary_coating", tube_x(-half, half, 0, 0, nominal_finished, p.silica_od), "teflon_af", "fluidic",
                      transparent=True, notes="Teflon AF 15 um/side nominal; exact grade unknown"))
    bx, by, bz = p.fitting_block
    bore = p.finished_od_max + 0.1
    z_blk0 = -bz / 2
    for sgn, tag in ((-1, "inlet"), (1, "outlet")):
        xi, xo = p.fitting_x_inner, p.fitting_x_inner + bx
        x0, x1 = (sgn * xo, sgn * xi) if sgn < 0 else (sgn * xi, sgn * xo)
        blk = box(x0, x1, -by / 2, by / 2, z_blk0, z_blk0 + bz).cut(cyl_x(x0 - 1, x1 + 1, 0, 0, bore))
        parts.append(Part(f"fitting_{tag}", blk, "peek", "fluidic", provisional=True,
                          notes="simplified end fitting; bore from larger-OD bound + 0.1 mm; seal/ferrule NOT designed"))
    # inlet T-junction beyond the inlet fitting: methane (+Y) and water (-Y) reference tubing stubs
    tx, ty, tz = p.tee_block
    t_x1 = -(p.fitting_x_inner + bx)
    tee = box(t_x1 - tx, t_x1, -ty / 2, ty / 2, -tz / 2, tz / 2)
    tee = tee.cut(cyl_x(t_x1 - tx - 1, t_x1 + 1, 0, 0, bore))
    parts.append(Part("tee_junction", tee, "stainless", "fluidic", provisional=True,
                      notes="low-dead-volume T placeholder (IDEX MicroTee candidates NOT confirmed compatible with this OD)"))
    xt = t_x1 - tx / 2
    parts.append(Part("methane_feed_stub", cyl_y(ty / 2, ty / 2 + p.tube_stub, xt, 0, p.tube_od), "tubing", "reference",
                      provisional=True, notes="reference stub to MFC/regulator"))
    parts.append(Part("water_feed_stub", cyl_y(-ty / 2 - p.tube_stub, -ty / 2, xt, 0, p.tube_od), "tubing", "reference",
                      provisional=True, notes="reference stub to metering pump"))
    # outlet: pressure-tap block, warm downstream block, outlet stub to BPR
    o_x0 = p.fitting_x_inner + bx
    ptap = box(o_x0, o_x0 + 10, -5, 5, -5, 5).cut(cyl_x(o_x0 - 1, o_x0 + 11, 0, 0, bore))
    parts.append(Part("pressure_tap", ptap, "stainless", "fluidic", provisional=True, notes="differential-pressure tap location (transducer omitted)"))
    parts.append(Part("pressure_tap_stub", cyl_y(5, 5 + p.tube_stub, o_x0 + 5, 0, p.tube_od), "tubing", "reference", provisional=True,
                      notes="reference line to downstream transducer"))
    wx, wy, wz = p.warm_block
    w_x0 = o_x0 + 10
    warm = box(w_x0, w_x0 + wx, -wy / 2, wy / 2, -wz / 2, wz / 2).cut(cyl_x(w_x0 - 1, w_x0 + wx + 1, 0, 0, bore))
    parts.append(Part("warm_downstream_block", warm, "aluminium", "thermal", provisional=True,
                      notes="temperature-controlled section to avoid plugging outside the observation zone; heater omitted"))
    parts.append(Part("outlet_stub_to_bpr", cyl_x(w_x0 + wx, w_x0 + wx + p.tube_stub, 0, 0, p.tube_od), "tubing", "reference",
                      provisional=True, notes="reference stub to back-pressure regulator / collection / approved vent"))
    return parts
