"""Part D-fluidic: a NONPRESSURIZED flow + imaging demonstration plan for the "fluidic integration"
lab milestone. Added 2026-11-17 in response to an audit finding: the repo had zero deliverable addressing
this milestone anywhere -- not a gap in an existing plan, an outright missing one.

What this is NOT: it is not the pressurized gas/water architecture in docs/fluidic_schematic.md (MFC-1,
BPR-1, the ISCO pump, PT-1/2, dPT-1 -- all of that stays exactly as documented there, untouched), it is
not a step toward Part F's pressure-qualification gate (PB-01, the capillary's own pressure rating, is
unaffected by anything here either way), and it never introduces methane. The project's standing
constraints (Part F must never prescribe an operating pressure or reclassify any enclosure as a pressure
vessel) are structurally satisfied here because this demonstration has no enclosure and no internal
pressure at all.

What this IS: the simplest physically honest way to show visible fluid movement inside the real
capillary bore under the actual microscope, using the capillary's own spontaneous wicking (capillary
action) rather than any pump, fitting, or regulator -- none of which exist in a design-complete, buildable
form in this repo (docs/interface_control_port_map.md's free-span fittings FL-04/FL-05 are still open).
Dip the capillary's free (unmounted) end in dyed water; atmospheric pressure and surface tension alone
pull the dye into the bore. This needs no new mechanical part, no pump, and no methane -- just the real
capillary this project already specifies (Molex TSU100375, docs/capillary_routing.md), already brought
into the lab for the Part C real-capillary imaging check (v0_optical.capillary_visibility_rows()).
"""
from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[3]


def equipment_rows():
    return [
        {"item": "Real capillary (dry, unmounted or freshly removed from the V0 mockup groove)",
         "source": "Molex TSU100375, 100 um ID / 363 um coated OD (docs/capillary_routing.md) -- same unit used in "
                    "v0_optical.capillary_visibility_rows()'s real-capillary imaging row, not a new purchase"},
        {"item": "Dyed water reservoir",
         "source": "a few mL of DI (or tap) water in a small open dish, with a drop of food colouring for "
                    "contrast under the microscope -- no methane, no pressurized source, room temperature "
                    "and atmospheric pressure throughout"},
        {"item": "Absorbent pad / paper towel",
         "source": "generic lab consumable, to catch any water that wicks past the viewing region or drips "
                    "during handling -- there is no fitting here to leak, only an open capillary end"},
        {"item": "V0/V1 printed mechanical mockup + microscope",
         "source": "the same printed groove/cartridge and the same HORIBA LabRAM HR Evolution / LabSpec 6 "
                    "setup used throughout Parts A-C; no new mechanical part is designed or printed for this plan"},
    ]


def procedure_rows():
    return [
        {"step": 1, "action": "Mount the real capillary dry in the V0 mockup groove per the Part B assembly "
                               "manual, leaving one end protruding past the mounted/cartridge region (the "
                               "same free-span arrangement capillary_post_inlet/outlet already assume)."},
        {"step": 2, "action": "Focus the microscope on the mounted portion of the bore at low magnification "
                               "(10x) under reflected or transmitted illumination, per the Part C optical checklist."},
        {"step": 3, "action": "Without disturbing the mounted portion or applying any force to the capillary, "
                               "touch ONLY the free protruding end to the surface of the dyed water reservoir -- "
                               "do not submerge the mounted length, and apply no pressure or syringe push."},
        {"step": 4, "action": "Observe and record (video preferred) the dye advancing into the bore by capillary "
                               "action alone; note the time the front takes to cross the field of view."},
        {"step": 5, "action": "Withdraw the free end from the reservoir before the dye front reaches the mounted "
                               "region under direct view, if demonstrating a bounded, observable advance is the "
                               "goal; or let it proceed further if a longer fill is wanted -- either is acceptable, "
                               "this plan does not require a specific fill length."},
        {"step": 6, "action": "Wipe the exterior dry with the absorbent pad; the capillary may be dried and "
                               "reused afterward for the Part C dry real-capillary imaging check -- the two "
                               "checks are independent and may be run in either order."},
    ]


def acceptance_criteria_rows():
    return [
        {"criterion": "Fluidic movement visible and imaged",
         "target": "dyed water observably advancing inside the capillary bore, captured as a still image or video "
                    "through the microscope objective",
         "method": "Sec.2 procedure above; log per the same `mh100.imaging.metadata.Quantity(kind=\"direct\")` "
                    "convention Part C's optical checklist uses -- this is a direct observation, not an inference",
         "caveat": "this demonstrates WICKING/CAPILLARY-ACTION flow only -- zero applied pressure, zero metered "
                    "flow rate, and no methane. It exercises none of docs/fluidic_schematic.md's pressurized "
                    "components (MFC-1, BPR-1, the ISCO pump, PT-1/2, dPT-1) and proves nothing about them."},
        {"criterion": "Wicking-front advance rate (optional, bonus)",
         "target": "no target number exists or is proposed here -- purely an observational measurement if desired",
         "method": "if a stage micrometer calibration (`mh100.imaging.metadata.Calibration`, same object Part C "
                    "uses for FOV) is taken first, the dye front's px/s advance can be converted to um/s and logged",
         "caveat": "any number recorded this way describes capillary wicking under these specific conditions "
                    "(fluid, temperature, surface condition) -- it is not a flow-rate specification for the "
                    "pressurized architecture and must not be read as one"},
    ]


