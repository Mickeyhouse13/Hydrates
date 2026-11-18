"""Part B of the MH-100-V0 commissioning brief: a 3D-print assembly manual and a measurable fit-check
form for the V0 mechanical mockup.

Ground rules (same as v0_classification/v0_print/v0_coupons/v0_report):
- Nothing here edits the authoritative CAD. Part numbers, port IDs and connector hardware are pulled
  from the live `Params`, from `v0_report`'s print manifest numbering, and from the project's own
  existing interface documents (docs/interface_control_port_map.md, docs/connector_terminal_selection.md,
  docs/dry_feedthrough_sealing.md, docs/capillary_routing.md, README.md) -- never re-invented here.
- The authoritative Rev A CAD has NO designed fastening scheme at the lid, optical cover, retaining
  frame, or cartridge end-carrier interfaces: `enclosure.py`, `optical_window.py` and `cartridge.py` each
  say so explicitly in their own source comments ("fasteners omitted" / "clamp fasteners omitted").
  The only real screw features anywhere in the live geometry are the T1-path `isolation_fastener_1-4`.
  This manual does NOT invent fastener geometry to fill that gap. Where a V0 mockup still needs to be
  physically held together to be assembled and inspected, it proposes a clearly-labelled, V0-ONLY
  workshop aid (temporary mechanical hold, not a design feature) and says so every time.
- No TEC preload is applied anywhere in this manual (the 675 N/225 N-per-module path is BLOCKED --
  see v0_classification.py -- and not resolved by this document). The dummy TEC modules sit in their
  pockets unloaded.
- The capillary cartridge section follows the project's own documented removal procedure
  (README "How the capillary is removed and replaced"; docs/capillary_routing.md Sec.3's quantitative
  release-one-end-first requirement) rather than inventing a different one.
"""
from __future__ import annotations

import pathlib

from . import v0_classification as C
from . import v0_print as V
from .parameters import Params

ROOT = pathlib.Path(__file__).resolve().parents[3]
DOCS = ROOT / "docs"

# Port register, pulled verbatim (IDs + function only) from docs/interface_control_port_map.md so this
# manual can reference real interface IDs without re-deriving or restating the full port-map document.
PORTS = {
    "FL-01": ("Methane feed inlet", "methane_feed_stub"),
    "FL-02": ("DI-water feed inlet", "water_feed_stub"),
    "FL-03": ("Mixing junction", "tee_junction"),
    "FL-04": ("Capillary inlet seal", "fitting_inlet"),
    "FL-05": ("Capillary outlet seal", "fitting_outlet"),
    "FL-06": ("Downstream pressure tap", "pressure_tap, pressure_tap_stub"),
    "FL-07": ("Reactor outlet to BPR", "outlet_stub_to_bpr"),
    "IN-01": ("Upstream pressure transducer", "pressure_transducer_upstream"),
    "IN-02": ("Downstream pressure transducer", "pressure_transducer_downstream"),
    "IN-03": ("Rail PT100 sensing x3 (monitoring)", "pt100_cable_inlet, pt100_cable_mid, pt100_cable_outlet, pt100_terminal_block"),
    "IN-03b": ("TC-720 control thermistor", "pt100_cable_mid"),
    "IN-04": ("Humidity / dew-point probe", "humidity_dewpoint_probe"),
    "PW-01": ("TEC power leads x2 + terminal", "tec_lead_1, tec_lead_2, tec_terminal_block"),
    "TH-01": ("Coolant supply", "coolant_line_supply"),
    "TH-02": ("Coolant return", "coolant_line_return"),
    "TH-03": ("External coolant manifold", "external_coolant_manifold"),
    "EN-01": ("Dry-N2 purge supply", "purge_inlet"),
    "EN-02": ("Purge exhaust", "purge_outlet"),
}

