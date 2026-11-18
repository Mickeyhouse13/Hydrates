"""docs/MH100_rendering_index.md: figure ID, view name/number (of the 18-view spec), CAD revision/commit,
assembly configuration, component visibility, engineering purpose and outstanding uncertainties for every
rendering this pipeline produces. Batch 7's deliverable per the brief ("a rendering index: figure ID, view
name, CAD revision/commit, assembly config, component visibility, engineering purpose, outstanding
uncertainties"). Pulls the CAD commit live from check_stale (refuses nothing -- it reports, same check the
render pipeline itself gates on) rather than hard-coding a commit hash that would go stale the next time this
is regenerated.
"""
from __future__ import annotations

import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[3]
OUT = ROOT / "docs" / "MH100_rendering_index.md"
CONFIG = "10x MPlanN objective, T2 (independent-rail) cartridge, Scenario A capillary (provisional)"

# (figure_id, view_no, view_name, file_stem(s), visibility/config, purpose, uncertainties)
ROWS = [
    ("pres1", "1", "Closed instrument, iso angle 1 (presentation, white+dark, 4K)", "pres1_closed_{white,dark}",
     "Full assembly, closed, nothing hidden", "Hero shot of the complete instrument as it will sit on the microscope stage",
     "Every part is PARAMETRIC or PLACEHOLDER (schedule.py); no part is a finished design"),
    ("pres2", "2", "Closed instrument, iso angle 2 (presentation, white+dark, 4K)", "pres2_closed_opposite_{white,dark}",
     "Full assembly, closed, opposite azimuth", "Second angle to show the +Y (coolant/TEC) and -Y (PT100/purge) faces not visible in pres1",
     "Same as pres1"),
    ("pres3", "3", "Lid removed (presentation, white+dark, 4K)", "pres3_hero_lid_removed_{white,dark}",
     "Lid, window, port insert hidden", "Shows the retaining frame/cover and the TEC/rail stack under the lid",
     "Frame/cover and TEC are PLACEHOLDER or PARAMETRIC; no clamp-bridge geometry exists (Figure 9)"),
    ("pres4", "4", "Transparent enclosure (presentation, white+dark, 4K)", "pres4_hero_transparent_{white,dark}",
     "Shell/lid/window rendered at low opacity", "See the internal stack (rail, TEC, capillary, fittings) through the closed enclosure",
     "Transparency is a rendering convenience, not a real sapphire/glass window over the whole shell"),
    ("pres5", "5", "Exploded assembly (presentation, white+dark, 4K)", "pres5_hero_exploded_{white,dark}",
     "Every part offset along Z per figures.exploded_offsets()", "Shows build order / part separation for a viewer unfamiliar with the stack",
     "Offsets show ORDER only, not real assembly clearances or fastening"),
    ("fig01", "1-4 (engineering set)", "Closed / lid-removed / transparent / unlabeled isometric", "fig01_assembly_isometric + fig1b/1c/1d",
     "main / hidden_lid / transparent / unlabeled variants", "White-background engineering equivalents of pres1-4, for print/report use",
     "Same as pres1-4"),
    ("fig02", "5 (engineering set)", "Exploded engineering assembly, numbered + schedule legend", "fig02_exploded_assembly",
     "All 35 schedule groups, numbered, offset by figures.exploded_offsets()", "Numbered key to every component group with its design-status colour, for the written report",
     "No group is FULLY MODELED (legend never shows green)"),
    ("fig03", "6", "Longitudinal section (y = 0)", "fig03_longitudinal_section",
     "Exact boolean section through the full stack", "Shows the cooled-rail / TEC / capillary stack height and the window stack in one cut",
     "Section is geometric only; does not imply any interface (e.g. rail-capillary contact) is validated"),
    ("fig04", "7", "Transverse section (x = 0)", "fig04_transverse_section",
     "Exact boolean section at the capillary/window", "Shows the groove, capillary, cover and frame opening in cross-section",
     "Groove/cover clearances are from provisional capillary OD (363 um coated, pending Molex)"),
    ("fig05", "15", "Microscope objective clearance", "fig05_optical_integration",
     "10x (primary) and 50x (provisional) objective cones overlaid on the window stack", "Checks the objective cone against the frame opening and cover for both objective options",
     "50x clearance is explicitly marked NOT VALIDATED; sapphire insert / transmitted light path has no CAD slot"),
    ("fig06", "17", "Overall experimental system with external hardware", "fig06_system_diagram",
     "P&ID-style schematic: reactor + every external system (pumps, BPR, DAQ, TEC controller, coolant pump/chiller, safety review)",
     "Shows what is in the CAD (blue), historical Chen et al. equipment (grey dashed, NOT confirmed installed), and unidentified/undesigned items (red dotted) together",
     "Relief sizing, flammable-gas handling and containment: safety review explicitly NOT DONE (box says so)"),
    ("fig07", "8", "Capillary groove / window detail", "fig07_capillary_groove_window",
     "True-scale transverse crop at the capillary", "Dimensions the groove, capillary OD/ID and cover gap at true scale (not the full-assembly section's scale)",
     "All dimensions provisional; cover gap assumes zero manufacturing tolerance stack-up"),
    ("fig08", "9", "3-TEC arrangement and leads", "fig08_tec_arrangement_leads",
     "Cropped iso: rail + 3 TEC modules + cold plate + leads; everything else hidden", "Shows the TEC module span vs. the 60 mm rail and the power-lead routing",
     "TEC modules are PLACEHOLDER envelopes (no module selected); leads' gauge/connector undecided"),
    ("fig09", "10", "TEC preload / clamp-bridge feasibility", "fig09_clamp_bridge_feasibility",
     "Longitudinal section (y=0) + 2D hatched overlay (NOT 3D geometry) marking the only candidate clamp-bridge landing strips",
     "Shows, with live numbers (675 N total / 225 N per module preload), that no CAD-modelled surface exists to react the TEC preload without crossing the PT100 pocket or the window frame",
     "Explicitly NO CAD GEOMETRY for the clamp bridge -- a prior attempt to draw it caused real interference and was removed (see docs/clamp_bridge_load_path.md). This is the single biggest open mechanical item in Rev A"),
    ("fig10", "11", "Coolant / heat-rejection path", "fig10_coolant_heat_rejection",
     "Cropped iso: cold plate, supply/return lines, external manifold, preload springs; everything else hidden", "Traces the heat path from the TEC hot face to the external coolant manifold",
     "Cold plate has no flow channels/ports yet; hose, fitting and penetration-seal design are open (docs/tec_integration_decision.md)"),
    ("fig11", "12", "CH4/water inlet, mixing and outlet", "fig11_ch4_water_inlet_mixing_outlet",
     "Two-panel crop: inlet/tee/capillary-entry (panel A), outlet/tap/BPR-stub (panel B)",
     "Shows that methane and water first meet at the single tee_junction part, before the capillary; and the outlet path back to the BPR",
     "Tee internal geometry (dead volume, mixing) undesigned; inlet/outlet fitting ferrule and seal undetermined"),
    ("fig12", "13", "Sensor wiring, connectors, feedthroughs", "fig12_sensor_wiring_feedthroughs",
     "Cropped iso: rail, 3x PT100 + cables, terminal block, shell/insulation shown transparent for context",
     "Traces the PT100 cable run from the rail pockets through the insulation and shell wall to the external terminal block (-Y side)",
     "Cable gauge, connector and shell-penetration seal all open; PT100s measure RAIL temperature, not fluid temperature"),
    ("fig13", "14", "Dry-N2 purge and seals", "fig13_purge_seals",
     "Cropped iso: shell/lid transparent, lid gasket loop, both capillary notch-seal pairs, purge inlet/outlet, humidity probe",
     "Shows every part of the enclosure's gas-tight boundary together",
     "Pressure seal at the capillary notches is explicitly NOT modelled (schedule.py); gasket compression, probe selection and purge restrictor are open"),
    ("fig14", "16", "Capillary cartridge replacement sequence", "fig14_capillary_replacement_sequence",
     "3 panels following replacement.py.SEQUENCE (lid+window off -> frame+cover off -> fittings disconnected, cartridge lifted)",
     "Shows the as-designed cartridge-swap procedure, with the panel geometry and the interference check both read from the live CAD, not drawn by hand",
     "Live replacement.lift_sweep() result is embedded in the figure itself (currently: no interference for a straight vertical lift); hand access, tool clearance and seal release are not modelled"),
    ("fig15", "18", "Full assembly, every service routed and labeled", "fig15_full_assembly_all_services",
     "Closed assembly, all 35 schedule groups numbered and colour-coded by subsystem (fluidic/thermal/electrical/optical/structural) and by design status",
     "The single most complete view: every fluidic, thermal, electrical and optical service shown together on the real (non-exploded) geometry",
     "No group is FULLY MODELED; every service shown is parametric or a placeholder envelope (see legend on the figure itself)"),
    ("MH100_RevA_assembly.glb", "4 (interactive)", "Interactive 3D model", "MH100_RevA_assembly.glb",
     "All parts, grouped under 5 subsystem nodes (group_fluidic/thermal/electrical/optical/structural); every part node carries group/status/subsystem/provenance in glTF extras",
     "Supports rotate/zoom/part-selection/show-hide/transparent/exploded in any glTF viewer; feeds the bundled viewer below",
     "Same design-status caveats as every other figure, carried per-part in the file itself (node.extras.status)"),
    ("MH100_RevA_viewer.html", "4 (interactive)", "Bundled three.js viewer", "MH100_RevA_viewer.html",
     "Loads the GLB above; show/hide by subsystem, transparent-enclosure and exploded-assembly toggles, click-to-select part info panel, colour-by status/provenance/material",
     "Lets a reviewer without CAD software explore the assembly, check subsystem grouping and see per-part status/provenance without re-deriving it",
     "Exploded offsets are Z-only and show ORDER, not real clearances (same caveat as fig02/pres5); requires a browser with WebGL and network access to the three.js CDN"),
]


