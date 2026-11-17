"""docs/MH100_RevA_3D_Design_Review.pdf: 11-section visual design review assembled from outputs/renderings/*.png and the component schedule."""
from __future__ import annotations

import pathlib
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.image as mpimg
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

from . import schedule as S

ROOT = pathlib.Path(__file__).resolve().parents[3]
R = ROOT / "outputs" / "renderings"
OUT = ROOT / "docs" / "MH100_RevA_3D_Design_Review.pdf"
PAGE = (11.69, 8.27)          # A4 landscape

SECTIONS = ["1 Cover", "2 Design objectives", "3 Fully assembled reactor", "4 Exploded assembly", "5 Longitudinal section", "6 Transverse section and capillary detail",
            "7 Capillary groove / window detail", "8 Thermal architecture", "9 TEC arrangement and leads", "10 TEC preload / clamp-bridge feasibility",
            "11 Coolant and heat-rejection path", "12 Optical and Raman integration", "13 CH4/water inlet, mixing and outlet", "14 Sensor wiring, connectors and feedthroughs",
            "15 Dry-N2 purge and seals", "16 Complete flow and instrumentation diagram", "17 Capillary cartridge replacement sequence",
            "18 Full assembly - every service routed and labeled", "19 Component schedule and status",
            "20 Limitations, unresolved items and future work", "21 Interface review: corrections after the design review",
            "22 Interactive 3D model and rendering index"]

OBJECTIVES = [
    "Continuous-flow methane-hydrate capillary microreactor with in-situ Raman and video observation of nucleation and growth.",
    "Capillary: 100 um ID, 333 um silica OD, 363 um coated OD (provisional, pending Molex finished-OD confirmation), 200 mm in the cartridge.",
    "Cooled length 50 mm on a grooved copper rail, dry contact, TEC cold side + liquid-cooled hot side; T2 architecture (PEEK carriers carry the rail, springs preload the TEC).",
    "Primary objective: Olympus 10x MPlanN (10.6 mm working distance). 50x LCPLN50XIR is retained as PROVISIONAL only (1.11 mm front-lens margin against a 1.0 mm placeholder requirement, not validated).",
    "Sealed dry-N2 enclosure (0.2 sL/min design), removable lid with objective-specific port insert, removable capillary cartridge.",
    "Improvement targeted over the Linkam CAP500 (documented: <=50 mm controlled length, <=0.6 mm OD, 7.8 mm WD, 0.1 C readout, no pressure rating): this is design INTENT, not a demonstrated result.",
]

THERMAL = [
    "Heat path: fluid -> capillary wall/coating -> dry contact in the rail groove -> copper rail -> TEC cold face -> TEC hot face -> liquid cold plate -> coolant loop (pump/chiller not selected).",
    "Ambient heat gain enters through the lid/window and the enclosure; 6 mm closed-cell lateral insulation limits side gain. The N2 purge keeps the enclosure dry (no condensation on the window).",
    "Three PT100s (inlet, mid = control, outlet) sit on the rail: they measure RAIL temperature. Fluid temperature = rail temperature + an offset that has NOT been measured.",
    "Offsets: assumed uniform-film scenario 2.19 K (original); wedge contact with the capillary SEATED on the groove floor 0.14-0.45 K by support strategy (delta0 0.3-5 um); 55 um floating bound 1.05 K. None is a calibrated correction; a measurement is required.",
    "TEC curves for CP50141 / CP35147 / CP20151 were extracted for comparison; no module is selected (compression path, hot side, supply and controller are open).",
    "Corrected interfaces: capillary seated on the groove floor; cover clearance 60 um nominal (tolerance stack); TEC preload must close through the rail thickness (end-reacted path bows the rail ~309 um); 3 x 15 mm baseline layout. See docs/rev_a_interface_review.md.",
    "Not modelled in CAD: cold-plate channels, TEC modules, clamp bridge and disc springs, retention pads, cover seat, fasteners, thermal interface materials, wiring.",
]