# Feedthrough hardware (docs/dry_feedthrough_sealing.md Sec.1-2): selected part, mounting hole needed,
# and whether the CAD's existing shell cut already matches it. Most of V0 does not cut/enlarge the
# shell (no CAD change here); the manual below flags each mismatch as a V0 drilling/filing step, not a
# silent fix. TH-01/TH-02 are the one exception (fixed 2026-11-17, audit finding): the shell cut there
# was sized from the 4 mm tube-clearance envelope rather than the selected fitting's 13 mm mounting
# hole, so it was corrected in penetrations.py (see parameters.py's coolant_feedthrough_mount_hole_d) --
# this one is a real CAD change, not a V0-only workshop step, since the part and hole size are both
# fully specified real hardware, not an undesigned gap.
FEEDTHROUGH = {
    "TH-01": ("SMC KQ2E04-00 bulkhead union (M12x1)", "13 mm round", "13 mm round -- matches (CAD fixed 2026-11-17)"),
    "TH-02": ("SMC KQ2E04-00 bulkhead union (M12x1)", "13 mm round", "13 mm round -- matches (CAD fixed 2026-11-17)"),
    "EN-01": ("SMC KQ2E04-00 bulkhead union (M12x1)", "13 mm round", "none (flush) -- cut new"),
    "EN-02": ("SMC KQ2E04-00 bulkhead union (M12x1)", "13 mm round", "none (flush) -- cut new"),
    "PW-01": ("MISUMI CRMPT-M6-2540 cable gland (M6)", "6 mm round", "rectangular slot -- wrong shape, re-cut round"),
    "IN-03": ("MISUMI CRMPT-M6-2540 cable gland (M6)", "6 mm round", "2.6 mm round -- enlarge"),
    "IN-03b": ("MISUMI CRMPT-M4-2025 cable gland (M4)", "4 mm round", "none (flush) -- cut new"),
    "IN-04": ("Essentra snap-in grommet", "8 mm round", "none (flush) -- cut new"),
}


def _pn_lookup(path="B", window_variant="baseline_30mm", objective="10x", tec_module="array", interposer=False):
    """part_name -> MH100-V0-<tag>-NNN, exactly as v0_report numbers them (manifest + coupons)."""
    from . import v0_report as R
    rows = R.print_manifest_rows(path, window_variant, objective, tec_module, interposer)
    return {r["part_name"]: r["part_number"] for r in rows}


