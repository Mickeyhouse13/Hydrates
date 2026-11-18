"""9.2 / 9.6 Thermal stack: cold rail (grooved), TEC module(s), heat-rejection interface, insulation, PT100 sensors.

TEC: docs/tec_integration_decision.md (2026-11-16) PROVISIONALLY selects "CP50141x3" (3x Same Sky CP50141,
15x15x4.0 mm, centres -15.6/0/+15.6 mm) as the Rev A architecture, with "HP127_single" retained as a
documented, drawn-but-unintegrated fallback. CORRECTED 2026-11-17: "HP127_single" is the internal
identifier only (kept for backward compatibility with existing config tags/exports) -- the real module it
now represents is the Tark Thermal Solutions CP14-127-06-L1-W4.5 (MFG P/N 56760-505; the owner supplied
the manufacturer datasheet), NOT the previously-assumed TE Technology HP-127-1.4-1.5-74. 40x40x3.81 mm,
SOURCED from that datasheet. Neither TEC path is fabrication-ready: the CP50141x3 preload/clamp-bridge
load path is identified (rev_a_interface_review.md s0) but NOT drawn (its real envelope and clearance to
the groove/sensor/optical features above the rail are not yet derivable without inventing geometry);
controller compatibility and transmitted illumination through the small inter-module gaps are likewise
not designed/demonstrated (see that doc's open items).
The groove is sized from the larger finished-OD bound of the chosen OD scenario and is PROVISIONAL.
"""
from .common import Part, box, cyl_x, cyl_y, cyl_z
from . import penetrations, cartridge