LIMITS = [
    "No fabrication drawings: groove, ferrule and seal dimensions are NOT final and wait for Molex finished-OD and bend-radius information (no verified minimum bend radius).",
    "No TEC, camera, pump, chiller, BPR or other component is selected or purchased.",
    "Every CAD part is PARAMETRIC (awaiting validation) or a PLACEHOLDER envelope; see section 10. Missing: seals, cooling channels, interfaces, restrictor vent, relief protection.",
    "Microscope field of view is UNKNOWN (not the same as the 30 mm window length). The 50x configuration is not validated (0.11 mm spare).",
    "Predicted liquid-film thickness (0.17 um) and the fluid-temperature offset are model results, unvalidated by experiment.",
    "Future (deferred Phase 8, after this review): external heat-gain model reconciliation, fluid-temperature calibration plan, two-phase hydrodynamics with sourced interfacial properties, validation / procurement-blocker register.",
]

INTERFACE = [
    "Capillary support: the visual-review CAD floated the capillary 55 um above the groove floor (not a verified dry contact; bound 1.05 K). The CAD now seats the nominal capillary on the floor (capillary_seating = floor).",
    "Thermal contact is a gas wedge with an unmeasured gap delta0: offset 0.39 K (flat floor, 2 um), 0.22 K (V-groove), 0.17 K (round bottom); the 50 um 'film' was a groove clearance, not a gas gap.",
    "Cover clearance: 5 um nominal gives -43 .. +48 um worst case (interference possible). Adopted 60 um nominal: +12 .. +103 um worst case (ASSUMED tolerances). The cover never retains the capillary.",
    "TEC: 3 x 15 mm baseline (46.2 mm); 4 do not fit the 60 mm rail. 225 N per module (1 MPa, SOURCED from the Same Sky datasheet): an end-reacted load path bows the rail ~309 um; the load must close through the rail thickness via a rigid clamp bridge.",
    "Pressure boundary: ISCO 65DM 10,000 psi exceeds the documented 5000 psi fittings and the unrated capillary; hydrate-blockage, trapped-pressure dissociation and rupture scenarios need relief, pump limit, enclosure relief and vent (all undesigned).",
    "No CAD interference in either objective configuration (10x and 50x provisional). Nothing here is fabrication-ready.",
]


def _page(pdf, title, section, body=None, image=None, bullets=None, footer=None):
    fig = plt.figure(figsize=PAGE, dpi=150)
    fig.text(0.04, 0.955, title, fontsize=15, fontweight="bold", color="#102030")
    fig.text(0.04, 0.925, f"Section {section}  |  MH-100 Rev A 3D design review  |  CAD-derived; STEP assembly is authoritative", fontsize=7.5, color="#556677")
    y0 = 0.90
    if bullets:
        y = 0.87
        for b in bullets:
            for i, line in enumerate(textwrap.wrap(b, 150)):
                fig.text(0.05 + (0.015 if i else 0), y, ("- " if i == 0 else "") + line, fontsize=9.5, color="#111111")
                y -= 0.035
            y -= 0.012
        y0 = y
    if image is not None:
        img = mpimg.imread(image)
        h, w = img.shape[:2]
        top, bot = y0, 0.05 if not footer else 0.08
        ax = fig.add_axes([0.03, bot, 0.94, top - bot])
        ax.imshow(img)
        ax.axis("off")
    if footer:
        fig.text(0.04, 0.04, footer, fontsize=7.5, color="#6a1b1b")
    pdf.savefig(fig)
    plt.close(fig)


