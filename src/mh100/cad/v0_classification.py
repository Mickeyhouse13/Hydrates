"""Part A item 1-2: per-part printability / engineering-function audit and classification for the MH-100
V0 3D-print prototype, against the exact taxonomy requested:

    PRINTABLE_MOCKUP      -- print now, fit-check / geometry-visualization only, no claimed function
    PRINTABLE_POTENTIAL   -- print now; MIGHT carry forward into a later functional stage once validated
                             (never a fluid-pressure or TEC-compression part -- see BLOCKED)
    PURCHASE              -- a commercial component; do not fabricate at all (glass, wire, real sensors,
                             real TEC, real capillary/dummy rod, cut-to-size foam/gasket stock, ...)
    MACHINE               -- needs precision or thermal performance a printer cannot give; final version is
                             a machined part (aluminium/copper/PEEK), even though a printed V0 mockup of the
                             same envelope is usually still useful for fit-check (see v0_mockup_ok below)
    BLOCKED               -- sits on an unverified structural or pressure interface (schedule.py PLACEHOLDER
                             status on the fluid-pressure boundary, the undesigned TEC clamp-bridge load path,
                             or a seal with no real design) -- NEVER 3D-printed as, or substituted for, the
                             functional part. A clearance-only, explicitly non-functional mockup MAY still be
                             printed purely to check position/routing (v0_mockup_ok=True), but the manifest
                             and every drawing must say so is not pressure- or load-rated.

Every row also carries why (one line) and final_stage (what the eventual functional/qualified part actually
is, for Part D/F's benefit) so this table is also the authoritative source for the V0 bill of materials and
the printability report (Part G items 3-4).
"""
from __future__ import annotations

PRINTABLE_MOCKUP, PRINTABLE_POTENTIAL, PURCHASE, MACHINE, BLOCKED = (
    "PRINTABLE - mechanical mockup", "PRINTABLE - potentially usable (pending validation)", "PURCHASE", "MACHINE", "BLOCKED",
)

