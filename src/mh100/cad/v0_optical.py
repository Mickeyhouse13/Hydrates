"""Part C of the MH-100-V0 commissioning brief: a lab checklist for mounting the printed V0 prototype on
the actual HORIBA microscope (LabRAM HR Evolution / LabSpec 6, per `src/mh100/imaging/interfaces.py` and
`docs/unresolved_dependencies.md`), covering objective clearance, FOV, reflected illumination, window
compatibility and capillary-interface visibility, plus recording/storage of the observed results.

Ground rules (same family as Parts A/B):
- Numbers here come from live CAD (`Params`), the live instrumentation config
  (`mh100.imaging.interfaces`), and the project's own imaging/dependency documents
  (docs/imaging_requirements.md, docs/unresolved_dependencies.md) -- cited, never re-derived or guessed.
- This is a V0 MECHANICAL fit-check only: no methane, no pressure, no Raman acquisition. The dummy
  capillary rod is a solid OD-matched stand-in -- it is NOT optically representative of the real
  fused-silica capillary (no bore, no coating, likely opaque or translucent depending on print
  material) and this checklist says so wherever a capillary-interface view is checked, so a V0 pass
  here is never read as validating image quality through the real part.
- Where the project's own documents already flag an item UNRESOLVED or UNVERIFIED (camera, relay,
  illumination, laser-vs-objective wavelength match, 50x clearance margin), this checklist carries that
  status forward rather than assuming it has since been resolved.
"""
from __future__ import annotations

import pathlib

from .parameters import Params
from . import v0_print as V

ROOT = pathlib.Path(__file__).resolve().parents[3]


def _instrumentation():
    from mh100.imaging import interfaces as I
    return I.InstrumentationConfig()


def stage_fit_check():
    """CORRECTED 2026-11-17 (was a unit/quantity mismatch, not a real fit problem): `stage_configuration`
    ("75x50mm", interfaces.py ObservedSoftwareConfig) is an OBSERVED SOFTWARE SETTING read from LabSpec's
    stage-configuration field. On HORIBA/Marzhauser/Prior motorized stages, this number is standard
    nomenclature for the stage's XY MOTORIZED TRAVEL RANGE (how far a specimen already on the stage can
    move under the objective) -- not the physical size of the specimen plate/insert the sample sits on,
    which is routinely much larger than the travel range. Comparing the V0 base footprint (120 x 70 mm)
    directly against the travel-range number, as an earlier version of this function did, compares two
    different physical quantities and produces a false "does not fit" verdict. This function no longer
    makes that comparison. What IS a real open question -- the physical specimen-plate/insert dimensions
    and clamp type the base must actually sit in/on -- is not contained in any OBSERVED_SOFTWARE_SETTING
    in this repo and must be measured directly on the instrument."""
    p = Params()
    base_L, base_W, _T = p.base
    instr = _instrumentation()
    stage = instr.observed_software_config.stage_configuration   # e.g. "75x50mm" -- travel range, not plate size
    return {
        "base_mm": f"{base_L:.0f} x {base_W:.0f}",
        "observed_stage_travel_range_mm": stage,
        "known_open_item": "the specimen-plate/insert physical dimensions and clamp type are NOT recorded "
                            "anywhere in this repo's OBSERVED_SOFTWARE_SETTING data (that field is the XY "
                            "travel range, not a plate size) -- measure the actual plate/insert in the lab "
                            "before assuming the V0 base either fits or doesn't.",
        "verdict": ("UNDETERMINED by anything in this repo -- do not compare the base footprint against "
                    f"the {stage} travel-range figure; it answers a different question. Bring the V0 "
                    "base to the instrument and test-fit it directly, or measure the plate/insert first."),
    }


