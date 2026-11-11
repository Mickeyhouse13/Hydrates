"""Figure 6: complete experimental apparatus and instrumentation diagram (schematic; status of every block is shown by its style)."""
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


def build(png=None, pdf=None):
    png = png or OUT / "fig06_system_diagram.png"
    pdf = pdf or OUT / "fig06_system_diagram.pdf"
    OUT.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(10, 6.25), dpi=200)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 62.5)
    ax.axis("off")
    boxes = {}

    def box(k, x, y, w, h, text, st="cad", fs=5.4, bold=False):
        s = STY[st]
        ax.add_patch(mp.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.15,rounding_size=0.5", fc=s["fc"], ec=s["ec"], ls=s["ls"], lw=s["lw"], zorder=2))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, zorder=3, fontweight="bold" if bold else "normal", color="#101820", linespacing=1.15)
        boxes[k] = (x, y, w, h)

    def edge(k, side):
        x, y, w, h = boxes[k]
        return {"l": (x, y + h / 2), "r": (x + w, y + h / 2), "t": (x + w / 2, y + h), "b": (x + w / 2, y)}[side]

    def arrow(a, sa, b, sb, color="#1f4e79", lw=1.3, ls="-", text=None, tpos=0.5, toff=(0, 0.9), rad=0.0, fs=5.0, both=False):
        p0, p1 = edge(a, sa), edge(b, sb)
        ax.annotate("", xy=p1, xytext=p0, arrowprops=dict(arrowstyle="<|-|>" if both else "-|>", color=color, lw=lw, ls=ls, connectionstyle=f"arc3,rad={rad}", mutation_scale=7), zorder=1)
        if text:
            ax.text(p0[0] + (p1[0] - p0[0]) * tpos + toff[0], p0[1] + (p1[1] - p0[1]) * tpos + toff[1], text, fontsize=fs, ha="center", va="center", color=color,
                    bbox=dict(fc="white", ec="none", alpha=0.85, pad=0.5), zorder=4)

    ax.text(1, 61.2, "Figure 6 - MH-100 Rev A: complete experimental apparatus and instrumentation (schematic)", fontsize=10.5, fontweight="bold", va="center", color="#102030")
    ax.text(1, 59.2, "Blue = in the reactor CAD (placeholder envelope or parametric part); grey dashed = historical Chen et al. 2017 equipment (reference, NOT confirmed installed); red dotted = unidentified / undesigned.",
            fontsize=5.7, va="center", color="#445566")
    # ---- fluid path ----
    box("ch4", 1, 49.5, 9, 6, "CH4 supply\n(cylinder; supplier\nnot identified)", "unk")
    box("ch4p", 12.5, 49.5, 14, 6, "High-pressure CH4\nmetering pump\n(ISCO 65DM, historical)", "hist")
    box("h2o", 1, 39.5, 9, 6, "Deionised water\nsupply", "unk")
    box("h2op", 12.5, 39.5, 14, 6, "Water syringe pump\n(ISCO 65DM, historical)", "hist")
    box("tee", 29.5, 44.5, 10, 6, "Mixing tee\n(CAD envelope:\nsets flow regime)", "cad")
    box("pup", 41.5, 53, 9.5, 5, "Upstream pressure\n(WIKA A-10, historical)", "cad")
    box("reactor", 42, 33, 25, 18.5, "COOLED CAPILLARY REACTOR\nfused-silica capillary, 100 um ID,\n50 mm cooled length on the cold rail\nremovable cartridge (T2)\n\nHYDRATES FORM HERE\n(T_fluid = T_rail + offset: offset unmeasured)", "key", fs=5.7, bold=False)
    box("pdn", 70.5, 53, 11, 5, "Downstream pressure + dP\nprovision (WIKA A-10, hist.)", "cad")
    box("warm", 70.5, 44, 11, 6, "Temperature-controlled\ndownstream line\n(warm block, heating undesigned)", "cad")
    box("bpr", 84.5, 44, 14, 6, "Back-pressure regulator\nEquilibar ZF1SNN8\n(historical; 200 bar published)", "hist")
    box("vent", 84.5, 34, 14, 6, "Collection / APPROVED vent\n(relief, trapped-pressure\nprotection undesigned)", "unk")
    arrow("ch4", "r", "ch4p", "l")
    arrow("ch4p", "r", "tee", "t", rad=0.0, text="CH4", toff=(0, 0.9))
    arrow("h2o", "r", "h2op", "l")
    arrow("h2op", "r", "tee", "b", text="water", toff=(0, -0.9))
    arrow("tee", "r", "pup", "b", rad=-0.2)
    arrow("tee", "r", "reactor", "l", text="gas-liquid flow", toff=(0, 1.1))
    arrow("reactor", "r", "pdn", "b", rad=0.25)
    arrow("reactor", "r", "warm", "l", text="to warm line", toff=(0, 1.0))
    arrow("warm", "r", "bpr", "l")
    arrow("bpr", "b", "vent", "t")
    arrow("pup", "b", "reactor", "t", color="#7f7f7f", ls="--", lw=0.9)
    arrow("pdn", "b", "warm", "t", color="#7f7f7f", ls="--", lw=0.9)
    # ---- thermal ----
    box("psu", 1, 12, 15, 6.5, "DC power supply\n(Lavolta BPS-305 seen in the\nlab; role UNVERIFIED)", "unk")
    box("ctl", 1, 22, 15, 7, "TEC controller\n(TE Technology software seen;\nmodel / protocol unidentified)", "unk")
    box("tec", 20, 22, 15, 7, "TEC modules (3-4 x 15 x 15 mm)\nNOT SELECTED; compression\npath undesigned", "cad")
    box("pt", 20, 12, 15, 6.5, "PT100 x3 on the rail\n(rail temperature,\nNOT fluid temperature)", "cad")
    box("plate", 38.5, 22, 13, 7, "Hot-side liquid\ncold plate\n(CAD envelope)", "cad")
    box("chil", 55, 22, 13, 7, "Coolant pump / chiller\n(not selected)", "unk")
    arrow("psu", "t", "ctl", "b")
    arrow("ctl", "r", "tec", "l", text="drive current", toff=(0, 1.0))
    arrow("pt", "t", "ctl", "r", color="#d62728", rad=0.3, text="feedback", toff=(0, 0.8))
    arrow("tec", "r", "plate", "l", color="#e07b00", text="heat", toff=(0, 1.0))
    arrow("tec", "t", "reactor", "b", color="#e07b00", rad=-0.05, text="cooling", toff=(2.2, 0.0))
    arrow("plate", "r", "chil", "l", color="#1f77b4", both=True, text="coolant out / return", toff=(0, 1.0), fs=4.6)
    # ---- purge ----
    box("n2", 71, 22, 12, 7, "Dry-N2 purge\nsupply\n(0.2 sL/min design)", "unk")
    box("enc", 86, 22, 12.5, 7, "Sealed enclosure (CAD)\nrestrictor vent and seals\nundesigned", "cad")
    arrow("n2", "r", "enc", "l", text="purge", toff=(0, 1.0))
    arrow("enc", "t", "reactor", "r", color="#7f7f7f", ls="--", lw=0.9, rad=0.2)
    # ---- optics and data ----
    box("raman", 1, 1.2, 25, 8, "Raman microscope (HORIBA LabRAM HR Evolution: historical;\nLabSpec 6 observed). 10x MPlanN primary, 50x LCPLN50XIR\nprovisional. Laser selection 532 / 633 / 785 nm: software option", "hist", fs=5.0)
    box("cam", 28.5, 1.2, 20, 8, "Video camera + relay (UNIDENTIFIED)\nreflected / transmitted illumination\n(transmitted path not designed)", "unk", fs=5.0)
    box("daq", 51, 1.2, 25, 8, "Data acquisition and logging\nLabSpec 6, camera software, P / T / flow logs\n(synchronisation UNVERIFIED; no Python control assumed)", "unk", fs=5.0)
    box("lid", 78, 1.2, 20.5, 8, "Optical lid, window and cover\n(CAD): 30 x 8 mm preliminary opening;\nobjective looks down through the lid", "cad", fs=5.0)
    arrow("raman", "t", "reactor", "b", color="#7b3294", rad=0.0, text="objective views the capillary", toff=(-9, 2.5), fs=4.8)
    arrow("cam", "t", "reactor", "b", color="#7b3294", rad=-0.1)
    arrow("lid", "t", "enc", "b", color="#7f7f7f", ls="--", lw=0.9)
    arrow("raman", "r", "cam", "l", color="#7b3294", both=True)
    arrow("cam", "r", "daq", "l", color="#7b3294")
    arrow("pt", "b", "daq", "l", color="#d62728", ls="--", lw=0.9, rad=-0.15)
    ax.text(2, 31.2, "THERMAL: TEC + liquid-cooled hot side", fontsize=5.8, color="#1f4e79", fontweight="bold")
    ax.text(2, 11.0 - 1.6, "", fontsize=5)
    ax.text(70.5, 31.2, "PURGE", fontsize=5.8, color="#1f4e79", fontweight="bold")
    ax.text(1, 56.8, "FLUID PATH", fontsize=5.8, color="#1f4e79", fontweight="bold")
    ax.text(1, 10.2, "OPTICS, VIDEO AND DATA", fontsize=5.8, color="#1f4e79", fontweight="bold")
    fig.savefig(png, dpi=200)
    fig.savefig(pdf, dpi=200)
    plt.close(fig)
    return png


if __name__ == "__main__":
    print(build())