def _cad_commit():
    try:
        from mh100.cad import check_stale as C
        r = C.check()
        return (r.get("manifest_commit") or "unknown")[:7], r.get("stale", None)
    except Exception as e:
        return "unknown", None


def _head_commit():
    try:
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=10)
        return r.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def render() -> str:
    cad_commit, stale = _cad_commit()
    head = _head_commit()
    stale_note = "STALE -- do not treat this index as current" if stale else "current as of this regeneration"
    L = ["# MH-100 Rev A - rendering index", "",
         f"Generated by `mh100.viz.rendering_index`. CAD geometry commit: `{cad_commit}` ({stale_note}). "
         f"Rendering/viz code commit: `{head}`. Assembly configuration for every row unless noted otherwise: {CONFIG}.",
         "",
         "Every figure is a software render (CadQuery geometry -> a custom numpy rasterizer), not an Autodesk export -- "
         "no Autodesk or Blender tooling is available in this environment. Engineering-set figures (fig01-fig15) are "
         "~2000-2400 px wide, white background; the presentation set (pres1-pres5) is 3840x2160 (4K), rendered both "
         "white and dark background. No figure invents geometry for an unresolved part: where a part is PLACEHOLDER or "
         "has no CAD design at all (Figure 9's clamp bridge), the figure marks it explicitly rather than drawing it as finished.",
         "", "| Figure ID | View (of 18) | Name | File(s) | Assembly config / component visibility | Engineering purpose | Outstanding uncertainties |",
         "|---|---|---|---|---|---|---|"]
    for fid, view, name, files, vis, purpose, unc in ROWS:
        L.append(f"| {fid} | {view} | {name} | `{files}` | {vis} | {purpose} | {unc} |")
    L += ["", "## Do not", "",
          "- Do not merge this branch to `main` or release any figure here as a fabrication drawing without the owner's explicit approval.",
          "- Do not treat any rendering as current if the CAD-commit line above is marked STALE -- regenerate "
          "(`PYTHONPATH=src python -m mh100.cad.build` then `python -m mh100.viz.build_renderings`) first.",
          "- Do not read a PLACEHOLDER or PARAMETRIC part's appearance in any figure as a completed design, "
          "including provisional pressure fittings, thermal clamps and seals -- see `docs/MH100_component_schedule.md` "
          "for the authoritative per-part status."]
    return "\n".join(L) + "\n"


def write(path=OUT):
    pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(path).write_text(render(), encoding="utf-8")
    return path


if __name__ == "__main__":
    print(write())