def objective_clearance_rows():
    """10x/50x objective clearance, grounded in docs/imaging_requirements.md Sec.2/4 and
    docs/unresolved_dependencies.md #8/#14 -- cited, not recomputed here."""
    p = Params.for_objective("10x", od_scenario="A")
    p50 = Params.for_objective("50x", od_scenario="A")
    return [
        {
            "objective": "10x MPlanN (Chen apparatus; NOT the confirmed-installed objective)",
            "na_wd": "NA 0.25, WD 10.6 mm (published; Olympus drawing/OFN still OPEN -- unresolved_dependencies.md #8)",
            "cad_clearance": f"lid_opening_length {p.lid_opening_length:.3f} mm against the window_length {p.window_length:.1f} mm stack",
            "physical_check": "Lower the objective toward the printed lid WITHOUT the real capillary installed. Confirm by eye/feeler gauge that the barrel clears the lid_port_insert_10x opening before motorized focus is used; back off immediately on any resistance.",
            "known_open_item": "OFN and the real barrel/nose drawing are still OPEN (unresolved_dependencies.md #8) -- this check validates THIS V0 print's envelope, not the final barrel clearance.",
        },
        {
            "objective": "50x LCPLN50XIR (CONFIRMED installed, per interfaces.py ObjectiveSpec)",
            "na_wd": "NA 0.65, OFN 22 mm; WD 3.76 mm conservative (manufacturer range 3.76-5.09 mm depending on correction collar) -- imaging_requirements.md Sec.4",
            "cad_clearance": f"lid_opening_length {p50.lid_opening_length:.3f} mm; margin vs the 50x envelope reported as only 1.06 mm (imaging_requirements.md Sec.1 item 2), and unresolved_dependencies.md #14 explicitly states a 0.06 mm spare-clearance figure elsewhere is NOT acceptable/validated",
            "physical_check": "DO NOT drive focus down under motor control on the first approach. Manually jog in small steps with the lid/window stack in place but NO capillary and NO load, watching the nose/cover gap directly or with a mirror. Stop and record the gap at first visible contact risk.",
            "known_open_item": "unresolved_dependencies.md #14/#25: 50x focus, WD, cover-correction-collar setting, and 532/785 nm suitability are all OPEN (physical test). This V0 check can rule out a gross mechanical crash; it cannot close #14/#25.",
        },
    ]


def fov_check_rows():
    """FOV verification against the published (Chen apparatus) and manufacturer-reference figures --
    docs/imaging_requirements.md Sec.2. Neither figure is from the installed camera (camera is UNKNOWN,
    interfaces.py CameraSpec -- see unresolved_dependencies.md #3)."""
    return [
        {"objective": "10x MPlanN", "reference_fov": "2.2 mm (OFN 22 mm ASSUMED for this objective -- imaging_requirements.md Sec.2, flagged unconfirmed)",
         "method": "stage micrometer across the full video frame; record the measured FOV and compare, don't assume the reference figure applies to whatever camera is actually installed"},
        {"objective": "50x LCPLN50XIR", "reference_fov": "0.44 mm (manufacturer figure, confirmed objective -- imaging_requirements.md Sec.2/4)",
         "method": "stage micrometer across the full video frame"},
    ]


def illumination_check_rows():
    instr = _instrumentation()
    ref = instr.manufacturer_reference_config
    obs = instr.observed_software_config
    return [
        {"check": "Reflected (epi) illumination present and adjustable",
         "reference": ref.reflected_illumination, "observed_state": "not yet physically verified this session",
         "v0_action": "with the V0 lid/window stack mounted and NO capillary, confirm even illumination across the lid_port_insert opening at low and high intensity; look for shadowing from the retaining_frame or enclosure_shell walls"},
        {"check": "Transmitted illumination (if attempted)",
         "reference": ref.transmitted_illumination, "observed_state": "imaging_requirements.md Sec.1 item 5: transmitted illumination from below is BLOCKED by the cold rail/TEC/heat block/base in this geometry",
         "v0_action": "do not attempt a transmitted-light path through the V0 base -- it is blocked by design, not a V0-specific limitation; confirm by eye that the base/rail stack between the bench and the capillary groove is in fact opaque/blocking as expected"},
        {"check": "Mode switching (visualisation <-> Raman)", "reference": ref.mode_switching,
         "observed_state": f"software: {obs.labspec_selected_objective}, laser {obs.labspec_selected_laser_nm} nm displayed, detector {obs.labspec_detector}, grating {obs.labspec_grating}, ND filter {obs.nd_filter_percent}% (OBSERVED, not independently verified physically -- interfaces.py ObservedSoftwareConfig)",
         "v0_action": "record the CURRENT software state before mounting the V0 prototype (log in Sec.6 below); do not change laser/grating/ND settings during a V0 mechanical-only session -- there is no Raman acquisition in V0"},
    ]


