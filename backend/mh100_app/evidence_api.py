"""Run-linked imaging and Raman evidence (Step 5): import saved frames and LabSpec text exports, process spectra, and keep the
operator's observations. Reuses the portal's run resolution, evidence directories, run ids and package.

Never touches an adapter: every endpoint works from what the operator uploads or what is already saved, so it behaves the
same with the instrument disconnected. Viewers cannot reach these POST routes (the access middleware answers 403)."""
from __future__ import annotations

import json
import math
import pathlib
from typing import Any

from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse

from . import evidence_import as ei
from . import portal_api as pa
from .evidence_import import ImportError_
from .identity import current_actor

router = APIRouter(prefix="/api/portal")

OBSERVATION_KINDS = {"candidate_onset": "image", "front_position": "image", "peak": "raman", "flow_regime": "image"}
# What the operator SAW in a saved frame (or over an interval). Deliberately separate from the Taylor-flow calculator's model prediction.
FLOW_REGIMES = ("taylor_slug", "bubbly", "slug", "annular", "stratified", "single_phase_liquid", "single_phase_gas", "other")
PEAK_STATUSES = ("manual", "suggested", "confirmed", "rejected")


def _fail(e: ImportError_) -> JSONResponse:
    return JSONResponse({"error": e.message, "code": e.code, **e.extra}, status_code=e.status)


def _run_or_404(key: str, body: dict | None = None):
    exp, ctx = pa._resolve(key)
    if exp is None:
        return None, None, pa._not_found(key)
    claimed = (body or {}).get("run_id")
    if claimed not in (None, "") and ctx is not None and claimed != ctx["run_id"]:
        return None, None, pa._err("run_mismatch", f"This evidence belongs to run {ctx['run_id']}, not {claimed}.", 422)
    return exp, ctx, None


def _alignment(body_alignment, exp, ctx, acquired_utc: str | None) -> dict | None:
    """The operator's explicit placement of this evidence on the run's chart axis. Stores the chosen offset AND the original
    timestamp. Never inferred: with no alignment object the evidence is unaligned (still reviewable, no chart link)."""
    if body_alignment in (None, {}):
        return None
    if not isinstance(body_alignment, dict):
        raise ImportError_("invalid_alignment", "alignment must be an object.")
    try:
        offset = float(body_alignment.get("offset_s"))
    except (TypeError, ValueError):
        raise ImportError_("invalid_alignment", "alignment.offset_s must be a number of seconds.") from None
    if not math.isfinite(offset):
        raise ImportError_("invalid_alignment", "alignment.offset_s must be finite.")
    original = body_alignment.get("original_timestamp_utc") or acquired_utc
    original_dt = ei.parse_utc(original, "alignment.original_timestamp_utc") if original else None
    tele = pa._telemetry(exp, ctx)
    if not tele["available"] or tele["n_samples"] == 0:
        raise ImportError_("no_samples", "This run has no recorded samples to align against.", 409)
    kind = tele["time_basis"]["kind"]
    if kind == "source_timestamp":
        if original_dt is None:
            raise ImportError_("alignment_needs_timestamp", "This run's chart axis is absolute time, so alignment needs the evidence's original "
                                                            "timestamp (the offset is applied to it).")
        x = original_dt.timestamp() + offset
    elif kind == "elapsed":
        x = offset
    else:
        raise ImportError_("unknown_time_basis", "This run's time axis is unknown; evidence cannot be aligned to it.", 409)
    xs = [v for v in (pa._x_of(s, kind) for s in tele["samples"]) if v is not None]
    if not xs:
        raise ImportError_("no_samples", "This run's samples carry no usable time.", 409)
    if x < min(xs) - 0.5 or x > max(xs) + 0.5:
        raise ImportError_("alignment_outside_data", "The chosen alignment lies outside this run's recorded data.")
    return {"kind": "operator_offset", "time_basis": kind, "offset_s": offset,
            "original_timestamp_utc": original_dt.isoformat() if original_dt else None, "x": x,
            "set_utc": ei.utc_now().isoformat(), "set_by": current_actor()}


