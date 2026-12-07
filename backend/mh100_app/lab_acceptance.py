"""Step 8 lab-data acceptance checks. Reads files the operator provides and a downloaded run package; talks to nothing but (optionally) the
app's read-only API; never touches an instrument. Each check is parsed INDEPENDENTLY of the app's importer so it can disagree with it.

    python -m mh100_app.lab_acceptance raman     --export export.txt --package run.zip
    python -m mh100_app.lab_acceptance calibrate --marks marks.json
    python -m mh100_app.lab_acceptance speed     --package run.zip --reference ref.json [--frames-dir DIR] [--analysis ID]
                                                 [--expected-um-per-px X] [--reopened reopened.json]
Run with PYTHONPATH=backend. Every check prints PASS / FAIL with the numbers behind it; --markdown prints a block for GitHub."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import pathlib
import re
import sys
import zipfile

from . import scale_calibration as sc

K = 2.0                    # a difference is accepted when it is within K combined standard uncertainties
_NUM = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def check(name: str, ok: bool, detail: str, **data) -> dict:
    return {"name": name, "status": "PASS" if ok else "FAIL", "detail": detail, **data}


def parse_two_columns(raw: bytes) -> tuple[list[float], list[float]]:
    """A deliberately separate, minimal reader: every line whose first two fields are plain numbers is a data row."""
    text = raw.decode("utf-8-sig") if not raw.startswith((b"\xff\xfe", b"\xfe\xff")) else raw.decode("utf-16")
    xs, ys = [], []
    for line in text.splitlines():
        s = line.strip()
        if not s or s[0] in "#;":
            continue
        f = [t for t in re.split(r"[\t;, ]+", s) if t]
        if len(f) >= 2 and _NUM.match(f[0]) and _NUM.match(f[1]):
            xs.append(float(f[0]))
            ys.append(float(f[1]))
    return xs, ys


# -- 1. Raman import ------------------------------------------------------------------------------------------------

def raman(export: pathlib.Path, package: pathlib.Path) -> list[dict]:
    raw = export.read_bytes()
    src_sha = sha256(raw)
    xs, ys = parse_two_columns(raw)
    out = [check("source export readable", len(xs) >= 10, f"{len(xs)} numeric rows found in {export.name}", sha256=src_sha, n=len(xs))]
    z = zipfile.ZipFile(package)
    originals = [n for n in z.namelist() if n.startswith("evidence/raman/") and n.endswith(".original.txt")]
    match = [n for n in originals if sha256(z.read(n)) == src_sha]
    out.append(check("package preserves the original file byte-for-byte", len(match) == 1,
                     f"{len(match)} of {len(originals)} saved originals have the source SHA-256 {src_sha[:16]}…", file=match[0] if match else None))
    if not match:
        return out
    stem = match[0][: -len(".original.txt")]
    side = json.loads(z.read(stem + ".json"))
    out.append(check("sidecar records the source hash and file name", (side.get("import") or {}).get("sha256") == src_sha and bool((side.get("import") or {}).get("filename")),
                     f"sidecar sha256 {str((side.get('import') or {}).get('sha256'))[:16]}…, filename {(side.get('import') or {}).get('filename')!r}"))
    rows = list(csv.reader(io.StringIO(z.read(stem + ".csv").decode())))
    head, body = rows[0], rows[1:]
    sx, sy = [float(r[0]) for r in body], [float(r[1]) for r in body]
    same_n = len(sx) == len(xs)
    dx = max((abs(a - b) for a, b in zip(sx, xs)), default=math.inf) if same_n else math.inf
    dy = max((abs(a - b) for a, b in zip(sy, ys)), default=math.inf) if same_n else math.inf
    out.append(check("saved wavenumber and intensity equal the source", same_n and dx == 0.0 and dy == 0.0,
                     f"{len(sx)} saved vs {len(xs)} source points; max |Δ wavenumber| = {dx:g}, max |Δ intensity| = {dy:g}; columns {head}", max_dx=dx, max_dy=dy))
    hdr = {k: v for k, v in (re.split(r"\s*[=:\t]\s*", l.lstrip("#; ").strip(), maxsplit=1) for l in raw.decode("utf-8-sig", "replace").splitlines()
                              if l.strip()[:1] in "#;" and re.search(r"[=:\t]", l)) if k}
    kept = side.get("instrument_metadata") or {}
    missing = [k for k, v in hdr.items() if kept.get(k, "").strip() != v.strip().lstrip("=").strip()]
    out.append(check("instrument header lines kept as stated", not missing, f"{len(hdr)} header fields in the file; not kept verbatim: {missing or 'none'}"))
    return out


# -- 2. calibration -------------------------------------------------------------------------------------------------

def calibrate(marks_file: pathlib.Path, expected_um_per_px: float | None = None) -> list[dict]:
    m = json.loads(marks_file.read_text())
    try:
        r = sc.calibrate(m["points_px"], m["pitch_um"], m["pitch_sigma_um"], m.get("reference"))
    except sc.CalibrationError as e:
        return [check("scale from marked target features", False, str(e))]
    out = [check("scale from marked target features", True,
                 f"{r['um_per_px']:.5f} ± {r['um_per_px_sigma']:.5f} µm/px from {r['n_marks']} marks at {r['pitch_um']} ± {r['pitch_sigma_um']} µm "
                 f"(marks {r['sigma_from_marks_um_per_px']:.5f}, target {r['sigma_from_target_um_per_px']:.5f})", result=r),
           check("a calibration reference is stated", r["usable_as_verified_scale"], f"reference: {r['calibration_reference']!r}")]
    if expected_um_per_px is not None:
        d = r["um_per_px"] - expected_um_per_px
        out.append(check("agrees with the objective's nominal scale", abs(d) <= K * r["um_per_px_sigma"],
                         f"difference {d:+.5f} µm/px against nominal {expected_um_per_px}; limit {K:g}σ = {K * r['um_per_px_sigma']:.5f}"))
    return out


# -- 3. known-speed recovery ----------------------------------------------------------------------------------------

def speed(package: pathlib.Path, reference: dict, frames_dir: pathlib.Path | None = None, analysis_id: int | None = None,
          expected_um_per_px: float | None = None, reopened: dict | None = None) -> list[dict]:
    z = zipfile.ZipFile(package)
    names = z.namelist()
    metas = sorted(n for n in names if re.fullmatch(r"run/front_propagation/analysis_\d+\.json", n))
    if analysis_id is not None:
        metas = [n for n in metas if n.endswith(f"analysis_{analysis_id}.json")]
    if len(metas) != 1:
        return [check("one saved analysis in the package", False, f"{len(metas)} analyses match; pass --analysis to choose one")]
    meta = json.loads(z.read(metas[0]))
    aid = meta["id"]
    ph = meta["physical"]
    out = [check("one saved analysis in the package", True, f"analysis #{aid} ({metas[0]})")]
    if not ph or not ph.get("available"):
        return out + [check("the analysis reports a physical rate", False, "; ".join((ph or {}).get("reasons") or ["no fit"]))]
    v, s_tot = ph["v_um_s"], ph["sigma_total_um_s"]
    vr, sr = float(reference["speed_um_s"]), float(reference.get("speed_sigma_um_s", 0.0))
    d = v - vr
    comb = math.hypot(s_tot, sr)
    out.append(check("fitted rate agrees with the independent reference", abs(d) <= K * comb,
                     f"fitted {v:.3f} ± {s_tot:.3f} µm/s (fit {ph['sigma_fit_um_s']:.3f}, scale {ph['sigma_cal_um_s']:.3f}); reference {vr:.3f} ± {sr:.3f} µm/s "
                     f"({reference.get('method', 'method not stated')}); difference {d:+.3f} µm/s ({100 * d / vr:+.2f} %), combined σ {comb:.3f}, "
                     f"limit {K:g}σ = {K * comb:.3f}", difference_um_s=d, combined_sigma_um_s=comb, fitted_um_s=v, fitted_sigma_um_s=s_tot))
    out.append(check("scale, uncertainty and calibration reference are recorded", bool(ph.get("calibration_reference")) and ph.get("um_per_px", 0) > 0 and ph.get("um_per_px_sigma") is not None,
                     f"{ph.get('um_per_px')} ± {ph.get('um_per_px_sigma')} µm/px, reference {ph.get('calibration_reference')!r}"))
    if expected_um_per_px is not None:
        dd = ph["um_per_px"] - expected_um_per_px
        out.append(check("recorded scale equals the calibrated scale", abs(dd) <= 1e-9 + 1e-6 * expected_um_per_px, f"recorded {ph['um_per_px']}, calibrated {expected_um_per_px} (Δ {dd:+.2e})"))
    # points and source frames
    pts_csv = f"run/front_propagation/analysis_{aid}_points.csv"
    rows = list(csv.DictReader(io.StringIO(z.read(pts_csv).decode()))) if pts_csv in names else []
    fit_rows = [r for r in rows if r["in_fit"] == "yes"]
    ids = [r["frame_id"] for r in fit_rows]
    out.append(check("exported points match the analysis", bool(rows) and ids == meta["fit_frame_ids"] and len(rows) == len(meta["points"])
                     and all(abs(float(r["position_px"]) - p["position_px"]) < 1e-9 for r, p in zip(rows, meta["points"])),
                     f"{len(rows)} points, {len(fit_rows)} in the fit; fit frames {ids}"))
    bad, checked = [], 0
    for fid in ids:
        path = f"evidence/{fid}"
        side = f"evidence/{fid.rsplit('.', 1)[0]}.json"
        if path not in names or side not in names:
            bad.append(f"{fid}: not in the package")
            continue
        recorded = (json.loads(z.read(side)).get("import") or {})
        got = sha256(z.read(path))
        checked += 1
        if got != recorded.get("sha256"):
            bad.append(f"{fid}: package bytes do not match the recorded hash")
        if frames_dir is not None:
            orig = pathlib.Path(frames_dir) / str(recorded.get("filename"))
            if not orig.is_file():
                bad.append(f"{fid}: original file {recorded.get('filename')!r} not found in {frames_dir}")
            elif sha256(orig.read_bytes()) != got:
                bad.append(f"{fid}: differs from the file you provided ({recorded.get('filename')})")
    out.append(check("source frames in the package are the original files", not bad and checked == len(ids) > 0,
                     f"{checked} of {len(ids)} fit frames verified by SHA-256" + (f" against {frames_dir}" if frames_dir else " (hash recorded at import only; no --frames-dir)")
                     + (f"; problems: {bad}" if bad else "")))
    if reopened is not None:
        rows_api = [a for a in reopened.get("analyses", []) if a["id"] == aid]
        same = len(rows_api) == 1 and rows_api[0]["result"]["physical"] == meta["physical"] and rows_api[0]["result"]["interval"] == meta["interval"]
        out.append(check("reopened analysis equals the exported one", same, f"analysis #{aid} read back from the app: {'identical rate, uncertainty and interval' if same else 'DIFFERS or missing'}"))
    return out


def markdown(title: str, results: list[dict]) -> str:
    lines = [f"### {title}", "", "| Check | Result | Detail |", "|---|---|---|"]
    lines += [f"| {r['name']} | **{r['status']}** | {r['detail'].replace('|', '/')} |" for r in results]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="mh100_app.lab_acceptance", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("raman"); a.add_argument("--export", required=True, type=pathlib.Path); a.add_argument("--package", required=True, type=pathlib.Path)
    c = sub.add_parser("calibrate"); c.add_argument("--marks", required=True, type=pathlib.Path); c.add_argument("--expected-um-per-px", type=float)
    s = sub.add_parser("speed"); s.add_argument("--package", required=True, type=pathlib.Path); s.add_argument("--reference", required=True, type=pathlib.Path)
    s.add_argument("--frames-dir", type=pathlib.Path); s.add_argument("--analysis", type=int); s.add_argument("--expected-um-per-px", type=float)
    s.add_argument("--reopened", type=pathlib.Path, help="JSON of GET /api/portal/runs/<run>/front-analyses, saved after reopening the analysis")
    for sp in (a, c, s):
        sp.add_argument("--markdown", action="store_true")
    ns = p.parse_args(argv)
    if ns.cmd == "raman":
        res, title = raman(ns.export, ns.package), "Check 1 — Raman import"
    elif ns.cmd == "calibrate":
        res, title = calibrate(ns.marks, ns.expected_um_per_px), "Check 2 — image calibration"
    else:
        res = speed(ns.package, json.loads(ns.reference.read_text()), ns.frames_dir, ns.analysis, ns.expected_um_per_px,
                    json.loads(ns.reopened.read_text()) if ns.reopened else None)
        title = "Check 3 — known-speed recovery"
    print(markdown(title, res) if ns.markdown else "\n".join(f"{r['status']}  {r['name']}: {r['detail']}" for r in res))
    return 0 if all(r["status"] == "PASS" for r in res) else 1


if __name__ == "__main__":
    sys.exit(main())