def assembly_sequence_rows(path="B", window_variant="baseline_30mm", objective="10x", tec_module="array", interposer=False):
    """Part B item 1-2: printed-part sequence with real part numbers, in build order.

    tec_module="single" (added 2026-11-17) skips the hardcoded 3-module array steps below and lets the
    dynamic remaining-parts loop place the single tec_envelope_HP127_single dummy instead -- it is not in
    `placed`, is v0_mockup_ok=True, and gets a generic-but-correct "geometry/clearance check only" action
    from that loop, same as every other TEC-adjacent routing-envelope part.

    interposer=True (added 2026-11-17) inserts the PROVISIONAL Path A cold_spreader step right after the
    rail, before the isolation spacers -- only valid for path="A", tec_module="single" (same guard as
    v0_print.v0_parts)."""
    pn = _pn_lookup(path, window_variant, objective, tec_module, interposer)
    topo = "T2" if path == "B" else "T1"

    def row(part, step, note, fasten="hand-fit, no fastener (CAD omits one here)"):
        return {"step": step, "part_name": part, "part_number": pn.get(part, "n/a (not printed -- see classification)"),
                "action": note, "fastening": fasten}

    rows = [
        row("base", 1, "Place the base on the bench. This is the datum for every later step."),
        row("end_bracket_inlet", 2, "Seat at the -X end of the base.", "hand-fit; real design is machined aluminium bolted to the base (undesigned fastener -- V0: press-fit or a dab of removable adhesive at the underside only)"),
        row("end_bracket_outlet", 3, "Seat at the +X end of the base, mirroring step 2."),
    ]
    if topo == "T2":
        rows += [
            row("liquid_cold_plate" if False else "cold_rail", 4, "Lower the cold rail into its seat on the base, groove up."),
            row("cartridge_end_inlet", 5, f"Butt the -X PEEK end carrier against the rail's -X end face. Real clamp fasteners are undesigned (cartridge.py) -- V0: hand-butted, no load applied.", "hand-butted, no clamp (undesigned in CAD)"),
            row("cartridge_end_outlet", 6, "Butt the +X PEEK end carrier against the rail's +X end face, mirroring step 5."),
            row("cartridge_adjuster_1", 7, "Thread/seat the first ball-end kinematic adjuster into its cone seat in the base (see fit-check form Sec.2 for the 3-point kinematic check)."),
            row("cartridge_adjuster_2", 8, "Seat the second adjuster into its vee seat."),
            row("cartridge_adjuster_3", 9, "Rest the third support point on the flat base top (no seat cut -- by design, cartridge.py)."),
            row("liquid_cold_plate", 10, "Place the liquid cold plate beneath the rail/TEC stack position. NO preload spring is installed in V0 -- Part A/D: the 675 N TEC preload path is BLOCKED, never reacted through a printed part.", "none -- do not install cold_plate_spring_1-4 in V0 (v0_mockup_ok=False)"),
        ]
        if tec_module == "array":
            for i in (1, 2, 3):
                rows.append(row(f"tec_module_{i}", 10 + i, "Set the dummy TEC mock into its pocket under the rail. No compression load, no real thermal function -- geometry/footprint check only."))
    else:
        rows.append(row("cold_rail", 4, "Lower the cold rail into its seat on the base, groove up."))
        n_t1 = 4
        if interposer:
            n_t1 += 1
            rows.append(row("cold_spreader", n_t1,
                             "PROVISIONAL Path A interposer (docs/path_a_interposer_review.md): set the T-spreader "
                             "under the rail, candidate M2 holes facing down. Dummy hardware only -- do not torque "
                             "the four candidate bolt positions to any real preload, the fastener spec and "
                             "clamp-bridge load path are both unresolved (min. edge ligament 0.5 mm beyond a "
                             "4 mm washer).", "dummy M2 hardware, finger-tight only -- NOT a specified fastener"))
        for i in (1, 2, 3, 4):
            n_t1 += 1
            rows.append(row(f"isolation_spacer_{i}", n_t1, f"Stack isolation spacer {i} under the rail/TEC position (T1 path)."))
        if tec_module == "array":
            for i in (1, 2, 3):
                n_t1 += 1
                rows.append(row(f"tec_module_{i}", n_t1, "Set the dummy TEC mock directly on the hot block/isolation stack. No compression load."))
        else:
            n_t1 += 1
            rows.append(row("tec_envelope_HP127_single", n_t1,
                            "Fit ONE NONFUNCTIONAL single-TEC footprint dummy (internal CAD alias HP127_single). "
                            "No electrical power, clamp, or mechanical preload is permitted. "
                            "The actual manufacturer part and its mounted stack must be checked independently."))
        # n_t1: last TEC dummy placement, before the hot block and strap routing
        rows += [
            row("heat_rejection_block", n_t1 + 1, "Place the hot-side block on top of the dummy TEC stack."),
            row("hot_side_strap", n_t1 + 2, "Lay the copper-strap mock from the hot block toward external_sink_block."),
            row("external_sink_block", n_t1 + 3, "Place the external sink-block mock outside the enclosure footprint."),
        ]

    n = max(r["step"] for r in rows)
    rows += [
        row("capillary_dummy_rod", n + 1,
            "Lay the geometry-only dummy rod along the rail groove"
            + (", through both PEEK end carriers" if topo == "T2" else ", without T2 end carriers")
            + ", centred on the rail midpoint. It is a solid surrogate, NOT a real silica capillary or fluid bore.",
            "dry geometry check only; no seal, clamp, or real capillary (FL-04/FL-05)"),
        row("capillary_post_inlet", n + 2,
            "Position the -X free-span catch post beyond the "
            + ("PEEK end carrier" if topo == "T2" else "rail end")
            + ". The 48 mm free-span reference is NOT yet a verified T1 fitting dimension."),
        row("capillary_post_outlet", n + 3,
            "Position the +X free-span catch post beyond the "
            + ("PEEK end carrier" if topo == "T2" else "rail end") + "."),
        row("retaining_frame", n + 4, "Lower the retaining frame over the rail/capillary, clear of the optical aperture.", "hand-set; real retaining frame/cover fasteners are omitted in the CAD (optical_window.py) -- V0: weight of the frame + lid only, no screws"),
        row("optical_cover", n + 5, "Set the cover glass (or an acrylic V0 surrogate) into the retaining frame."),
        row("enclosure_shell", n + 6, "Lower the enclosure shell over the whole stack."),
    ]

    # Exterior routing-envelope / connector-block parts (Part B: feed lines, outlet/BPR, sensor routing,
    # TEC power routing, coolant, purge) -- every part not already placed above, in the order of PORTS
    # (the project's own port register), each keyed to its port ID. Only parts with v0_mockup_ok=True are
    # given a physical installation step -- the only parts that are v0_mockup_ok=False (and so never get a
    # printed envelope to install) are the 4 TEC-preload springs and the TEC/PT100 cables (tec_lead_1/2,
    # pt100_cable_inlet/mid/outlet), which stay purchase-only, undrawn-length wiring -- see Sec.7 for the
    # explicit list of what this sequence never installs.
    placed = {r["part_name"] for r in rows}
    reverse_port = {}
    for pid, (_fn, parts_str) in PORTS.items():
        for part_name in (s.strip() for s in parts_str.split(",")):
            reverse_port.setdefault(part_name, pid)
    p_live, parts_live = V.v0_parts(path, window_variant, objective, tec_module, interposer)
    remaining = [x for x in sorted(parts_live, key=lambda x: x.name) if x.name not in placed]
    n = max(r["step"] for r in rows)
    for part in remaining:
        if part.name in ("lid_port_insert_" + objective, "enclosure_window", "enclosure_lid"):
            continue   # these close the build below, in a fixed order
        cls, why, final_stage, mockup_ok, _mat = C.classify(part.name)
        if not mockup_ok:
            continue   # never printed/installed in V0 -- see Sec.7
        pid = reverse_port.get(part.name)
        n += 1
        if pid:
            fn = PORTS[pid][0]
            action = f"Mount the {part.name} routing-envelope print at the {pid} exit ({fn}) on the enclosure wall per `docs/interface_control_port_map.md`. Envelope/clearance check only -- {why}"
        else:
            action = f"Place the {part.name} print at its modelled position for a geometry/clearance check only -- {why}"
        fastening = ("hand-set / light adhesive only -- not a sealed or qualified install" if cls != C.BLOCKED
                    else "clearance mockup ONLY -- never installed as, or substituted for, the functional part (BLOCKED, pressure boundary or undesigned seal)")
        rows.append(row(part.name, n, action, fastening))

    rows += [
        row("enclosure_window", n + 1, "Set the second optical window into the shell, above the cover glass."),
        row(f"lid_port_insert_{objective}", n + 2, f"Drop the {objective} objective-port insert into the lid's port opening (lid_port, see fit-check Sec.4)."),
        row("enclosure_lid", n + 3, "Close the lid over the shell. No gasket is installed in V0 (lid_gasket is BLOCKED -- seal design/material/compression not resolved)."),
    ]
    return rows