def _acquired(body: dict) -> tuple[float | None, str | None, str | None]:
    """Acquisition time is recorded only when the operator gives it, and is kept separate from the import time."""
    v = body.get("acquired_utc")
    if v in (None, ""):
        return None, None, None
    dt = ei.parse_utc(v, "acquired_utc")
    return dt.timestamp(), "operator_entered", dt.isoformat()


def _existing_for_request(eid: str, sub: str, stem: str, sha: str):
    """A retried request: same stem. Same content -> the first record; different content -> a conflict, nothing written."""
    root = pa._st()._exp_dir(eid) / sub
    for suffix in (".png", ".jpg", ".csv"):
        data = root / (stem + suffix)
        if data.is_file():
            meta = ei.read_sidecar(data.with_suffix(".json")) or {}
            if (meta.get("import") or {}).get("sha256") != sha:
                raise ImportError_("request_id_conflict", "This request_id was already used for different content.", 409)
            return f"{sub}/{data.name}"
    return None


def _reply(exp, ctx, item_id: str, duplicate: bool):
    ev = next((e for e in pa._evidence(exp.id) if e["id"] == item_id), None)
    return JSONResponse({"evidence": ev, "duplicate": duplicate, "run_id": ctx["run_id"] if ctx else None, "experiment_id": exp.id},
                        status_code=200 if duplicate else 201)


# ---------------------------------------------------------------------------
# Frames
# ---------------------------------------------------------------------------

@router.post("/runs/{key}/evidence/frames")
async def import_frame(key: str, body: dict = Body(...)):
    exp, ctx, bad = _run_or_404(key, body)
    if bad:
        return bad
    try:
        raw = ei.decode_b64(body.get("content_base64"), ei.MAX_IMAGE_BYTES, "image")
        info = ei.inspect_image(raw)
        calib = ei.clean_calibration(body.get("calibration"))
        acq_unix, acq_src, acq_iso = _acquired(body)
        align = _alignment(body.get("alignment"), exp, ctx, acq_iso)
        source = str(body.get("source") or "file_import")
        if source not in ("file_import", "preview_frame"):
            raise ImportError_("invalid_source", "source must be file_import or preview_frame.")
        sha = ei.sha256(raw)
        request_id = str(body.get("request_id") or "") or None
        stem = ei.stem_for(request_id, exp.id, "imgimp")
        with ei.WRITE_LOCK:
            if request_id:
                dup = _existing_for_request(exp.id, "images", stem, sha)
                if dup:
                    return _reply(exp, ctx, dup, True)
            now = ei.utc_now()
            root = pa._st()._exp_dir(exp.id) / "images"
            data_name = stem + info["extension"]
            meta = {
                "schema": "mh100.imported_frame.v1", "origin": "import", "evidence_id": f"images/{data_name}",
                "run_id": ctx["run_id"] if ctx else None, "experiment_id": exp.id,
                "source": source, "kind": "imported" if source == "file_import" else "preview_snapshot",
                "source_note": (str(body.get("source_note") or "").strip()[:300] or None),
                "mode": (pa._bus.mode.value if pa._bus is not None else None) if source == "preview_frame" else None,
                "requested_by": "operator_import", "hardware_synchronized": False,
                # acquisition time (when the frame was taken; operator supplied) is kept apart from import time (the upload)
                "acquired_unix_s": acq_unix, "acquisition_timestamp_source": acq_src,
                "imported_unix_s": now.timestamp(), "capture_wall_unix_s": now.timestamp(), "imported_by": current_actor(),
                "clock_basis": acq_src, "time_basis": align["time_basis"] if align else "unaligned", "alignment": align,
                "dimensions": {"width_px": info["width_px"], "height_px": info["height_px"], "format": info["format"], "mode": info["mode"]},
                "calibration": calib, "pixel_scale_calibrated": calib is not None,
                "frame_metadata": {"source": source, "um_per_px": calib["um_per_px"] if calib else None,
                                   "um_per_px_sigma": calib["um_per_px_sigma"] if calib else None},
                "import": {"filename": ei.clean_name(body.get("filename")), "sha256": sha, "size_bytes": len(raw), "media": info["media"],
                           "request_id": request_id},
                "original_file": f"images/{data_name}", "image_file": f"images/{data_name}",
            }
            ei.write_record([(root / (stem + ".json"), (json.dumps(meta, indent=2, sort_keys=True) + "\n").encode()),
                             (root / data_name, raw)])
    except ImportError_ as e:
        return _fail(e)
    return _reply(exp, ctx, f"images/{data_name}", False)