def what_this_does_not_authorize_rows():
    return [
        "No step here introduces methane, pressurizes anything, or connects the capillary to a fitting, pump, "
        "or regulator of any kind -- the capillary's two ends are open to atmosphere throughout.",
        "This plan does not exercise, validate, or substitute for any component in docs/fluidic_schematic.md "
        "(MFC-1, BPR-1, V-1, the ISCO pump, PT-1/2, dPT-1) -- all of those remain exactly as documented there, "
        "untouched by this demonstration.",
        "This plan does not touch Part F's pressure-qualification gate in either direction: the capillary's own "
        "pressure rating (PB-01) is unresolved before this demonstration and remains unresolved after it, "
        "because nothing here pressurizes the capillary.",
        "A pass here is evidence of visible fluid movement under capillary action only -- it is not evidence "
        "of hydrate formation, methane handling, metered flow, or any pressurized-system behaviour.",
        "This plan does not design, select, or imply readiness of the free-span fittings FL-04/FL-05 "
        "(docs/interface_control_port_map.md) -- those remain open items, sidestepped here (not resolved) by "
        "using the capillary's own open ends instead of any fitting.",
    ]


def fluidic_demo_markdown():
    eq_rows = equipment_rows()
    proc_rows = procedure_rows()
    accept = acceptance_criteria_rows()
    not_auth = what_this_does_not_authorize_rows()

    lines = [
        "# MH-100 V0/V1 fluidic + imaging demonstration plan (nonpressurized)",
        "",
        "Generated by `mh100.cad.v0_fluidic_demo`. Fills the 'fluidic integration' lab milestone gap found "
        "in the 2026-11-17 audit: the repo previously had zero deliverable addressing fluidic integration "
        "at all, distinct from the fully pressurized gas/water architecture in `docs/fluidic_schematic.md` "
        "(which stays exactly as documented, untouched here) and from Part F's pressure-qualification gate "
        "(also untouched). **No methane, no pressure, no pump, no fitting anywhere in this plan.**",
        "",
        "## 0. Why capillary action, not a pump",
        "",
        "No design-complete, buildable fitting or pump path exists in this repo today: the free-span "
        "fittings FL-04/FL-05 (`docs/interface_control_port_map.md`) remain open items, and introducing a "
        "new, unverified fitting here just to push water through under pressure would repeat the project's "
        "own standing rule against inventing missing hardware as complete. Capillary action needs neither: "
        "atmospheric pressure and surface tension alone pull dyed water into the bore once the free end "
        "touches the reservoir, so this plan can run with equipment that already exists.",
        "",
        "## 1. Equipment",
        "",
        "| Item | Source / note |",
        "|---|---|",
    ]
    for r in eq_rows:
        lines.append(f"| {r['item']} | {r['source']} |")

    lines += [
        "",
        "## 2. Procedure",
        "",
        "| Step | Action |",
        "|---|---|",
    ]
    for r in proc_rows:
        lines.append(f"| {r['step']} | {r['action']} |")

    lines += [
        "",
        "## 3. Acceptance criteria",
        "",
        "| Criterion | Target | Method | Caveat |",
        "|---|---|---|---|",
    ]
    for r in accept:
        lines.append(f"| {r['criterion']} | {r['target']} | {r['method']} | {r['caveat']} |")

    lines += [
        "",
        "## 4. What this plan does not authorize",
        "",
    ]
    lines += [f"- {item}" for item in not_auth]

    lines += [
        "",
        "## 5. Relationship to the rest of the package",
        "",
        "- Independent of, and may run in either order relative to, Part C's real-capillary optical imaging "
        "check (`v0_optical.capillary_visibility_rows()`) -- the two checks use the same real capillary but "
        "test different things (optical resolvability vs. visible fluid movement).",
        "- Does not change Part D's V1 bench plan (`docs/MH100_V1_bench_commissioning_plan.md`), which remains "
        "a thermal/electrical/sensor bench stage with no fluid loop of its own.",
        "- Does not change Part F's gate verdict (`docs/MH100_pressure_qualification_gate.md`) or Part G's "
        "final-deliverables index beyond adding this plan as a new, explicitly nonpressurized deliverable.",
    ]
    return "\n".join(lines)


def write_fluidic_demo(out=None):
    out = pathlib.Path(out) if out else ROOT / "docs" / "MH100_V0_fluidic_imaging_demonstration.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(fluidic_demo_markdown())
    return out
