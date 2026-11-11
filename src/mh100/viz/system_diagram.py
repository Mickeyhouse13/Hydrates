"""Figure 6: complete experimental apparatus, instrumentation and safety-interface diagram (P&ID-style SCHEMATIC, not a design release).
Line types separate fluid, pressure sensing, differential-pressure sensing, control / trip signals, thermal links, coolant, optical observation, purge gas and safety relief paths.
Box styles show the status of every block: in the CAD, historical (Chen et al. 2017, not confirmed installed), unidentified / undesigned. A red '!' marks pressure-bearing items whose
pressure rating is NOT established for this capillary; a grey 'D' marks signals that go to data acquisition (synchronisation unverified)."""
from __future__ import annotations

import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mp

ROOT = pathlib.Path(__file__).resolve().parents[3]
OUT = ROOT / "outputs" / "renderings"

STY = {"cad": dict(fc="#dbe9f6", ec="#1f4e79", ls="-", lw=1.4), "hist": dict(fc="#eeeeee", ec="#555555", ls=(0, (4, 2)), lw=1.2),
       "unk": dict(fc="#fde7e7", ec="#b22222", ls=(0, (2, 2)), lw=1.2), "key": dict(fc="#d9f0d3", ec="#1b7837", ls="-", lw=2.2)}
LINE = {"fluid": dict(color="#1f4e79", lw=1.9, ls="-"), "psense": dict(color="#2e8b57", lw=1.1, ls=(0, (4, 1.5, 1, 1.5))), "dp": dict(color="#006400", lw=1.4, ls=(0, (6, 2))),
        "ctrl": dict(color="#7b3294", lw=1.2, ls=(0, (1, 1.6))), "heat": dict(color="#e07b00", lw=1.8, ls="-"), "cool": dict(color="#17a2c8", lw=1.8, ls="-"),
        "opt": dict(color="#d6249f", lw=1.5, ls="-"), "purge": dict(color="#6a7b8c", lw=1.4, ls="-"), "safe": dict(color="#d62728", lw=1.6, ls=(0, (5, 2)))}
LEG = [("fluid", "fluid (CH4 / water / mixture)"), ("psense", "pressure sensing"), ("dp", "differential-pressure provision"), ("ctrl", "control / trip signal"), ("heat", "thermal (heat flow)"),
       ("cool", "coolant loop"), ("opt", "optical observation"), ("purge", "dry-N2 purge / enclosure"), ("safe", "safety relief / vent path (UNDESIGNED)")]