# ---------------------------------------------------------------------------
# Raman (LabSpec plain text)
# ---------------------------------------------------------------------------

@router.get("/evidence/formats")
async def formats():
    """What the importers accept, shown in the UI so nothing has to be guessed."""
    return {"image": {"formats": ["PNG", "JPEG"], "max_bytes": ei.MAX_IMAGE_BYTES, "max_megapixels": ei.MAX_IMAGE_PIXELS // 1_000_000},
            "raman": {"layout": "LabSpec plain-text export: two columns, Raman shift (cm-1) then intensity", "delimiters": ei.ACCEPTED_DELIMITERS,
                      "decimal": "point", "optional_header_lines": "lines beginning with # or ; (key = value) become instrument metadata, unparsed",
                      "optional_column_names": "one row naming the columns, e.g. 'Raman shift (cm-1)<TAB>Intensity (counts)'",
                      "x_headers": ei.ACCEPTED_X_HEADERS, "x_units": ei.ACCEPTED_X_UNITS, "min_points": ei.MIN_POINTS, "max_points": ei.MAX_POINTS,
                      "max_bytes": ei.MAX_TEXT_BYTES, "encodings": ["UTF-8", "UTF-16 (BOM)", "Windows-1252"]}}


def _parse_upload(body: dict) -> tuple[bytes, dict]:
    raw = ei.decode_b64(body.get("content_base64"), ei.MAX_TEXT_BYTES, "spectrum file")
    return raw, ei.parse_labspec_text(raw)


@router.post("/runs/{key}/evidence/raman/preview")
async def preview_raman(key: str, body: dict = Body(...)):
    """Parse and validate an export WITHOUT saving anything."""
    exp, ctx, bad = _run_or_404(key, body)
    if bad:
        return bad
    try:
        _, parsed = _parse_upload(body)
    except ImportError_ as e:
        return _fail(e)
    return {"preview": {**parsed, "saved": False}, "run_id": ctx["run_id"] if ctx else None, "experiment_id": exp.id}


@router.post("/runs/{key}/evidence/raman")
async def import_raman(key: str, body: dict = Body(...)):
    exp, ctx, bad = _run_or_404(key, body)
    if bad:
        return bad
    try:
        raw, parsed = _parse_upload(body)
        assumed = body.get("assume_cm1") is True
        if not parsed["units_stated"] and not assumed:
            raise ImportError_("units_not_stated", "The file does not state its units. Confirm that column one is Raman shift in cm-1 to save it.")
        acq_unix, acq_src, acq_iso = _acquired(body)
        align = _alignment(body.get("alignment"), exp, ctx, acq_iso)
        sample_location = (str(body.get("sample_location") or "").strip()[:300]) or None
        sha = ei.sha256(raw)
        request_id = str(body.get("request_id") or "") or None
        stem = ei.stem_for(request_id, exp.id, "ramimp")
        with ei.WRITE_LOCK:
            if request_id:
                dup = _existing_for_request(exp.id, "raman", stem, sha)
                if dup:
                    return _reply(exp, ctx, dup, True)
            now = ei.utc_now()
            root = pa._st()._exp_dir(exp.id) / "raman"
            header = parsed["header"]
            header_acq = next((v for k, v in header.items() if k.lower().replace(".", "").replace(" ", "") in
                               ("acquired", "acquisitiondate", "date", "acquisitiontime", "acquiredon")), None)
            meta = {
                "schema": "mh100.imported_spectrum.v1", "origin": "import", "evidence_id": f"raman/{stem}.csv",
                "run_id": ctx["run_id"] if ctx else None, "experiment_id": exp.id,
                "source": "labspec_text_export", "kind": "imported", "requested_by": "operator_import", "hardware_synchronized": False,
                "acquired_unix_s": acq_unix, "acquisition_timestamp_source": acq_src,
                "imported_unix_s": now.timestamp(), "capture_wall_unix_s": now.timestamp(), "imported_by": current_actor(),
                "clock_basis": acq_src, "time_basis": align["time_basis"] if align else "unaligned", "alignment": align,
                "n_points": parsed["n_points"], "x_unit": "cm-1", "y_unit": parsed["y_unit"], "delimiter": parsed["delimiter"],
                "order": parsed["order"], "units_stated": parsed["units_stated"], "units_assumed": not parsed["units_stated"],
                "column_names": parsed["column_names"],
                # instrument metadata exactly as the file states it; nothing is filled in for fields it does not have
                "instrument_metadata": header or None, "header_acquired_text": header_acq,
                "sample_location": sample_location,
                "import": {"filename": ei.clean_name(body.get("filename")), "sha256": sha, "size_bytes": len(raw), "media": "text/plain",
                           "request_id": request_id},
                "original_file": f"raman/{stem}.original.txt", "data_file": f"raman/{stem}.csv",
            }
            ei.write_record([(root / (stem + ".json"), (json.dumps(meta, indent=2, sort_keys=True) + "\n").encode()),
                             (root / (stem + ".original.txt"), raw),
                             (root / (stem + ".csv"), ei.csv_bytes(["wavenumber_cm1", "intensity"], [parsed["x"], parsed["y"]]))])
    except ImportError_ as e:
        return _fail(e)
    return _reply(exp, ctx, f"raman/{stem}.csv", False)


def _evidence_item(exp, evidence_id, kind: str):
    ev = next((e for e in pa._evidence(exp.id) if e["id"] == evidence_id), None)
    if ev is None or ev["kind"] != kind:
        return None
    return ev


def _read_raw_spectrum(exp, item: dict) -> tuple[list[float], list[float]]:
    path = pa._st()._exp_dir(exp.id) / item["file"]
    xs, ys = [], []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines()):
        if i == 0:
            continue
        a, _, b = line.partition(",")
        try:
            xs.append(float(a))
            ys.append(float(b))
        except ValueError:
            continue
    return xs, ys