def window_compatibility_rows(path="B", window_variant="baseline_30mm", objective="10x"):
    p, _parts = V.v0_parts(path, window_variant, objective)
    return [
        {"check": "Cover glass / V0 acrylic surrogate clarity", "nominal": "optical_cover: purchased glass OR acrylic surrogate (v0_classification.py, PURCHASE, not printed)",
         "v0_action": "visually confirm no scratches/haze on whichever surrogate is used; an acrylic surrogate is for geometric/mechanical fit only -- it does NOT validate real-glass optical transmission, flatness, or 532/785 nm performance"},
        {"check": "Second enclosure window", "nominal": "enclosure_window: purchased glass (PURCHASE, not printed)",
         "v0_action": "same clarity check; confirm BOTH windows are present and in the correct stack order (cover glass closer to the capillary, enclosure window outermost) per the assembly manual Sec.1/4"},
        {"check": "Window length vs. objective NA cone (vignetting)", "nominal": f"window_length {p.window_length:.1f} mm, vignetting-free visible length {p.scan_limit_frame:.3f} mm at this objective",
         "v0_action": "sight down the objective with the lid open and the window stack in place (no capillary) -- confirm the visible groove length by eye roughly matches the computed scan_limit_frame before closing the lid"},
        {"check": "532/785 nm laser vs. the confirmed-installed 50x objective's corrected range",
         "nominal": "LCPLN50XIR corrected 700-1300 nm (confirmed); 532 and 633 nm are OUTSIDE that range, 785 nm is INSIDE it -- interfaces.py laser_vs_objective()",
         "v0_action": "NOT a V0 mechanical check (no laser is fired in V0) -- recorded here so the optical mounting check doesn't imply this is resolved; unresolved_dependencies.md #25 keeps this an open physical-test item"},
    ]


def capillary_visibility_rows(path="B", window_variant="baseline_30mm", objective="10x"):
    return [
        {"check": "Capillary-groove interface visible through the assembled window stack",
         "v0_action": "with the DUMMY capillary rod installed (never the real capillary in this check), confirm the rod's position in the groove is visible through the full assembled optical stack (cover glass + enclosure window + lid) under reflected illumination",
         "limitation": "the dummy rod is a solid OD-matched stand-in with no bore, no coating and no optical transparency guarantee -- this check validates GEOMETRIC alignment and that the view is not physically obstructed by a printed part, nothing about image quality through the real 100 um ID fused-silica capillary"},
        {"check": "Free-span catch-post interfaces do not obstruct the view",
         "v0_action": "confirm capillary_post_inlet/outlet (set in the assembly manual Sec.1) sit outside the window_length aperture and do not cast a shadow or physically block the objective cone at either 10x or 50x",
         "limitation": "posts are themselves PRINTABLE_MOCKUP envelopes (v0_classification.py); their final position/size may change once the real free-span fitting/ferrule design (FL-04/FL-05) exists"},
        {"check": "Real capillary image captured through the actual microscope (added 2026-11-17, "
                  "addresses the 'optical integration' milestone -- NOT a pressure or flow test)",
         "v0_action": "swap the opaque dummy rod for the REAL purchased capillary (Molex TSU100375, 100 um "
                      "ID / 363 um coated OD, docs/capillary_routing.md) laid dry and unpressurized in the "
                      "groove -- both ends open to atmosphere, NOT connected to any fitting, pump, or gas "
                      "supply. This is still a V0 mechanical/optical check, not a fluidic or pressure test: "
                      "no methane, no water flow, no fitting swaged on. Capture a still image or video "
                      "through the objective to confirm the bore and coated OD are actually resolvable at "
                      "this working distance and illumination -- something the opaque dummy rod can never "
                      "demonstrate, since it has no bore at all.",
         "limitation": "the capillary's PRESSURE rating is still not obtained (Part F PB-01) -- this check "
                       "never pressurizes it, so it does NOT touch Part F's gate in either direction, and "
                       "must not be read as any kind of pressure or leak qualification. Handle the capillary "
                       "per its minimum bend radius (>=42.1 mm per manufacturer reply, >=84 mm design target, "
                       "docs/capillary_routing.md) even though it is not under internal pressure here -- the "
                       "bend-stress limit is a handling/breakage risk on its own, not a pressure-boundary one."},
    ]


