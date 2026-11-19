"""Component schedule: groups of CAD parts with the honest design status of each (used by the exploded view, the review PDF and the README).

Status classes (as requested): FULLY MODELED | PARAMETRIC (awaiting engineering validation) | PLACEHOLDER envelope | NOT YET MODELED.
No part of the Rev A CAD is classed 'fully modeled': every dimension is either provisional (capillary OD, groove) or a placeholder (TEC, plates, fittings, seals).
"""
from __future__ import annotations

FULL, PARAM, PLACE, NONE = "FULLY MODELED", "PARAMETRIC - awaiting validation", "PLACEHOLDER envelope", "NOT YET MODELED"

# key, display name, part names, status, function, what is missing / why this status
GROUPS = [
    ("base", "Structural base 120 x 70 x 8", ["base"], PARAM, "carries every sub-assembly; microscope-stage interface holes", "stage interface and fastener scheme not defined; 4 x M3 holes are placeholders"),
    ("brackets", "End brackets (x2)", ["end_bracket_inlet", "end_bracket_outlet"], PARAM, "L-brackets carrying the fitting blocks beyond the base ends", "fasteners and tolerances omitted"),
    ("springs", "Cold-plate preload springs (x4)", ["cold_plate_spring_1", "cold_plate_spring_2", "cold_plate_spring_3", "cold_plate_spring_4"], PLACE, "hold the TEC against the rail", "envelope only: 1 MPa module compression (225 N per 15 mm module) cannot be met by this size; rate/preload undesigned"),
    ("coldplate", "Liquid-cooled hot-side plate", ["liquid_cold_plate"], PLACE, "rejects TEC heat to the coolant loop", "no flow channels, ports or seals; resistance at 25-100 mL/min unknown"),
    ("tec", "TEC modules (x3, CP50141)", ["tec_module_1", "tec_module_2", "tec_module_3"], PLACE, "Peltier cooling of the rail",
     "PROVISIONALLY selected (docs/tec_integration_decision.md); the preload clamp-bridge load path (rev_a_interface_review.md s0), "
     "controller compatibility, and transmitted illumination through the inter-module gaps are open design items, not yet drawn/demonstrated"),
    ("rail", "Cold rail (copper, grooved)", ["cold_rail"], PARAM, "supports and cools the capillary by dry contact; carries the PT100s", "groove from the provisional OD; contact seating unmeasured"),
    ("pt100", "PT100 sensors (x3: inlet, mid, outlet)", ["pt100_inlet", "pt100_mid", "pt100_outlet"], PLACE, "rail temperature (not fluid temperature)", "sensor body is an envelope; calibration/wiring not designed"),
    ("pt100cab", "PT100 cables (x3) and terminal block", ["pt100_cable_inlet", "pt100_cable_mid", "pt100_cable_outlet", "pt100_terminal_block"], PLACE, "4-wire leads leaving through the enclosure wall", "gauge/connector/penetration seal undecided"),
    ("insulation", "Lateral insulation (6 mm closed-cell AF)", ["insulation_lateral"], PARAM, "limits ambient heat gain into the cold stack", "grade/k to be verified; open-top PT100 slots and carrier cut-outs modelled"),
    ("carriers", "PEEK end carriers (x2)", ["cartridge_end_inlet", "cartridge_end_outlet"], PARAM, "carry the rail independently of the TEC (T2)", "clamp fasteners, creep and the compression load path undesigned"),
    ("adjusters", "Ball-end adjusters (x3: cone, vee, flat)", ["cartridge_adjuster_1", "cartridge_adjuster_2", "cartridge_adjuster_3"], PARAM, "kinematic seat of the removable cartridge", "thread, lock and range undesigned; ceramic balls assumed"),
    ("posts", "Capillary support posts (x2)", ["capillary_post_inlet", "capillary_post_outlet"], PARAM, "catch supports for the capillary outside the cooled rail", "free-span behaviour unanalysed beyond self-weight"),
    ("capillary", "Fused-silica capillary (ID 100 um, silica OD 333 um)", ["capillary_silica"], PARAM, "the reactor: methane + water flow and hydrate formation", "OD provisional (363 um coated pending Molex); bend radius and pressure rating unconfirmed"),
    ("coating", "Fluoropolymer coating (15 um per side)", ["capillary_coating"], PARAM, "external coating of the capillary", "nominal thickness, tolerance unspecified; grade unknown"),
    ("cover", "Optical cover glass", ["optical_cover"], PARAM, "flat window pressed over the capillary in the cold stack", "cover gap assumed 0; collar/correction for 50x unvalidated"),
    ("frame", "Retaining frame (30 x 8 mm opening)", ["retaining_frame"], PARAM, "holds the cover; defines the 30 x 8 mm preliminary observation opening", "clip/clamping and thermal contact undesigned"),
    ("shell", "Enclosure shell", ["enclosure_shell"], PARAM, "sealed dry-N2 enclosure walls", "seals, vent and penetration seals undesigned; polymer grade not selected"),
    ("lid", "Lid frame (standard objective port)", ["enclosure_lid"], PARAM, "removable lid", "fasteners and compression undesigned"),
    ("insert", "Lid port insert (10x primary)", ["lid_port_insert_10x"], PARAM, "swappable objective-specific port carrying the window", "retention and port seal undesigned"),
    ("window", "Enclosure window", ["enclosure_window"], PARAM, "second glass in the optical path", "bonding/sealing undesigned"),
    ("gasket", "Lid gasket loop", ["lid_gasket"], PLACE, "seal between lid and shell", "material, compression and leak rate not designed"),
    ("notch", "Capillary notch plugs (x4)", ["notch_seal_lower_inlet", "notch_seal_upper_inlet", "notch_seal_lower_outlet", "notch_seal_upper_outlet"], PLACE, "seal the capillary where it leaves the enclosure", "clearance/material not designed; pressure seal is NOT modelled"),
    ("purge", "Purge inlet / outlet (x2)", ["purge_inlet", "purge_outlet"], PLACE, "dry-N2 purge (0.2 sL/min design)", "fittings and the restrictor vent not designed"),
    ("probe", "Humidity / dew-point probe", ["humidity_dewpoint_probe"], PLACE, "verify enclosure dryness", "probe not selected"),
    ("fittings", "Fitting blocks (x2)", ["fitting_inlet", "fitting_outlet"], PLACE, "capillary-to-line connections", "ferrule/seal design undetermined (Molex OD and sealing guidance outstanding)"),
    ("tee", "Methane/water tee junction", ["tee_junction"], PLACE, "gas-liquid mixing: sets the flow regime", "internal geometry undesigned; dead volume is part of the reactor"),
    ("feeds", "Methane and water feed stubs (x2)", ["methane_feed_stub", "water_feed_stub"], PLACE, "supply lines to the tee", "1/16 in tubing reference envelopes"),
    ("cots", "COTS connection transition (illustrative)", ["cots_connection_transition"], PLACE, "shows how the purchased commercial tubing/fitting bridges the P-712 tee to the capillary", "ILLUSTRATIVE only (ECR Rev B s3): a purchased COTS item, not designed or dimensioned here"),
    ("tap", "Outlet pressure tap block and stub", ["pressure_tap", "pressure_tap_stub"], PLACE, "downstream pressure sensing", "differential-pressure provision not modelled"),
    ("transducers", "Pressure transducers (x2: up/downstream)", ["pressure_transducer_upstream", "pressure_transducer_downstream"], PLACE, "inlet/outlet pressure (WIKA A-10 is the historical reference)", "installed model/range unknown"),
    ("warmblock", "Warm downstream block", ["warm_downstream_block"], PLACE, "keeps the line above hydrate stability before the BPR", "heating/control not designed"),
    ("outlet", "Outlet stub to BPR", ["outlet_stub_to_bpr"], PLACE, "line to the back-pressure regulator", "BPR itself is outside the CAD"),
    ("coolant", "Coolant lines (x2)", ["coolant_line_supply", "coolant_line_return"], PLACE, "liquid loop to the hot-side plate", "hose, fittings and penetration seals undesigned"),
    ("manifold", "External coolant manifold", ["external_coolant_manifold"], PLACE, "quick-connect / manifold envelope", "pump and chiller not selected"),
    ("tecleads", "TEC power leads (x2) and terminal block", ["tec_lead_1", "tec_lead_2", "tec_terminal_block"], PLACE, "module power", "gauge/connector undecided until the module is chosen"),
    ("objective", "Objective envelope (10x MPlanN, placeholder)", ["objective_10x_envelope"], PLACE, "collision envelope of the primary Raman objective", "MPlanN outline drawing unavailable: assumed 31 mm cylinder"),
]