@router.post("/runs/{key}/evidence/raman/process")
async def process_raman(key: str, body: dict = Body(...)):
    """Basic processing of an imported or captured spectrum: polynomial baseline and peak suggestions. `save: false` previews;
    `save: true` stores the result beside the untouched raw spectrum with its method, parameters and the raw file's hash."""
    exp, ctx, bad = _run_or_404(key, body)
    if bad:
        return bad
    item = _evidence_item(exp, body.get("evidence_id"), "raman")
    if item is None:
        return pa._err("evidence_not_found", f"No Raman spectrum {body.get('evidence_id')!r} is saved with this run.")
    try:
        params = ei.clean_processing(body.get("processing"))
        xs, ys = _read_raw_spectrum(exp, item)
        if len(xs) < ei.MIN_POINTS:
            raise ImportError_("too_few_points", "The saved spectrum has too few points to process.")
        result = ei.process_spectrum(xs, ys, params)
        if body.get("save") is not True:
            return {"saved": False, "x": xs, "raw": ys, **result, "processing": params}
        data_path = pa._st()._exp_dir(exp.id) / item["file"]
        raw_sha = ei.sha256(data_path.read_bytes())
        request_id = str(body.get("request_id") or "") or None
        token = ei.stem_for(request_id, exp.id + item["file"], "p").split("_", 1)[1]
        stem = pathlib.PurePosixPath(item["file"]).stem
        root = data_path.parent
        out_csv, out_json = root / f"{stem}.processed.{token}.csv", root / f"{stem}.processed.{token}.json"
        with ei.WRITE_LOCK:
            if out_csv.is_file():
                prior = ei.read_sidecar(out_json) or {}
                if request_id and prior.get("parameters") == params and prior.get("input_sha256") == raw_sha:
                    return {"saved": True, "duplicate": True, "x": xs, "raw": ys, **result, "processing": params,
                            "file": f"raman/{out_csv.name}", "evidence": _evidence_item(exp, item["id"], "raman")}
                raise ImportError_("request_id_conflict", "This request_id was already used for different processing.", 409)
            import numpy
            import scipy
            meta = {"schema": "mh100.processed_spectrum.v1", "evidence_id": item["id"], "raw_file": item["file"], "input_sha256": raw_sha,
                    "run_id": ctx["run_id"] if ctx else None, "experiment_id": exp.id,
                    "method": "polynomial_baseline_subtraction" if params["baseline"]["method"] == "polynomial" else "no_baseline_correction",
                    "parameters": params, "suggested_peaks": result["suggested_peaks"],
                    "software": {"numpy": numpy.__version__, "scipy": scipy.__version__},
                    "created_utc": ei.utc_now().isoformat(), "actor": current_actor(), "request_id": request_id,
                    "columns": ["wavenumber_cm1", "intensity_processed", "baseline", "intensity_raw"]}
            ei.write_record([(out_json, (json.dumps(meta, indent=2, sort_keys=True) + "\n").encode()),
                             (out_csv, ei.csv_bytes(meta["columns"], [xs, result["processed"], result["baseline"], ys]))])
    except ImportError_ as e:
        return _fail(e)
    return JSONResponse({"saved": True, "duplicate": False, "x": xs, "raw": ys, **result, "processing": params, "file": f"raman/{out_csv.name}",
                         "evidence": _evidence_item(exp, item["id"], "raman")}, status_code=201)


