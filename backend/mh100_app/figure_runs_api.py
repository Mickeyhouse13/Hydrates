"""Figure Studio for saved runs ("My Run Figures"): a figure spec picks series (run + recorded channel) and states the time
alignment EXPLICITLY: either every series on its run's own axis shifted by a stated offset, or every series aligned so a NAMED EVENT
of its own run (run start, a protocol step, stability-zone entry, the reviewed onset, ...) is t = 0, plus the stated offset.
A run without the named event is refused, never guessed. The spec is the figure's recipe: saved with a run, it keeps the spec, the
source and serial of each run, the event times used, and a hash of the data it produced, so it can be re-rendered and checked; the
figure, its data and its recipe export together as one ZIP. Nothing is smoothed or interpolated; a series with no recorded values
for a channel is refused, not filled."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import zipfile
from datetime import datetime, timezone

from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse, Response

from . import portal_api as pa
from .evidence_api import _run_or_404
from .run_names import serial_of

router = APIRouter(prefix="/api/portal")

FIELDS = {"rail_temperature_c": ("Rail temperature (thermocouple location)", "°C"), "upstream_pressure_bar": ("Upstream pressure", "bar"),
          "flow_h2o_ul_min": ("Water flow read-back", "µL/min"), "flow_ch4_sccm": ("Methane flow read-back", "sccm")}
MAX_SERIES = 8
CSV_COLUMNS = ["series", "run_id", "run_serial", "source_mode", "t_original_s", "offset_s", "t_aligned_s", "value", "unit"]


def _lab_fields() -> dict[str, tuple[str, str]]:
    """Measured Lab Controller channels (channels.py), offered by their own labels and units."""
    from .channels import CHANNELS
    from .models import Kind
    return {k: (c.label, c.unit) for k, c in CHANNELS.items() if c.kind == Kind.MEASURED and c.unit not in ("-", "")}


def all_fields() -> dict[str, tuple[str, str]]:
    return {**FIELDS, **_lab_fields()}


def value_of(sample: dict, field: str):
    """A recorded value: a flat column (imported or simulated runs) or a Lab Controller channel read with quality ok."""
    v = sample.get(field)
    if v is not None:
        return v
    ch = (sample.get("channels") or {}).get(field) or {}
    return ch.get("value") if ch.get("quality") == "ok" and isinstance(ch.get("value"), (int, float)) else None


def _unix(iso) -> float | None:
    ms = pa._parse_ms(iso)
    return ms / 1000 if ms is not None else None


def named_events(exp, ctx, tele: dict | None = None) -> list[dict]:
    """Named moments of one run, each with its absolute time (unix s) and where it comes from. Imported data carries its own
    timestamps, so for an imported run the session's start/step events are not offered (they are review-session times)."""
    tele = tele if tele is not None else pa._telemetry(exp, ctx)
    out = []
    imported = (ctx or {}).get("source_mode") == "CSV_IMPORT"
    if tele.get("available") and tele["time_basis"]["kind"] == "source_timestamp":
        xs = [x for s in tele["samples"] if (x := pa._x_of(s, "source_timestamp")) is not None]
        if xs:
            out.append({"name": "first sample", "t": min(xs), "source": "first timestamp in the recorded data"})
    if ctx and not imported:
        if ctx.get("started_utc"):
            out.append({"name": "run start", "t": _unix(ctx["started_utc"]), "source": "run started (host clock)"})
        steps = ((ctx.get("template_snapshot") or {}).get("steps")) or []
        for e in pa._st().list_run_events(ctx["run_id"]):
            if e["kind"] == "step_changed" and e.get("step_index") is not None:
                i = e["step_index"]
                nm = (steps[i].get("name") if i < len(steps) and isinstance(steps[i], dict) else None) or ""
                out.append({"name": f"step {i + 1} start" + (f" ({nm})" if nm else ""), "t": _unix(e["ts_utc"]), "source": "protocol step changed"})
        if ctx.get("ended_utc"):
            out.append({"name": "run end", "t": _unix(ctx["ended_utc"]), "source": "run finished (host clock)"})
    try:
        from . import onset as on
        from . import raman_peaks as rp
        temps, _, _ = rp._temperature_series(exp, ctx)
        cond = on._conditions(exp, ctx, temps)
        if cond.get("t_enter") is not None:
            out.append({"name": "stability zone entry", "t": cond["t_enter"],
                        "source": f"recorded temperature first at or below T_eq = {cond['t_eq_c']:.2f} °C"})
    except Exception:                                                     # an event list must never break the figure
        pass
    from . import run_review as rv
    mine = [r for r in rv._load(exp) if r["outcome"] == "hydrate onset"]
    if mine and mine[-1]["verdict"] == "onset_confirmed":
        out.append({"name": "reviewed onset", "t": mine[-1]["bracket"]["to_t"], "source": "Run Review: first observation showing the onset"})
    seen, uniq = set(), []
    for e in sorted((e for e in out if e["t"] is not None), key=lambda e: e["t"]):
        if e["name"] not in seen:                                         # a repeated name keeps its first occurrence
            seen.add(e["name"])
            uniq.append({**e, "utc": datetime.fromtimestamp(e["t"], timezone.utc).isoformat()})
    return uniq