# part_name -> (class, why, final_stage, v0_mockup_ok, material_candidate)
# material_candidate is the suggested V0 print resin/filament for anything with a PRINTABLE class, or the
# purchased/machined material for everything else (echoes schedule.py's material field where that's final).
TABLE = {
    # ---- structural base / brackets / enclosure shell -------------------------------------------------
    "base": (PRINTABLE_MOCKUP, "large flat stage-interface plate; no load path through it is qualified yet",
             "machined aluminium (stage-interface tolerance + stiffness)", True, "PETG/ASA (stiff, low warp)"),
    "end_bracket_inlet": (PRINTABLE_MOCKUP, "carries fitting blocks beyond the base ends; no fluid pressure reacted in V0",
                           "machined aluminium", True, "PETG/ASA"),
    "end_bracket_outlet": (PRINTABLE_MOCKUP, "as end_bracket_inlet", "machined aluminium", True, "PETG/ASA"),
    "enclosure_shell": (PRINTABLE_POTENTIAL, "dry-N2 housing only (Part F keeps it a non-pressure-vessel); a validated print could persist into V1",
                         "same print, IF V1 dryness/seal testing (Part D) passes; otherwise re-evaluate", True, "ASA or PC (UV/warp resistance)"),
    "enclosure_lid": (PRINTABLE_POTENTIAL, "removable lid, dry-N2 boundary only, same reasoning as enclosure_shell",
                       "same print, pending V1 seal validation", True, "ASA or PC"),
    "lid_port_insert_10x": (PRINTABLE_POTENTIAL, "swappable objective-port insert, no pressure function",
                             "same print, pending port-seal validation", True, "PETG/ASA"),
    "lid_port_insert_50x": (PRINTABLE_POTENTIAL, "as lid_port_insert_10x -- the 50x objective is itself provisional (1.06 mm front-lens margin, not validated)",
                             "same print, pending port-seal validation AND the 50x objective-margin validation this config has not yet passed", True, "PETG/ASA"),
    "retaining_frame": (PRINTABLE_MOCKUP, "holds the cover glass; frame itself is NOT load-bearing against TEC preload (Figure 9 finding)",
                         "machined aluminium", True, "PETG/ASA"),
    "insulation_lateral": (PURCHASE, "closed-cell AF insulation sheet, cut to size; a solid print is not thermally equivalent to the intended foam",
                            "cut-to-size closed-cell AF sheet stock (grade/k pending verification)", True, "N/A (printed envelope only, no insulating value)"),

    # ---- optical path: real glass only ------------------------------------------------------------------
    "optical_cover": (PURCHASE, "optical glass window pressed over the capillary; cannot be 3D printed to optical flatness",
                       "purchased optical-glass window (or acrylic surrogate for V0 visual-only fit check)", False, "N/A"),
    "enclosure_window": (PURCHASE, "second glass in the optical path", "purchased optical-glass window", False, "N/A"),

    # ---- the capillary itself: never a printed fluid bore (explicit instruction) -----------------------
    "capillary_silica": (PURCHASE, "100 um ID fused-silica bore -- orders of magnitude below any printer's resolution; printing it is unsafe and meaningless",
                          "purchased fused-silica capillary (functional) or a solid dummy rod of the same OD (V0 fit-check)", False, "N/A"),
    "capillary_coating": (PURCHASE, "vendor-applied fluoropolymer coating on the capillary stock, inseparable from capillary_silica above",
                           "comes with the purchased capillary", False, "N/A"),

    # ---- fluid-pressure boundary: BLOCKED, never printed as functional --------------------------------
    "fitting_inlet": (BLOCKED, "capillary-to-line pressure interface; ferrule/seal design undetermined (schedule.py)",
                       "purchased/qualified fitting once the ferrule/seal design exists", True, "N/A (envelope print only, non-functional)"),
    "fitting_outlet": (BLOCKED, "as fitting_inlet", "purchased/qualified fitting", True, "N/A (envelope print only)"),
    "tee_junction": (BLOCKED, "CH4/water mixing point sits on the pressure boundary; internal geometry and seal undesigned",
                      "purchased/qualified fitting once a real design exists", True, "N/A (envelope print only)"),
    "pressure_tap": (BLOCKED, "downstream pressure-sensing tap on the pressure boundary; differential-pressure provision not modelled",
                      "purchased/qualified fitting", True, "N/A (envelope print only)"),
    "cots_connection_transition": (PURCHASE, "illustrative commercial off-the-shelf tubing/fitting transition (P-712 -> capillary); COTS placeholder, visualization only, never fabricated here",
                      "purchased commercial fitting/tubing once selected; not procurement-ready or pressure-qualified until verified", False, "commercial tubing/fitting (COTS)"),

    # ---- TEC preload / clamp-bridge load path: BLOCKED, explicit instruction #10 ----------------------
    "cold_plate_spring_1": (BLOCKED, "sized wrong for the 675 N/3-module preload and the clamp-bridge load path is undesigned (Figure 9); a printed spring has no real spring rate anyway",
                             "engineered preload hardware (disc springs + rigid clamp bridge), once designed", False, "N/A -- do not print as a functional spring"),
    "cold_plate_spring_2": (BLOCKED, "as cold_plate_spring_1", "engineered preload hardware", False, "N/A"),
    "cold_plate_spring_3": (BLOCKED, "as cold_plate_spring_1", "engineered preload hardware", False, "N/A"),
    "cold_plate_spring_4": (BLOCKED, "as cold_plate_spring_1", "engineered preload hardware", False, "N/A"),

    # ---- seals: BLOCKED (pressure/dry-gas seal with no real design) -----------------------------------
    "lid_gasket": (BLOCKED, "lid-to-shell seal; material, compression and leak rate not designed",
                   "purchased/qualified gasket once a design exists", True, "N/A (envelope print only, not sealed)"),
    "notch_seal_lower_inlet": (BLOCKED, "capillary shell-penetration seal; pressure seal explicitly NOT modelled (schedule.py)",
                                "purchased/qualified seal once designed", True, "N/A (envelope print only)"),
    "notch_seal_upper_inlet": (BLOCKED, "as notch_seal_lower_inlet", "purchased/qualified seal", True, "N/A"),
    "notch_seal_lower_outlet": (BLOCKED, "as notch_seal_lower_inlet", "purchased/qualified seal", True, "N/A"),
    "notch_seal_upper_outlet": (BLOCKED, "as notch_seal_lower_inlet", "purchased/qualified seal", True, "N/A"),

    # ---- TEC modules: explicit dummy-mock requirement (item 8) ----------------------------------------
    "tec_module_1": (PRINTABLE_MOCKUP, "dummy mechanical mock per Part A item 8 -- V0 has NO real TEC function or compression load",
                      "real CP50141 (or selected) TEC module once selected/qualified", True, "PETG/rigid resin (dimension-stable)"),
    "tec_module_2": (PRINTABLE_MOCKUP, "as tec_module_1", "real TEC module", True, "PETG/rigid resin"),
    "tec_module_3": (PRINTABLE_MOCKUP, "as tec_module_1", "real TEC module", True, "PETG/rigid resin"),
    "tec_envelope_HP127_single": (PRINTABLE_MOCKUP,
                                   "dummy mechanical mock of the real Tark Thermal Solutions CP14-127-06-L1-W4.5 module (MFG P/N "
                                   "56760-505, SOURCED from the manufacturer datasheet; CORRECTED 2026-11-17 -- this is V1's "
                                   "Path A TEC, replacing the previously-assumed TE Technology HP-127-1.4-1.5-74) -- V0 has NO real "
                                   "TEC function or compression load, same as tec_module_1-3; buildable at the SAME default "
                                   "cooled_length (50mm) as the array configs, unlike the previously-assumed footprint which needed "
                                   "a lengthened rail (that workaround has been removed; see v0_print.py module docstring)",
                                   "real Tark CP14-127-06-L1-W4.5 once the interposer (Part D Sec.2) is designed -- this mockup does "
                                   "NOT validate that interposer, only the module's own 40x40mm footprint; the interposer still needs "
                                   "to go from the narrow 12mm rail to this module's full 40mm-wide cold face", True, "PETG/rigid resin"),

    # ---- cold rail / cold plate: precision/thermal, MACHINE final, printable V0 mockup -----------------
    "cold_rail": (MACHINE, "dry-contact groove floor finish and flatness matter to the thermal contact -- a print cannot deliver that",
                   "machined copper", True, "PETG/ASA (dummy only; NEVER used for thermal-contact validation)"),
    "liquid_cold_plate": (MACHINE, "no flow channels/ports exist yet; even once designed, channel sealing needs machining",
                           "machined aluminium with brazed/sealed channels", True, "PETG/ASA (dummy only, no coolant)"),
    "warm_downstream_block": (MACHINE, "temperature-controlled block; heating/control undesigned, no real thermal function in V0",
                               "machined aluminium with heater cartridge", True, "PETG/ASA"),
    "external_coolant_manifold": (MACHINE, "quick-connect/manifold envelope only; pump/chiller not selected",
                                   "machined aluminium or purchased manifold block", True, "PETG/ASA"),

    # ---- PEEK carriers / adjusters / posts: precision kinematic, MACHINE final ------------------------
    "cartridge_end_inlet": (MACHINE, "carries the rail independently of the TEC (T2); clamp fasteners/load path undesigned",
                             "machined PEEK", True, "PETG/nylon (stand-in for PEEK's stiffness-at-temperature)"),
    "cartridge_end_outlet": (MACHINE, "as cartridge_end_inlet", "machined PEEK", True, "PETG/nylon"),
    "cartridge_adjuster_1": (MACHINE, "ball-end kinematic seat; thread/lock/range undesigned -- printed threads/balls are not precision parts",
                              "machined PEEK screw + ceramic ball", True, "resin (fine detail for fit-check only)"),
    "cartridge_adjuster_2": (MACHINE, "as cartridge_adjuster_1", "machined PEEK + ceramic ball", True, "resin"),
    "cartridge_adjuster_3": (MACHINE, "as cartridge_adjuster_1", "machined PEEK + ceramic ball", True, "resin"),
    "capillary_post_inlet": (MACHINE, "free-span catch support; behaviour beyond self-weight unanalysed",
                              "machined PEEK", True, "PETG/nylon"),
    "capillary_post_outlet": (MACHINE, "as capillary_post_inlet", "machined PEEK", True, "PETG/nylon"),

    # ---- sensors, cables, leads: real hardware, PURCHASE -----------------------------------------------
    "pt100_inlet": (PURCHASE, "RTD element; cannot be fabricated", "purchased PT100 (or printed standoff dummy for envelope-only fit check)", True, "N/A"),
    "pt100_mid": (PURCHASE, "as pt100_inlet", "purchased PT100", True, "N/A"),
    "pt100_outlet": (PURCHASE, "as pt100_inlet", "purchased PT100", True, "N/A"),
    "pt100_cable_inlet": (PURCHASE, "4-wire PT100 lead; gauge/connector undecided", "purchased manganin-recommended 4-wire cable", False, "N/A"),
    "pt100_cable_mid": (PURCHASE, "as pt100_cable_inlet", "purchased cable", False, "N/A"),
    "pt100_cable_outlet": (PURCHASE, "as pt100_cable_inlet", "purchased cable", False, "N/A"),
    "pt100_terminal_block": (PRINTABLE_MOCKUP, "external terminal block envelope; connector not selected",
                              "purchased terminal block/connector", True, "PETG/ASA (position/envelope check only)"),
    "pressure_transducer_upstream": (PURCHASE, "WIKA A-10 (historical reference) or equivalent; cannot be fabricated",
                                      "purchased pressure transducer", True, "N/A"),
    "pressure_transducer_downstream": (PURCHASE, "as pressure_transducer_upstream", "purchased pressure transducer", True, "N/A"),
    "humidity_dewpoint_probe": (PURCHASE, "probe not yet selected; cannot be fabricated", "purchased dew-point/humidity probe", True, "N/A"),
    "tec_lead_1": (PURCHASE, "TEC power lead; gauge/connector undecided until the module is chosen", "purchased power cable", False, "N/A"),
    "tec_lead_2": (PURCHASE, "as tec_lead_1", "purchased power cable", False, "N/A"),
    "tec_terminal_block": (PRINTABLE_MOCKUP, "power terminal-block envelope; connector not selected",
                            "purchased terminal block/connector", True, "PETG/ASA (position/envelope check only)"),

    # ---- fluid reference stubs / routing envelopes: not real lines, PRINTABLE mockup for routing --------
    "methane_feed_stub": (PRINTABLE_MOCKUP, "reference envelope for the line to the methane pump; not the real pressure line",
                           "purchased 1/16in tubing per the real pump/regulator interface", True, "PETG/ASA (routing envelope only)"),
    "water_feed_stub": (PRINTABLE_MOCKUP, "as methane_feed_stub (water side)", "purchased tubing", True, "PETG/ASA"),
    "outlet_stub_to_bpr": (PRINTABLE_MOCKUP, "reference envelope for the line to the BPR; BPR itself outside the CAD",
                            "purchased tubing", True, "PETG/ASA"),
    "pressure_tap_stub": (PRINTABLE_MOCKUP, "reference envelope; the tap itself is BLOCKED (pressure boundary), this stub is just routing",
                           "purchased tubing", True, "PETG/ASA"),
    "coolant_line_supply": (PRINTABLE_MOCKUP, "hose/fitting/penetration-seal design undesigned; print is a routing envelope, not a real hose",
                             "purchased flexible coolant hose", True, "TPU (flexible, approximates hose bend radius) or rigid PETG envelope"),
    "coolant_line_return": (PRINTABLE_MOCKUP, "as coolant_line_supply", "purchased flexible coolant hose", True, "TPU or rigid PETG envelope"),
    "purge_inlet": (PRINTABLE_MOCKUP, "dry-N2 purge port; fitting/restrictor undesigned, low flow (0.2 sL/min) so print is a reasonable V0 stand-in",
                     "purchased barbed/push-fit fitting + restrictor", True, "PETG/ASA"),
    "purge_outlet": (PRINTABLE_MOCKUP, "as purge_inlet", "purchased fitting", True, "PETG/ASA"),

    # ---- imaging ------------------------------------------------------------------------------------
    "objective_10x_envelope": (PURCHASE, "this IS the real HORIBA-compatible 10x MPlanN objective (existing instrument), not fabricated",
                                "the real objective (already owned); print a stand-in cylinder ONLY for a bench mock-up away from the microscope", True, "N/A (printed stand-in optional, envelope-only)"),
    "objective_50x_envelope": (PURCHASE, "the real 50x objective, itself provisional/not validated (1.06 mm front-lens margin) -- not fabricated here either way",
                                "the real 50x objective IF the owner proceeds with it; print a stand-in cylinder ONLY for a bench mock-up away from the microscope", True, "N/A (printed stand-in optional, envelope-only)"),

    # ---- Path A monolithic T-spreader interposer: PROVISIONAL, geometry-only (owner-submitted concept,
    # 2026-11-17; docs/path_a_interposer_review.md). Only present when path_a_interposer_thickness > 0. ---
    "cold_spreader": (MACHINE,
                       "PROVISIONAL interposer between the rail and the HP127_single TEC; spreads the 12 mm rail "
                       "to the TEC's full 40 mm hot face. NOT thermally/structurally validated: no FEA, no "
                       "clamp-bridge/preload design, 0.5 mm edge ligament beyond its candidate M2 washers, and it "
                       "consumes the full lateral-insulation margin inside the 62 mm internal enclosure width with "
                       "none left over (docs/path_a_interposer_review.md Sec.4) -- print a mockup for fit-check "
                       "only, never as a thermal-contact surface",
                       "machined copper, IF this interposer concept is pursued further (FEA, thermal-contact "
                       "verification, fastener spec and an enclosure-margin fix are all still open)",
                       True, "PETG/ASA (dummy only; NEVER used for thermal-contact validation)"),

    # ---- T1 ("Path A") topology-only parts: rail on TEC on hot block on spacers (no PEEK cartridge) ----
    "heat_rejection_block": (MACHINE, "T1 placeholder hot-side block; heat-leaves-through-copper-strap path, not yet a real thermal design",
                              "machined aluminium", True, "PETG/ASA"),
    "isolation_spacer_1": (MACHINE, "PEEK isolation spacer; k and grade still to verify (thermal_phase4c.md), no real thermal-isolation claim from a print",
                            "machined PEEK (k ~0.29 W/m.K baseline)", True, "PETG/nylon"),
    "isolation_spacer_2": (MACHINE, "as isolation_spacer_1", "machined PEEK", True, "PETG/nylon"),
    "isolation_spacer_3": (MACHINE, "as isolation_spacer_1", "machined PEEK", True, "PETG/nylon"),
    "isolation_spacer_4": (MACHINE, "as isolation_spacer_1", "machined PEEK", True, "PETG/nylon"),
    "isolation_fastener_1": (PURCHASE, "modelled as a simplified stainless screw (a parallel thermal bridge across the spacer); real fasteners are bought, not fabricated",
                              "purchased stainless screw", True, "N/A (printed placeholder for position check only)"),
    "isolation_fastener_2": (PURCHASE, "as isolation_fastener_1", "purchased stainless screw", True, "N/A"),
    "isolation_fastener_3": (PURCHASE, "as isolation_fastener_1", "purchased stainless screw", True, "N/A"),
    "isolation_fastener_4": (PURCHASE, "as isolation_fastener_1", "purchased stainless screw", True, "N/A"),
    "hot_side_strap": (MACHINE, "copper strap to the external sink; contact resistance unknown and the shell penetration seal is NOT designed (not the methane pressure boundary -- the dry-N2 enclosure wall)",
                        "machined copper", True, "PETG/ASA (dummy only, no thermal performance)"),
    "external_sink_block": (MACHINE, "finned-sink envelope outside the sealed enclosure; fin area, airflow and mount undesigned",
                             "purchased finned heatsink, or machined once a fin design exists", True, "PETG/ASA (envelope only)"),
}


