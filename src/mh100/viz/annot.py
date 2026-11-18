"""Annotation helpers drawn in the same pixel space as the rasterised image (3-D points are projected with the render camera)."""
from __future__ import annotations

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

FONT = "DejaVu Sans"


def compose(img, cam, draw, png, pdf=None, title=None, subtitle=None, footer=None, size_px=None, dpi=200, dark=False):
    """dark=True: premium presentation style -- near-black page, light caption text, no white
    annotation boxes under it (the `draw` callback, if given, is responsible for its own
    dark-safe colors; the built-in engineering annotation helpers in this module assume a
    white page and are not dark-safe -- use them only with dark=False)."""
    H, W = img.shape[:2]
    face = "#0a0b0d" if dark else "white"
    title_col = "#e8ecef" if dark else "#102030"
    sub_col = "#9aa6b2" if dark else "#445566"
    foot_col = "#c99" if dark else "#6a1b1b"
    fig = plt.figure(figsize=(W / dpi, H / dpi), dpi=dpi, facecolor=face)
    ax = fig.add_axes([0, 0, 1, 1], facecolor=face)
    ax.imshow(img, extent=[0, W, H, 0], interpolation="lanczos")
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")
    if draw:
        draw(ax, cam)
    if title:
        ax.text(24, 40, title, fontsize=12.5, fontweight="bold", va="center", color=title_col)
    if subtitle:
        ax.text(24, 72, subtitle, fontsize=7.6, va="center", color=sub_col)
    if footer:
        ax.text(24, H - 20, footer, fontsize=7.4, va="center", color=foot_col)
    fig.savefig(png, dpi=dpi, facecolor=face)
    if pdf:
        fig.savefig(pdf, dpi=dpi, facecolor=face)
    plt.close(fig)


def _box(fc="white", ec="#667788", a=0.92):
    return dict(boxstyle="round,pad=0.25", fc=fc, ec=ec, lw=0.6, alpha=a)


def dim3d(ax, cam, p0, p1, text, off=(0, 0, 0), fs=7.5, color="#0b3d91", ext=True):
    """Dimension line between two 3-D points (offset by `off` in world units), with extension lines and a centred label."""
    p0, p1, off = (np.asarray(v, float) for v in (p0, p1, off))
    a, b = cam.project(np.array([p0 + off, p1 + off]))[0]
    if ext and np.linalg.norm(off) > 0:
        for p in (p0, p1):
            e0, e1 = cam.project(np.array([p, p + off]))[0]
            ax.plot([e0[0], e1[0]], [e0[1], e1[1]], color=color, lw=0.5, ls=":")
    ax.annotate("", xy=(b[0], b[1]), xytext=(a[0], a[1]), arrowprops=dict(arrowstyle="<->", color=color, lw=0.9, shrinkA=0, shrinkB=0))
    mid = (a + b) / 2
    ang = np.degrees(np.arctan2(b[1] - a[1], b[0] - a[0]))
    if ang > 90:
        ang -= 180
    if ang < -90:
        ang += 180
    ax.text(mid[0], mid[1], text, fontsize=fs, color=color, ha="center", va="center", rotation=ang, bbox=dict(fc="white", ec="none", alpha=0.85, pad=1.2))


def callout(ax, cam, anchor3d, text, xy_text, fs=7.4, color="#112233", fc="white", ec="#667788", num=None):
    a = cam.project(np.asarray(anchor3d, float)[None, :])[0][0]
    ax.annotate(text, xy=(a[0], a[1]), xytext=xy_text, fontsize=fs, color=color, ha="left" if num is None else "center", va="center",
                bbox=_box(fc, ec), arrowprops=dict(arrowstyle="-", color="#556677", lw=0.7, shrinkA=0, shrinkB=0))
    ax.plot([a[0]], [a[1]], "o", ms=2.6, color="#aa2200", zorder=6)


def numbered(ax, cam, items, W, H, top=110, bottom=70, left_x=None, right_x=None, fs=7.2, pad=110):
    """Numbered callouts in two columns just outside the object (leaders stay short).
    items: [(number, anchor3d)] or [(number, anchor3d, color)] -- color defaults to "#1f4e79" (e.g. to group
    callouts by subsystem: fluidic/thermal/electrical/optical/structural each get their own badge color)."""
    norm = [(it[0], it[1], it[2] if len(it) > 2 else "#1f4e79") for it in items]
    pts = [(n, cam.project(np.asarray(p, float)[None, :])[0][0], c) for n, p, c in norm]
    cx = np.mean([p[0] for _, p, _ in pts])
    xs = [p[0] for _, p, _ in pts]
    ys = [p[1] for _, p, _ in pts]
    left_x = left_x if left_x is not None else max(60, min(xs) - pad)
    right_x = right_x if right_x is not None else min(W - 60, max(xs) + pad)
    y0, y1 = max(top, min(ys) - 40), min(H - bottom, max(ys) + 40)
    left = sorted([(p[1], n, p, c) for n, p, c in pts if p[0] < cx])
    right = sorted([(p[1], n, p, c) for n, p, c in pts if p[0] >= cx])
    for col, side in ((left, left_x), (right, right_x)):
        k = len(col)
        if not k:
            continue
        yv = np.linspace(y0, y1, k) if k > 1 else [(y0 + y1) / 2]
        for (y, n, p, c), yl in zip(col, yv):
            ax.plot([side, p[0]], [yl, p[1]], color="#7a8896", lw=0.55, zorder=3)
            ax.plot([p[0]], [p[1]], "o", ms=2.4, color="#aa2200", zorder=6)
            ax.text(side, yl, str(n), fontsize=fs, fontweight="bold", ha="center", va="center", color="white", zorder=7,
                    bbox=dict(boxstyle="circle,pad=0.28", fc=c, ec="white", lw=0.6))