class SpecError(ValueError):
    def __init__(self, code: str, msg: str, status: int = 422):
        super().__init__(msg)
        self.code, self.status = code, status


def _num(v, name: str) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise SpecError("invalid_spec", f"{name} must be a number.") from None
    if not math.isfinite(f):
        raise SpecError("invalid_spec", f"{name} must be finite.")
    return f


def clean_spec(raw) -> dict:
    if not isinstance(raw, dict):
        raise SpecError("invalid_spec", "spec must be an object.")
    series = raw.get("series")
    align = raw.get("align_event")
    if align is not None and (not isinstance(align, str) or not align.strip()):
        raise SpecError("invalid_spec", "align_event names an event (e.g. 'stability zone entry'), or is left out.")
    if not isinstance(series, list) or not 1 <= len(series) <= MAX_SERIES:
        raise SpecError("invalid_spec", f"A figure needs 1 to {MAX_SERIES} series.")
    out = []
    for i, s in enumerate(series):
        fields = all_fields()
        if not isinstance(s, dict) or not s.get("run") or s.get("field") not in fields:
            raise SpecError("invalid_spec", f"series {i + 1}: choose a run and one of the recorded channels.")
        if s.get("offset_s") is None:
            raise SpecError("alignment_required", f"series {i + 1}: state its time offset in seconds (0 is allowed, but it must be stated).")
        lo = _num(s["t_from_s"], "t_from_s") if s.get("t_from_s") is not None else None
        hi = _num(s["t_to_s"], "t_to_s") if s.get("t_to_s") is not None else None
        if lo is not None and hi is not None and hi <= lo:
            raise SpecError("invalid_spec", f"series {i + 1}: t_to_s must be greater than t_from_s.")
        out.append({"run": str(s["run"]), "field": s["field"], "label": str(s.get("label") or "").strip()[:80] or None,
                    "offset_s": _num(s["offset_s"], "offset_s"), "t_from_s": lo, "t_to_s": hi})
    return {"title": str(raw.get("title") or "").strip()[:120] or None, "align_event": align.strip() if align else None, "series": out}