def recording_storage_section():
    """Part C's 'recording/storage of observed imaging results' -- reuses the project's own imaging
    metadata scaffold (mh100.imaging.metadata: Calibration/FrameMeta/Quantity/Report, direct vs inferred)
    rather than inventing a separate logging convention for V0."""
    return (
        "Every observation in this checklist is a DIRECT measurement (a clearance distance, a measured "
        "FOV, a pass/fail on illumination evenness) -- none of it is an inference about hydrate formation, "
        "so `mh100.imaging.metadata.Quantity(kind=\"direct\")` applies throughout; nothing here is `kind=\"inferred\"`.\n\n"
        "Storage convention for this V0 optical check (new, V0-specific; does not change the authoritative "
        "imaging pipeline's own conventions in `imaging_requirements.md` Sec.3/5):\n\n"
        "- Photos/video of each check above: `outputs/prototype_v0/<config>/optical_verification/<check-name>_<YYYYMMDD>.{jpg,mp4}`.\n"
        "- A filled copy of this checklist (Sec.7 below) alongside them as `optical_verification_log.md`.\n"
        "- If a stage micrometer FOV measurement is taken (Sec.3), record it as a `mh100.imaging.metadata.Calibration` "
        "entry (`um_per_px`, `method=\"stage micrometer\"`, `objective=...`, `date=...`) in that log -- this is the "
        "same calibration object the authoritative imaging pipeline (`imaging/analysis.py`) expects, so a real "
        "calibration taken here can be reused later without re-deriving it.\n"
        "- No video/photo from this V0 check is itself evidence of hydrate formation or optical performance through "
        "the real capillary (Sec.5's limitation note) -- do not file it as such."
    )