NOT_MODELED = [
    ("Ferrules / pressure seals / capillary-to-fitting connection", "no design: Molex finished OD, bend radius and sealing guidance outstanding"),
    ("Cold-plate flow channels, ports and seals", "envelope only"),
    ("Actual TEC modules (15 x 15 mm candidates)", "selection blocked by compression path, hot side, supply, controller"),
    ("TEC compression / hold-down load path", "225 N per module at 1 MPa: undesigned (T2 design driver)"),
    ("Clamp fasteners, screws, thermal interface materials", "omitted throughout"),
    ("Wiring harness, connectors, TE Technology controller, power supply", "not identified"),
    ("Sapphire optical insert / transmitted-light illumination path", "analysed only (docs/phase7): no CAD slot through the TEC or plate"),
    ("Methane/water pumps, back-pressure regulator, collection/vent", "outside the reactor CAD (historical Chen et al. equipment)"),
    ("Raman microscope body, turret, camera, relay and illumination hardware", "installed hardware unidentified"),
    ("Restrictor vent, relief and trapped-pressure protection", "safety requirement undesigned"),
]


# ---- amendments from the interface review (docs/rev_a_interface_review.md): the schedule text follows the corrected interfaces ----
_AMEND = {
    "rail": "groove floor seats the NOMINAL capillary (depth 168.8 um, width 473 um, side clearance 50 um): profile, flatness and the contact gap delta0 are unmeasured; round-bottom / V options evaluated, not chosen",
    "capillary": "OD provisional (363 um coated pending Molex); seated on the groove floor in the CAD; pressure rating NOT obtained; bend radius unverified",
    "cover": "NO cover seat or ledge exists (pocket cut through); nominal clearance 60 um from the tolerance stack (ASSUMED tolerances); the cover must not retain the capillary",
    "frame": "1.4 mm frame is NOT load-bearing and cannot react the TEC preload (deflects mm); the clamp bridge is undesigned",
    "springs": "envelope only and the WRONG SIZE: 3 modules x 225 N = 675 N needs ~169 N per spring; a 4 mm coil spring cannot supply it; disc springs / clamp bridge undesigned",
    "tec": "no module selected; baseline layout 3 x 15 mm (46.2 mm span; 4 modules do not fit the 60 mm rail with body tolerance); 60 x 30 x 3.5 mm envelope is oversized",
    "coldplate": "no flow channels, ports or seals; a plain serpentine gives ~0.8 K/W (Phase 7 assumed 0.1 K/W); leak path into the dry enclosure undesigned",
}
GROUPS = [(g[0], g[1], g[2], g[3], g[4], _AMEND.get(g[0], g[5])) for g in GROUPS]
NOT_MODELED = NOT_MODELED + [
    ("Compliant capillary retention pads (two, outside the 30 mm opening)", "specified in the interface review (20 N/m, ~0.4 N total); no CAD"),
    ("Cover seat / ledge / adjustable shim", "required by the clearance stack; the CAD pocket has no ledge"),
    ("Rigid clamp bridge + disc springs for the TEC preload", "required: end-reacted load path bows the rail ~309 um; bridge height vs the objective cone undesigned"),
    ("Line relief, pump pressure limit, enclosure relief and approved vent", "pump range (690 bar) exceeds the fittings (345 bar) and the capillary is unrated: safety interfaces undesigned"),
]


