"""Stage humidity bench report, built from exported run packages (the Experimental Portal's "Download package").

    python -m mh100_app.bench_report RUN1.zip RUN2.zip ... --out bench_report.md
        [--min-margin-k 2] [--max-sample-delta-k 0.5]

Reads only the packages: run/run.json, run/lab_channels.csv, run/timing.csv, run/timing_summary.json and
run/notes.json. It never opens the data folder or an instrument. What a run did not record is written as
"not recorded"; a criterion without an agreed tolerance is "not assessed", never passed.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import statistics
import sys
import zipfile
from pathlib import Path

PROBES = {1: "block surface (s1)", 2: "surface 2 (s2)", 3: "surface 3 (s3)"}
NOT_RECORDED = "not recorded"
UNTESTED = [
    "Firmware compiled for and flashed to the UNO R4 Minima",
    "Valve, driver and supply ratings checked against the parts actually bought",
    "PT100 offset checked at 0 °C (ice point)",
    "Auto mode through a full cool-down, hold and warm-up on hardware",
    "Pressurized operation (the first test is an unpressurized dummy run with process CO2 isolated)",
]


def _float(v: str | None) -> float | None:
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


def load(path: Path) -> dict:
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        read = lambda n: z.read(n).decode("utf-8") if n in names else None
        run = json.loads(read("run/run.json") or "{}")
        channels = list(csv.DictReader(io.StringIO(read("run/lab_channels.csv") or "")))
        timing = list(csv.DictReader(io.StringIO(read("run/timing.csv") or "")))
        summary = json.loads(read("run/timing_summary.json") or "null")
        notes = json.loads(read("run/notes.json") or "[]")
    series: dict[str, list[tuple[float, float]]] = {}
    for r in channels:
        t, v = _float(r.get("t_run_s")), _float(r.get("value"))
        if r.get("quality") == "ok" and t is not None and v is not None:
            series.setdefault(r["channel"], []).append((t, v))
    return {"path": path, "run": run, "series": series, "timing": timing, "summary": summary, "notes": notes}


def _nearest(points: list[tuple[float, float]], t: float, within: float = 1.0) -> float | None:
    best = min(points, key=lambda p: abs(p[0] - t), default=None)
    return best[1] if best is not None and abs(best[0] - t) <= within else None


def frost(r: dict, min_margin: float | None) -> dict:
    s = r["series"]
    margin = s.get("stage_min_margin_k") or []
    dry = s.get("purge_dry") or []
    flow = [v for _, v in s.get("purge_slpm") or []]
    valve = s.get("purge_valve_cmd") or []
    open_flow = [v for t, v in s.get("purge_slpm") or [] if _nearest(valve, t) == 1]
    if margin:
        t_min, low = min(margin, key=lambda p: p[1])
        probe = _nearest(s.get("stage_margin_probe") or [], t_min)
    else:
        t_min = low = probe = None
    verdict = ("not assessed (no tolerance agreed)" if min_margin is None else NOT_RECORDED if low is None
               else "PASS" if low >= min_margin else "FAIL")
    events = [e for e in r["timing"] if e.get("row") == "event"]
    faults = [e for e in events if e.get("channel_or_event") == "purge_fault"]
    return {"min_margin_k": low, "at_s": t_min, "probe": PROBES.get(int(probe)) if probe else None,
            "dry_fraction": sum(v == 1 for _, v in dry) / len(dry) if dry else None,
            "flow_open_median": statistics.median(open_flow) if open_flow else None,
            "flow_open_min": min(open_flow) if open_flow else None, "flow_max": max(flow) if flow else None,
            "faults": [f"{e['t_run_s']} s {e.get('value') or ''}".strip() for e in faults], "verdict": verdict}


def temperature_impact(r: dict, max_delta: float | None) -> dict:
    """The independent sample-location probe (surface 2) against the block surface and the TE controller's sensor."""
    s = r["series"]
    sample, block, te = s.get("stage_surface_2_c") or [], s.get("stage_block_surface_c") or [], s.get("te_control_temp_c") or []
    d_block = [v - b for t, v in sample if (b := _nearest(block, t)) is not None]
    d_te = [v - c for t, v in sample if (c := _nearest(te, t)) is not None]
    worst = max((abs(d) for d in d_block), default=None)
    verdict = ("not assessed (no tolerance agreed)" if max_delta is None else NOT_RECORDED if worst is None
               else "PASS" if worst <= max_delta else "FAIL")
    stat = lambda xs: (statistics.mean(xs), max(xs, key=abs)) if xs else (None, None)
    return {"sample_vs_block": stat(d_block), "sample_vs_te": stat(d_te), "n_pairs": len(d_block), "verdict": verdict}


