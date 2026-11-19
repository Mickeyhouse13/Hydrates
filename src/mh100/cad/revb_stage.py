"""MH-100 Rev B custom thermal-stage OCC geometry (ECR §1/§2; CAP500 removed).

A self-contained parametric assembly of the custom heating/cooling stage built AROUND the KIMBLE
34500-99 glass capillary (OD 2.05 mm reference, 1.9-2.2 mm sensitivity). The existing fused-silica
design is preserved separately (it lives in the core CAD modules and is untouched here). Major
components, all parametric on the glass OD:

  glass capillary · replaceable PEEK cartridge (grooved) · copper cold rail · cold spreader ·
  TEC module · HOT-SIDE spreader + finned heat sink (the rejection path, ECR priority) ·
  insulation shell · structural frame · cover + observation window · PT100 sensor envelopes ·
  existing laboratory IDEX P-712 inlet surrogate + illustrative COTS connection.

Coordinate frame (repo convention): X along the capillary (flow -X -> +X), Y across, Z up, z = 0 at
the capillary centreline. Nothing here is a measurement; dimensions are PUBLISHED-UNVERIFIED (glass)
or ASSUMED (stage). Glass sealing / pressure / methane qualification stay BLOCKED (ECR §7).
"""
from __future__ import annotations

from .capillary import idex_p712_tee
from .common import Part, box, cyl_x, cyl_z, tube_x
from .revb_capillary import CAD_REFERENCE_OD_MM, CapillaryPlatform, KIMBLE_GLASS