def build(p):
    parts = []
    L = p.rail_length
    # cold rail with U-groove along X (partial contact: capillary NOT glued, NOT fully embedded)
    rail = box(-L / 2, L / 2, -p.rail_width / 2, p.rail_width / 2, p.z_rail_bottom, p.z_rail_top)
    groove = box(-L / 2 - 1, L / 2 + 1, -p.groove_width / 2, p.groove_width / 2, p.z_groove_bottom, p.z_rail_top + 1)
    rail = rail.cut(groove)
    # PT100 pockets (3 mm from groove side, along Y from the -Y side, mid-thickness) at inlet / middle / outlet of cooled length
    zs = (p.z_rail_top + p.z_rail_bottom) / 2
    sensor_x = (-p.cooled_length / 2 + 3.0, 0.0, p.cooled_length / 2 - 3.0)
    for x in sensor_x:
        rail = rail.cut(cyl_y(-p.rail_width / 2 - 1, -p.groove_width / 2 - 0.6, x, zs, 1.7))
    parts.append(Part("cold_rail", rail, "copper", "thermal", provisional=True,
                      notes="60 x 12 x 4 starting geometry; groove provisional (OD unconfirmed); partial-contact groove"))
    for i, x in enumerate(sensor_x):
        y_in = -p.groove_width / 2 - 0.6
        s = cyl_y(-p.rail_width / 2 - 4.0, y_in, x, zs, 1.5)
        parts.append(Part(f"pt100_{('inlet', 'mid', 'outlet')[i]}", s, "sensor", "sensor", provisional=True,
                          notes="PT100 envelope near the capillary; measures rail, NOT fluid temperature; wiring omitted"))
    if p.tec_module == "CP50141x3":
        ux, uy, uz = p.tec_unit
        fitted = set(p.tec_fitted_centers_x)   # single source of truth shared with Params.tec_lead_x -- a module
                                                # that doesn't fit within p.stack_x (short-rail configuration) is
                                                # omitted here rather than mis-drawn overhanging or resized, and
                                                # the lead-clearance check in parameters.py agrees with this same set
        for i, (x, y) in enumerate(p.tec_module_positions, start=1):
            if x not in fitted:
                continue
            parts.append(Part(f"tec_module_{i}", box(x - ux / 2, x + ux / 2, y - uy / 2, y + uy / 2, p.z_tec_bottom, p.z_rail_bottom),
                              "tec", "thermal", provisional=True,
                              notes=(f"Same Sky CP50141 (15x15x4.0 mm, sealed, 5A/2.1V/5.5W, dTmax 68K) active-area envelope, centre x={x:g} mm; "
                                     "PROVISIONALLY selected (docs/tec_integration_decision.md); preload (~225 N/module, 1 MPa SOURCED from the Same Sky datasheet) "
                                     "stands but its clamp-bridge reaction path is NOT designed")))
        # NOTE: rev_a_interface_review.md section 0 identifies that the ~675 N total CP50141x3 preload must be
        # reacted through the rail thickness (a clamp bridge opposite the modules) rather than at the rail ends
        # (rail bow 309 um end-reacted vs ~0.04 um bridge-reacted). That bridge is NOT drawn here: the rail-top
        # z-level it would occupy already carries the capillary groove, PT100 sensor pockets, and (above) the
        # optical window/retaining-frame opening, so its real envelope, clearance to those features, and its
        # bolt pattern/stiffness cannot be specified without inventing geometry the repo has not derived. This
        # remains an explicit open mechanical-design item (see docs/tec_integration_decision.md item 3) --
        # fabrication is blocked on it, not assumed resolved by omission.
        # 2026-11-16: docs/clamp_bridge_load_path.md quantifies this conflict precisely (live-derived numbers,
        # no bridge drawn -- a prior attempt caused real CAD interference) and lays out two undrawn candidate
        # concepts. As currently modelled, with no bridge, the cold_plate_spring_i preload below has nowhere
        # to react except the PEEK end carriers in cartridge.py -- exactly the rejected 309 um end-reacted case.
    else:
        tx, ty, tz = p.tec_size
        tx = min(tx, p.stack_x)
        has_interposer = p.path_a_interposer_thickness > 0
        parts.append(Part("tec_envelope_HP127_single", box(-tx / 2, tx / 2, -ty / 2, ty / 2, p.z_tec_bottom, p.z_spreader_bottom), "tec", "thermal",
                          provisional=True,
                          notes=("Tark Thermal Solutions CP14-127-06-L1-W4.5 active-area footprint (40x40x3.81 mm; MFG P/N 56760-505; "
                                 "SOURCED from the manufacturer datasheet the owner supplied 2026-11-17). CORRECTED 2026-11-17: this "
                                 "replaces the previously-assumed TE Technology HP-127-1.4-1.5-74 (62x62 mm, a part-number estimate, "
                                 "never a verified datasheet figure) -- docs/tec_integration_decision.md Sec.2, docs/phase7_fluid_temperature_tec.md "
                                 "already analysed this real module's thermal capacity (grossly oversized for the design loads) but the CAD "
                                 "default here had not been updated to match until now. "
                                 "Drawn for comparison only; LENGTHWISE this footprint fits the rail/stack (40 mm vs stack_x=60 mm default), "
                                 "but WIDTHWISE the module (40 mm) is far wider than the drawn rail (12 mm) -- " +
                                 ("the cold_spreader part below is a PROVISIONAL, geometry-only answer to that gap (owner-submitted Path A "
                                  "interposer concept, 2026-11-17; NOT validated -- see docs/path_a_interposer_review.md)."
                                  if has_interposer else
                                  "the cartridge/base would still need redesigning around a heat-spreading interposer to go from the narrow "
                                  "rail to this module's full cold face, which is NOT drawn here.")) ))
        if has_interposer:
            sw = p.path_a_interposer_width
            spreader = box(-p.stack_x / 2, p.stack_x / 2, -sw / 2, sw / 2, p.z_spreader_bottom, p.z_rail_bottom)
            bx, by = p.path_a_interposer_bolt_xy
            for sx in (-1, 1):
                for sy in (-1, 1):
                    spreader = spreader.cut(cyl_z(p.z_spreader_bottom - 1, p.z_rail_bottom + 1, sx * bx, sy * by, p.path_a_interposer_bolt_hole_d))
            parts.append(Part("cold_spreader", spreader, "copper", "thermal", provisional=True,
                              notes=(f"PROVISIONAL, geometry-only Path A monolithic T-spreader interposer (owner-submitted concept, "
                                     f"2026-11-17; see mh100_interposer_concept/ and docs/path_a_interposer_review.md). Spreads the "
                                     f"narrow {p.rail_width:.0f} mm rail to the TEC's full {ty:.0f} mm hot face via a "
                                     f"{sw:.0f} x {p.stack_x:.0f} x {p.path_a_interposer_thickness:.1f} mm copper plate. Four candidate "
                                     f"M2 clearance holes at the concept's own bolt pattern -- DIMENSIONAL FEASIBILITY CANDIDATES, not a "
                                     f"fastener specification (minimum edge ligament beyond a 4 mm washer is only 0.5 mm per the concept's "
                                     f"own geometry check -- too little to release without proper mechanical design). NOT fabrication-ready: "
                                     f"no FEA, no thermal-contact verification, no clamp-bridge/preload reaction path, and it consumes the "
                                     f"full 6 mm/side lateral-insulation margin inside the 62 mm internal enclosure width with no "
                                     f"manufacturing/service margin left (confirmed against this repo's own enclosure.py, not merely the "
                                     f"submitted concept's claim).")))
    hx, hy, hz = p.heat_block
    hx = p.stack_x
    hy = p.stack_y_envelope   # widest layer in the stack (TEC row / heat_block / Path A spreader when enabled) --
                               # AUDIT FIX 2026-11-17: heat_block[1]=30mm alone is 10mm narrower than a 40mm HP127_single
                               # TEC, so the hot-side block could not support its full hot face as drawn; draw it to
                               # match whatever's actually sitting on it instead of the raw placeholder constant.
    t2 = p.thermal_topology == "T2"
    heat = box(-hx / 2, hx / 2, -hy / 2, hy / 2, p.z_heat_bottom, p.z_tec_bottom)
    if p.isolation_n > 0 and p.fastener_material != "none" and not t2:
        for (x, y) in p.isolation_positions:
            heat = heat.cut(cyl_z(p.z_heat_bottom - 1, p.z_heat_bottom + p.fastener_embed, x, y, p.fastener_hole_d))
    if t2:
        parts.append(Part("liquid_cold_plate", heat, "aluminium", "thermal", provisional=True,
                          notes="liquid-cooled hot-side plate ENVELOPE (channels, ports and seals NOT designed); floats on preload springs so the rail position is set by the kinematic cartridge, not the TEC stack"))
        for i, (x, y) in enumerate(p.isolation_positions, start=1):
            parts.append(Part(f"cold_plate_spring_{i}", cyl_z(p.z_ins_bottom, p.z_heat_bottom, x, y, p.spring_d), "stainless", "structure", provisional=True,
                              notes="preload spring ENVELOPE (warm plate to warm base; rate and preload NOT designed): holds the TEC in thermal contact with the rail"))
    else:
        parts.append(Part("heat_rejection_block", heat, "aluminium", "thermal", provisional=True,
                          notes="T1 (as-built Phase 4/5): placeholder for the hot-side block; heat leaves through the copper strap to an external sink"))
    ix, iy = p.insulation_outer
    if t2:
        pass
    elif p.isolation_n > 0:
        # PEEK spacers (with fastener holes) and simplified screws carry the cooled assembly; the rest of the gap is AIR
        sa, sb, sl = p.isolation_size
        for i, (x, y) in enumerate(p.isolation_positions, start=1):
            sp = box(x - sa / 2, x + sa / 2, y - sb / 2, y + sb / 2, p.z_ins_bottom, p.z_heat_bottom)
            if p.fastener_material != "none":
                sp = sp.cut(cyl_z(p.z_ins_bottom - 1, p.z_heat_bottom + 1, x, y, p.fastener_hole_d))
                mat = {"stainless": "stainless", "titanium": "stainless", "peek": "peek", "nylon": "peek"}[p.fastener_material]
                parts.append(Part(f"isolation_fastener_{i}",
                                  cyl_z(p.z_ins_bottom - p.fastener_embed + 0.3, p.z_heat_bottom + p.fastener_embed - 0.3, x, y, p.fastener_d),
                                  mat, "structure", provisional=True,
                                  notes=f"simplified {p.fastener_material} screw: a PARALLEL thermal bridge across the spacer (thermal_phase4c.md)"))
            parts.append(Part(f"isolation_spacer_{i}", sp, "peek", "thermal", provisional=True,
                              notes="PEEK (k about 0.29 W/m.K baseline, grade to verify); parametric concept size, not finalized"))
    else:
        plate = box(-ix / 2, ix / 2, -iy / 2, iy / 2, p.z_ins_bottom, p.z_heat_bottom)
        parts.append(Part("insulation_plate", plate, "insulation", "thermal", provisional=True, notes="material not selected"))
    lat = box(-ix / 2, ix / 2, -iy / 2, iy / 2, p.z_heat_bottom, p.z_rail_top)
    lat = lat.cut(box(-hx / 2, hx / 2, -hy / 2, hy / 2, p.z_heat_bottom - 0.1, p.z_rail_bottom))
    lat = lat.cut(box(-L / 2, L / 2, -p.rail_width / 2, p.rail_width / 2, p.z_rail_bottom - 0.1, p.z_rail_top + 0.1))
    # capillary relief channel along the full insulation length (insulation extends beyond the rail ends)
    lat = lat.cut(box(-ix / 2 - 1, ix / 2 + 1, -p.groove_width / 2, p.groove_width / 2, p.z_groove_bottom, p.z_rail_top + 1))
    # sensor wiring pockets (diameter 2.4 mm) from the rail side to the outer -Y face
    for x in sensor_x:      # open-top slots (T2: the PT100 sensors lift out with the cartridge; the 4-wire cable flexes or disconnects at the terminal block)
        lat = lat.cut(box(x - 1.5, x + 1.5, -iy / 2 - 1, -p.rail_width / 2 + 0.1, zs - 1.5 - p.pt100_v0_exit_drop_mm, p.z_rail_top + 1))
    for c in penetrations.insulation_channels(p) + cartridge.insulation_cuts(p):    # hot-side strap/coolant channels, TEC lead holes, carrier footprints
        lat = lat.cut(c)
    parts.append(Part("insulation_lateral", lat, "insulation", "thermal", provisional=True,
                      notes="surrounds TEC, heat block and rail; sensor wiring slots omitted"))
    return parts