# ---------------------------------------------------------------------------
# Observations: candidate onset / front position on a frame, peak markers on a spectrum
# ---------------------------------------------------------------------------

def _num(v, field: str) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ImportError_("invalid_observation", f"{field} must be a number.") from None
    if not math.isfinite(f):
        raise ImportError_("invalid_observation", f"{field} must be finite.")
    return f


@router.get("/runs/{key}/observations")
async def list_observations(key: str):
    exp, ctx, bad = _run_or_404(key)
    if bad:
        return bad
    rk = ctx["run_id"] if ctx else exp.id
    return {"run_id": ctx["run_id"] if ctx else None, "experiment_id": exp.id,
            "observations": [pa._observation_view(o, rk) for o in pa._st().list_observations(exp.id)]}


@router.post("/runs/{key}/observations")
async def add_observation(key: str, body: dict = Body(...)):
    exp, ctx, bad = _run_or_404(key, body)
    if bad:
        return bad
    kind = str(body.get("kind") or "")
    if kind not in OBSERVATION_KINDS:
        return pa._err("invalid_observation", f"kind must be one of {', '.join(OBSERVATION_KINDS)}.", 422)
    item = _evidence_item(exp, body.get("evidence_id"), OBSERVATION_KINDS[kind])
    if item is None:       # also what keeps an observation inside ITS run: the evidence must belong to this run's experiment
        return pa._err("evidence_not_found", f"{body.get('evidence_id')!r} is not a saved {OBSERVATION_KINDS[kind]} of this run.")
    note = (str(body.get("note") or "").strip()[:1000]) or None
    try:
        if kind == "flow_regime":
            regime = str(body.get("regime") or "")
            if regime not in FLOW_REGIMES:
                raise ImportError_("invalid_observation", f"regime must be one of {', '.join(FLOW_REGIMES)}.", 422)
            interval = None
            if body.get("t_from_s") is not None or body.get("t_to_s") is not None:
                a, b = _num(body.get("t_from_s"), "t_from_s"), _num(body.get("t_to_s"), "t_to_s")
                if not (b > a >= 0):
                    raise ImportError_("invalid_observation", "The interval must satisfy 0 <= t_from_s < t_to_s (seconds on the run's elapsed axis).", 422)
                interval = {"t_from_s": a, "t_to_s": b, "time_basis": "elapsed"}
            mp = body.get("model_prediction")
            data = {"regime": regime, "scope": "interval" if interval else "frame", "interval": interval, "label": "observed",
                    # the calculator's prediction, if the operator carried it over, stays labelled as a MODEL result
                    "model_prediction": ({"regime": str(mp.get("regime") or "")[:80], "basis": str(mp.get("basis") or "")[:200], "label": "model result"}
                                         if isinstance(mp, dict) and mp.get("regime") else None)}
            status = "operator_observed"
        elif kind in ("candidate_onset", "front_position"):
            dims = item.get("dimensions")
            if not dims:
                w = h = None
            else:
                w, h = dims["width_px"], dims["height_px"]
            if w is None:
                raise ImportError_("frame_size_unknown", "This frame has no recorded pixel size, so a position cannot be validated against it.", 409)
            x, y = _num(body.get("x_px"), "x_px"), _num(body.get("y_px"), "y_px")
            if not (0 <= x <= w and 0 <= y <= h):
                raise ImportError_("outside_frame", f"The position must lie inside the {w}×{h} pixel frame.")
            data = {"x_px": round(x, 2), "y_px": round(y, 2), "image_width_px": w, "image_height_px": h}
            status = "operator_marked"
        else:
            pos = _num(body.get("position_cm1"), "position_cm1")
            if not (-20000 <= pos <= 20000):
                raise ImportError_("invalid_observation", "position_cm1 is outside the plausible range.")
            origin = str(body.get("origin") or "manual")
            if origin not in ("manual", "algorithm_suggestion"):
                raise ImportError_("invalid_observation", "origin must be manual or algorithm_suggestion.")
            view = str(body.get("view") or "raw")
            if view not in ("raw", "processed"):
                raise ImportError_("invalid_observation", "view must be raw or processed.")
            data = {"position_cm1": pos, "intensity": None if body.get("intensity") is None else _num(body.get("intensity"), "intensity"),
                    "view": view, "origin": origin, "processing_file": body.get("processing_file") or None}
            if data["processing_file"] and data["processing_file"] not in [r["file"] for r in item["processing"]]:
                raise ImportError_("evidence_not_found", "That processed result is not saved with this spectrum.")
            status = "manual" if origin == "manual" else "suggested"
    except ImportError_ as e:
        return _fail(e)
    row, created = pa._st().add_observation(exp.id, ctx["run_id"] if ctx else None, item["id"], kind, status, data, note,
                                            str(body.get("request_id") or "") or None)
    rk = ctx["run_id"] if ctx else exp.id
    return JSONResponse({"observation": pa._observation_view(row, rk), "duplicate": not created,
                         "chart_link": item["chart_link"]}, status_code=201 if created else 200)