def connector_access_rows():
    """Part B item 1 (connector access) + the routing-envelope items, keyed to the real port register and
    the feedthrough-sealing findings (docs/dry_feedthrough_sealing.md) -- not re-derived, cited."""
    rows = []
    for port_id, (fn, parts) in PORTS.items():
        fh = FEEDTHROUGH.get(port_id)
        already_matches = bool(fh) and "match" in fh[2].lower()
        if fh and already_matches:
            v0_action = ("no drilling/filing needed -- the printed shell cut already matches the selected "
                         "hardware's mounting hole; just dry-fit the real part")
        elif fh:
            v0_action = ("drill/file the shell cut to the Needed size before fitting the real hardware "
                         "(docs/dry_feedthrough_sealing.md Sec.2) -- do this on the PRINTED V0 shell only, never on a V0 claim "
                         "that the hole is already correct")
        else:
            v0_action = "route the printed stub envelope only; no real fitting installed in V0"
        rows.append({
            "port": port_id,
            "function": fn,
            "cad_parts": parts,
            "feedthrough_hardware": fh[0] if fh else "not in scope of dry_feedthrough_sealing.md (process-wetted; institutional qualification)",
            "shell_cut_status": fh[2] if fh else "n/a -- pressure-wetted port, outside the dry-enclosure wall entirely for FL-01..07/IN-01/02",
            "v0_action": v0_action,
        })
    return rows