def classify(part_name: str):
    """(class, why, final_stage, v0_mockup_ok, material_candidate) for a part name, raising if unknown
    rather than silently defaulting -- a part missing from TABLE means this audit has not actually looked
    at it yet, which is exactly the failure mode Part A item 1 exists to prevent."""
    if part_name not in TABLE:
        raise KeyError(f"'{part_name}' has not been classified in v0_classification.TABLE -- "
                        f"add it before treating the V0 audit as complete")
    return TABLE[part_name]


def audit_coverage(part_names):
    """Returns (missing, extra): part names in `part_names` not yet in TABLE, and TABLE entries that no
    longer correspond to a live CAD part (stale classification). Used by tests to keep this file honest
    as the CAD schedule evolves."""
    names = set(part_names)
    return sorted(names - set(TABLE)), sorted(set(TABLE) - names)


# ---- STL export safety bucket (audit fix, 2026-11-17) -----------------------------------------------
# v0_print.export_v0() used to dump every part's STL into one undifferentiated folder and merge ALL of
# them -- including BLOCKED pressure fittings and TEC-preload springs that "have no real spring rate
# anyway" -- into a single combined mesh. An independent review correctly flagged that as unsafe: nothing
# in the STL filename or folder said a given mesh was a pressure fitting or a preload spring rather than
# an approved, ready-to-print part. v0_mockup_ok (above) answers a different question -- "is a non-
# functional clearance print of this part useful at all" -- and is True for most BLOCKED/PURCHASE/MACHINE
# entries precisely because those clearance mockups ARE useful; print_category below answers the export
# question instead: which combined, sliceable plate (if any) is this part's STL allowed to sit on.
PRINT_ONLY, REFERENCE_ONLY, BLOCKED_DO_NOT_PRINT = "PRINT_ONLY", "REFERENCE_ONLY", "BLOCKED_DO_NOT_PRINT"