@router.post("/runs/{key}/observations/{obs_id}/review")
async def review_observation(key: str, obs_id: int, body: dict = Body(...)):
    """The operator's review of a peak marker. Only here does a marker become a confirmed identification, and only with an
    assignment written by the operator; an algorithm suggestion never confirms itself."""
    exp, ctx, bad = _run_or_404(key, body)
    if bad:
        return bad
    status = str(body.get("status") or "")
    if status not in ("confirmed", "rejected"):
        return pa._err("invalid_observation", "status must be confirmed or rejected.", 422)
    assignment = (str(body.get("assignment") or "").strip()[:300]) or None
    if status == "confirmed" and assignment is None:
        return pa._err("assignment_required", "Confirming a peak needs the assignment you are confirming (for example the band name).", 422)
    row = pa._st().review_observation(exp.id, obs_id, status, assignment if status == "confirmed" else None)
    if row is None:
        return pa._err("observation_not_found", f"No peak marker {obs_id} on this run.")
    return {"observation": pa._observation_view(row, ctx["run_id"] if ctx else exp.id)}


# ---------------------------------------------------------------------------
# Residence-time estimates (Hydrodynamics): geometry + flow sources + assumptions, saved with the run
# ---------------------------------------------------------------------------

import math as _math

FLOW_SOURCES = ("pump_reported", "measured", "manual", "model")


def _pos(body: dict, name: str, hi: float | None = None) -> float:
    v = _num(body.get(name), name)
    if not (v > 0) or (hi is not None and v > hi):
        raise ImportError_("invalid_estimate", f"{name} must be positive" + (f" and at most {hi}" if hi else "") + ".", 422)
    return v


def _residence_view(row: dict, key: str) -> dict:
    return {"id": row["id"], "run_id": row["run_id"], "created_utc": row["created_utc"], "actor": row["actor"], **row["payload"]}