def _fmt(v, digits=2, unit=""):
    return NOT_RECORDED if v is None else f"{v:.{digits}f}{unit}"


def report(runs: list[dict], min_margin: float | None, max_delta: float | None) -> str:
    out = ["# MH-100 stage humidity bench report", "",
           f"Tolerances: minimum dew/frost margin {_fmt(min_margin, 1, ' K') if min_margin is not None else 'NOT AGREED'}; "
           f"sample-location difference {_fmt(max_delta, 2, ' K') if max_delta is not None else 'NOT AGREED'}.", ""]
    for r in runs:
        run = r["run"]
        name = run.get("name") or run.get("run_id") or r["path"].stem
        out += [f"## {name}", "", f"- Run: {run.get('run_id', NOT_RECORDED)} · package {r['path'].name}",
                f"- Started {run.get('started_utc') or NOT_RECORDED} · ended {run.get('ended_utc') or NOT_RECORDED}", ""]
        f = frost(r, min_margin)
        where = f" at {f['at_s']:.0f} s, set by {f['probe']}" if f["at_s"] is not None and f["probe"] else ""
        out += ["### Frost and condensation", "", "| Item | Value |", "|---|---|",
                f"| Smallest margin | {_fmt(f['min_margin_k'], 1, ' K')}{where} |",
                f"| Readings marked dry | {_fmt(f['dry_fraction'] * 100 if f['dry_fraction'] is not None else None, 0, ' %')} |",
                f"| Purge flow while valve open (median / lowest) | {_fmt(f['flow_open_median'], 2)} / {_fmt(f['flow_open_min'], 2, ' sL/min')} |",
                f"| Faults | {'; '.join(f['faults']) if f['faults'] else 'none recorded'} |",
                f"| Margin criterion | {f['verdict']} |", ""]
        t = temperature_impact(r, max_delta)
        out += ["### Temperature at the sample location", "", "| Item | Mean / worst |", "|---|---|",
                f"| Sample location − block surface | {_fmt(t['sample_vs_block'][0], 2)} / {_fmt(t['sample_vs_block'][1], 2, ' K')} ({t['n_pairs']} pairs) |",
                f"| Sample location − TE controller sensor | {_fmt(t['sample_vs_te'][0], 2)} / {_fmt(t['sample_vs_te'][1], 2, ' K')} |",
                f"| Sample-location criterion | {t['verdict']} |", ""]
        notes = [n.get("text") for n in r["notes"] if n.get("text")]
        out += ["### Viewing area (operator observations)", ""] + ([f"- {n}" for n in notes] or [f"- {NOT_RECORDED}: add fog/frost location and time as run notes"]) + [""]
        summary = r["summary"]
        out += ["### Timing", ""]
        if not summary:
            out += [f"- {NOT_RECORDED} (package has no run/timing_summary.json)", ""]
        else:
            out += ["| Channel | Readings | Interval median / p95 (s) | Gaps | Delayed | Clock uncertainty | Time from |", "|---|---|---|---|---|---|---|"]
            for ch, c in sorted(summary["channels"].items()):
                iv = c["update_interval_s"]
                out.append(f"| {ch} | {c['n_valid_readings']} | {_fmt(iv['median'], 2)} / {_fmt(iv['p95'], 2)} | {len(c['gaps'])} | "
                           f"{c['n_delayed']} | {_fmt(c['clock_uncertainty_ms_max'], 0, ' ms')} | {', '.join(c['time_basis'])} |")
            ls = summary.get("labspec") or {}
            out += ["", f"- LabSpec spectra: {ls.get('n_spectra', 0)}, of which {ls.get('n_arrival_time_only', 0)} timed by file arrival only.",
                    f"- {summary.get('uncertainty_note', '')}", ""]
        events = [e for e in r["timing"] if e.get("row") == "event" and str(e.get("channel_or_event", "")).startswith(("purge_", "data_"))]
        out += ["### Purge events", ""] + ([f"- {e['t_run_s'] or '?'} s · {e['channel_or_event']} · {e.get('value') or ''} ({e.get('time_basis')})"
                                           for e in events] or [f"- {NOT_RECORDED}"]) + [""]
    out += ["## Not tested", ""] + [f"- {u}" for u in UNTESTED] + [""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("packages", nargs="+", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--min-margin-k", type=float)
    ap.add_argument("--max-sample-delta-k", type=float)
    a = ap.parse_args(argv)
    text = report([load(p) for p in a.packages], a.min_margin_k, a.max_sample_delta_k)
    if a.out:
        a.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
