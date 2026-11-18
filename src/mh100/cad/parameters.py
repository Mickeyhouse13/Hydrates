"""MH-100 Rev A CAD parameters (mm). Every dimension that is not manufacturer-verified is flagged.

Coordinate system (fixed): X along the capillary, flow from -X (inlet) to +X (outlet); Y across; Z up.
Origin = capillary centreline at the middle of the cooled length. All other z-levels are derived from it.

ACTIVE Rev A capillary (scenario A, CONFIRMED in writing by Molex 2026-11-15): finished coated OD 363 +/-10 um,
coating 15 um/side, silica OD 333 um (Molex glass target), ID 100 +/-4 um, silica wall 116.5 um (derived).
Scenario "B" (363 um = bare silica, finished 393 um) is NOT part of the active configuration; it is retained only as a legacy
sensitivity switch (the 393 um interpretation is recorded in docs/assumptions_register.md A10).
OD-dependent features (groove, bores, cover height) are sized from the larger-OD bound (363+10 um). The OD is now confirmed, but the
groove, ferrule and seal are not yet designed: do not release those drawings. Molex minimum bend radius 42.1 mm (40 kpsi, lifetime).
The 100 kpsi proof test is a flaw screen, not an allowable stress or an internal-pressure rating.
"""
from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass, field

from mh100.calculations import optics as o