@router.get("/runs/{key}/residence-estimates")
async def list_residence_estimates(key: str):
    exp, ctx, bad = _run_or_404(key)
    if bad:
        return bad
    rk = ctx["run_id"] if ctx else exp.id
    return {"run_id": ctx["run_id"] if ctx else None, "experiment_id": exp.id,
            "estimates": [_residence_view(r, rk) for r in pa._st().list_residence_estimates(exp.id)]}


@router.post("/runs/{key}/residence-estimates")
async def add_residence_estimate(key: str, body: dict = Body(...)):
    """residence time = V / Q for each flow source the operator names. V = pi (d/2)^2 L + dead volume. The estimate stores the
    geometry, every flow source with where it came from, the assumptions (operator text), and the result; the result is a
    simple plug-flow volume/flow estimate, NOT a measurement, and uncertainty is propagated only from the sigmas supplied."""
    exp, ctx, bad = _run_or_404(key, body)
    if bad:
        return bad
    try:
        d_um, l_mm = _pos(body, "inner_diameter_um", 5000), _pos(body, "length_mm", 5000)
        dead_ul = _num(body.get("dead_volume_ul") or 0, "dead_volume_ul")
        if dead_ul < 0:
            raise ImportError_("invalid_estimate", "dead_volume_ul cannot be negative.", 422)
        sd, sl = (_num(body.get(n) or 0, n) for n in ("sigma_inner_diameter_um", "sigma_length_mm"))
        srcs = body.get("flow_sources")
        if not isinstance(srcs, list) or not srcs:
            raise ImportError_("invalid_estimate", "At least one flow source is needed.", 422)
        assumptions = [str(a).strip()[:300] for a in (body.get("assumptions") or []) if str(a).strip()]
        if not assumptions:
            raise ImportError_("assumptions_required", "State the assumptions behind the estimate (for example single-phase plug flow, no dead volume other than that entered).", 422)
        vol = _math.pi * (d_um / 2000.0) ** 2 * l_mm + dead_ul          # mm^3 == uL
        rel_v = _math.hypot(2 * sd / d_um, sl / l_mm)
        results = []
        for s in srcs:
            if not isinstance(s, dict):
                raise ImportError_("invalid_estimate", "Each flow source must be an object.", 422)
            src = str(s.get("source") or "")
            if src not in FLOW_SOURCES:
                raise ImportError_("invalid_estimate", f"flow source 'source' must be one of {', '.join(FLOW_SOURCES)}.", 422)
            q = _pos(s, "q_ul_min")
            sq = _num(s.get("sigma_q_ul_min") or 0, "sigma_q_ul_min")
            t = vol / q * 60.0
            results.append({"label": str(s.get("label") or "")[:80], "source": src, "channel": (str(s.get("channel") or "")[:80] or None),
                            "q_ul_min": q, "sigma_q_ul_min": sq or None, "residence_time_s": t,
                            "sigma_residence_time_s": t * _math.hypot(rel_v if not dead_ul else 0.0, sq / q) if (sd or sl or sq) else None,
                            "note": "pump-reported flow, not an independent measurement" if src == "pump_reported" else None})
    except ImportError_ as e:
        return _fail(e)
    payload = {"geometry": {"inner_diameter_um": d_um, "length_mm": l_mm, "dead_volume_ul": dead_ul, "volume_ul": vol,
                            "sigma_inner_diameter_um": sd or None, "sigma_length_mm": sl or None},
               "flow_sources": results, "assumptions": assumptions, "method": "plug-flow volume / volumetric flow",
               "label": "estimate (model), not a measurement", "note": (str(body.get("note") or "").strip()[:500] or None),
               "stage_revision": (ctx["meta"].get("stage_revision") or {}).get("id") if ctx else None}
    row, created = pa._st().add_residence_estimate(exp.id, ctx["run_id"] if ctx else None, payload, str(body.get("request_id") or "") or None)
    rk = ctx["run_id"] if ctx else exp.id
    return JSONResponse({"estimate": _residence_view(row, rk), "duplicate": not created}, status_code=201 if created else 200)