def build(path=OUT):
    pdf_path = pathlib.Path(path)
    with PdfPages(pdf_path) as pdf:
        # 1 cover
        fig = plt.figure(figsize=PAGE, dpi=150)
        ax = fig.add_axes([0.02, 0.12, 0.96, 0.72])
        ax.imshow(mpimg.imread(R / "fig01_assembly_isometric.png"))
        ax.axis("off")
        fig.text(0.04, 0.94, "MH-100 Rev A - 3D Design Review", fontsize=24, fontweight="bold", color="#102030")
        fig.text(0.04, 0.895, "Methane-hydrate continuous-flow capillary microreactor: 10x MPlanN primary, T2 PEEK cartridge, Scenario A capillary", fontsize=11, color="#334455")
        fig.text(0.04, 0.07, "Rendered from the committed STEP parts. Provisional design for review: not fabrication-ready. Placeholders and unvalidated items are labelled in every figure.", fontsize=8.5, color="#6a1b1b")
        fig.text(0.04, 0.04, "Contents: " + "; ".join(SECTIONS[1:]), fontsize=5.8, color="#556677")
        pdf.savefig(fig)
        plt.close(fig)
        _page(pdf, "Design objectives", SECTIONS[1], bullets=OBJECTIVES)
        _page(pdf, "Fully assembled reactor", SECTIONS[2], image=R / "fig01_assembly_isometric.png")
        _page(pdf, "Fully assembled reactor - lid removed", SECTIONS[2], image=R / "fig01b_assembly_lid_removed.png")
        if (R / "fig01d_assembly_unlabeled.png").exists():
            _page(pdf, "Fully assembled reactor - unlabeled view", SECTIONS[2], image=R / "fig01d_assembly_unlabeled.png")
        _page(pdf, "Fully assembled reactor - transparent enclosure", SECTIONS[2], image=R / "fig01c_assembly_transparent_enclosure.png")
        _page(pdf, "Exploded assembly (numbers match the component schedule)", SECTIONS[3], image=R / "fig02_exploded_assembly.png")
        _page(pdf, "Longitudinal section", SECTIONS[4], image=R / "fig03_longitudinal_section.png")
        _page(pdf, "Transverse section and capillary detail", SECTIONS[5], image=R / "fig04_transverse_section.png")
        if (R / "fig07_capillary_groove_window.png").exists():
            _page(pdf, "Capillary groove / window detail (true scale)", SECTIONS[6], image=R / "fig07_capillary_groove_window.png")
        _page(pdf, "Thermal architecture", SECTIONS[7], bullets=THERMAL)
        if (R / "fig08_tec_arrangement_leads.png").exists():
            _page(pdf, "TEC arrangement and leads", SECTIONS[8], image=R / "fig08_tec_arrangement_leads.png")
        if (R / "fig09_clamp_bridge_feasibility.png").exists():
            _page(pdf, "TEC preload / clamp-bridge feasibility - NO CAD geometry exists for the bridge", SECTIONS[9], image=R / "fig09_clamp_bridge_feasibility.png")
        if (R / "fig10_coolant_heat_rejection.png").exists():
            _page(pdf, "Coolant and heat-rejection path", SECTIONS[10], image=R / "fig10_coolant_heat_rejection.png")
        _page(pdf, "Optical and Raman integration", SECTIONS[11], image=R / "fig05_optical_integration.png")
        if (R / "fig11_ch4_water_inlet_mixing_outlet.png").exists():
            _page(pdf, "CH4/water inlet, mixing and outlet", SECTIONS[12], image=R / "fig11_ch4_water_inlet_mixing_outlet.png")
        if (R / "fig12_sensor_wiring_feedthroughs.png").exists():
            _page(pdf, "Sensor wiring, connectors and feedthroughs", SECTIONS[13], image=R / "fig12_sensor_wiring_feedthroughs.png")
        if (R / "fig13_purge_seals.png").exists():
            _page(pdf, "Dry-N2 purge and seals", SECTIONS[14], image=R / "fig13_purge_seals.png")
        _page(pdf, "Complete flow and instrumentation diagram", SECTIONS[15], image=R / "fig06_system_diagram.png")
        if (R / "fig14_capillary_replacement_sequence.png").exists():
            _page(pdf, "Capillary cartridge replacement sequence", SECTIONS[16], image=R / "fig14_capillary_replacement_sequence.png")
        if (R / "fig15_full_assembly_all_services.png").exists():
            _page(pdf, "Full assembly - every service routed and labeled", SECTIONS[17], image=R / "fig15_full_assembly_all_services.png")
        # 19 schedule (tables over pages)
        rows = [(str(i), g[1], g[3], g[5]) for i, g in enumerate(S.GROUPS, 1)]
        colors = {S.FULL: "#c7e9c0", S.PARAM: "#fff2b3", S.PLACE: "#fdd0a2", S.NONE: "#f4a6a6"}
        per = 17
        for pi in range(0, len(rows), per):
            fig = plt.figure(figsize=PAGE, dpi=150)
            fig.text(0.04, 0.955, "Component schedule and modelling status", fontsize=15, fontweight="bold", color="#102030")
            fig.text(0.04, 0.925, f"Section {SECTIONS[18]}  |  no component is FULLY MODELED; colour = status", fontsize=7.5, color="#556677")
            ax = fig.add_axes([0.03, 0.04, 0.94, 0.86])
            ax.axis("off")
            chunk = rows[pi:pi + per]
            tb = ax.table(cellText=[[r[0], r[1], r[2], "\n".join(textwrap.wrap(r[3], 62))] for r in chunk], colLabels=["#", "Component", "Status", "Missing / why"], colWidths=[0.04, 0.30, 0.22, 0.44],
                          loc="upper center", cellLoc="left")
            tb.auto_set_font_size(False)
            tb.set_fontsize(6.6)
            tb.scale(1, 2.35)
            for (r, c), cell in tb.get_celld().items():
                if r == 0:
                    cell.set_facecolor("#dde6ee")
                elif c == 2:
                    cell.set_facecolor(colors[chunk[r - 1][2]])
            pdf.savefig(fig)
            plt.close(fig)
        fig = plt.figure(figsize=PAGE, dpi=150)
        fig.text(0.04, 0.955, "Not yet modelled - gaps in the Rev A design", fontsize=15, fontweight="bold", color="#102030")
        y = 0.88
        for item, why in S.NOT_MODELED:
            fig.text(0.05, y, "- " + item, fontsize=10, fontweight="bold", color="#8b1a1a")
            fig.text(0.07, y - 0.027, why, fontsize=9, color="#333333")
            y -= 0.075
        pdf.savefig(fig)
        plt.close(fig)
        _page(pdf, "Limitations, unresolved items and future work", SECTIONS[19], bullets=LIMITS)
        _page(pdf, "Interface review: corrected interfaces and remaining blockers", SECTIONS[20], bullets=INTERFACE)
        if (ROOT / "outputs" / "plots" / "interface_review.png").exists():
            _page(pdf, "Interface review: contact offset, cover clearance, rail bow", SECTIONS[20], image=ROOT / "outputs" / "plots" / "interface_review.png",
                  footer="Predicted, uncalibrated; tolerances ASSUMED. Source: docs/rev_a_interface_review.md (generated by mh100.validation.interface_review).")
        _page(pdf, "Interactive 3D model and rendering index", SECTIONS[21], bullets=[
            "MH100_RevA_assembly.glb (outputs/renderings/): every part as a glTF node, grouped under 5 subsystem nodes "
            "(fluidic/thermal/electrical/optical/structural); each part node carries its schedule group, design status "
            "and a provisional V0 fabrication provenance (printable/purchased/machined/not yet qualified) in glTF extras.",
            "MH100_RevA_viewer.html (outputs/renderings/): a bundled three.js viewer for the GLB above -- rotate/zoom, "
            "click-to-select part info, show/hide by subsystem, a transparent-enclosure toggle and an exploded-assembly "
            "toggle (same Z offsets as this PDF's exploded-assembly page), and colour-by status/provenance/material. "
            "Open it from the same folder as the .glb; a static file server avoids browser file:// CORS restrictions.",
            "docs/MH100_rendering_index.md: every figure and interactive file in this review, with its view number "
            "(of the 18-view spec), the CAD and code commit it was generated from, its assembly configuration and "
            "component visibility, its engineering purpose, and its outstanding uncertainties -- the authoritative "
            "cross-reference this PDF does not duplicate.",
            "Neither the GLB nor the viewer invents geometry: every part's visual appearance (including the diagonal-"
            "hatch texture on PLACEHOLDER parts) comes from the same build_meshes() pipeline as every static figure in "
            "this document.",
        ])
        d = pdf.infodict()
        d["Title"] = "MH-100 Rev A 3D Design Review"
        d["Subject"] = "Generated by mh100.viz.review_pdf"
    return pdf_path


if __name__ == "__main__":
    print(build())