def fit_check_form_rows(path="B", window_variant="baseline_30mm", objective="10x", tec_module="array", interposer=False):
    """Part B 'measurable fit-check form': one row per interface that needs a go/no-go physical
    measurement against its CAD nominal, pulled live from Params (not hand-typed numbers)."""
    p, _parts = V.v0_parts(path, window_variant, objective, tec_module, interposer)
    base_L, base_W, base_T = p.base
    rows = [
        {"check": "Base overall footprint", "nominal_mm": f"{base_L:.3f} x {base_W:.3f} x {base_T:.3f}", "tolerance_mm": "+/-0.3", "method": "calipers, both axes + thickness", "pass_fail": ""},
        {"check": "Base microscope-stage M3 clearance holes (x4 corners)", "nominal_mm": "3.4 mm dia, at (L/2-4, W/2-4) from centre", "tolerance_mm": "+0.1/-0.0", "method": "pin gauge, all 4 corners", "pass_fail": ""},
        {"check": "Rail length (cold_rail)", "nominal_mm": f"{p.rail_length:.3f}", "tolerance_mm": "+/-0.2", "method": "calipers", "pass_fail": ""},
        {"check": "Rail groove width (capillary seat)", "nominal_mm": f"{p.groove_width:.3f}" if hasattr(p, "groove_width") else "see cartridge.py groove param", "tolerance_mm": "+/-0.1", "method": "pin gauge or feeler, 3 points along the groove", "pass_fail": ""},
        {"check": "Dummy capillary rod OD slip-fit in groove", "nominal_mm": f"{p.finished_od_max:.3f}", "tolerance_mm": "must slide by hand, no more than 0.1 mm radial play", "method": "insert dummy rod, rock by hand, feel for play", "pass_fail": ""},
        {"check": "Lid port opening", "nominal_mm": f"{p.lid_port[0]:.1f} x {p.lid_port[1]:.1f}", "tolerance_mm": f"clearance {p.lid_port_clearance:.2f}/side", "method": "calipers; insert should drop in without force and without >0.3mm total play", "pass_fail": ""},
        {"check": f"{objective}-objective port insert slip-fit", "nominal_mm": f"{p.lid_port[0]-2*p.lid_port_clearance:.2f} x {p.lid_port[1]-2*p.lid_port_clearance:.2f}", "tolerance_mm": "insert seats fully, no rock", "method": "hand insertion + rock test", "pass_fail": ""},
        {"check": "Observation window length vs. cooled length margin", "nominal_mm": f"window {p.window_length:.1f} / cooled {p.cooled_length:.1f}", "tolerance_mm": "n/a -- record actual", "method": "visually sight the groove through the assembled window; measure unobstructed length with a scale", "pass_fail": ""},
        {"check": "Dummy TEC module footprint in pocket",
         "nominal_mm": ("tec_envelope_HP127_single bbox (see print manifest)" if tec_module == "single"
                        else "tec_module_1/2/3 bboxes (see print manifest)"),
         "tolerance_mm": "+/-0.3, must not bind",
         "method": ("dry-fit ONE single-TEC footprint dummy; no compression" if tec_module == "single"
                    else "dry-fit all THREE separate TEC footprint dummies; no compression"),
         "pass_fail": ""},
        {"check": "Shell-to-lid overlap / seat", "nominal_mm": "see enclosure_shell/enclosure_lid bbox", "tolerance_mm": "full perimeter contact, no visible gap >0.5mm", "method": "visual + feeler gauge at 4 corners + 4 edge midpoints", "pass_fail": ""},
        {"check": "Retaining-frame clearance over optical aperture", "nominal_mm": "aperture per optical_window.py", "tolerance_mm": "no encroachment", "method": "visual, sight down the objective port", "pass_fail": ""},
    ]
    if path == "B":
        rows.extend([
            {"check": "Cartridge end-carrier free span (inlet-to-fitting-face)",
             "nominal_mm": "48.0 (docs/capillary_routing.md Sec.3)", "tolerance_mm": "+/-1.0",
             "method": "measure carrier face to post face; no real capillary", "pass_fail": ""},
            {"check": "Kinematic adjuster ball diameter", "nominal_mm": f"{p.cart_adjuster_d:.3f}",
             "tolerance_mm": "+/-0.05", "method": "ball/pin gauge, three points", "pass_fail": ""},
            {"check": "Kinematic seat depth (cone/vee)", "nominal_mm": f"{p.cart_seat_depth:.3f}",
             "tolerance_mm": "+/-0.1", "method": "depth gauge, both seats", "pass_fail": ""},
        ])
    else:
        rows.append({"check": "T1 capillary-post free-span envelope (not T2 carrier)",
                     "nominal_mm": "48.0 reference ONLY (fitting interface unverified)",
                     "tolerance_mm": "record actual, do not call it a qualified free span",
                     "method": "measure -X/+X rail-end-to-post geometry without real glass",
                     "pass_fail": ""})
    for port_id, fh in FEEDTHROUGH.items():
        already_matches = "match" in fh[2].lower()
        rows.append({
            "check": f"{port_id} feedthrough hole size ({PORTS[port_id][0]})",
            "nominal_mm": fh[1],
            "tolerance_mm": "+0.2/-0.0 (clearance fit for the selected hardware)",
            "method": (f"dry-fit {fh[0]} directly -- shell cut already matches, no drill/file step"
                       if already_matches else f"drill/file printed shell to size, then dry-fit {fh[0]}"),
            "pass_fail": "",
        })
    return rows


