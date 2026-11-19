"""9.4 / 9.7 Removable capillary cartridge and simplified fluidic connections.

The capillary is two solids (fused-silica tube, Teflon AF coating) of the chosen OD scenario. End fitting blocks with bores,
the inlet T-junction, reference tubing stubs, a pressure-tap block and a warm downstream block are SIMPLIFIED, PROVISIONAL
geometry: seal/ferrule design is undetermined and the finished OD is unconfirmed (README sec. 7).
"""
from .common import Part, box, cyl_x, cyl_y, tube_x
from .revb_capillary import P712


def idex_p712_tee(cx, spec=P712, reach=15.0, boss_od=6.35, nut_od=8.0, body=7.0):
    """Vendor-dimensioned IDEX P-712 PEEK Tee as a labeled dimensional ENVELOPE (ECR Rev B §4).

    Verified port features are modelled exactly (0.50 mm through-hole, 1/16 in = 1.5875 mm tubing
    counterbores, three 1/4-28 ports). The EXTERIOR body/nut sizes are a reasonable labeled envelope
    because IDEX does not publish a full exterior drawing — this is NOT a manufacturer-certified CAD
    (ECR §9). Ports: −X run inlet (water), +X run outlet (toward the capillary), +Y branch (methane).
    Centred on the capillary axis at x = cx.
    """
    thru, tub = spec.thru_hole_mm, spec.tubing_od_mm   # 0.50, 1.5875
    boss, nut = 0.6 * reach, reach                      # boss out to 9 mm, nut face at 15 mm
    s = box(cx - body / 2, cx + body / 2, -body / 2, body / 2, -body / 2, body / 2)
    for sgn in (-1, 1):                                 # X run: inlet (−) and outlet (+)
        x_face, x_boss = cx + sgn * nut, cx + sgn * boss
        s = s.union(cyl_x(min(x_face, x_boss), max(x_face, x_boss), 0, 0, nut_od))
        s = s.union(cyl_x(min(x_boss, cx), max(x_boss, cx), 0, 0, boss_od))
    s = s.union(cyl_y(boss, nut, cx, 0, nut_od)).union(cyl_y(0, boss, cx, 0, boss_od))   # +Y branch
    # 0.50 mm through-holes (run + branch), then 1/16 in tubing counterbores at the three faces
    s = s.cut(cyl_x(cx - nut - 1, cx + nut + 1, 0, 0, thru)).cut(cyl_y(0, nut + 1, cx, 0, thru))
    s = s.cut(cyl_x(cx - nut, cx - nut + 6, 0, 0, tub)).cut(cyl_x(cx + nut - 6, cx + nut, 0, 0, tub))
    s = s.cut(cyl_y(nut - 6, nut, cx, 0, tub))
    return s, nut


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
    # inlet T-junction: IDEX P-712 vendor-dimensioned envelope (ECR Rev B §4). Its +X outlet port
    # faces the inlet fitting / capillary; water enters the -X run port, methane the +Y branch port.
    t_x1 = -(p.fitting_x_inner + bx)
    cots_gap = 4.0                                     # short COTS tubing transition between P-712 and capillary
    cx = t_x1 - 15.0 - cots_gap
    tee, reach = idex_p712_tee(cx)                     # outlet-port face lands at t_x1 - cots_gap
    parts.append(Part("tee_junction", tee, "peek", "fluidic", provisional=True,
                      notes="IDEX P-712 PEEK Tee — vendor-dimensioned envelope (verified ports: 1/4-28 flat-bottom, "
                            "1/16in OD tubing, 0.50 mm through-hole, 2.9 uL swept, 1000 psi / 69 bar CATALOG). Exterior "
                            "is a labeled envelope, NOT a manufacturer-certified CAD (ECR §9). The catalog rating does "
                            "NOT qualify the assembled methane system — pressure qualification BLOCKED (ECR §13)."))
    parts.append(Part("methane_feed_stub", cyl_y(reach, reach + p.tube_stub, cx, 0, p.tube_od), "tubing", "reference",
                      provisional=True, notes="reference stub to MFC/regulator into the P-712 +Y branch port"))
    parts.append(Part("water_feed_stub", cyl_x(cx - reach - p.tube_stub, cx - reach, 0, 0, p.tube_od), "tubing", "reference",
                      provisional=True, notes="reference stub to metering pump into the P-712 -X run port"))
    # ILLUSTRATIVE commercial-off-the-shelf connection between the P-712 outlet and the capillary
    # (ECR Rev B §3): a simple commercial tubing/fitting transition, visualization ONLY. NOT designed
    # connector hardware, NOT a bespoke seal, NOT procurement-ready, NOT pressure-qualified (§3, §13).
    cots = cyl_x(cx + reach, t_x1, 0, 0, p.tube_od)
    parts.append(Part("cots_connection_transition", cots, "tubing", "reference", provisional=True,
                      notes="ILLUSTRATIVE commercial off-the-shelf tubing/fitting transition (P-712 outlet -> capillary); "
                            "visualization only — connector hardware will be PURCHASED, not designed; not procurement-ready, "
                            "not pressure-qualified (ECR Rev B §3, §13)"))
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