# ---- V0 physical-prototype provenance (Batch 7, for the next milestone: a full-scale V0 print) ----
# NOT a procurement decision and NOT sourced from any BOM or vendor quote -- a provisional, reviewable
# judgment call made here for prototype planning, keyed to this schedule. Every PLACEHOLDER-status group
# defaults to NOT_YET_QUALIFIED: a fabrication method cannot be chosen for geometry that is not yet a real
# design. Only PARAMETRIC groups (real dimensioned geometry) get an explicit method, and even those are
# the V0 (fit-check-grade) choice, not necessarily the eventual flight/production choice.
PRINTABLE, PURCHASED, MACHINED, NOT_YET_QUALIFIED = "printable", "purchased", "machined", "not yet qualified"
_PROVENANCE_PARAM = {
    "base": (MACHINED, "aluminium plate; stage-interface holes need real tolerances, not a printed fit"),
    "brackets": (MACHINED, "aluminium; carries the fitting blocks beyond the base ends"),
    "rail": (MACHINED, "copper, dry-contact groove floor: surface finish/flatness matter to the thermal contact"),
    "insulation": (PURCHASED, "cut from closed-cell AF sheet stock, not fabricated in-house"),
    "carriers": (MACHINED, "PEEK; clamps the rail independently of the TEC (T2) -- precision fit"),
    "adjusters": (MACHINED, "PEEK screw + ball-tip kinematic seat; not printable to the needed precision"),
    "posts": (MACHINED, "PEEK catch supports"),
    "capillary": (PURCHASED, "fused-silica capillary stock (vendor-drawn, not fabricated here)"),
    "coating": (PURCHASED, "vendor-applied fluoropolymer coating on the capillary stock"),
    "cover": (PURCHASED, "optical glass window, bought to size"),
    "frame": (MACHINED, "aluminium; holds the cover and defines the observation opening"),
    "shell": (PRINTABLE, "enclosure housing: a strong V0 FDM/resin candidate for the fit-check prototype"),
    "lid": (PRINTABLE, "removable lid housing"),
    "insert": (PRINTABLE, "swappable objective-port insert"),
    "window": (PURCHASED, "second optical glass window, bought to size"),
}