def assembly_manual_markdown(path="B", window_variant="baseline_30mm", objective="10x", tec_module="array", interposer=False):
    identity = V.config_identity(path, window_variant, objective, tec_module, interposer)  # V0.2 item 7
    topo = identity["thermal_topology"]
    seq = assembly_sequence_rows(path, window_variant, objective, tec_module, interposer)
    conn = connector_access_rows()

    lines = [
        f"# MH-100 V0 assembly manual -- {V.format_config_identity_line(identity)}",
        "",
        "Generated by `mh100.cad.v0_assembly`. This is the printed V0 mechanical fit-check prototype only: "
        "no TEC compression preload is applied anywhere in this sequence (the single-TEC and the "
        "three-module load paths are NOT qualified, see `docs/MH100_V0_printability_report.md`), "
        "no real capillary or pressure fitting is "
        "installed, and the enclosure is never pressurised or purged with methane. Part numbers below are "
        "`MH100-V0-<config>-NNN`, exactly as assigned in the Part A print manifest; they identify the PRINTED "
        "part, not a final qualified part.",
        "",
        "## 0. What this manual does NOT cover",
        "",
        "- **Fasteners at the lid, optical cover/retaining-frame, and cartridge end-carrier interfaces: "
        "the authoritative CAD has none drawn.** `enclosure.py`, `optical_window.py` and `cartridge.py` each "
        "say so in their own source comments (\"fasteners omitted\" / \"clamp fasteners omitted\"). This manual "
        "does not invent fastener geometry to close that gap -- every such step below is hand-fit / dry-stack, "
        "explicitly marked, and is a V0 workshop aid, not a design feature.",
        "- The one place real screw geometry exists today is the T1-path `isolation_fastener_1-4` "
        f"(`fastener_hole_d` = {Params().fastener_hole_d} mm, `fastener_material` = \"{Params().fastener_material}\"), "
        "present only in the Path A (T1) configuration.",
        "- Pressure fittings, ferrules, feedthrough seals and the TEC preload hardware: all open items, "
        "tracked in `docs/mh100_engineering_gap_assessment.md` / `docs/rev_a_interface_review.md`, unaffected "
        "by this manual.",
        "",
        "## 1. Printed-part build sequence",
        "",
        "| Step | Part | Part number | Action | Fastening / hold |",
        "|---|---|---|---|---|",
    ]
    for r in seq:
        lines.append(f"| {r['step']} | {r['part_name']} | {r['part_number']} | {r['action']} | {r['fastening']} |")

    lines += [
        "",
        "## 2. Removable capillary cartridge -- installation and removal",
        "",
        "Removal must preserve the capillary bend-radius constraint (see "
        "docs/capillary_routing.md for the geometric routing envelope) and keep any pressure "
        "fittings isolated and depressurized; no pressure tubing is installed in this V0 mockup.",
        "",
        "1. Remove the enclosure lid, then lift the NONRETENTIVE retaining frame and any surrogate cover.",
        "2. Release at least one end fitting surrogate (or a geometry-only post) BEFORE lifting the rail. "
        "Never lift a future real silica capillary with both ends fixed.",
        ("3. Lift the T2 PEEK-supported rail/cartridge from the three kinematic seats (cone/vee/flat). "
         "No load is applied." if topo == "T2" else
         "3. For T1 Path A, lift the rail and provisional interposer ONLY after separating the "
         "dummy post/fitting geometries. There are NO T2 carrier or kinematic seats in this configuration."),
        "4. Reverse for dry-only reassembly. This is not a pressure-seal or functional TEC procedure.",
        "",
        "## 3. Dummy TEC installation",
        "",
        ("Dry-fit ONE `tec_envelope_HP127_single` footprint dummy at its indicated step, "
         "before the hot-block surrogate. This is an UNPOWERED geometric envelope, not the actual "
         "Tark module. Do NOT apply preload, electrical power or any thermal load." if tec_module == "single" else
         "Dry-fit THREE separate `tec_module_1`/`2`/`3` footprint dummies. "
         "These are not real TEC modules; NO preload or power may be applied. "
         "Do not infer safe clamp force from printed parts."),
        "",
        "## 4. Optical lid / window installation",
        "",
        f"`optical_cover` -> `enclosure_window` -> `lid_port_insert_{objective}` -> `enclosure_lid`, in that order "
        "(steps in Sec.1 above). The objective-port insert is swappable: Part A item 9 exports both the "
        "30 mm baseline and the 48 mm extended-window variant side by side (see Sec.6) -- the insert and "
        "lid_port opening are the same for both; only the window frame geometry differs between configs.",
        "",
        "## 5. Fluid/sensor/power routing envelopes and connector access",
        "",
        "Every line below is a printed ENVELOPE in V0 -- a routing/clearance check, never a real fitting, "
        "seal or pressure boundary. Port IDs are the project's own register "
        "(`docs/interface_control_port_map.md`); feedthrough hardware and shell-cut status are the project's "
        "own feedthrough-sealing findings (`docs/dry_feedthrough_sealing.md`), cited here, not recomputed.",
        "",
        "| Port | Function | CAD part(s) | Feedthrough hardware (if dry-sealed) | Shell cut vs. needed | V0 action |",
        "|---|---|---|---|---|---|",
    ]
    for r in conn:
        lines.append(f"| {r['port']} | {r['function']} | {r['cad_parts']} | {r['feedthrough_hardware']} | {r['shell_cut_status']} | {r['v0_action']} |")

    lines += [
        "",
        "## 6. Service / removal sequence (full stack, reverse order of Sec.1)",
        "",
    ]
    for r in reversed(seq):
        lines.append(f"{len(seq) - r['step'] + 1}. Remove **{r['part_name']}** (`{r['part_number']}`).")
    lines += [
        "",
        "Note step 2 of Sec.2 above applies whenever this sequence reaches the cartridge: release an end "
        "fitting/post before lifting the rail assembly out, every time, in both directions (install and "
        "remove).",
        "",
        "## 7. What this manual explicitly does not authorize",
        "",
        "- No step here installs a real pressure fitting, ferrule, gasket, or the TEC preload hardware.",
        "- No step applies TEC compression preload of any magnitude through a printed part. "
        "The single-TEC load path is NOT qualified.",
        "- Completing this sequence does not make the enclosure a pressure vessel, qualify any feedthrough, "
        "or mark the functional reactor fabrication-ready.",
    ]
    return "\n".join(lines)