def print_category(part_name: str) -> str:
    """Bucket a part for safe STL export, not just manifest classification:

        PRINT_ONLY            -- PRINTABLE_MOCKUP / PRINTABLE_POTENTIAL parts. The only parts that may ever
                                  land on a combined, sliceable print plate.
        REFERENCE_ONLY        -- PURCHASE / MACHINE parts (and the capillary dummy rod, which this module's
                                  own notes say to purchase, never print). Still exported as an envelope STL
                                  for fit-check, but never on a plate meant to be printed and installed.
        BLOCKED_DO_NOT_PRINT  -- BLOCKED parts: an unverified pressure or TEC-preload interface. Still
                                  exported (v0_mockup_ok clearance checks remain useful) but kept out of
                                  every combined/sliceable plate, in its own folder, under a name that says
                                  so -- the single thing this bucket exists to make impossible is someone
                                  mistaking a fitting_inlet.stl or cold_plate_spring_1.stl mesh for an
                                  approved, install-ready part.
    """
    if part_name == "capillary_dummy_rod":
        return REFERENCE_ONLY   # explicit instruction: purchase a tube/rod at this OD; never a printed fluid bore
    cls, _why, _final_stage, _mockup_ok, _material = classify(part_name)
    if cls == BLOCKED:
        return BLOCKED_DO_NOT_PRINT
    if cls in (PURCHASE, MACHINE):
        return REFERENCE_ONLY
    return PRINT_ONLY   # PRINTABLE_MOCKUP / PRINTABLE_POTENTIAL