def provenance_of(key):
    """(label, note) for a schedule group key. PLACEHOLDER-status groups are always NOT_YET_QUALIFIED
    regardless of _PROVENANCE_PARAM (a part can't have a V0 fabrication method until its design exists)."""
    g = next((g for g in GROUPS if g[0] == key), None)
    if g is None:
        return (NOT_YET_QUALIFIED, "unknown group")
    if g[3] == PLACE:
        return (NOT_YET_QUALIFIED, "placeholder envelope: no real design yet to fabricate")
    return _PROVENANCE_PARAM.get(key, (NOT_YET_QUALIFIED, "not yet assigned"))


# ---- subsystem grouping (Batch 5-7): the five systems named in the brief (fluidic/thermal/electrical/
# optical/structural), used by the "all services" renderings (Figure 15), the interactive 3D viewer's
# show/hide groups, and the GLB's node hierarchy. Keyed by schedule group key so it stays in lock-step
# with GROUPS; purge/probe are grouped as structural (enclosure penetrations) rather than fluidic, since
# they're part of the dry-N2 containment boundary, not the process fluid path.
SUBSYSTEM = {
    "base": "structural", "brackets": "structural", "posts": "structural", "carriers": "structural", "adjusters": "structural",
    "shell": "structural", "lid": "structural", "gasket": "structural", "notch": "structural", "purge": "structural", "probe": "structural",
    "springs": "thermal", "coldplate": "thermal", "tec": "thermal", "rail": "thermal", "insulation": "thermal",
    "coolant": "thermal", "manifold": "thermal",
    "tecleads": "electrical", "pt100": "electrical", "pt100cab": "electrical",
    "capillary": "fluidic", "coating": "fluidic", "fittings": "fluidic", "tee": "fluidic", "feeds": "fluidic", "cots": "fluidic",
    "tap": "fluidic", "transducers": "fluidic", "warmblock": "fluidic", "outlet": "fluidic",
    "cover": "optical", "frame": "optical", "insert": "optical", "window": "optical", "objective": "optical",
}
SUBSYSTEM_COLOR = {"fluidic": "#1f4e79", "thermal": "#c1440e", "electrical": "#7b3294", "optical": "#1b7837", "structural": "#555555"}


def subsystem_of(part_name):
    for g in GROUPS:
        if part_name in g[2]:
            return SUBSYSTEM.get(g[0], "structural")
    return "structural"


def groups_of(part_names):
    seen = set()
    out = []
    for g in GROUPS:
        members = [n for n in g[2] if n in part_names]
        seen.update(members)
        if members:
            out.append(g)
    missing = sorted(set(part_names) - seen)
    return out, missing


def number_map():
    return {g[0]: i + 1 for i, g in enumerate(GROUPS)}