@dataclass(frozen=True)
class Params:
    # ---- capillary (Molex TSU100375, datasheet 987651-3471) ----
    capillary_id: float = 0.100
    capillary_id_tol: float = 0.004
    datasheet_od: float = 0.363
    od_tol: float = 0.010
    coating: float = 0.015                      # per side, nominal
    od_scenario: str = "A"                      # ACTIVE "A" coated OD (provisional) | "B" legacy sensitivity only (393 um), not active
    capillary_total_length: float = 200.0       # proposed
    cooled_length: float = 50.0                 # proposed
    visible_length: float = 27.0                # vignetting-free scan length supported by the 30 mm opening at NA 0.65 (derived, see scan_limit_frame)
    # ---- optical window (proposed, unvalidated) ----
    window_length: float = 30.0
    window_width: float = 8.0
    cover_thickness: float = 0.5                # within 0-1.2 mm collar range
    cover_margin: float = 3.0                   # glass overhang beyond the opening, each side
    cover_gap: float = 0.055                    # cover underside above the r_max capillary top; nominal clearance to the NOMINAL capillary = 5 + 55 = 60 um (tolerance stack, docs/rev_a_interface_review.md; was 0.0 = 5 um)
    # ---- thermal stack (proposed envelopes; TEC NOT selected) ----
    rail_margin: float = 10.0                   # rail length = cooled_length + margin  (60 mm)
    rail_width: float = 12.0
    rail_thickness: float = 4.0
    groove_clearance: float = 0.05              # each side beyond the larger finished OD (provisional)
    groove_depth_fraction: float = 0.6          # of the larger finished OD (provisional; partial contact); only used by capillary_seating = "legacy"
    capillary_seating: str = "floor"            # "floor": the nominal capillary rests on the groove floor (gravity + retention; contact line + gas wedge); rail top z unchanged.
                                                # "legacy": Rev A visual-review geometry, capillary axis 55 um ABOVE the floor (r_max + clearance): NOT a verified contact arrangement
    # TEC decision (docs/tec_integration_decision.md, 2026-11-16): "CP50141x3" is the PROVISIONAL Rev A
    # architecture (owner direction, pending the 5 verification items in that doc -- none complete; NOT
    # fabrication-ready). "HP127_single" is the internal identifier only (kept for backward compatibility
    # with existing config tags/exports) -- CORRECTED 2026-11-17: the real module it represents is the
    # Tark Thermal Solutions CP14-127-06-L1-W4.5 (MFG P/N 56760-505, owner-supplied manufacturer datasheet),
    # NOT the previously-assumed TE Technology HP-127-1.4-1.5-74. Still NOT drawn to a real cartridge
    # interface (Path A would need the cartridge/base redesigned to go from the narrow 12 mm rail to this
    # module's 40x40 mm cold face -- that redesign has not been done; the single envelope below is sized
    # only for the comparison in the decision doc, not for fabrication).
    tec_module: str = "CP50141x3"
    tec_unit: tuple = (15.0, 15.0, 4.0)         # Same Sky CP50141 active footprint (SOURCED, docs/phase7_fluid_temperature_tec.md §4); used only if tec_module == "CP50141x3"
    tec_centers_x: tuple = (-15.6, 0.0, 15.6)   # module centres along X (docs/physics_design/07_thermal_tec_configuration.md §4): 46.2 mm span, meets the <=0.05 K axial-uniformity criterion
    tec_single_size: tuple = (40.0, 40.0, 3.81) # HP127_single fallback footprint -- real Tark CP14-127-06-L1-W4.5 active area (40x40 mm) and thickness (3.81 mm, suffix L1), SOURCED from the manufacturer datasheet (MFG P/N 56760-505; owner-supplied 2026-11-17; docs/phase7_fluid_temperature_tec.md §4). Replaces the earlier 62x62x3.5 mm PART-NUMBER ESTIMATE for the (incorrect) HP-127-1.4-1.5-74 assumption.
    heat_block: tuple = (60.0, 30.0, 6.0)       # heat-rejection interface placeholder
    # ---- Path A monolithic T-spreader interposer (PROVISIONAL, geometry-only; owner-submitted concept,
    # 2026-11-17, independently reviewed against this file's live values at commit f571422 -- see
    # mh100_interposer_concept/README.md and docs/path_a_interposer_review.md). Disabled by default
    # (thickness 0.0 -> every z-level formula below is byte-identical to its pre-existing value; this
    # option changes NOTHING unless explicitly turned on). When enabled it inserts one extra copper layer
    # between the rail and the TEC -- a wide spreader plate that lets the narrow 12 mm rail reach the full
    # 40x40 mm TEC hot face (tec_module="HP127_single") that heat_block/insulation_outer above cannot
    # currently support (heat_block[1]=30 mm is 10 mm narrower than that TEC -- confirmed from this same
    # file, not merely asserted by the submitted concept). NOT validated: thermal contact resistance,
    # fastener preload/clamp-bridge load path, and the resulting enclosure-width margin are all unverified
    # (see docs/path_a_interposer_review.md Secs 3-5). Never combine with thermal_topology=="T2" (the
    # spring-loaded floating cold plate and a rigid bolted spreader would overconstrain the assembly -- the
    # concept's own README states this) or tec_module=="CP50141x3" (the interposer targets the single
    # 40x40 mm module's footprint, not the 3-module row) -- __post_init__ raises if combined incorrectly.
    path_a_interposer_thickness: float = 0.0     # mm; 0.0 = feature OFF (no geometry/levels change). 3.0 = the submitted concept's SPREADER_THICKNESS.
    path_a_interposer_width: float = 50.0        # mm, across Y (SPREADER_WIDTH in the submitted concept); only used if thickness > 0
    path_a_interposer_bolt_xy: tuple = (27.0, 22.5)   # mm, candidate M2 clearance-hole centres (+/-x, +/-y) on the spreader flanges -- DIMENSIONAL FEASIBILITY CANDIDATES only, not a fastener spec (concept's own framing)
    path_a_interposer_bolt_hole_d: float = 2.2   # mm, M2 clearance (candidate)
    # V0.2 item 3 fix, 2026-11-17 (owner instruction: "resolve the zero-clearance condition... compare
    # enlargement of the enclosure against a narrower spreader"): with the interposer active, the lateral
    # insulation's outer footprint (insulation_outer[1] = path_a_interposer_width + 2*insulation_thickness
    # = 50 + 12 = 62 mm) exactly equals the enclosure's internal cavity width (base[1] - 2*enclosure_inset -
    # 2*enclosure_wall = 70-4-4 = 62 mm) -- zero clearance, confirmed by direct OCC interference check
    # (docs/path_a_interposer_review.md Sec.4).
    #
    # Narrowing the spreader (the other option asked for) is NOT taken: the submission's own concept
    # (mh100_interposer_concept/README.md) already flags its 4 candidate M2 bolt holes at y=+/-22.5 mm on
    # the 50-mm-wide flange as having only a 0.5 mm edge ligament beyond a 4 mm OD washer -- "too little to
    # release without proper mechanical design" IN THE SUBMITTER'S OWN WORDS, at the CURRENT width.
    # Narrowing the spreader shrinks that already-marginal edge ligament further (or forces the bolt
    # pattern inward, shrinking the structural flange that holds the preload), compounding an unresolved
    # fastener-design defect rather than fixing the clearance one. The submission's own text also
    # recommends this direction ("Either modify the enclosure/insulation... or use Path A initially as an
    # unsealed bench stage").
    #
    # So: enlarge the enclosure instead, by the minimum amount that gives a real, nonzero clearance.
    # interposer_enclosure_clearance is that margin, per side -- 2.0 mm, a modest, explicit choice (smaller
    # than the 6 mm/side insulation itself) meant to give real assembly/service margin for the compressible
    # insulation sheet, not to be generous. Applied ONLY when path_a_interposer_thickness > 0 (__post_init__
    # grows base[1] by exactly the shortfall, never more, and never for any configuration with the
    # interposer off -- so every existing, non-interposer configuration's base/enclosure geometry stays
    # BYTE-IDENTICAL, preserving the same invariant Sec.2 established for thickness=0). This does reopen
    # the still-OPEN, unmeasured question of the real HORIBA stage/specimen-plate fit (task #79's finding:
    # the earlier base-vs-stage check compared against the wrong figure and was removed, not resolved) --
    # a 120x74 mm base is not verified against the real stage any more than the existing 120x70 mm one was.
    interposer_enclosure_clearance: float = 2.0  # mm, per side, each side of the interposer's lateral insulation; only applied if path_a_interposer_thickness > 0
    insulation_plate_t: float = 2.0
    insulation_thickness: float = 6.0           # DECISION: 6 mm closed-cell AF/ArmaFlex (k 0.036 W/m.K) laterally around the cold stack; grade/installation to verify
    insulation_length: float = 100.0            # along X (posts abut at +/-50 mm)
    # ---- thermal isolation supports (decision: PEEK spacers; starting concept 4 x 5x5x5 mm, parametric) ----
    isolation_n: int = 4                        # 0 = old 2 mm insulation plate under the heat block
    isolation_size: tuple = (5.0, 5.0, 5.0)     # a, b footprint and L (gap height) [mm]
    isolation_inset: float = 4.0                # spacer centre inset from the stack edge [mm]
    fastener_d: float = 2.0                     # simplified M2 screw through each spacer [mm]
    fastener_hole_d: float = 2.2
    fastener_embed: float = 4.0                 # blind-hole depth into the heat block and the base [mm]
    fastener_material: str = "stainless"        # stainless | titanium | peek | nylon | none (a thermal bridge!)
    # ---- thermal architecture (DECISION: T2 preferred for Rev A, pending the quantitative T1/T2 comparison; see docs/phase6_architecture.md) ----
    thermal_topology: str = "T2"                # "T2" PEEK-isolated cartridge on kinematic adjusters + spring-loaded liquid cold plate | "T1" rail on TEC on hot block on spacers
    cart_block: tuple = (8.0, 14.0)             # PEEK end carrier footprint (x, y); butts against the rail end faces
    cart_block_clear: float = 4.0               # carrier underside above the base top [mm]
    cart_adjuster_d: float = 3.0                # ball-end adjuster screw (PEEK; ceramic ball ASSUMED) [mm]
    cart_seat_depth: float = 1.2                # 90 deg cone / vee seat apex depth below the base top [mm]
    cart_adjuster_y: float = 5.0                # outlet adjusters at y = +/- this
    cart_adjuster_top_gap: float = 2.5          # adjuster top below the carrier top (blind thread)
    spring_d: float = 4.0                       # cold-plate preload spring envelope [mm]
    coolant_line_d: float = 4.0                 # liquid-cooling line envelope (hose/tube not selected) [mm]
    coolant_feedthrough_mount_hole_d: float = 13.0  # TH-01/TH-02 shell cut: the SELECTED real part (SMC KQ2E04-00
                                                 # bulkhead union, 4 mm push-in x2, M12x1) needs a 13 mm mounting
                                                 # hole for its threaded body -- the tube itself is only 4 mm, but
                                                 # the fitting that has to pass through the wall is not (audit
                                                 # finding 2026-11-17; was coolant_line_d + 2*penetration_clearance
                                                 # = 5.0 mm, sized for tube clearance only, see
                                                 # docs/dry_feedthrough_sealing.md and validation/dry_feedthrough_
                                                 # sealing.py's SEALS["TH-01"]/["TH-02"] mount_hole_mm)
    coolant_x: tuple = (-26.0, -16.0)           # supply / return line positions along X
    coolant_manifold: tuple = (30.0, 14.0, 14.0)  # external manifold / quick-connect envelope (not designed)
    lid_port: tuple = (40.0, 14.0)              # standard lid-frame port for the swappable objective insert (10x primary, 50x provisional)
    lid_port_clearance: float = 0.1             # insert-to-frame clearance per side
    # ---- hot-side heat path, electrical routing, seals (concept envelopes; module, wiring and seals NOT designed) ----
    strap_x: float = -18.0                      # strap centre along X
    strap_w: float = 20.0                       # along X
    strap_t: float = 4.5                        # along Z (heat-block height less 1.5 mm)
    strap_end_y: float = 40.0                   # strap reaches the external sink here
    sink_block: tuple = (30.0, 30.0, 20.0)      # external finned-sink envelope outside the enclosure (not designed)
    tec_lead_d: float = 1.6
    pt100_wire_d: float = 1.6
    penetration_clearance: float = 0.5          # radial/side clearance in shell cuts
    gasket_groove: tuple = (1.2, 0.8)           # lid O-ring groove width, depth in the shell rim (flush gasket)
    # ---- dry-service connector mounting holes, corrected 2026-11-17 to the SELECTED real catalogue parts
    # (src/mh100/validation/dry_feedthrough_sealing.py's SEALS dict) rather than tube/wire clearance alone.
    # PW-01/IN-03/EN-01/EN-02/IN-04 -- see that module's docstring for the live-finding audit this answers.
    pw01_mount_hole_d: float = 6.0              # MISUMI CRMPT-M6-2540 slim cable gland (TEC power leads, bundled)
    # Optional V0 nonpressure fit-check routing: lowers the external gland without
    # moving the three actual PT100 sensing pockets on the copper rail. The default
    # stays zero so authoritative Rev A and all existing production comparisons
    # are unchanged. V0 only; validate actual cable bend/strain-relief in the lab.
    pt100_v0_exit_drop_mm: float = 0.0
    pt100_mount_hole_d: float = 6.0             # MISUMI CRMPT-M6-2540 slim cable gland (IN-03, x3 inlet/mid/outlet)
    purge_mount_hole_d: float = 13.0            # SMC KQ2E04-00 bulkhead union (EN-01/EN-02, same fitting family as TH-01/TH-02)
    humidity_probe_mount_hole_d: float = 8.0    # Essentra standard open grommet (IN-04) -- already matches the probe's own drawn envelope diameter
    # ---- base (proposed) ----
    base: tuple = (120.0, 70.0, 8.0)
    # ---- retaining frame / enclosure ----
    frame_width: float = 24.0
    frame_thickness: float = 1.4                # reduced from 1.6 to keep the 1.0 mm placeholder margin with the conservative WD 3.76 mm
    enclosure_wall: float = 2.0
    enclosure_lid_thickness: float = 1.5
    enclosure_lid_gap: float = 0.5              # frame top -> lid bottom
    enclosure_window_glass: float = 0.5
    enclosure_inset: float = 2.0                # shell outer = base - 2*inset
    enclosure_slot_open_top: bool = True        # open-top end notches allow vertical cartridge removal (closed slots trap the capillary)
    # V0.2 fix, 2026-11-17 (outputs/prototype_v0_1 mesh-check findings): the O-ring groove (gasket_groove,
    # 1.2 mm wide) used to be centred in the plain 2.0 mm enclosure_wall, leaving only 0.4 mm of material
    # on each side -- below any printable/machinable minimum. enclosure_rim_wall is a LOCAL, thicker wall
    # used only in the top rim band (where seals.groove() cuts), leaving everywhere else -- penetrations,
    # stack_y_envelope/insulation_outer, the interposer enclosure-margin check -- keyed to the unchanged
    # enclosure_wall. enclosure_rim_band_height must cover gasket_groove[1] (0.8 mm) with margin; confirmed
    # clear of every shell_cuts() Z-level (TH-01/02, PW-01, IN-03, EN-01/02, IN-04 all sit >=10 mm below it
    # for every V0 config checked) so the thicker rim never intrudes on an existing penetration.
    #
    # CONSTRUCTION, not just margin: the rim band is built as an ADDITIVE boss (enclosure.py build():
    # the original plain-wall shell, unioned with a separate boss solid that overlaps 1 mm past
    # z_rim_start -- but never past z_lid_bottom itself -- into material the plain shell already has),
    # not as two subtractive step-cuts sharing an exact coincident Z-face. The subtractive form was tried
    # first and is NOT just a margin choice to avoid: at wr=4..9 it produced a different non-deterministic
    # sliver (0.10-0.70 mm) at almost every value tried, regardless of margin size -- an OCC boolean
    # coincident-face robustness issue, not a dimensional one. The additive boss does not have this
    # failure mode. A first version of the boss over-extended its own top past z_lid_bottom (meant as
    # "give it 1 mm of clean overlap," applied to the wrong end) and silently added an unwanted 1 mm
    # protrusion above the real lid rim; fixed by capping the boss's own top at z1 exactly, leaving only
    # its DOWNWARD overlap past z_rim_start for the union to grab onto solid material cleanly.
    #
    # wr=4.0 gives the groove a margin a=(wr-gasket_groove[0])/2=1.4 mm per side, verified (after the
    # additive-boss fix) with the mesh check's own sampling raised to 4000 points (see v0_1_mesh_checks.py)
    # to reliably see small-area features: min wall thickness 0.93 mm at 400 samples, but a genuine
    # ~0.10 mm localized defect at 4000+ samples, unrelated to wr or the boss at all -- see the KNOWN,
    # UNRESOLVED finding below.
    #
    # KNOWN, UNRESOLVED (left for owner decision, NOT fixed by any wr value tried: 4.0 through 9.0 all
    # still fail here): the IN-03 (PT100) cable gland hole's own curved wall (radius pt100_mount_hole_d/2
    # = 3 mm, centred at the rail height zs) comes within a FIXED 0.0999 mm of the O-ring groove's Z-start
    # (z_lid_bottom - gasket_groove[1]) at its highest point, directly above each of the 3 PT100 holes --
    # independent of enclosure_rim_wall, since the gap is set entirely by zs (real rail-height geometry)
    # and the groove's own Z position (real gasket geometry), neither of which this parameter touches.
    # This is a genuine design interference between two real, fixed features, not a construction defect:
    # resolving it needs an owner decision (relocate the PT100 cable exit away from the rim; accept a
    # local groove-path deviation around each hole; or qualify it as printer/process-dependent, the same
    # path item 6 uses for retaining_frame) -- see docs/path_a_interposer_review.md Sec.6.
    enclosure_rim_wall: float = 4.0             # local wall thickness in the O-ring rim band only
    enclosure_rim_band_height: float = 1.5      # how far down from z_lid_bottom the thicker rim wall extends
    # V0.2 fix, 2026-11-17: the lid-port-insert's own outer wall around the window glass seat pocket used
    # to be (0.8/2 - lid_port_clearance - 0.1 seat-overcut) = 0.3 mm for the extended-window 50x config --
    # a print-wall-thickness failure. lid_port_insert_wall_margin replaces that bare "0.8" constant (was
    # inlined in enclosure.py); raised to leave a full 1.0 mm margin. Grows only the port/insert's OUTER
    # size (already dynamically enlarged for a big window, per the pre-existing max() against the
    # documented lid_port baseline) -- the window aperture and glass-seat dimensions, i.e. the optical
    # geometry itself, are unchanged.
    lid_port_insert_wall_margin: float = 2.2
    # ---- supports / fittings (simplified, provisional) ----
    post_x: float = 52.0
    post_size: tuple = (4.0, 6.0)
    bracket_length: float = 45.0                # beyond each base end
    fitting_block: tuple = (16.0, 12.0, 10.0)
    fitting_x_inner: float = 86.0
    tee_block: tuple = (10.0, 10.0, 10.0)
    tube_od: float = 1.5875                     # 1/16 in reference tubing
    tube_stub: float = 18.0
    warm_block: tuple = (30.0, 12.0, 8.0)
    # ---- objective: Olympus LCPLN50XIR (user-supplied from Evident/Edmund listings) ----
    obj_wd_min: float = o.OBJ_WD_CONSERVATIVE_MM   # DECISION: 3.76 mm conservative clearance reference; exact WD to verify (version, collar, wavelength, sample)
    obj_barrel_d: float = o.OBJ_BARREL_D_MAX_MM
    obj_margin: float = 1.0                     # UNKNOWN safe margin; placeholder
    obj_na: float = o.OBJ_NA
    objective: str = "50x"                      # "50x" (LCPLN50XIR, drawing) | "10x" (MPlanN, PLACEHOLDER envelope); use Params.for_objective()
    # ---- real-time imaging envelopes (simplified; camera, relay optics, illumination hardware UNKNOWN) ----
    imaging_config: str = "objective"           # "none" | "objective" (stepped 50x envelope) | "full" (+ oblique wide-field camera and LED; needs a huge lid opening)
    oblique_deg: float = 72.0                   # wide-field camera axis from vertical (+Y); the real nose (25 mm front) needs >= ~70 deg
    camera_aperture_r: float = 10.0             # lens clear-aperture radius at its working distance [mm] (cone apex at the focus)
    camera_wd_mm: float = 60.0                  # macro-lens working distance (placeholder)
    camera_lens: tuple = (30.0, 50.0)           # lens barrel diameter, length [mm] (placeholder)
    camera_body: tuple = (40.0, 40.0, 60.0)     # camera body envelope (placeholder)
    led_deg: float = 72.0                       # oblique LED bar from -Y (same clearance constraint)
    led_dist_mm: float = 45.0
    led_size: tuple = (40.0, 6.0, 6.0)
    led_aperture_r: float = 3.0                 # LED beam radius at the LED distance (cone apex at the focus)

    # ---------------- derived ----------------
    def __post_init__(self):
        if self.objective not in o.OBJECTIVE_PROFILES:
            raise ValueError("objective must be '50x' or '10x'")
        if self.imaging_config not in ("none", "objective", "full"):
            raise ValueError("imaging_config must be 'none', 'objective' or 'full'")
        if self.thermal_topology not in ("T1", "T2"):
            raise ValueError("thermal_topology must be 'T1' or 'T2'")
        if not 0 <= self.isolation_n <= 8:
            raise ValueError("isolation_n must be 0..8")
        if self.fastener_material not in ("stainless", "titanium", "peek", "nylon", "none"):
            raise ValueError("unknown fastener_material")
        if self.od_scenario not in ("A", "B"):
            raise ValueError("od_scenario must be 'A' or 'B'")
        if self.tec_module not in ("CP50141x3", "HP127_single"):
            raise ValueError("tec_module must be 'CP50141x3' or 'HP127_single'")
        if self.capillary_seating not in ("floor", "legacy"):
            raise ValueError("capillary_seating must be 'floor' or 'legacy'")
        if self.capillary_id <= 0 or self.capillary_id >= self.silica_od:
            raise ValueError("capillary_id must be >0 and < silica_od")
        if self.rail_length < self.window_length + 2.0:
            raise ValueError("rail too short for the optical window")
        if self.path_a_interposer_thickness > 0:
            if self.thermal_topology != "T1":
                raise ValueError("path_a_interposer_thickness > 0 requires thermal_topology='T1' -- mixing the "
                                  "rigid bolted spreader with T2's spring-loaded floating cold plate would "
                                  "overconstrain the assembly (the submitted concept's own README states this)")
            if self.tec_module != "HP127_single":
                raise ValueError("path_a_interposer_thickness > 0 requires tec_module='HP127_single' -- the "
                                  "interposer spreads the narrow rail to this single 40x40 mm module's hot "
                                  "face, not the CP50141x3 three-module row")
            if self.path_a_interposer_width < self.rail_width:
                raise ValueError("path_a_interposer_width must be >= rail_width (the spreader must be at least "
                                  "as wide as the rail it spreads)")
            # Item 3 fix (see interposer_enclosure_clearance's comment above for the full trade-study
            # reasoning): grow base[1] (and so the whole enclosure built from it) only enough to give the
            # interposer's lateral insulation stack a real, nonzero clearance -- never less than what the
            # non-interposer default already provides (max(...) below), and never applied when the
            # interposer is off (this whole branch is gated on path_a_interposer_thickness > 0).
            required_ey = self.stack_y_envelope + 2 * self.insulation_thickness + 2 * self.interposer_enclosure_clearance
            required_base_y = required_ey + 2 * self.enclosure_inset + 2 * self.enclosure_wall
            if required_base_y > self.base[1]:
                object.__setattr__(self, "base", (self.base[0], required_base_y, self.base[2]))

    @property
    def tec_size(self):
        """Overall bounding footprint (x, y, z) of the selected TEC arrangement -- kept as a derived
        property (not a stored field) so existing consumers that read p.tec_size[0..2] as "the TEC row's
        overall footprint" (enclosure_thermal.py, illumination.py, eng_matrix.py) do not need to change
        when the module selection changes. CP50141x3: x-span covers all 3 module centres + one module
        width each end (-> 46.2 mm, matching the documented span); y/z = one module's width/thickness
        (all 3 sit at the same y, z). HP127_single: the single module's own footprint."""
        if self.tec_module == "HP127_single":
            return self.tec_single_size
        ux, uy, uz = self.tec_unit
        span_x = (max(self.tec_centers_x) - min(self.tec_centers_x)) + ux
        return (span_x, uy, uz)

    @property
    def tec_fitted_centers_x(self):
        """CP50141x3 module centres that actually fit within the available stack length (p.stack_x), i.e. the
        same set cooling_block.build() draws. Empty for HP127_single (that path is drawn as one envelope, not
        per-module -- see tec_size). A short rail/cooled_length can drop the outer modules (or all of them);
        this property is the single source of truth for "which modules are really there" so the drawing code
        and the lead-clearance check (tec_lead_x) can never disagree about it."""
        if self.tec_module != "CP50141x3":
            return []
        ux = self.tec_unit[0]
        half_stack = self.stack_x / 2
        return [x for x in self.tec_centers_x if -half_stack <= x - ux / 2 and x + ux / 2 <= half_stack]

    @property
    def tec_lead_x(self):
        """(x, x) positions of the two external TEC power-lead feedthroughs. Found 2026-11-16: the previous
        fixed constant (18.0, 22.0) sat squarely inside the CP50141x3 row's module 3 footprint (x 8.1-23.1 mm)
        once that row was drawn as discrete modules -- a port-coordination defect, not a literal solid clash
        (the leads route at a different z, below the TEC hot face), but still wrong: a lead meant to exit
        beside the TEC was instead routed underneath one. Derived to sit just outside whichever TEC footprint
        is actually drawn, within the rail margin, with >=1.5 mm clearance on both sides:
          - CP50141x3: just past the outer edge of whichever modules actually fit (tec_fitted_centers_x),
            not the nominal full-row span -- so a short rail that only fits the centre module still gets a
            correctly-cleared lead position instead of an over-conservative one
          - HP127_single (comparison envelope, not integrated): past that envelope's edge instead

        Raises ValueError, rather than silently returning a position that violates clearance, when:
          - CP50141x3 and NO module fits within stack_x at all (this tec_module choice is infeasible for the
            given cooled_length/rail_length -- not just the lead, the cooling itself would not be drawn)
          - the clearing position does not fit within the rail half-length (minus 1 mm end clearance) for
            whichever footprint IS drawn

        Found 2026-11-16 (second pass): the first version of this property silently clamped x0 with min(...),
        which could place the lead back inside the module footprint on a short rail instead of failing loudly.
        A design-infeasibility should stop the build, not produce geometry that quietly violates its own
        clearance rule.

        If the lead count itself needs to change (e.g. CP50141x3 modules wired in series externally still need
        inter-module jumpers, or in parallel need up to 6 external leads), that is a separate, still-open
        electrical-design item (docs/tec_integration_decision.md section 3 item 4: controller compatibility),
        NOT resolved here -- this property only fixes WHERE the drawn 2-lead envelope exits, not how many
        real leads exist."""
        if self.tec_module == "CP50141x3":
            fitted = self.tec_fitted_centers_x
            if not fitted:
                raise ValueError(
                    f"tec_module='CP50141x3' is geometrically infeasible for cooled_length={self.cooled_length:.1f} mm "
                    f"(stack_x={self.stack_x:.1f} mm): no 15 mm module fits within the available stack length, so "
                    "there would be no TEC cooling at all, not just a lead-routing problem. Increase cooled_length, "
                    "or use tec_module='HP127_single'."
                )
            edge = max(abs(x) + self.tec_unit[0] / 2 for x in fitted)
        else:
            edge = self.tec_size[0] / 2
        x0 = edge + 1.5
        x1 = x0 + 3.0
        limit = self.rail_length / 2 - 1.0   # clearance to the physical rail end
        if x1 > limit:
            raise ValueError(
                f"TEC lead feedthrough needs x in [{x0:.1f}, {x1:.1f}] mm to clear the {self.tec_module} footprint "
                f"(edge {edge:.1f} mm), but the rail half-length minus end clearance is only {limit:.1f} mm "
                f"(rail_length={self.rail_length:.1f} mm). This rail/TEC combination is not geometrically feasible "
                "as specified -- lengthen the rail (cooled_length), or pick a different tec_module."
            )
        return (x0, x1)

    @property
    def tec_module_positions(self):
        """(x, y) centre of each physical TEC module, y always 0 (modules sit on the rail centreline).
        Empty list for HP127_single (drawn as one envelope in cooling_block.py, not per-module)."""
        if self.tec_module == "HP127_single":
            return []
        return [(x, 0.0) for x in self.tec_centers_x]

    @property
    def stack_y_envelope(self):
        """Widest Y-footprint of any single layer in the cold-to-hot stack (TEC row, heat-rejection block,
        or -- when enabled -- the Path A interposer spreader, which at its proposed 50 mm width is wider
        than either). Single source of truth for both insulation_outer (below) and cooling_block.py's
        drawn heat_block width, so the two can never disagree about how wide the stack actually is."""
        w = max(self.tec_size[1], self.heat_block[1])
        if self.path_a_interposer_thickness > 0:
            w = max(w, self.path_a_interposer_width)
        return w

    @property
    def insulation_outer(self):
        """(x, y) footprint of the lateral insulation: fixed length along X, widest stack layer (see
        stack_y_envelope) + 2 x thickness across Y. Uses max(...) rather than tec_size[1] alone because
        the insulation must wrap the whole cold-to-hot stack, and the layer widths can differ (e.g. the
        CP50141x3 row is 15 mm wide, narrower than the 30 mm heat_block it sits under; the Path A spreader,
        when enabled, is wider than both)."""
        return (self.insulation_length, self.stack_y_envelope + 2 * self.insulation_thickness)

    @property
    def stack_x(self):
        """Length of the TEC / hot-side plate along X. T2: never longer than the rail (the cartridge carriers sit beyond the rail ends)."""
        return min(self.heat_block[0], self.rail_length) if self.thermal_topology == "T2" else self.heat_block[0]

    @property
    def support_gap(self):
        return self.isolation_size[2] if self.isolation_n > 0 else self.insulation_plate_t

    @property
    def isolation_positions(self):
        """(x, y) [mm] of the spacer centres: corners of the heat-block footprint, then mid-sides (up to 8)."""
        hx, hy = self.stack_x / 2, self.heat_block[1] / 2
        cx, cy = hx - self.isolation_inset, hy - self.isolation_inset
        pat = [(-1, -1), (1, -1), (1, 1), (-1, 1), (0, -1), (0, 1), (-1, 0), (1, 0)]
        return [(sx * cx, sy * cy) for sx, sy in pat[: self.isolation_n]]

    @property
    def silica_od(self):
        return self.datasheet_od - 2 * self.coating if self.od_scenario == "A" else self.datasheet_od

    @property
    def silica_wall(self):
        """Radial silica wall (derived): (silica OD - ID)/2 = 0.1165 mm in the active scenario."""
        return (self.silica_od - self.capillary_id) / 2

    @property
    def finished_od(self):
        return self.datasheet_od if self.od_scenario == "A" else self.datasheet_od + 2 * self.coating

    @property
    def finished_od_max(self):
        return self.finished_od + self.od_tol

    @property
    def r_max(self):
        return self.finished_od_max / 2

    @property
    def rail_length(self):
        return self.cooled_length + self.rail_margin

    @property
    def groove_width(self):
        return self.finished_od_max + 2 * self.groove_clearance

    @property
    def z_groove_bottom_legacy(self):
        return -(self.r_max + self.groove_clearance)

    @property
    def z_rail_top_legacy(self):
        """Rail top of the visual-review geometry; kept fixed so that every level above and below the rail is unchanged by the seating option."""
        return self.z_groove_bottom_legacy + self.groove_depth_fraction * self.finished_od_max

    @property
    def groove_depth(self):
        return self.z_rail_top - self.z_groove_bottom

    @property
    def groove_floor_gap(self):
        """Nominal-capillary bottom to groove floor [mm]: 0 (seated) or 0.055 (legacy)."""
        return -self.finished_od / 2 - self.z_groove_bottom

    # z-levels (mm); centreline z = 0
    @property
    def z_groove_bottom(self):
        return -(self.finished_od / 2) if self.capillary_seating == "floor" else self.z_groove_bottom_legacy

    @property
    def z_rail_top(self):
        return self.z_rail_top_legacy

    @property
    def z_rail_bottom(self):
        return self.z_rail_top - self.rail_thickness

    @property
    def z_spreader_bottom(self):
        """Bottom of the optional Path A interposer spreader layer (z_rail_bottom when the feature is off,
        i.e. path_a_interposer_thickness == 0 -- this property then equals z_rail_bottom exactly, so nothing
        downstream changes unless the feature is explicitly enabled)."""
        return self.z_rail_bottom - self.path_a_interposer_thickness

    @property
    def z_tec_bottom(self):
        return self.z_spreader_bottom - self.tec_size[2]

    @property
    def z_heat_bottom(self):
        return self.z_tec_bottom - self.heat_block[2]

    @property
    def z_ins_bottom(self):
        return self.z_heat_bottom - self.support_gap

    @property
    def z_base_top(self):
        return self.z_ins_bottom

    @property
    def z_base_bottom(self):
        return self.z_base_top - self.base[2]

    @property
    def z_cover_bottom(self):
        return self.r_max + self.cover_gap

    @property
    def z_cover_top(self):
        return self.z_cover_bottom + self.cover_thickness

    @property
    def z_frame_top(self):
        return self.z_rail_top + self.frame_thickness

    @property
    def z_lid_bottom(self):
        return self.z_frame_top + self.enclosure_lid_gap

    @property
    def z_lid_top(self):
        return self.z_lid_bottom + self.enclosure_lid_thickness

    @property
    def z_front_lens(self):
        """Conservative front-lens plane: cover top + minimum published WD."""
        return self.z_cover_top + self.obj_wd_min

    @property
    def z_front_lens_alt(self):
        """Alternative front-plane height: WD + the glass above the focus the collar would be set for (cover + enclosure window).
        Higher than the conservative cover-top placement; both are unvalidated (an air gap sits between the two glasses)."""
        return o.front_plane_alt_mm(self.obj_wd_min, self.total_glass_in_path)

    @property
    def frame_opening_width(self):
        """Retaining-frame opening across the capillary: the cover/window width, widened if the oblique camera or LED bundles need it."""
        w = self.window_width
        if self.imaging_config == "full":
            for deg, ap, dist in ((self.oblique_deg, self.camera_aperture_r, self.camera_wd_mm), (self.led_deg, self.led_aperture_r, self.led_dist_mm)):
                w = max(w, 2 * self.oblique_half_width(self.z_frame_top, deg, ap, dist) + 1.0)
        return w

    @property
    def cover_retention(self):
        """Frame material above the cover top (holds the cover down). Minimum acceptable value is an UNKNOWN placeholder (0.5 mm)."""
        return self.z_frame_top - self.z_cover_top

    @property
    def cone_tan(self):
        return math.tan(math.asin(self.obj_na))

    def cone_radius_at_z(self, z):
        """Conservative air-cone radius at height z above the focus (capillary centreline)."""
        return z * self.cone_tan

    @property
    def scan_limit_frame(self):
        """Longest vignetting-free scan length through the retaining-frame opening (NA 0.65, top of frame)."""
        return self.window_length - 2 * self.cone_radius_at_z(self.z_frame_top)

    @property
    def window_length_for_visible(self):
        """Frame opening length needed for the full visible_length to be vignetting-free."""
        return self.visible_length + 2 * self.cone_radius_at_z(self.z_frame_top)

    @property
    def lid_opening_length(self):
        return self.visible_length + 2 * self.cone_radius_at_z(self.z_lid_top) + 1.0

    @property
    def lid_opening_width(self):
        w = max(self.window_width, 2 * self.cone_radius_at_z(self.z_lid_top) + 2.0)
        if self.imaging_config == "full":     # oblique camera and LED bundles must pass the lid opening
            for deg, ap, dist in ((self.oblique_deg, self.camera_aperture_r, self.camera_wd_mm), (self.led_deg, self.led_aperture_r, self.led_dist_mm)):
                w = max(w, 2 * self.oblique_half_width(self.z_lid_top, deg, ap, dist) + 1.0)
        return w

    @staticmethod
    def oblique_half_width(z, deg, aperture_r, dist):
        """Half-width across the capillary (y) of a converging oblique cone (apex at the focus, radius aperture_r at `dist` along its axis)
        where it crosses the horizontal plane at height z: centre offset z tan(theta) + ellipse semi-axis (z/cos)(ap/dist)/cos."""
        a = math.atan(aperture_r / dist)
        t = math.radians(deg)
        if t + a >= math.pi / 2:
            return float("inf")                      # outer edge of the cone is horizontal or below: no finite opening works
        return z * math.tan(t + a)                   # outer (far) edge of the converging cone at height z; exact, not small-angle

    @property
    def total_glass_in_path(self):
        return self.cover_thickness + self.enclosure_window_glass

    @classmethod
    def for_objective(cls, name: str, **kw) -> "Params":
        """Parameter set for an objective: '50x' = conservative WD 3.76 mm, NA 0.65; '10x' = published MPlanN WD 10.6 mm, NA 0.25."""
        if name == "50x":
            base = dict(objective="50x", obj_wd_min=o.OBJ_WD_CONSERVATIVE_MM, obj_na=o.OBJ_NA)
        elif name == "10x":
            base = dict(objective="10x", obj_wd_min=o.OBJ10_WD_MM, obj_na=o.OBJ10_NA)
        else:
            raise ValueError("objective must be '50x' or '10x'")
        base.update(kw)
        return cls(**base)

    @property
    def cart_block_bottom(self):
        return self.z_base_top + self.cart_block_clear

    @property
    def cart_ball_r(self):
        return self.cart_adjuster_d / 2

    @property
    def cart_adjusters(self):
        """Kinematic (Maxwell) support: [(x, y, kind, z_ball_centre)]. inlet cone (3 constraints), outlet vee (2), outlet flat (1).
        90 deg cone/vee seats: the ball centre sits sqrt(2) r above the seat apex; 0.02 mm is left open so the model has no false interference."""
        xi = -(self.rail_length / 2 + self.cart_block[0] / 2)
        xo = self.rail_length / 2 + self.cart_block[0] / 2
        r, d = self.cart_ball_r, self.cart_seat_depth
        zs = self.z_base_top - d + math.sqrt(2) * r + 0.02
        return [(xi, 0.0, "cone", zs), (xo, self.cart_adjuster_y, "vee", zs), (xo, -self.cart_adjuster_y, "flat", self.z_base_top + r + 0.02)]

    @property
    def objective_profile(self):
        return o.OBJECTIVE_PROFILES[self.objective]

    def replace(self, **kw) -> "Params":
        return dataclasses.replace(self, **kw)

    def as_table(self):
        rows = [(f.name, getattr(self, f.name)) for f in dataclasses.fields(self)]
        rows += [(n, getattr(self, n)) for n in ("silica_od", "finished_od", "finished_od_max", "rail_length", "groove_width",
                                                 "groove_depth", "z_rail_top", "z_cover_top", "z_frame_top", "z_lid_top",
                                                 "z_front_lens", "z_base_top", "z_base_bottom", "total_glass_in_path", "scan_limit_frame",
                                                 "window_length_for_visible", "lid_opening_length", "lid_opening_width")]
        return rows


PROVISIONAL = ["groove_width/depth (OD confirmed 363 +/-10 um; profile not designed)", "fitting/bore sizes", "cover_gap (best case 0)", "obj_margin (unknown)",
               "TEC module CP50141x3 PROVISIONALLY selected (docs/tec_integration_decision.md); preload/clamp-bridge mechanism, "
               "controller compatibility and transmitted-illumination-through-the-gaps are NOT designed/demonstrated",
               "heat-rejection envelope (hot-side plate design not finalized for either TEC path)",
               "all supports, brackets, posts, T-junction",
               "enclosure seals (omitted)", "wiring (omitted)"]
