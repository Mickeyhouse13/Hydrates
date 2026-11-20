"""Render the owner-approved standalone-platform assembly boundary."""
from __future__ import annotations

import argparse
import pathlib

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle


def box(ax, x, y, width, height, color, title, detail, edge="#223047"):
    patch = FancyBboxPatch(
        (x, y), width, height,
        boxstyle="round,pad=0.025,rounding_size=0.07",
        facecolor=color, edgecolor=edge, linewidth=1.5,
    )
    ax.add_patch(patch)
    ax.text(x + width / 2, y + height * 0.62, title, ha="center", va="center", fontsize=10, fontweight="bold")
    ax.text(x + width / 2, y + height * 0.26, detail, ha="center", va="center", fontsize=8, color="#34465d")
    return patch


def render(output: pathlib.Path) -> None:
    fig, (left, right) = plt.subplots(1, 2, figsize=(16, 9), gridspec_kw={"width_ratios": [1.12, 0.88]})
    fig.patch.set_facecolor("#f4f7fb")
    fig.suptitle("Custom CAP500-like modular assembly - standalone platform boundary", fontsize=19, fontweight="bold", color="#17263a")

    left.set_xlim(0, 10)
    left.set_ylim(0, 10)
    left.axis("off")
    left.set_title("Exploded functional stack (conceptual, not to scale)", fontsize=13, fontweight="bold", pad=12)

    box(left, 1.25, 0.55, 7.5, 0.65, "#cbd3df", "HORIBA microscope stage", "measured mounting interface still required")
    box(left, 1.05, 1.55, 7.9, 1.10, "#6e9bc8", "STANDALONE PLATFORM CHASSIS", "mount + optical opening + reusable receiver gaps only")
    left.add_patch(Rectangle((4.03, 1.58), 1.94, 0.18, facecolor="#f4f7fb", edgecolor="#23354d", linestyle="--", linewidth=1.2))
    left.text(5.0, 1.67, "original heat-sink receiver", ha="center", va="center", fontsize=6.5, fontweight="bold")

    box(left, 3.1, 3.12, 3.8, 0.82, "#5ab9bd", "40 x 80 WATER-COOLING BLOCK", "purchased reference - insert only - do not redesign")
    box(left, 3.42, 4.48, 3.16, 0.48, "#e7a251", "MARLOW TR060-6.5-40 TEC", "purchased reference component - do not redesign")
    box(left, 2.85, 5.48, 4.3, 0.66, "#c77a48", "REMOVABLE SPREADER / COLD RAIL", "separate machined thermal part")
    box(left, 2.2, 6.62, 5.6, 0.72, "#83b77b", "CAPILLARY CARTRIDGE", "replaceable, aligned to platform datums")
    box(left, 2.45, 7.82, 5.1, 0.68, "#b8d8e8", "WINDOW + SERVICE LID", "separate optical and purge components")

    for y0, y1 in ((2.68, 3.1), (3.97, 4.46), (4.98, 5.46), (6.17, 6.60), (7.37, 7.80)):
        left.add_patch(FancyArrowPatch((5, y0), (5, y1), arrowstyle="-|>", mutation_scale=12, color="#53657a", linewidth=1.2))

    box(left, 0.02, 1.66, 0.78, 0.86, "#b49bd4", "INLET\nSLEEVE", "insert")
    box(left, 9.20, 1.66, 0.78, 0.86, "#b49bd4", "OUTLET\nSLEEVE", "insert")
    left.add_patch(FancyArrowPatch((0.82, 2.08), (1.03, 2.08), arrowstyle="-|>", mutation_scale=12, color="#6c4c8d"))
    left.add_patch(FancyArrowPatch((9.18, 2.08), (8.97, 2.08), arrowstyle="-|>", mutation_scale=12, color="#6c4c8d"))
    left.text(5.0, 2.83, "capillary / connector entry-exit ends", ha="center", va="center", fontsize=8, color="#4f6d43", fontweight="bold")
    left.text(5, 9.22, "Assembled outcome: compact optical access + capillary support + thermal control + serviceability", ha="center", fontsize=9.5, color="#1f516d")

    right.set_xlim(0, 10)
    right.set_ylim(0, 10)
    right.axis("off")
    right.set_title("Part ownership and release boundary", fontsize=13, fontweight="bold", pad=12)

    box(right, 0.55, 7.05, 8.9, 1.45, "#d8e8f6", "PLATFORM PART CONTAINS", "microscope mount | optical opening | heat-sink receiver | connector-sleeve gaps | clamp reactions")
    box(right, 0.55, 4.80, 8.9, 1.55, "#eee3f5", "SEPARATE ASSEMBLY PARTS", "purchased water block + TEC | spreader | cartridge | sleeves | fittings | hoses | lid/window")
    box(right, 0.55, 2.70, 8.9, 1.40, "#f8e6cf", "REFERENCE DIMENSIONS", "water block 40 x 80 x 12 mm nominal (vendor) | TR060 body 40.13 +/- 0.64 mm (manufacturer)")
    box(right, 0.55, 0.58, 8.9, 1.42, "#f2d7d3", "NOT YET RELEASED", "HORIBA mount | pocket clearances | nozzle sweep | exact TEC suffix | clamp preload | stack height")

    for y0, y1 in ((7.0, 6.38), (4.76, 4.13), (2.66, 2.03)):
        right.add_patch(FancyArrowPatch((5, y0), (5, y1), arrowstyle="-|>", mutation_scale=13, color="#596b80", linewidth=1.2))

    fig.text(0.5, 0.025, "PLANNING IMAGE ONLY - accessory solids are not fused into the platform - not fabrication-ready, thermally validated, or pressure-authorized", ha="center", fontsize=10, fontweight="bold", color="#a23c2d")
    fig.tight_layout(rect=(0.02, 0.055, 0.98, 0.93))
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=180, facecolor=fig.get_facecolor())
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("output_png", type=pathlib.Path)
    args = parser.parse_args()
    render(args.output_png)


if __name__ == "__main__":
    main()