def build(png=None, pdf=None):
    png = png or OUT / "fig06_system_diagram.png"
    pdf = pdf or OUT / "fig06_system_diagram.pdf"
    OUT.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(12, 8.4), dpi=200)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 70)
    ax.axis("off")
    boxes = {}

    def box(k, x, y, w, h, text, st="cad", fs=5.8, bang=False, data=False, bold=False):
        s = STY[st]
        ax.add_patch(mp.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.15,rounding_size=0.5", fc=s["fc"], ec=s["ec"], ls=s["ls"], lw=s["lw"], zorder=2))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, zorder=3, color="#101820", linespacing=1.18, fontweight="bold" if bold else "normal")
        if bang:
            ax.add_patch(mp.Circle((x + 0.2, y + h - 0.2), 0.95, fc="#d62728", ec="white", lw=0.8, zorder=5))
            ax.text(x + 0.2, y + h - 0.2, "!", fontsize=6.6, color="white", ha="center", va="center", fontweight="bold", zorder=6)
        if data:
            ax.add_patch(mp.Circle((x + w - 0.3, y + h - 0.2), 0.95, fc="#6c757d", ec="white", lw=0.8, zorder=5))
            ax.text(x + w - 0.3, y + h - 0.2, "D", fontsize=6.0, color="white", ha="center", va="center", fontweight="bold", zorder=6)
        boxes[k] = (x, y, w, h)

    def pt(k, side, f=0.5):
        x, y, w, h = boxes[k]
        return {"l": (x, y + h * f), "r": (x + w, y + h * f), "t": (x + w * f, y + h), "b": (x + w * f, y)}[side]

    def arrow(a, sa, b, sb, kind, text=None, tpos=0.5, toff=(0, 0.9), rad=0.0, fs=4.9, both=False, fa=0.5, fb=0.5, z=1):
        p0, p1 = pt(a, sa, fa), pt(b, sb, fb)
        st = LINE[kind]
        ax.annotate("", xy=p1, xytext=p0, arrowprops=dict(arrowstyle="<|-|>" if both else "-|>", color=st["color"], lw=st["lw"], ls=st["ls"], connectionstyle=f"arc3,rad={rad}", mutation_scale=7), zorder=z)
        if text:
            ax.text(p0[0] + (p1[0] - p0[0]) * tpos + toff[0], p0[1] + (p1[1] - p0[1]) * tpos + toff[1], text, fontsize=fs, ha="center", va="center", color=st["color"],
                    bbox=dict(fc="white", ec="none", alpha=0.9, pad=0.4), zorder=4)

    def poly(points, kind):
        st = LINE[kind]
        xs, ys = zip(*points)
        ax.plot(xs[:-1], ys[:-1], color=st["color"], lw=st["lw"], ls=st["ls"], zorder=1)
        ax.annotate("", xy=points[-1], xytext=points[-2], arrowprops=dict(arrowstyle="-|>", color=st["color"], lw=st["lw"], ls=st["ls"], mutation_scale=7), zorder=1)

    ax.text(1, 68.7, "Figure 6 - MH-100 Rev A: experimental apparatus, instrumentation and safety interfaces (P&ID-style schematic - NOT a design release)", fontsize=9.6, fontweight="bold", va="center", color="#102030")
    ax.text(1, 67.5, "Box fill: blue = in the reactor CAD (envelope or parametric); grey dashed = historical Chen et al. 2017 equipment (reference, NOT confirmed installed); red dotted = unidentified / undesigned.", fontsize=5.4, va="center", color="#445566")
    ax.text(1, 66.4, "Red '!' = pressure-bearing, rating NOT established for this capillary.   Grey 'D' = logged by the data acquisition (synchronisation unverified).", fontsize=5.4, va="center", color="#445566")
    for i, (kind, lab) in enumerate(LEG):
        st = LINE[kind]
        lx, ly = 1.0 + 19.6 * (i % 5), 64.6 - 1.5 * (i // 5)
        ax.plot([lx, lx + 3.2], [ly, ly], color=st["color"], lw=st["lw"], ls=st["ls"])
        ax.text(lx + 3.6, ly, lab, fontsize=5.1, va="center", color="#223344")

    # ---------------- optics band (the objective looks down onto the reactor)
    box("raman", 30, 55, 21, 6.8, "Raman microscope (HORIBA LabRAM HR Evolution: historical;\nLabSpec 6 observed). 10x MPlanN primary; 50x provisional.\nLaser 532 / 633 / 785 nm: software option. UNQUALIFIED here", "hist", fs=5.2, data=True)
    box("cam", 53, 55, 16, 6.8, "Video camera + relay\n(UNIDENTIFIED)\nreflected / transmitted light\n(transmitted path undesigned)", "unk", fs=5.2, data=True)
    box("lid", 71, 55, 27.5, 6.8, "Optical lid, window and cover glass (CAD)\n30 x 8 mm preliminary opening; objective looks down\nthrough the lid; cover seat / shim NOT designed", "cad", fs=5.2)
    # ---------------- reactor
    box("reactor", 40, 33, 28, 17, "COOLED CAPILLARY REACTOR\nfused-silica capillary, 100 um ID, 363 um coated OD (provisional)\n50 mm cooled length on the cold rail, removable cartridge (T2)\n\nHYDRATES FORM HERE\n(T_fluid = T_rail + offset: offset unmeasured)\ncapillary pressure rating NOT obtained", "key", fs=5.6, bang=True)
    # ---------------- fluid side (left)
    box("ch4", 1, 50, 9, 5.5, "CH4 supply\n(cylinder; supplier\nnot identified)", "unk")
    box("ch4p", 12, 50, 14, 5.5, "CH4 metering pump\n(ISCO 65DM, historical)\nrange 10,000 psi: exceeds fittings", "hist", fs=5.2, bang=True, data=True)
    box("h2o", 1, 41, 9, 5.5, "Deionised water\nsupply", "unk")
    box("h2op", 12, 41, 14, 5.5, "Water syringe pump\n(ISCO 65DM, historical)\nrange 10,000 psi: exceeds fittings", "hist", fs=5.2, bang=True, data=True)
    box("tee", 28, 40, 9.5, 6, "Mixing tee\n(CAD envelope;\nsets flow regime)", "cad", bang=True)
    box("trip", 12, 31, 14, 6.5, "Pump pressure limit +\nover-pressure trip\n(UNDESIGNED)", "unk", fs=5.4)
    box("pup", 28, 31, 10, 4.6, "Upstream pressure\n(WIKA A-10, historical)", "cad", fs=5.2, data=True)
    # ---------------- outputs (right)
    box("warm", 71, 40, 12, 6, "Temp.-controlled\ndownstream line\n(heating undesigned)", "cad", bang=True)
    box("bpr", 85, 40, 14, 6, "Back-pressure regulator\nEquilibar ZF1SNN8 (hist.)\n200 bar published", "hist", fs=5.3, bang=True)
    box("pdn", 71, 31, 12, 4.6, "Downstream pressure\n(WIKA A-10, historical)", "cad", fs=5.2, data=True)
    box("vent", 85, 31, 14, 6, "Collection / APPROVED vent\n(location, gas handling\nundesigned)", "unk", fs=5.3)
    box("dp", 71, 22, 12, 5, "dP provision\n(differential transducer\nNOT selected)", "unk", fs=5.2, data=True)
    box("relief", 85, 22, 14, 6, "Line relief + trapped-\npressure protection\n(UNDESIGNED)", "unk", fs=5.3)
    box("enc", 71, 13, 12, 6, "Sealed dry-N2 enclosure\n(CAD; surrounds reactor,\nrail, TEC, PT100; seals undesigned)", "cad", fs=4.9)
    box("n2", 85, 13, 14, 6, "Dry-N2 purge supply\n(0.2 sL/min design)\nrestrictor vent undesigned", "unk", fs=5.2)
    # ---------------- thermal band
    box("psu", 14, 14, 12, 5.5, "DC power supply\n(Lavolta BPS-305 seen\nin the lab: UNVERIFIED)", "unk", fs=5.0)
    box("ctl", 28, 14, 12, 5.5, "TEC controller\n(TE Technology software\nseen; model unidentified)", "unk", fs=5.0, data=True)
    box("pt", 28, 23, 12, 5.5, "PT100 x3 on the rail\n(RAIL temperature,\nNOT fluid temperature)", "cad", fs=5.2, data=True)
    box("tec", 42, 23, 12, 5.5, "TEC modules (3 x 15 mm\nbaseline), NOT SELECTED;\nclamp bridge undesigned", "cad", fs=5.0)
    box("plate", 56, 23, 12, 5.5, "Hot-side liquid cold\nplate (CAD envelope;\nchannels undesigned)", "cad", fs=5.0)
    box("hot", 42, 14, 12, 5.5, "Hot-face / coolant\nover-temperature sensors\n(NOT designed)", "unk", fs=5.0)
    box("chil", 56, 14, 12, 5.5, "Coolant pump / chiller\n(not selected; fittings\noutside the enclosure)", "unk", fs=5.0)
    # ---------------- bottom band
    box("daq", 1, 1.2, 33, 8, "Data acquisition and logging (UNIDENTIFIED)\nLabSpec 6, camera software, P / dP / T / flow / TEC logs;\nsynchronisation UNVERIFIED; no Python control assumed", "unk", fs=5.1)
    box("review", 36, 1.2, 30, 8, "Facility pressure-system safety review\n(relief sizing, flammable-gas handling,\ncontainment): NOT DONE - precondition", "unk", fs=5.2)
    box("encrel", 68, 1.2, 31, 8, "Enclosure relief + approved vent; limit on connected\nmethane inventory (restriction upstream); glass-fragment\ncontainment: ALL UNDESIGNED", "unk", fs=5.0)
    # ---------------- fluid arrows
    arrow("ch4", "r", "ch4p", "l", "fluid")
    arrow("ch4p", "r", "tee", "t", "fluid", text="CH4", toff=(0.4, 1.0))
    arrow("h2o", "r", "h2op", "l", "fluid")
    arrow("h2op", "r", "tee", "l", "fluid", text="water", toff=(0, -0.9), fa=0.5, fb=0.35)
    arrow("tee", "r", "reactor", "l", "fluid", text="gas-liquid flow", toff=(0, 1.0), fa=0.6, fb=0.3)
    arrow("reactor", "r", "warm", "l", "fluid", text="to warm line", toff=(0, 1.0), fa=0.3, fb=0.5)
    arrow("warm", "r", "bpr", "l", "fluid")
    arrow("bpr", "b", "vent", "t", "fluid")
    # ---------------- pressure sensing, dP, trips
    arrow("tee", "b", "pup", "t", "psense")
    arrow("warm", "b", "pdn", "t", "psense")
    arrow("pup", "l", "trip", "r", "ctrl", text="P_up", toff=(0, 0.8), fa=0.5, fb=0.4)
    arrow("trip", "t", "h2op", "b", "ctrl", text="trip", toff=(1.5, 0), fa=0.5, fb=0.5)
    poly([(33, 31), (33, 29.6), (77, 29.6), (77, 27)], "dp")
    ax.text(61, 30.6, "differential pressure P_up - P_down (provision)", fontsize=4.8, color=LINE["dp"]["color"], ha="center", bbox=dict(fc="white", ec="none", alpha=0.9, pad=0.3))
    arrow("pdn", "b", "dp", "t", "dp")
    # ---------------- safety
    arrow("relief", "l", "warm", "b", "safe", rad=-0.35, fa=0.8, fb=0.1)
    arrow("encrel", "t", "enc", "b", "safe", fa=0.6, fb=0.5)
    # ---------------- thermal arrows
    arrow("psu", "r", "ctl", "l", "ctrl", text="power", toff=(0, 0.8))
    arrow("pt", "b", "ctl", "t", "ctrl", text="T feedback", toff=(-3.3, 0))
    arrow("ctl", "r", "tec", "b", "ctrl", text="drive current", toff=(1.0, -1.4), fa=0.6, fb=0.3)
    arrow("hot", "l", "ctl", "r", "ctrl", text="trip", toff=(0, -0.9), fa=0.7, fb=0.7)
    arrow("tec", "t", "reactor", "b", "heat", text="cooling", toff=(2.3, 0), fa=0.5, fb=0.2)
    arrow("tec", "r", "plate", "l", "heat", text="heat", toff=(0, 0.9))
    arrow("plate", "b", "chil", "t", "cool", both=True, text="coolant", toff=(2.5, 0))
    # ---------------- purge and optics
    arrow("n2", "l", "enc", "r", "purge", text="purge", toff=(0, 0.9))
    arrow("raman", "b", "reactor", "t", "opt", text="objective views the capillary", toff=(-2.0, 1.4), fa=0.5, fb=0.25)
    arrow("cam", "b", "reactor", "t", "opt", fa=0.5, fb=0.7)
    arrow("lid", "b", "reactor", "t", "purge", fa=0.2, fb=0.95)
    ax.text(1, 59.2, "FLUID PATH", fontsize=5.8, color="#1f4e79", fontweight="bold")
    ax.text(1, 29.5, "THERMAL: TEC + liquid-cooled hot side", fontsize=5.8, color="#1f4e79", fontweight="bold")
    ax.text(30, 62.3, "OPTICS AND VIDEO", fontsize=5.8, color="#1f4e79", fontweight="bold")
    ax.text(71, 49.2, "OUTLET, SAFETY AND PURGE", fontsize=5.8, color="#1f4e79", fontweight="bold")
    ax.text(1, 10.4, "DATA, SAFETY REVIEW AND ENCLOSURE PROTECTION", fontsize=5.8, color="#1f4e79", fontweight="bold")
    fig.savefig(png, dpi=200)
    fig.savefig(pdf, dpi=200)
    plt.close(fig)
    return png


if __name__ == "__main__":
    print(build())
