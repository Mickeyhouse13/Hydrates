"""Extract the manufacturer performance curves of the Same Sky CP50141 / CP35147 / CP20151 Peltier modules from the official datasheet PDFs (vector graphics, page 3).

This tool needs PyMuPDF (`pip install pymupdf`), which is NOT a project dependency: run it once in a throw-away environment and commit its OUTPUT
(config/tec_curves/*.csv + extraction_report.json). The PDFs are not stored in the repository; their SHA-256 and URLs are recorded.

Two drawing styles occur on page 3 and are both handled WITHOUT image digitisation:
  * CP50 / CP35: each curve is a chain of separate *filled outlines*, one per straight segment; the segment end-points (cap centres) are the manufacturer's plotted vertices.
  * CP20: curves are *stroked straight lines* (Q lines are drawn beyond the frame and clipped; V lines are two-point segments).
Axis calibration uses the thin gridlines (PDF points) paired with the tick-label text: vertical gridlines <-> dT = 70..10 K (dT = 0 at the right frame edge; the CP20 tick labels
are not text, the 10 K spacing was confirmed by rendering the axis), horizontal gridlines <-> the left-axis labels of the two stacked families (voltage on top, heat pumped Q below).

    python tools/extract_tec_curves.py <dir with cp50.pdf cp35.pdf cp20.pdf> [out_dir]
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import pathlib
import re
import sys

import pymupdf

MODULES = {"cp50": "CP50141", "cp35": "CP35147", "cp20": "CP20151"}
URLS = {"cp50": "https://www.sameskydevices.com/product/resource/cp50.pdf", "cp35": "https://www.sameskydevices.com/product/resource/cp35.pdf", "cp20": "https://www.sameskydevices.com/product/resource/cp20.pdf"}
PAGE = 3


def _fit(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    a = my - b * mx
    return a, b, max(abs(y - (a + b * x)) for x, y in zip(xs, ys))


def _panels(page):
    titles = []
    for b in page.get_text("blocks"):
        m = re.search(r"(CP\w+) PERFORMANCE \(Th=(\d+)", b[4].replace("\n", " "))
        if m:
            titles.append((b[1], b[3], m.group(1), int(m.group(2))))
    titles.sort()
    return [{"module": mod, "Th": th, "y0": y1, "y1": (titles[i + 1][0] if i + 1 < len(titles) else page.rect.y1 - 40)} for i, (y0, y1, mod, th) in enumerate(titles)]


def _gridlines(drawings, y0, y1):
    """Thin vertical/horizontal gridlines inside the panel, from filled rectangles (CP50/CP35) or from stroked lines (CP20)."""
    v, h = [], []
    for d in drawings:
        for it in d["items"]:
            if it[0] == "re":
                r = it[1]
                if r.width < 0.4 and r.height > 100 and y0 <= r.y0 <= y1:
                    v.append((r.x0 + r.x1) / 2)
                if r.height < 0.4 and r.width > 200 and y0 <= r.y0 <= y1:
                    h.append((r.y0 + r.y1) / 2)
            elif it[0] == "l" and d["type"] == "s" and (d.get("width") or 9) < 0.2:
                p, q = it[1], it[2]
                if abs(p.x - q.x) < 0.05 and abs(p.y - q.y) > 100 and y0 <= min(p.y, q.y) <= y1:
                    v.append(p.x)
                if abs(p.y - q.y) < 0.05 and abs(p.x - q.x) > 200 and y0 <= p.y <= y1:
                    h.append(p.y)
    return sorted(set(round(x, 2) for x in v)), sorted(set(round(y, 2) for y in h))


def _calibrate(words, vlines, hlines, y0, y1):
    ws = [w for w in words if y0 <= (w[1] + w[3]) / 2 <= y1]
    rows = {}
    for w in ws:
        if re.fullmatch(r"\d+", w[4]) and int(w[4]) in range(0, 71, 10):
            rows.setdefault(round(w[1] / 3), []).append(w)
    xrow = sorted(max(rows.values(), key=len), key=lambda w: w[0]) if rows else []
    labels = [70, 60, 50, 40, 30, 20, 10]
    text_ok = [int(w[4]) for w in xrow] == [70, 60, 50, 40, 30, 20, 10, 0]
    if text_ok:
        chosen = []
        for w, lb in zip(xrow[:7], labels):
            xc = (w[0] + w[2]) / 2
            near = min(vlines, key=lambda x: abs(x - xc))
            if abs(near - xc) > 6:
                raise RuntimeError(f"no gridline near tick label {lb}")
            chosen.append(near)
    else:
        if len(vlines) < 7:
            raise RuntimeError(f"cannot calibrate x: {len(vlines)} vertical gridlines")
        chosen = sorted(vlines)[:-1][-7:]                    # drop the right frame edge (dT = 0); the next seven are dT = 70 ... 10 K; spacing must be uniform
        sp = [b - a for a, b in zip(chosen, chosen[1:])]
        if max(sp) - min(sp) > 1.0:
            raise RuntimeError(f"gridline spacing not uniform: {sp}")
    ax, bx, rx = _fit(labels, chosen)
    xmin = min(chosen) - 40
    lab = sorted(((w[1] + w[3]) / 2, float(w[4])) for w in ws if re.fullmatch(r"\d+(\.\d+)?", w[4]) and w[2] < xmin + 40 and w[0] > 60)
    fams, cur = [], [lab[0]]
    for a, b in zip(lab, lab[1:]):
        if b[1] > a[1]:
            fams.append(cur)
            cur = [b]
        else:
            cur.append(b)
    fams.append(cur)
    if len(fams) != 2:
        raise RuntimeError(f"expected two label families, found {len(fams)}: {fams}")
    cal = {}
    for name, fam in zip(("V", "Q"), fams):
        snapped, loose = [], []
        for yc, val in fam:
            near = [h for h in hlines if abs(h - yc) < 5]
            (snapped if near else loose).append((val, min(near, key=lambda h: abs(h - yc)) if near else yc))
        pts = snapped if len(snapped) >= 3 else snapped + loose        # prefer gridline positions; a label without a gridline (the '0') is only used when needed
        a, b, r = _fit([p[0] for p in pts], [p[1] for p in pts])
        cal[name] = {"a": a, "b": b, "resid_pt": r, "labels": [p[0] for p in pts]}
    cal["x"] = {"a": ax, "b": bx, "resid_pt": rx, "dT_per_pt": 1 / abs(bx), "x_tick_labels_were_text": text_ok, "x_right_edge_pt": ax}
    currents = sorted({float(m.group(1)) for w, nxt in zip(ws, ws[1:]) for m in [re.fullmatch(r"(\d+(?:\.\d+)?)", w[4])] if m and nxt[4] == "A"})
    return cal, currents


def _outline_pieces(drawings, y0, y1):
    """CP50/CP35 style: filled outlines of straight segments -> (start, end) centres, de-duplicated."""
    pieces = []
    for d in drawings:
        if d["type"] != "f" or len(d["items"]) != 6 or d["items"][0][0] != "l" or not (y0 <= d["rect"].y0 and d["rect"].y1 <= y1 + 1):
            continue
        ls = [it for it in d["items"] if it[0] == "l"]
        if len(ls) != 2:
            continue
        a0, a1, b0, b1 = ls[0][1], ls[0][2], ls[1][1], ls[1][2]
        s, e = ((a0.x + b1.x) / 2, (a0.y + b1.y) / 2), ((a1.x + b0.x) / 2, (a1.y + b0.y) / 2)
        if e[0] < s[0]:
            s, e = e, s
        if any(abs(s[0] - p[0][0]) < 0.3 and abs(s[1] - p[0][1]) < 0.3 and abs(e[0] - p[1][0]) < 0.3 and abs(e[1] - p[1][1]) < 0.3 for p in pieces):
            continue
        pieces.append((s, e))
    chains, used = [], [False] * len(pieces)
    for i, (s, e) in enumerate(pieces):
        if used[i]:
            continue
        chain, used[i], grew = [s, e], True, True
        while grew:
            grew = False
            for j, (s2, e2) in enumerate(pieces):
                if used[j]:
                    continue
                if math.hypot(s2[0] - chain[-1][0], s2[1] - chain[-1][1]) < 0.8:
                    chain.append(e2); used[j] = True; grew = True
                elif math.hypot(e2[0] - chain[0][0], e2[1] - chain[0][1]) < 0.8:
                    chain.insert(0, s2); used[j] = True; grew = True
        chains.append(chain)
    return chains


def _stroke_lines(drawings, y0, y1):
    """CP20 style: heavy near-black straight strokes (Q lines drawn beyond the frame; V lines). Returns two-point chains."""
    out = []
    for d in drawings:
        if d["type"] != "s" or (d.get("width") or 0) < 1.0 or not d.get("color") or max(d["color"]) > 0.3:
            continue
        for it in d["items"]:
            if it[0] != "l":
                continue
            p, q = it[1], it[2]
            right = p if p.x > q.x else q                    # the ΔT = 0 end lies inside the frame; the far end of a Q line is drawn outside it (clipped)
            if not (y0 <= right.y <= y1):
                continue
            if abs(p.y - q.y) < 0.05:
                continue                                    # flat line = the V = 0 baseline, not a curve
            out.append(sorted([(p.x, p.y), (q.x, q.y)]))
    return out


def extract_panel(page, panel):
    y0, y1 = panel["y0"], panel["y1"]
    drawings = page.get_drawings()
    vlines, hlines = _gridlines(drawings, y0, y1)
    cal, currents = _calibrate(page.get_text("words"), vlines, hlines, y0, y1)
    ax, bx = cal["x"]["a"], cal["x"]["b"]
    y_v0 = cal["V"]["a"]
    style = "outline"
    chains = _outline_pieces(drawings, y0, y1)
    if not chains:
        style = "stroke"
        chains = _stroke_lines(drawings, y0, y1)
    dropped, out = [], {"V": [], "Q": []}
    for ch in chains:
        ym = sum(p[1] for p in ch) / len(ch)
        yr = max(ch, key=lambda p: p[0])[1]
        fam = "V" if (yr < y_v0 - 1.0) else "Q"
        if max(p[1] for p in ch) - min(p[1] for p in ch) < 0.3:
            dropped.append({"region": fam, "y_pt": round(ym, 2), "value_at_y": round((ym - cal[fam]["a"]) / cal[fam]["b"], 3)})
            continue
        out[fam].append(ch)
    val = lambda fam, y: (y - cal[fam]["a"]) / cal[fam]["b"]
    res = {"calibration": cal, "currents": currents, "curves": {}, "dropped_flat_lines": dropped, "style": style}
    for fam in ("V", "Q"):
        chs = sorted(out[fam], key=lambda ch: val(fam, max(ch, key=lambda p: p[0])[1]))
        if len(chs) != len(currents):
            desc = [[(round(p[0], 1), round(p[1], 1)) for p in ch] for ch in chs]
            raise RuntimeError(f"{panel['module']} Th={panel['Th']} {fam}: {len(chs)} curves vs {len(currents)} current labels {currents}; chains {desc}")
        for I, ch in zip(currents, chs):
            pts = []
            for x, y in ch:
                dt = (x - ax) / bx
                pts.append((dt, val(fam, y)))
            if style == "stroke" and fam == "Q":
                # the Q line is drawn beyond the frame: keep dT >= 0 and Q >= 0 (replace the clipped end by the zero crossing)
                (d0, q0), (d1, q1) = sorted(pts)
                slope = (q1 - q0) / (d1 - d0)
                dt_zero = d0 - q0 / slope
                pts = [(max(d0, 0.0), q0 + slope * (max(d0, 0.0) - d0)), (dt_zero, 0.0)]
            res["curves"].setdefault(fam, {})[I] = sorted((round(dt, 3), round(v, 4)) for dt, v in pts)
    return res


def main(pdf_dir, out_dir):
    pdf_dir, out_dir = pathlib.Path(pdf_dir), pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {"tool": "tools/extract_tec_curves.py (PyMuPDF %s)" % pymupdf.VersionBind, "modules": {}}
    for key, model in MODULES.items():
        pdf = pdf_dir / f"{key}.pdf"
        page = pymupdf.open(str(pdf))[PAGE - 1]
        rows, entry = [], {"model": model, "pdf_url": URLS[key], "pdf_sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(), "page": PAGE, "panels": {}}
        for panel in _panels(page):
            if panel["module"] != model:
                continue
            r = extract_panel(page, panel)
            c = r["calibration"]
            unc = {"dT_K": (0.1 + c["x"]["resid_pt"]) * c["x"]["dT_per_pt"], "V_V": (0.1 + c["V"]["resid_pt"]) / abs(c["V"]["b"]), "Q_W": (0.1 + c["Q"]["resid_pt"]) / abs(c["Q"]["b"])}
            entry["panels"][str(panel["Th"])] = {"drawing_style": r["style"], "calibration": {k: ({kk: (round(vv, 5) if isinstance(vv, float) else vv) for kk, vv in v.items()}) for k, v in c.items()},
                                                 "currents_A": r["currents"], "uncertainty_estimate": {k: round(v, 4) for k, v in unc.items()}, "dropped_flat_lines": r["dropped_flat_lines"]}
            for fam, qty in (("Q", "Q_W"), ("V", "V_V")):
                for I, pts in r["curves"][fam].items():
                    for dt, v in pts:
                        rows.append({"module": model, "Th_C": panel["Th"], "quantity": qty, "current_A": I, "dT_K": dt, "value": v, "source_pdf": pdf.name, "source_url": URLS[key], "source_page": PAGE,
                                     "method": ("PDF vector polyline vertex" if r["style"] == "outline" else "PDF vector straight-line end point (Q: zero crossing computed on the drawn line)") + "; gridline-calibrated",
                                     "u_value_est": round(unc[qty], 4), "u_dT_est_K": round(unc["dT_K"], 4)})
        with open(out_dir / f"{model}_curves.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        report["modules"][model] = entry
        print(model, "rows", len(rows))
    (out_dir / "extraction_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "config/tec_curves")