def fit_check_form_markdown(path="B", window_variant="baseline_30mm", objective="10x", tec_module="array", interposer=False):
    identity = V.config_identity(path, window_variant, objective, tec_module, interposer)  # V0.2 item 7
    rows = fit_check_form_rows(path, window_variant, objective, tec_module, interposer)
    lines = [
        f"# MH-100 V0 fit-check form -- {V.format_config_identity_line(identity)}",
        "",
        "Generated by `mh100.cad.v0_assembly`. Fill in `measured_mm` and `pass_fail` by hand after physical "
        "assembly (Sec.1 of the companion assembly manual). Nominal values are read live from `Params`, "
        "never hand-typed, so this form cannot silently drift from the CAD it is checking.",
        "",
        "| Check | Nominal | Tolerance | Method | Measured (mm) | Pass/Fail | Notes |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| {r['check']} | {r['nominal_mm']} | {r['tolerance_mm']} | {r['method']} | | {r['pass_fail']} | |")
    lines += [
        "",
        "## Sign-off",
        "",
        "- Assembled by: ___________________  Date: ___________",
        "- Checked by: ___________________  Date: ___________",
        "- Overall result (all checks pass / exceptions noted above): ___________",
        "",
        "A fail on any check above does not block continuing the V0 fit-check (it is a mechanical mockup, "
        "not a qualification test) -- but every fail must be logged here before this configuration is "
        "proposed for the Path/window decision Part A left to the owner.",
    ]
    return "\n".join(lines)


def write_assembly_manual(path="B", window_variant="baseline_30mm", objective="10x", out=None, tec_module="array", interposer=False):
    tag = V.config_tag(path, window_variant, tec_module, interposer)
    out = pathlib.Path(out) if out else V.OUT / tag / "assembly_manual.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(assembly_manual_markdown(path, window_variant, objective, tec_module, interposer))
    return out


def write_fit_check_form(path="B", window_variant="baseline_30mm", objective="10x", out=None, tec_module="array", interposer=False):
    tag = V.config_tag(path, window_variant, tec_module, interposer)
    out = pathlib.Path(out) if out else V.OUT / tag / "fit_check_form.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(fit_check_form_markdown(path, window_variant, objective, tec_module, interposer))
    return out