def arrow3d(ax, cam, p0, p1, color="#d62728", lw=2.0, text=None, fs=7.4, tpos=0.5, toff=(0, -14)):
    a, b = cam.project(np.array([p0, p1], float))[0]
    ax.annotate("", xy=(b[0], b[1]), xytext=(a[0], a[1]), arrowprops=dict(arrowstyle="-|>", color=color, lw=lw, mutation_scale=11))
    if text:
        m = a + (b - a) * tpos
        ax.text(m[0] + toff[0], m[1] + toff[1], text, fontsize=fs, color=color, ha="center", va="center", bbox=dict(fc="white", ec="none", alpha=0.8, pad=1))


def margin_callouts(ax, cam, items, W, H, top=120, bottom=60, col_w=330, fs=7.6):
    """Text callouts stacked in two margin columns (sorted by the anchor's vertical position) with straight leaders. items: [(anchor3d, text)]."""
    pts = [(cam.project(np.asarray(a, float)[None, :])[0][0], t) for a, t in items]
    cx = np.mean([p[0] for p, _ in pts])
    left = sorted([(p[1], p, t) for p, t in pts if p[0] < cx], key=lambda z: z[0])
    right = sorted([(p[1], p, t) for p, t in pts if p[0] >= cx], key=lambda z: z[0])
    for col, xt, ha in ((left, 30, "left"), (right, W - 30, "right")):
        k = len(col)
        if not k:
            continue
        ys = np.linspace(top, H - bottom, k) if k > 1 else [H / 2]
        for (y, p, t), yl in zip(col, ys):
            ax.annotate(t, xy=(p[0], p[1]), xytext=(xt, yl), fontsize=fs, ha=ha, va="center", color="#112233", bbox=_box(),
                        arrowprops=dict(arrowstyle="-", color="#556677", lw=0.6, shrinkA=0, shrinkB=0, relpos=(1.0 if ha == "left" else 0.0, 0.5)))
            ax.plot([p[0]], [p[1]], "o", ms=2.6, color="#aa2200", zorder=6)


class OffsetCam:
    """A render camera whose projected pixels are shifted into a larger canvas (for stacked / side-by-side panels)."""

    def __init__(self, cam, dx=0, dy=0):
        self.cam, self.dx, self.dy = cam, dx, dy
        self.size = cam.size

    def project(self, P, ss=1.0):
        px, z = self.cam.project(P, ss)
        return px + np.array([self.dx, self.dy]) * ss, z


def paste_panels(panels, canvas_size, background=255):
    """panels: [(img, x, y)] -> uint8 canvas."""
    W, H = canvas_size
    canvas = np.full((H, W, 3), background, dtype=np.uint8)
    for img, x, y in panels:
        h, w = img.shape[:2]
        canvas[y:y + h, x:x + w] = img[: H - y, : W - x] if (y + h > H or x + w > W) else img
    return canvas


def row_labels(ax, cam, items, y_px, side="top", min_gap=205, fs=6.8, x_min=40, x_max=None):
    """Labels on a horizontal row (y_px) with vertical leaders to the projected anchors; labels are spread so that they do not overlap. items: [(anchor3d, text)]."""
    pts = sorted([(cam.project(np.asarray(a, float)[None, :])[0][0], t) for a, t in items], key=lambda z: z[0][0])
    xs = []
    for p, t in pts:
        x = p[0]
        if xs and x < xs[-1] + min_gap:
            x = xs[-1] + min_gap
        xs.append(x)
    if x_max is not None and xs and xs[-1] > x_max:                    # shift the whole row left if it overflows
        d = xs[-1] - x_max
        xs = [x - d for x in xs]
    for x, (p, t) in zip(xs, pts):
        ax.annotate(t, xy=(p[0], p[1]), xytext=(x, y_px), fontsize=fs, ha="center", va="center", color="#112233", bbox=_box(),
                    arrowprops=dict(arrowstyle="-", color="#556677", lw=0.6, shrinkA=0, shrinkB=0))
        ax.plot([p[0]], [p[1]], "o", ms=2.4, color="#aa2200", zorder=6)
