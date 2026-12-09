"""Saved-evidence import for Step 5: microscope frames and LabSpec plain-text spectra.

Pure parsing, validation and file writing. No instrument or adapter is ever touched: the operator supplies the file.
Layout inside an experiment directory (the existing evidence directories and the existing sidecar convention):

  images/<stem>.png|.jpg       the ORIGINAL uploaded bytes (no re-encoding)
  images/<stem>.json           provenance sidecar (source, acquisition time, import time, alignment, calibration, sha256)
  raman/<stem>.csv             the RAW spectrum parsed from the export (wavenumber_cm1,intensity)
  raman/<stem>.original.txt    the original uploaded text, byte for byte
  raman/<stem>.json            provenance sidecar (parse report, header metadata, sample location, alignment, sha256)
  raman/<stem>.processed.<id>.csv/.json   a saved processed result: method, parameters, input hash (raw is never changed)

Each import writes the sidecar and original first and the listed data file LAST, so a failure part-way leaves nothing that
the evidence list would show, and the partial files are removed.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import io
import json
import math
import os
import pathlib
import re
import threading
import uuid
from datetime import datetime, timezone

import numpy as np

# -- limits (documented in docs/dashboard_workflows.md) ------------------------------------------------
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
IMAGE_FORMATS = {"PNG": ".png", "JPEG": ".jpg"}
MAX_TEXT_BYTES = 5 * 1024 * 1024
MIN_POINTS, MAX_POINTS = 5, 200_000
MAX_HEADER_FIELDS = 60
ACCEPTED_DELIMITERS = ["tab", "semicolon", "comma", "space(s)"]
ACCEPTED_X_HEADERS = ["Raman shift", "Wavenumber", "Shift"]
ACCEPTED_X_UNITS = ["cm-1", "cm^-1", "cm⁻¹", "1/cm"]

WRITE_LOCK = threading.Lock()


class ImportError_(Exception):
    """A rejected import: a stable code, a human message, and an HTTP status (422 unless stated)."""

    def __init__(self, code: str, message: str, status: int = 422, **extra):
        super().__init__(message)
        self.code, self.message, self.status, self.extra = code, message, status, extra


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def parse_utc(value, field: str) -> datetime:
    """An ISO-8601 instant that states its own offset. A time with no offset is refused rather than assumed to be UTC."""
    if not isinstance(value, str) or not value.strip():
        raise ImportError_("invalid_timestamp", f"{field} must be an ISO-8601 time with a UTC offset, for example 2026-03-02T14:05:00Z.")
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        raise ImportError_("invalid_timestamp", f"{field} is not a valid ISO-8601 time.") from None
    if dt.tzinfo is None:
        raise ImportError_("timestamp_without_zone", f"{field} has no time zone. Give it with an offset (Z or +hh:mm); nothing is assumed.")
    return dt.astimezone(timezone.utc)


def decode_b64(value, limit: int, what: str) -> bytes:
    if not isinstance(value, str) or not value:
        raise ImportError_("missing_file", f"No {what} content was sent.")
    if len(value) > (limit * 4) // 3 + 8:
        raise ImportError_("file_too_large", f"The {what} is larger than the {limit // (1024 * 1024)} MB limit.", 413)
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        raise ImportError_("invalid_encoding", f"The {what} content is not valid base64.") from None
    if len(raw) > limit:
        raise ImportError_("file_too_large", f"The {what} is larger than the {limit // (1024 * 1024)} MB limit.", 413)
    if not raw:
        raise ImportError_("empty_file", f"The {what} is empty.")
    return raw


def clean_name(name) -> str:
    base = str(name or "").replace("\\", "/").rsplit("/", 1)[-1]
    base = re.sub(r"[^\w.\- ()]", "_", base).strip()[:120]
    return base or "unnamed"


# -- images ----------------------------------------------------------------------------------------------

def inspect_image(raw: bytes) -> dict:
    """Validate a PNG or JPEG by content (not by extension): decodable, within the pixel limit, and sized."""
    from PIL import Image, UnidentifiedImageError
    try:
        with Image.open(io.BytesIO(raw)) as im:
            fmt = im.format
            width, height = im.size
            if fmt not in IMAGE_FORMATS:
                raise ImportError_("unsupported_image_format", f"Unsupported image format {fmt or 'unknown'}. Supported formats: PNG and JPEG.")
            if width < 1 or height < 1 or width * height > MAX_IMAGE_PIXELS:
                raise ImportError_("image_too_large", f"Images may hold at most {MAX_IMAGE_PIXELS // 1_000_000} megapixels.", 413)
            im.load()
            mode = im.mode
    except ImportError_:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise ImportError_("invalid_image", "The file is not a readable PNG or JPEG image.") from None
    return {"format": fmt, "extension": IMAGE_FORMATS[fmt], "width_px": width, "height_px": height, "mode": mode,
            "media": "image/png" if fmt == "PNG" else "image/jpeg"}


def clean_calibration(raw) -> dict | None:
    """A pixel scale counts as verified only with all three of: µm per pixel, its uncertainty and where it came from."""
    if raw in (None, {}):
        return None
    if not isinstance(raw, dict):
        raise ImportError_("invalid_calibration", "calibration must be an object.")
    um, sig, ref = raw.get("um_per_px"), raw.get("um_per_px_sigma"), str(raw.get("reference") or "").strip()
    if um in (None, "") and sig in (None, "") and not ref:
        return None
    try:
        um_f, sig_f = float(um), float(sig)
    except (TypeError, ValueError):
        raise ImportError_("incomplete_calibration", "A verified pixel scale needs µm per pixel, its uncertainty and a calibration reference; "
                                                      "give all three or none.") from None
    if not (math.isfinite(um_f) and math.isfinite(sig_f)) or um_f <= 0 or sig_f < 0 or not ref:
        raise ImportError_("incomplete_calibration", "A verified pixel scale needs a positive finite µm per pixel, a non-negative uncertainty "
                                                      "and a calibration reference; give all three or none.")
    return {"um_per_px": um_f, "um_per_px_sigma": sig_f, "reference": ref[:300]}


# -- LabSpec plain text -----------------------------------------------------------------------------------

_X_NAME = re.compile(r"raman\s*shift|wavenumber|shift", re.I)
_Y_NAME = re.compile(r"intens|count|signal|cps", re.I)
_CM1 = re.compile(r"cm\s*(\^|⁻|-|−)?\s*[-−⁻]?\s*1|1\s*/\s*cm", re.I)
_UNIT_PAREN = re.compile(r"[\(\[]\s*([^\)\]]*)[\)\]]")


def _decode_text(raw: bytes) -> str:
    if b"\x00" in raw and not raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise ImportError_("binary_file", "This looks like a binary file. Export the spectrum from LabSpec as a plain-text (.txt) file.")
    for enc in ("utf-8-sig", "utf-16") if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ImportError_("unsupported_encoding", "The text could not be decoded (UTF-8, UTF-16 with BOM or Windows-1252 are accepted).")


def _split(line: str, delim: str | None) -> tuple[list[str], str]:
    if delim == "tab" or (delim is None and "\t" in line):
        return [f.strip() for f in line.split("\t")], "tab"
    if delim == "semicolon" or (delim is None and ";" in line):
        return [f.strip() for f in line.split(";")], "semicolon"
    if delim == "comma" or (delim is None and "," in line):
        return [f.strip() for f in line.split(",")], "comma"
    return line.split(), "space(s)"


def _kv(line: str) -> tuple[str, str] | None:
    body = line.lstrip("#;").strip()
    for sep in ("=", ":", "\t"):
        if sep in body:
            k, v = body.split(sep, 1)
            k, v = k.strip(), v.strip().lstrip("=:\t ").strip()
            if k:
                return k[:80], v[:300]
    return None


def parse_labspec_text(raw: bytes) -> dict:
    """Parse ONE supported layout: a plain-text export with two columns, Raman shift (cm-1) then intensity.

    Optional `#` / `;` header lines (key = value) before the data become instrument metadata, verbatim and unparsed.
    An optional single column-name row ("Raman shift (cm-1)<TAB>Intensity (counts)") states the units. Without it the file
    is still previewed but the units are reported as not stated, and saving needs the operator to confirm cm-1.
    Delimiters: tab, semicolon, comma or runs of spaces; decimal point only. Every row must have exactly two finite numbers."""
    text = _decode_text(raw)
    first = next((line for line in text.splitlines() if line.strip() and line.strip()[0] not in "#;"), "")
    if _is_array_header(first.split("\t")):
        rows = sum(1 for line in text.splitlines() if line.strip()) - 1
        raise ImportError_("array_export", f"This is a LabSpec scan export ({rows} spectra, one per row). This dialog imports one spectrum; "
                                            "save single spectra from LabSpec, or let the LabSpec watch folder import scans.")
    header: dict[str, str] = {}
    header_notes: list[str] = []
    names: list[str] | None = None
    delim: str | None = None
    xs: list[float] = []
    ys: list[float] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        s = line.strip()
        if not s:
            continue
        if s[0] in "#;" and not xs:
            kv = _kv(s)
            if kv and len(header) < MAX_HEADER_FIELDS:
                header[kv[0]] = kv[1]
            elif len(header_notes) < 20:
                header_notes.append(s.lstrip("#; ")[:200])
            continue
        fields, d = _split(s, delim)
        if delim is None:
            delim = d
        elif d != delim and delim != "space(s)":
            fields, _ = _split(s, delim)
        fields = [f for f in fields if f != ""] if delim == "space(s)" else fields
        if len(fields) != 2:
            raise ImportError_("wrong_column_count", f"Line {lineno} has {len(fields)} columns; exactly two are expected "
                                                      "(Raman shift, intensity).", line=lineno)
        try:
            x, y = float(fields[0]), float(fields[1])
        except ValueError:
            if not xs and names is None:                      # the one column-name row, before any data
                names = fields
                continue
            if re.fullmatch(r"-?\d+,\d+", fields[0]) or re.fullmatch(r"-?\d+,\d+", fields[1]):
                raise ImportError_("decimal_comma", f"Line {lineno} uses a decimal comma. Export with a decimal point.", line=lineno) from None
            raise ImportError_("non_numeric_value", f"Line {lineno} has a value that is not a number: {s[:60]!r}.", line=lineno) from None
        if not (math.isfinite(x) and math.isfinite(y)):
            raise ImportError_("nonfinite_value", f"Line {lineno} has a non-finite value (NaN or infinity).", line=lineno)
        xs.append(x)
        ys.append(y)
        if len(xs) > MAX_POINTS:
            raise ImportError_("too_many_points", f"More than {MAX_POINTS} points; this importer takes single spectra only.", 413)
    if len(xs) < MIN_POINTS:
        raise ImportError_("too_few_points", f"Only {len(xs)} data rows were found; at least {MIN_POINTS} are needed for a spectrum.")
    # column names and units
    x_unit = y_unit = None
    units_stated = False
    if names is not None:
        if len(names) != 2:
            raise ImportError_("unsupported_header", f"The column-name row {names!r} must name exactly two columns: Raman shift and intensity.")
        m = _UNIT_PAREN.search(names[0])
        unit_text = (m.group(1) if m else names[0]).strip()
        if _CM1.search(names[0]) or _CM1.search(unit_text):
            x_unit, units_stated = "cm-1", True
        elif m or re.search(r"\b(nm|um|µm|ev|mev|thz|ghz)\b", names[0], re.I):
            raise ImportError_("unsupported_unit", f"The first column is in {unit_text or names[0]!r}; only Raman shift in cm-1 is accepted.")
        if not _X_NAME.search(names[0]) or not _Y_NAME.search(names[1]):
            raise ImportError_("unsupported_header", f"Column names {names!r} are not Raman shift / intensity. Accepted first columns: "
                                                     f"{', '.join(ACCEPTED_X_HEADERS)}.")
        m2 = _UNIT_PAREN.search(names[1])
        y_unit = m2.group(1).strip() if m2 else None
    arr = np.asarray(xs)
    diffs = np.diff(arr)
    if not (np.all(diffs > 0) or np.all(diffs < 0)):
        raise ImportError_("non_monotonic_axis", "The Raman shift column is not strictly increasing or decreasing (repeated or unordered "
                                                  "values). This importer takes one spectrum per file.")
    if abs(float(arr.min())) > 20000 or abs(float(arr.max())) > 20000:
        raise ImportError_("implausible_axis", "Raman shift values beyond ±20000 cm-1 were found; check that column one is Raman shift.")
    warnings = []
    if not units_stated:
        warnings.append("The file does not state its units. The first column is read as Raman shift in cm-1 only if you confirm it.")
    return {"x": xs, "y": ys, "n_points": len(xs), "delimiter": delim or "space(s)", "column_names": names, "x_unit": x_unit, "y_unit": y_unit,
            "units_stated": units_stated, "header": header, "header_notes": header_notes,
            "x_min": float(arr.min()), "x_max": float(arr.max()), "order": "descending" if diffs[0] < 0 else "ascending",
            "y_min": float(min(ys)), "y_max": float(max(ys)), "warnings": warnings}


MAX_ARRAY_SPECTRA = 1000
# A LabSpec Raman spectrum has hundreds to thousands of points. Map colour profiles and other small two-column exports
# (e.g. "Blue map.txt": 50 points from -1000) are not spectra; the folder watcher skips files below this.
MIN_WATCH_POINTS = 100


def _is_array_header(fields: list[str]) -> bool:
    return len(fields) > 3 and fields[0] == ""


def parse_labspec_array(raw: bytes) -> dict:
    """LabSpec "text with axis" export of an ARRAY (depth or line scan, time series): row 1 is the Raman shift axis after an
    empty first cell; every following row is one spectrum, its first cell the scan position (unit not stated in the file).
    Tab-separated, decimal point. Seen on the lab PC: 6 to 11 spectra x 896 to 10 912 points."""
    text = _decode_text(raw)
    rows = [line.rstrip("\r\n") for line in text.splitlines() if line.strip()]
    if not rows:
        raise ImportError_("too_few_points", "The file is empty.")
    head = rows[0].split("\t")
    if not _is_array_header(head):
        raise ImportError_("not_array", "Row 1 is not a LabSpec array axis (an empty first cell, then Raman shift values).")
    try:
        axis = [float(v) for v in head[1:] if v.strip() != ""]
    except ValueError:
        raise ImportError_("non_numeric_value", "Row 1 (the Raman shift axis) has a value that is not a number.") from None
    n = len(axis)
    if n < MIN_POINTS:
        raise ImportError_("too_few_points", f"The axis has only {n} points.")
    if n > MAX_POINTS:
        raise ImportError_("too_many_points", f"The axis has more than {MAX_POINTS} points.", 413)
    arr = np.asarray(axis)
    diffs = np.diff(arr)
    if not (np.all(diffs > 0) or np.all(diffs < 0)):
        raise ImportError_("non_monotonic_axis", "The Raman shift axis in row 1 is not strictly increasing or decreasing.")
    if abs(float(arr.min())) > 20000 or abs(float(arr.max())) > 20000:
        raise ImportError_("implausible_axis", "Raman shift values beyond ±20000 cm-1 were found in row 1.")
    spectra = []
    for lineno, line in enumerate(rows[1:], start=2):
        fields = line.split("\t")
        if fields and fields[-1].strip() == "":
            fields = fields[:-1]
        if len(fields) != n + 1:
            raise ImportError_("wrong_column_count", f"Row {lineno} has {len(fields) - 1} intensities; the axis has {n}.", line=lineno)
        try:
            values = [float(v) for v in fields]
        except ValueError:
            if any(re.fullmatch(r"-?\d+,\d+", v.strip()) for v in fields[:5]):
                raise ImportError_("decimal_comma", f"Row {lineno} uses a decimal comma. Export with a decimal point.", line=lineno) from None
            raise ImportError_("non_numeric_value", f"Row {lineno} has a value that is not a number.", line=lineno) from None
        if not all(math.isfinite(v) for v in values):
            raise ImportError_("nonfinite_value", f"Row {lineno} has a non-finite value (NaN or infinity).", line=lineno)
        spectra.append({"position": values[0], "y": values[1:]})
        if len(spectra) > MAX_ARRAY_SPECTRA:
            raise ImportError_("too_many_spectra", f"More than {MAX_ARRAY_SPECTRA} spectra in one file.", 413)
    if not spectra:
        raise ImportError_("too_few_points", "The file has an axis row but no spectra.")
    return {"layout": "array", "x": axis, "spectra": spectra, "n_points": n, "n_spectra": len(spectra),
            "x_min": float(arr.min()), "x_max": float(arr.max()), "order": "descending" if diffs[0] < 0 else "ascending",
            "position_unit": None}


def parse_labspec_export(raw: bytes) -> dict:
    """Either supported LabSpec text layout, as a list of spectra: {"layout": "single"|"array", "x", "spectra": [{"position", "y"}]}."""
    text = _decode_text(raw)
    first = next((line for line in text.splitlines() if line.strip() and line.strip()[0] not in "#;"), "")
    if _is_array_header(first.split("\t")):
        return parse_labspec_array(raw)
    single = parse_labspec_text(raw)
    return {**single, "layout": "single", "spectra": [{"position": None, "y": single["y"]}], "n_spectra": 1, "position_unit": None}


# -- processing -----------------------------------------------------------------------------------------

BASELINE_METHODS = ("none", "polynomial")


def clean_processing(raw) -> dict:
    """Validated parameters for the basic workflow: optional polynomial baseline subtraction, optional peak suggestions."""
    raw = raw if isinstance(raw, dict) else {}
    base = raw.get("baseline") or {"method": "none"}
    method = base.get("method", "none")
    if method not in BASELINE_METHODS:
        raise ImportError_("invalid_processing", f"baseline.method must be one of {', '.join(BASELINE_METHODS)}.")
    out: dict = {"baseline": {"method": method}}
    if method == "polynomial":
        try:
            order, iters = int(base.get("order", 3)), int(base.get("iterations", 50))
        except (TypeError, ValueError):
            raise ImportError_("invalid_processing", "baseline.order and baseline.iterations must be integers.") from None
        if not 1 <= order <= 6 or not 1 <= iters <= 200:
            raise ImportError_("invalid_processing", "baseline.order must be 1-6 and baseline.iterations 1-200.")
        out["baseline"].update({"order": order, "iterations": iters})
    peaks = raw.get("peaks")
    if peaks:
        try:
            frac, sep = float(peaks.get("prominence_fraction", 0.05)), float(peaks.get("min_separation_cm1", 8.0))
        except (TypeError, ValueError):
            raise ImportError_("invalid_processing", "peaks.prominence_fraction and peaks.min_separation_cm1 must be numbers.") from None
        if not (0 < frac <= 1) or not (0 < sep <= 500):
            raise ImportError_("invalid_processing", "peaks.prominence_fraction must be in (0, 1] and peaks.min_separation_cm1 in (0, 500].")
        out["peaks"] = {"method": "scipy.signal.find_peaks", "prominence_fraction": frac, "min_separation_cm1": sep}
    return out


def process_spectrum(x: list[float], y: list[float], params: dict) -> dict:
    """Baseline subtraction (iterative polynomial, each pass clipping to the fitted curve so peaks do not pull it up) and
    peak SUGGESTIONS. Deterministic; the raw arrays are never modified. Suggestions are not identifications."""
    xa, ya = np.asarray(x, float), np.asarray(y, float)
    base = np.zeros_like(ya)
    b = params["baseline"]
    if b["method"] == "polynomial":
        xn = (xa - xa.mean()) / (np.ptp(xa) or 1.0)
        work = ya.copy()
        for _ in range(b["iterations"]):
            coef = np.polyfit(xn, work, b["order"])
            fit = np.polyval(coef, xn)
            work = np.minimum(work, fit)
        base = np.polyval(np.polyfit(xn, work, b["order"]), xn)
    processed = ya - base
    suggestions: list[dict] = []
    if params.get("peaks"):
        from scipy.signal import find_peaks
        p = params["peaks"]
        step = float(np.median(np.abs(np.diff(xa)))) or 1.0
        span = float(np.ptp(processed)) or 1.0
        idx, props = find_peaks(processed, prominence=p["prominence_fraction"] * span, distance=max(1, int(round(p["min_separation_cm1"] / step))))
        suggestions = [{"position_cm1": float(xa[i]), "intensity": float(processed[i]), "prominence": float(pr)}
                       for i, pr in zip(idx, props["prominences"])]
    return {"baseline": base.tolist(), "processed": processed.tolist(), "suggested_peaks": suggestions}


# -- writing --------------------------------------------------------------------------------------------

def stem_for(request_id: str | None, eid: str, prefix: str) -> str:
    """Deterministic for a repeated request (a retry finds the same record); random without a request id."""
    token = hashlib.sha1(f"{eid}\x00{prefix}\x00{request_id}".encode()).hexdigest()[:12] if request_id else uuid.uuid4().hex[:12]
    return f"{prefix}_{token}"


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def read_sidecar(path: pathlib.Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_atomic(path: pathlib.Path, payload: bytes) -> None:
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:6]}.tmp")
    try:
        with open(tmp, "xb") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def write_record(files: list[tuple[pathlib.Path, bytes]]) -> None:
    """Write files in order (the evidence list keys off the LAST one). On any failure remove what this call wrote."""
    done: list[pathlib.Path] = []
    try:
        for path, payload in files:
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                raise ImportError_("record_exists", f"{path.name} already exists; nothing was overwritten.", 409)
            write_atomic(path, payload)
            done.append(path)
    except BaseException:
        for p in done:
            p.unlink(missing_ok=True)
        raise


def csv_bytes(header: list[str], cols: list[list[float]]) -> bytes:
    buf = io.StringIO()
    buf.write(",".join(header) + "\n")
    for row in zip(*cols):
        buf.write(",".join(repr(float(v)) for v in row) + "\n")
    return buf.getvalue().encode("utf-8")