def render(spec: dict) -> dict:
    """Series data straight from each run's saved record. Returns {ok, ...} so a missing run does not hide the saved spec."""
    spec = clean_spec(spec)
    fields = all_fields()
    align = spec.get("align_event")
    units = {fields[s["field"]][1] for s in spec["series"]}
    if len(units) > 1:
        raise SpecError("mixed_units", "One figure has one y unit; series mix " + ", ".join(sorted(units)) + ". Make a figure per unit.")
    unit = units.pop()
    cache, out = {}, []
    for s in spec["series"]:
        if s["run"] not in cache:
            exp, ctx = pa._resolve(s["run"])
            if exp is None:
                raise SpecError("run_not_found", f"Run {s['run']!r} was not found.", 404)
            cache[s["run"]] = (exp, ctx, pa._telemetry(exp, ctx))
        exp, ctx, tele = cache[s["run"]]
        if not tele.get("available"):
            raise SpecError("telemetry_unavailable", f"Run {s['run']}: {tele.get('reason')}", 409)
        kind = tele["time_basis"]["kind"]
        run_id = ctx["run_id"] if ctx else exp.id
        serial = serial_of(ctx) if ctx else None
        start = _unix((ctx or {}).get("started_utc"))
        event = None
        if align:
            event = next((e for e in named_events(exp, ctx, tele) if e["name"] == align), None)
            if event is None:
                raise SpecError("event_missing", f"Run {serial or run_id} has no event {align!r}; choose an event every run in the figure has.", 409)
            if kind == "elapsed" and start is None:
                raise SpecError("event_missing", f"Run {serial or run_id} has no start time, so its samples cannot be placed against {align!r}.", 409)
        pts, first = [], None
        for sm in tele["samples"]:
            x = pa._x_of(sm, kind)
            v = value_of(sm, s["field"])
            if x is None or v is None:
                continue
            first = x if first is None else first
            if event is not None:
                t = (x if kind == "source_timestamp" else start + x) - event["t"]       # seconds from the run's own event
            else:
                t = x - first if kind == "source_timestamp" else x
            if (s["t_from_s"] is not None and t < s["t_from_s"]) or (s["t_to_s"] is not None and t > s["t_to_s"]):
                continue
            pts.append((t, float(v)))
        if not pts:
            raise SpecError("no_data", f"Run {serial or run_id} recorded no {fields[s['field']][0].lower()} values in the chosen interval.", 409)
        zero = (f"{align} of this run ({event['utc']}: {event['source']})" if event is not None
                else "run start (host clock)" if kind == "elapsed"
                else "first sample of the imported file (the file carries timestamps, not elapsed time)")
        out.append({**s, "label": s["label"] or f"{serial or run_id} · {fields[s['field']][0]}", "run_id": run_id, "run_serial": serial,
                    "source_mode": tele.get("source_mode"), "source_revision": tele.get("bound_revision"), "unit": unit, "time_zero": zero,
                    "event": {"name": event["name"], "utc": event["utc"], "source": event["source"]} if event is not None else None,
                    "t_original_s": [p[0] for p in pts], "t_aligned_s": [p[0] + s["offset_s"] for p in pts], "values": [p[1] for p in pts], "n": len(pts)})
    x_label = (f"Time (s) from {align} (each run's own), shifted by the stated offset" if align
               else "Time (s) on each run's own axis, shifted by the stated offset")
    return {"ok": True, "title": spec["title"], "align_event": align, "x_label": x_label, "y_label": unit, "unit": unit, "series": out}


def data_csv(fig: dict) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_COLUMNS)
    for s in fig["series"]:
        for t0, ta, v in zip(s["t_original_s"], s["t_aligned_s"], s["values"]):
            w.writerow([s["label"], s["run_id"], s.get("run_serial") or "", s["source_mode"], repr(t0), s["offset_s"], repr(ta), repr(v), s["unit"]])
    return buf.getvalue().encode()


def _view(row: dict) -> dict:
    return {"id": row["id"], "created_utc": row["created_utc"], "actor": row["actor"], **row["payload"]}


def _fail(e: SpecError) -> JSONResponse:
    return JSONResponse({"error": str(e), "code": e.code}, status_code=e.status)


def _sources(fig: dict) -> list[dict]:
    seen, out = set(), []
    for s in fig["series"]:
        k = (s["run_id"], s["source_mode"], s["source_revision"])
        if k not in seen:
            seen.add(k)
            out.append({"run_id": k[0], "run_serial": s.get("run_serial"), "source_mode": k[1], "source_revision": k[2],
                        **({"event": s["event"]} if s.get("event") else {})})
    return out


@router.get("/figure-fields")
async def fields():
    return {"fields": [{"field": k, "label": v[0], "unit": v[1], "lab_controller": k not in FIELDS} for k, v in all_fields().items()]}