def optical_checklist_markdown(path="B", window_variant="baseline_30mm", objective="10x"):
    tag = V.config_tag(path, window_variant)
    stage = stage_fit_check()
    obj_rows = objective_clearance_rows()
    fov_rows = fov_check_rows()
    illum_rows = illumination_check_rows()
    win_rows = window_compatibility_rows(path, window_variant, objective)
    cap_rows = capillary_visibility_rows(path, window_variant, objective)

    lines = [
        f"# MH-100 V0 optical verification checklist -- config `{tag}`",
        "",
        "Generated by `mh100.cad.v0_optical`. Lab checklist for mounting the printed V0 mechanical "
        "prototype on the actual HORIBA LabRAM HR Evolution / LabSpec 6 microscope "
        "(`src/mh100/imaging/interfaces.py`, `docs/unresolved_dependencies.md`). **No methane, no "
        "pressure, no Raman acquisition in this check.** The opaque dummy capillary rod used throughout "
        "Secs.0-4 is a geometric stand-in only and can never itself produce a real image (it has no bore) "
        "-- Sec.5's last row (added 2026-11-17) instead swaps in the REAL, dry, unpressurized capillary "
        "for an actual imaging capture, without ever pressurizing it or connecting it to a fluid source.",
        "",
        "## 0. Stage fit (physical check required -- cannot be resolved from recorded data)",
        "",
        f"- V0 base footprint: **{stage['base_mm']} mm**",
        f"- Observed microscope stage configuration (interfaces.py `ObservedSoftwareConfig.stage_configuration`): **{stage['observed_stage_travel_range_mm']}** -- this is the stage's XY "
        "motorized TRAVEL RANGE (standard nomenclature on HORIBA/Marzhauser/Prior stages), NOT the physical "
        "specimen-plate/insert size. An earlier version of this check compared the base footprint directly "
        "against this number and reported a false mismatch; that comparison has been removed.",
        f"- **Verdict: {stage['verdict']}**",
        f"- {stage['known_open_item']}",
        "",
        "**Physical check needed before mounting:** measure the actual specimen-plate/insert dimensions "
        "and clamp type on the instrument, or simply bring the printed V0 base to the microscope and "
        "test-fit it directly. Do not assume either a fit or a mismatch from the travel-range figure above.",
        "",
        "## 1. Objective clearance (10x / 50x)",
        "",
        "| Objective | NA / WD | CAD clearance (live) | Physical check | Known open item |",
        "|---|---|---|---|---|",
    ]
    for r in obj_rows:
        lines.append(f"| {r['objective']} | {r['na_wd']} | {r['cad_clearance']} | {r['physical_check']} | {r['known_open_item']} |")

    lines += [
        "",
        "## 2. Field of view (FOV)",
        "",
        "| Objective | Reference FOV | Method |",
        "|---|---|---|",
    ]
    for r in fov_rows:
        lines.append(f"| {r['objective']} | {r['reference_fov']} | {r['method']} |")

    lines += [
        "",
        "## 3. Reflected illumination",
        "",
        "| Check | Reference / manufacturer config | Observed state | V0 action |",
        "|---|---|---|---|",
    ]
    for r in illum_rows:
        lines.append(f"| {r['check']} | {r['reference']} | {r['observed_state']} | {r['v0_action']} |")

    lines += [
        "",
        "## 4. Window compatibility",
        "",
        "| Check | Nominal | V0 action |",
        "|---|---|---|",
    ]
    for r in win_rows:
        lines.append(f"| {r['check']} | {r['nominal']} | {r['v0_action']} |")

    lines += [
        "",
        "## 5. Capillary-interface visibility (dummy rod -- geometric check only)",
        "",
        "| Check | V0 action | Limitation |",
        "|---|---|---|",
    ]
    for r in cap_rows:
        lines.append(f"| {r['check']} | {r['v0_action']} | {r['limitation']} |")

    lines += [
        "",
        "## 6. Recording and storage of observed imaging results",
        "",
        recording_storage_section(),
        "",
        "## 7. Sign-off log",
        "",
        "| Check (Sec.) | Observed result | Pass/Fail/Open | Photo/video ref | By | Date |",
        "|---|---|---|---|---|---|",
        "| 0 Stage fit | | | | | |",
        "| 1 10x objective clearance | | | | | |",
        "| 1 50x objective clearance | | | | | |",
        "| 2 10x FOV | | | | | |",
        "| 2 50x FOV | | | | | |",
        "| 3 Reflected illumination evenness | | | | | |",
        "| 4 Window clarity (both windows) | | | | | |",
        "| 4 Vignetting-free length by eye | | | | | |",
        "| 5 Capillary-groove visibility (dummy rod) | | | | | |",
        "| 5b Real capillary image captured (dry, unpressurized) | | | | | |",
        "",
        "## 8. What this checklist does not authorize",
        "",
        "- No step here fires the Raman laser, acquires a spectrum, or validates 532/633/785 nm "
        "performance through any objective (unresolved_dependencies.md #14/#25 stay OPEN).",
        "- A pass on Sec.5's dummy-rod visibility row is never evidence of optical performance through "
        "the real fused-silica capillary -- that is what the real-capillary row (5b) is for instead.",
        "- The real-capillary row (5b) is never pressurized, never connected to a fitting, pump, or gas "
        "supply, and is never evidence toward Part F's pressure-qualification gate (the capillary's own "
        "pressure rating, PB-01, stays unresolved regardless of this check's result).",
        "- Completing this checklist does not resolve the installed-camera/relay/illumination open items "
        "(unresolved_dependencies.md #3/#4) or qualify any instrument integration -- see Part E.",
    ]
    return "\n".join(lines)


def write_optical_checklist(path="B", window_variant="baseline_30mm", objective="10x", out=None):
    tag = V.config_tag(path, window_variant)
    out = pathlib.Path(out) if out else V.OUT / tag / "optical_verification_checklist.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(optical_checklist_markdown(path, window_variant, objective))
    return out