def build_stage(platform: CapillaryPlatform | None = None, od_mm: float | None = None) -> list[Part]:
    """Build the custom glass thermal stage. OD defaults to the selected 2.05 mm reference."""
    if od_mm is None:
        od_mm = (max(platform.od_range_mm) + min(platform.od_range_mm)) / 2 if platform else CAD_REFERENCE_OD_MM
    R = od_mm / 2.0
    id_mm = od_mm - 2 * 0.20
    halfL = 50.0                     # 100 mm glass
    parts: list[Part] = []

    # --- glass capillary (transparent) ---
    parts.append(Part("glass_capillary", tube_x(-halfL, halfL, 0, 0, od_mm, id_mm), "borosilicate", "fluidic",
                      transparent=True, notes=f"KIMBLE 34500-99 borosilicate, OD {od_mm:.2f} mm ref (1.9-2.2), ID {id_mm:.2f}, "
                                              "wall 0.20; PUBLISHED-UNVERIFIED until receiving inspection"))

    # --- replaceable PEEK cartridge with a groove cradling the tube ---
    # Seat the cartridge on TOP of the rail (rail top z=-0.6 mm). The former
    # z=-6 lower face overlapped the entire copper rail volume and was only an
    # illustrative envelope, not a valid interference-free assembly.
    cart = box(-52, 52, -8, 8, -0.6, R + 0.5).cut(cyl_x(-53, 53, 0, 0, od_mm + 0.2))
    parts.append(Part("glass_cartridge", cart, "peek", "structure", provisional=True,
                      notes=f"replaceable cartridge above copper rail z=-0.6 mm; groove {od_mm + 0.2:.2f} mm for glass tube (nominal radial clearance 0.1 mm; fit and retention UNVERIFIED)"))

    # --- copper cold rail (grooved) under the capillary ---
    rail = box(-48, 48, -6, 6, -6.0, -0.6).cut(cyl_x(-49, 49, 0, 0, od_mm + 0.2))
    parts.append(Part("cold_rail", rail, "copper", "thermal", notes="copper cold rail, grooved to the glass OD"))

    # --- cold spreader: narrow rail (12 mm) -> wide TEC (40 mm) ---
    parts.append(Part("cold_spreader", box(-20, 20, -20, 20, -8.0, -6.0), "copper", "thermal", provisional=True,
                      notes="spreads the 12 mm rail to the 40 mm TEC cold face (geometry-only; clamp/preload NOT designed)"))

    # --- TEC (Tark CP14-127-06, 40x40x3.81) ---
    parts.append(Part("tec_module", box(-20, 20, -20, 20, -11.81, -8.0), "tec", "thermal", provisional=True,
                      notes="Tark CP14-127-06-L1-W4.5 envelope (40x40x3.81, datasheet-sourced); preload/clamp NOT designed, BLOCKED for load"))

    # --- HOT-SIDE: spreader + finned heat sink (rejection path, ECR priority) ---
    parts.append(Part("hot_spreader", box(-22, 22, -22, 22, -13.81, -11.81), "copper", "thermal",
                      notes="hot-side copper spreader carrying Qh from the TEC to the heat sink"))
    sink_base = box(-24, 24, -24, 24, -15.81, -13.81)
    fins = sink_base
    for i in range(9):                       # 9 fins across Y, 12 mm deep
        yc = -22 + i * 5.5
        fins = fins.union(box(-24, 24, yc - 0.9, yc + 0.9, -27.81, -15.81))
    parts.append(Part("heat_sink", fins, "aluminium", "thermal",
                      notes="finned heat sink (hot-side rejection). Required sink R<=~1.4 K/W for Qh~2.2 W -> forced-air; see revb_thermal"))

    # --- insulation shell around the cartridge (optical aperture on top) ---
    ins = box(-54, 54, -12, 12, -6, R + 4).cut(box(-53, 53, -8.5, 8.5, -6.5, R + 4.5)).cut(box(-16, 16, -13, 13, R, R + 5))
    parts.append(Part("insulation", ins, "insulation", "thermal", provisional=True,
                      notes="closed-cell insulation shell (geometry-only; foam not equivalent to a solid print) with a top optical aperture"))

    # --- structural frame: base plate + 4 posts ---
    parts.append(Part("stage_base", box(-56, 56, -26, 26, -30.5, -27.81), "aluminium", "structure",
                      notes="stage base plate / mounting"))
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(Part(f"frame_post_{'p' if sx>0 else 'm'}{'p' if sy>0 else 'm'}",
                              box(sx * 50 - 2, sx * 50 + 2, sy * 14 - 2, sy * 14 + 2, -27.81, R + 10),
                              "aluminium", "structure", notes="structural corner post"))

    # --- cover + observation window ---
    parts.append(Part("cover", box(-54, 54, -12, 12, R + 8, R + 10).cut(box(-16, 16, -5, 5, R + 7, R + 11)),
                      "peek", "enclosure", provisional=True, notes="stage cover with observation aperture; condensation purge to be added"))
    parts.append(Part("observation_window", box(-16, 16, -5, 5, R + 8, R + 8.5), "optical_glass", "optical",
                      transparent=True, notes="optical window over the observation region (purchased optical glass)"))

    # --- PT100 sensor envelopes near the rail ---
    for i, xc in enumerate((-30, 0, 30), start=1):
        parts.append(Part(f"pt100_{i}", box(xc - 1, xc + 1, 6, 8, -4, -2), "sensor", "sensor",
                          notes="PT100 element envelope (purchased)"))

    # --- inlet: existing lab IDEX P-712 (catalog interface, assumed exterior) + illustrative COTS connection ---
    cots_gap = 4.0
    cx = -halfL - 15.0 - cots_gap
    tee, reach = idex_p712_tee(cx)
    parts.append(Part("tee_junction", tee, "peek", "fluidic", provisional=True,
                      notes="Existing lab IDEX P-712 catalog-interface surrogate (verified nominal ports; exterior dimensions ASSUMED, not certified CAD); pressure BLOCKED"))
    # Catalog-based P-712 tubing OD is 1/16 in (1.5875 mm). No manufacturer-supported
    # seal exists yet between that port and the larger KIMBLE 1.9-2.2 mm OD glass.
    # Show the reference tubing STOPPING before the glass, leaving an EXPLICIT OPEN GAP.
    # The bore below is diagrammatic (matching the tee flow hole), NOT a sourced
    # tubing ID or a proposed sealing specification. Never export this as a connector.
    unconnected_gap_mm = 1.0
    reference_stub_id_mm = 0.50
    parts.append(Part(
        "cots_connection_transition",
        tube_x(cx + reach, -halfL - unconnected_gap_mm, 0, 0,
               1.5875, reference_stub_id_mm),
        "tubing", "reference", provisional=True,
        notes=("UNCONNECTED 1/16-inch P-712 outlet reference tube, not a fitting: "
               f"{unconnected_gap_mm:.1f} mm OPEN AXIAL GAP before KIMBLE glass; "
               "0.50 mm diagrammatic inner bore not actual tubing specification; "
               "ILLUSTRATIVE only, not pressure-qualified. A verified commercial "
               "glass transition must be designed and selected separately.")
    ))
    from .common import cyl_y
    parts.append(Part("methane_feed_stub", cyl_y(reach, reach + 18, cx, 0, 1.5875), "tubing", "reference",
                      provisional=True, notes="reference stub to MFC/regulator (nonhazardous fluid for initial testing) into the +Y branch"))
    parts.append(Part("water_feed_stub", cyl_x(cx - reach - 18, cx - reach, 0, 0, 1.5875), "tubing", "reference",
                      provisional=True, notes="reference stub to metering pump into the -X run port"))

    return parts