@router.get("/figure-events")
async def figure_events(runs: str = ""):
    """The named events of each listed run (comma-separated keys), and the names every one of them has."""
    keys = [k for k in runs.split(",") if k.strip()][:MAX_SERIES]
    out, common = [], None
    for k in keys:
        exp, ctx = pa._resolve(k.strip())
        if exp is None:
            out.append({"run": k, "found": False, "events": []})
            continue
        ev = named_events(exp, ctx)
        out.append({"run": k, "run_id": ctx["run_id"] if ctx else exp.id, "run_serial": serial_of(ctx) if ctx else None, "found": True, "events": ev})
        names = {e["name"] for e in ev}
        common = names if common is None else common & names
    order = [e["name"] for r in out for e in r["events"]]
    return {"runs": out, "common": [n for n in dict.fromkeys(order) if common and n in common]}


@router.post("/runs/{key}/figures/preview")
async def preview(key: str, body: dict = Body(...)):
    exp, ctx, bad = _run_or_404(key, body)
    if bad:
        return bad
    try:
        return {"figure": render(body.get("spec")), "saved": False}
    except SpecError as e:
        return _fail(e)


@router.post("/runs/{key}/figures")
async def save(key: str, body: dict = Body(...)):
    exp, ctx, bad = _run_or_404(key, body)
    if bad:
        return bad
    try:
        spec = clean_spec(body.get("spec"))
        fig = render(spec)
    except SpecError as e:
        return _fail(e)
    payload = {"spec": spec, "sources": _sources(fig), "data_sha256": hashlib.sha256(data_csv(fig)).hexdigest(), "n_points": sum(s["n"] for s in fig["series"]),
               "unit": fig["unit"]}
    row, created = pa._st().add_figure_spec(exp.id, ctx["run_id"] if ctx else None, payload, str(body.get("request_id") or "") or None)
    return JSONResponse({"figure": _view(row), "duplicate": not created}, status_code=201 if created else 200)


@router.get("/runs/{key}/figures")
async def list_figures(key: str):
    exp, ctx, bad = _run_or_404(key)
    if bad:
        return bad
    return {"run_id": ctx["run_id"] if ctx else None, "figures": [_view(r) for r in pa._st().list_figure_specs(exp.id)]}


def _saved(key: str, fid: int):
    exp, ctx, bad = _run_or_404(key)
    if bad:
        return None, bad
    row = next((r for r in pa._st().list_figure_specs(exp.id) if r["id"] == fid), None)
    if row is None:
        return None, JSONResponse({"error": f"No saved figure {fid} on this run.", "code": "figure_not_found"}, status_code=404)
    return row, None


@router.get("/runs/{key}/figures/{fid}")
async def reopen(key: str, fid: int):
    """Re-render a saved figure from the saved run records and say whether the data still matches what was saved."""
    row, bad = _saved(key, fid)
    if bad:
        return bad
    try:
        fig = render(row["payload"]["spec"])
    except SpecError as e:
        return JSONResponse({"figure": _view(row), "rendered": None, "error": str(e), "code": e.code}, status_code=200)
    same = hashlib.sha256(data_csv(fig)).hexdigest() == row["payload"]["data_sha256"]
    return {"figure": _view(row), "rendered": fig, "matches_saved": same}


