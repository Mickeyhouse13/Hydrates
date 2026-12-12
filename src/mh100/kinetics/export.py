"""Export pipeline for Kinetics & Figure Studio figures: CSV (raw numbers), SVG/PNG/PDF
(rendered plot), and a metadata JSON that carries the same provenance notes shown in the
UI, so a figure taken out of the app is never separated from where its numbers came from.
"""
from __future__ import annotations

import csv
import io

from mh100._lazy import lazy

plt = lazy("matplotlib.pyplot")  # the Agg backend is chosen on first use

SUPPORTED_FORMATS = ("csv", "svg", "png", "pdf", "json")


class ExportError(ValueError):
    pass


def to_csv(fig_data: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    if "series" in fig_data:
        w.writerow(["series", "x", "y", "provenance"])
        for s in fig_data["series"]:
            prov = s.get("provenance", "")
            for x, y in zip(s["x"], s["y"]):
                w.writerow([s["name"], x, y, prov])
    elif "rows" in fig_data:
        rows = fig_data["rows"]
        if rows:
            keys = sorted({k for r in rows for k in r})
            w.writerow(keys)
            for r in rows:
                w.writerow([r.get(k, "") for k in keys])
    else:
        raise ExportError(f"figure '{fig_data.get('fig_id')}' has no series/rows data to export")
    return buf.getvalue()


def _render_figure(fig_data: dict):
    fig, ax = plt.subplots(figsize=(7, 4.5))
    series = fig_data.get("series", [])
    for s in series:
        style = s.get("style", "line")
        if style == "points":
            ax.plot(s["x"], s["y"], "o", label=s["name"], markersize=4)
        elif style == "marker":
            ax.plot(s["x"], s["y"], "*", label=s["name"], markersize=14)
        else:
            ax.plot(s["x"], s["y"], label=s["name"])
    ax.set_title(fig_data.get("title", fig_data.get("fig_id", "")))
    ax.set_xlabel(fig_data.get("x_label", ""))
    ax.set_ylabel(fig_data.get("y_label", ""))
    if series:
        ax.legend(fontsize=8)
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    return fig


def to_image(fig_data: dict, fmt: str) -> bytes:
    if fmt not in ("svg", "png", "pdf"):
        raise ExportError(f"unsupported image format '{fmt}'")
    if not fig_data.get("series"):
        raise ExportError(f"figure '{fig_data.get('fig_id')}' has no plottable series for a {fmt} export; try the csv or json export")
    fig = _render_figure(fig_data)
    buf = io.BytesIO()
    fig.savefig(buf, format=fmt)
    plt.close(fig)
    buf.seek(0)
    return buf.read()


def metadata(fig_data: dict) -> dict:
    out = {"fig_id": fig_data.get("fig_id"), "title": fig_data.get("title"), "notes": fig_data.get("notes", [])}
    if "series" in fig_data:
        out["series_provenance"] = {s["name"]: s.get("provenance", "") for s in fig_data["series"]}
    out["citation"] = "Chen, W., Pinho, B., Hartman, R. L. (2017). Lab on a Chip, 17, 3051-3060. doi:10.1039/C7LC00645D"
    return out