def _svg(fig: dict) -> bytes:
    """A plain vector rendering of the figure (one axis, one line per series), for the export bundle."""
    W, H, L, R, T, B = 900, 520, 80, 230, 40, 60
    xs = [x for s in fig["series"] for x in s["t_aligned_s"]]
    ys = [y for s in fig["series"] for y in s["values"]]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    x1, y1 = (x1 if x1 > x0 else x0 + 1), (y1 if y1 > y0 else y0 + 1)
    sx = lambda x: L + (x - x0) / (x1 - x0) * (W - L - R)
    sy = lambda y: H - B - (y - y0) / (y1 - y0) * (H - T - B)
    colours = ["#257de0", "#f47230", "#00b894", "#6a4ce2", "#ec4647", "#7a5c3e", "#d6409f", "#4a4a4a"]
    esc = lambda t: str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="sans-serif" font-size="12">',
             f'<rect width="{W}" height="{H}" fill="white"/>',
             f'<text x="{L}" y="24" font-size="15" font-weight="600">{esc(fig.get("title") or "Run figure")}</text>',
             f'<rect x="{L}" y="{T}" width="{W - L - R}" height="{H - T - B}" fill="none" stroke="#999"/>']
    for k in range(6):
        xv, yv = x0 + (x1 - x0) * k / 5, y0 + (y1 - y0) * k / 5
        parts.append(f'<text x="{sx(xv):.1f}" y="{H - B + 16}" text-anchor="middle" fill="#555">{xv:.4g}</text>')
        parts.append(f'<text x="{L - 6}" y="{sy(yv) + 4:.1f}" text-anchor="end" fill="#555">{yv:.4g}</text>')
    if x0 < 0 < x1 and fig.get("align_event"):
        parts.append(f'<line x1="{sx(0):.1f}" x2="{sx(0):.1f}" y1="{T}" y2="{H - B}" stroke="#555" stroke-dasharray="4 3"/>')
    parts.append(f'<text x="{(L + W - R) / 2}" y="{H - 14}" text-anchor="middle" fill="#333">{esc(fig["x_label"])}</text>')
    parts.append(f'<text x="18" y="{(T + H - B) / 2}" transform="rotate(-90 18 {(T + H - B) / 2})" text-anchor="middle" fill="#333">{esc(fig["unit"])}</text>')
    for i, s in enumerate(fig["series"]):
        c = colours[i % len(colours)]
        d = " ".join(f"{'M' if j == 0 else 'L'}{sx(x):.1f},{sy(y):.1f}" for j, (x, y) in enumerate(zip(s["t_aligned_s"], s["values"])))
        parts.append(f'<path d="{d}" fill="none" stroke="{c}" stroke-width="1.6"/>')
        parts.append(f'<line x1="{W - R + 12}" x2="{W - R + 32}" y1="{T + 14 + 18 * i}" y2="{T + 14 + 18 * i}" stroke="{c}" stroke-width="2"/>')
        parts.append(f'<text x="{W - R + 38}" y="{T + 18 + 18 * i}">{esc(s["label"])[:34]}</text>')
    parts.append("</svg>")
    return "\n".join(parts).encode()


def recipe(row: dict, fig: dict | None) -> dict:
    """What it takes to make the figure again: the spec, each run's source and serial, the event times used, and the data hash."""
    p = row["payload"]
    return {"format": "mh100-figure-recipe/1", "figure_id": row["id"], "saved_utc": row["created_utc"], "saved_by": row["actor"],
            "spec": p["spec"], "sources": p["sources"], "unit": p["unit"], "n_points": p["n_points"], "data_sha256": p["data_sha256"],
            "rendered_now_matches_saved": (hashlib.sha256(data_csv(fig)).hexdigest() == p["data_sha256"]) if fig else None,
            "how_to_reproduce": "POST the spec to /api/portal/runs/{run}/figures/preview, or open the figure in Kinetics & Figure Studio "
                                "> My Run Figures; the data come from the saved run records, never from this file."}


@router.get("/runs/{key}/figures/{fid}/bundle.zip")
async def bundle(key: str, fid: int):
    """The figure (SVG), its plotted data (CSV) and its recipe (JSON), together."""
    row, bad = _saved(key, fid)
    if bad:
        return bad
    try:
        fig = render(row["payload"]["spec"])
    except SpecError as e:
        return _fail(e)
    name = "_".join(filter(None, [(fig["series"][0].get("run_serial") or fig["series"][0]["run_id"]), f"figure{fid}"]))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{name}.svg", _svg(fig))
        z.writestr(f"{name}_data.csv", data_csv(fig))
        z.writestr(f"{name}_recipe.json", json.dumps(recipe(row, fig), indent=2, default=str))
    return Response(buf.getvalue(), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}.zip"'})


@router.get("/runs/{key}/figures/{fid}/data.csv")
async def data(key: str, fid: int):
    row, bad = _saved(key, fid)
    if bad:
        return bad
    try:
        body = data_csv(render(row["payload"]["spec"]))
    except SpecError as e:
        return _fail(e)
    return Response(body, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="figure_{fid}_data.csv"'})
