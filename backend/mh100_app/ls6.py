"""Reader for LabSpec 6's own binary files: .l6s (spectrum), .l6m (map or depth/line scan), .l6v (camera image).

HORIBA does not publish this format. What is read here was worked out from files saved on this instrument and checked
against LabSpec's own TXT export of the same acquisitions (identical axes and intensities, to the TXT's rounding):

* The file starts with "LabSpec6". It is a stream of records. A record is an 8-byte key, whose bytes 4..7 are
  `?? 7f 00 00`, followed by an 8-byte value; between records sit 8 bytes (a type code and an id).
* Arrays are stored inline: everything between a record's 16 bytes and the next record's type/id is the array.
  Numbers are little-endian float32.
* An axis is labelled by the `typm` record (its name, e.g. "Spectr", "Z", "X") and the `uni|` record (its unit, e.g.
  "1/cm", "µm") just before its array.
* Spectra: the spectral axis is a strictly increasing float32 array; the intensities are one float32 array of
  N × M values, row by row (row i is the spectrum at position i).
* Scans: the positions are an N-value float32 array whose axis is named X, Y or Z.
* Text: "Acquired\\0dd.mm.yyyy hh:mm:ss" (local time) is the acquisition start; "Full time(mm:ss)" is preceded by the
  scan's total duration "mm:ss".
* Stage position: a `namm` record holding "X (µm)", "Y (µm)" or "Z (µm)" is followed by a `Ûal}` record whose value is
  the stage coordinate as a float64 (µm), where the spectrum was taken. Checked against Z offsets named in file names.
* Settings (LabSpec's Acquisition options and Instrument setup): `namm` (name) and `Ûal}` (value) records. Under
  Acquisition options the value record comes first, then the name; under Instrument setup the name comes first, then
  the value, then a `pos` record with its number. A value or name of up to 7 characters is held in the record itself;
  a longer one is a reference (3 address bytes, 0, length + 1, 0 0 0) to a string stored in a later data block.
  Checked against LabSpec's panels on this instrument and over 223 saved files.
* Camera image (.l6v): X and Y axes (µm) of W and H values, and W × H pixels of 4 bytes, blue-green-red-unused.

Anything that does not fit raises LS6Unreadable with the reason; nothing is ever returned half-decoded."""
from __future__ import annotations

import re
from datetime import datetime

import numpy as np

MAGIC = b"LabSpec6"
_KEY_HIGH = (0xF5, 0xF6, 0xF7, 0xF8)


class LS6Unreadable(ValueError):
    """The file is not a LabSpec 6 file this reader understands. str(e) says why."""


def _keys(b: bytes) -> np.ndarray:
    a = np.frombuffer(b, np.uint8)
    if len(a) < 16:
        return np.zeros(0, np.int64)
    p = np.nonzero(a[5:len(a) - 2] == 0x7F)[0]                 # p + 5 is the 0x7f byte
    p = p[(a[p + 6] == 0) & (a[p + 7] == 0) & np.isin(a[p + 4], _KEY_HIGH)]
    return p.astype(np.int64)


class _File:
    def __init__(self, b: bytes):
        if not b.startswith(MAGIC):
            raise LS6Unreadable("not a LabSpec 6 file (it does not start with 'LabSpec6')")
        self.b = b
        self.keys = _keys(b)
        # (record position, data start, data length in bytes) for every record followed by inline data
        self.blocks: list[tuple[int, int, int]] = []
        for k, p in enumerate(self.keys):
            nxt = int(self.keys[k + 1]) if k + 1 < len(self.keys) else len(b)
            start, end = int(p) + 16, nxt - 8
            if end - start >= 8:                             # two float32s: a 2-point scan's positions
                self.blocks.append((int(p), start, end - start))

    def tag(self, p: int) -> bytes:
        return self.b[p:p + 4]

    def text_value(self, p: int) -> str:
        return self.b[p + 8:p + 16].split(b"\0", 1)[0].decode("latin-1")

    def floats(self, start: int, length: int) -> np.ndarray | None:
        if length % 4:
            return None
        a = np.frombuffer(self.b, "<f4", length // 4, start)
        return a if np.all(np.isfinite(a)) else None

    def labels(self, record_pos: int, back: int = 4) -> tuple[str | None, str | None]:
        """The axis name (typm) and unit (uni|) recorded just before the array at this record. Older files hang the
        array straight off the uni| record, so the record itself counts too."""
        i = int(np.searchsorted(self.keys, record_pos))
        name = unit = None
        for q in self.keys[max(0, i - back):i + 1][::-1]:
            t = self.tag(int(q))
            if t == b"typm" and name is None:
                name = self.text_value(int(q))
            elif t == b"uni|" and unit is None:
                unit = self.text_value(int(q))
        return name, unit


def _unit(u: str | None) -> str | None:
    if u is None:
        return None
    return {"1/cm": "cm-1", "\xb5m": "um"}.get(u, u)


def _acquired(b: bytes) -> datetime | None:
    m = re.search(rb"Acquired\x00(\d{2})\.(\d{2})\.(\d{4}) (\d{2}):(\d{2}):(\d{2})", b)
    if not m:
        return None
    d, mo, y, h, mi, s = (int(v) for v in m.groups())
    try:
        return datetime(y, mo, d, h, mi, s).astimezone()            # LabSpec writes the PC's local time
    except ValueError:
        return None


def _full_time_s(b: bytes) -> float | None:
    """LabSpec's "Full time" of the acquisition, in seconds. Its label names the format: (mm:ss) and, for scans over an
    hour, (hh:mm) hold text such as "1:19"; (s) holds a little-endian float64 in the record just before the label."""
    m = re.search(rb"Full time\(([a-z:]{1,8})\)\x00", b)
    if not m:
        return None
    fmt, win = m.group(1), b[max(0, m.start() - 80):m.start()]
    if fmt == b"s":
        v = re.findall(rb"al\}[\xf5-\xf8]\x7f\x00\x00(.{8})", win, re.S)
        if not v:
            return None
        sec = float(np.frombuffer(v[-1], "<f8")[0])
        return sec if np.isfinite(sec) and 0 < sec < 30 * 86400 else None
    parts = fmt.split(b":")
    scale = {b"hh": 3600, b"mm": 60, b"ss": 1}
    if not all(q in scale for q in parts):
        return None
    found = re.findall(rb"(\d{1,4}(?::\d{2}){%d})\x00" % (len(parts) - 1), win)
    if not found:
        return None
    return float(sum(int(v) * scale[q] for v, q in zip(found[-1].split(b":"), parts)))


def _spectral(f: _File) -> tuple[np.ndarray, str | None, int, np.ndarray]:
    """(x, x unit, record of the intensities, intensities N x M)."""
    axes = []
    for rec, start, length in f.blocks:
        a = f.floats(start, length)
        if a is not None and len(a) >= 32 and a[0] > -2000 and a[-1] < 20000 and np.all(np.diff(a) > 0):
            axes.append((rec, a))
    best = None
    for rec_x, x in axes:
        name, unit = f.labels(rec_x)
        if unit is not None and _unit(unit) == "um":
            continue                                             # a spatial axis, not the spectral one
        m = len(x)
        for rec_y, start, length in f.blocks:
            if rec_y == rec_x or length % (4 * m):
                continue
            n = length // (4 * m)
            if best is None or n * m > best[3].size:
                y = f.floats(start, length)
                if y is not None:
                    best = (x, unit, rec_y, y.reshape(n, m))
    if best is None:
        raise LS6Unreadable("no spectral axis with matching intensities was found")
    return best


_STAGE_NAMES = {b"X (\xb5m)": "x", b"Y (\xb5m)": "y", b"Z (\xb5m)": "z"}


def _stage_um(f: _File) -> dict | None:
    """Where the stage was, {"x", "y", "z"} in µm (any it records), or None."""
    out: dict[str, float] = {}
    keys = [int(q) for q in f.keys]
    for k, q in enumerate(keys):
        if f.tag(q) != b"namm":
            continue
        axis = _STAGE_NAMES.get(f.b[q + 8:q + 16].split(b"\0", 1)[0])
        if axis is None or axis in out:
            continue
        nxt = next((r for r in keys[k + 1:k + 4] if f.tag(r) == b"\xdbal}"), None)
        if nxt is not None:
            v = float(np.frombuffer(f.b, "<f8", 1, nxt + 8)[0])
            if np.isfinite(v) and abs(v) < 1e6:
                out[axis] = v
    return out or None


# LabSpec's setting name -> (key, how to read it). Only these are returned; anything else in the file is ignored.
SETTINGS = {
    "Objective": ("objective", str), "Grating": ("grating", str), "ND Filter": ("nd_filter", str), "Laser": ("laser", str),
    "Hole": ("hole_um", float), "Range": ("spectrometer_range", str), "Detector": ("detector", str),
    "Range (cm-\xb9)": ("range_cm1", str), "Windows": ("windows", int), "Acq. time (s)": ("acq_time_s", float),
    "Accumulations": ("accumulations", int), "Spike filter": ("spike_filter", str), "Dark correction": ("dark_correction", str),
    "ICS correction": ("ics_correction", str), "DeNoise": ("denoise", str), "Readout mode": ("readout_mode", str),
    "Binning": ("binning", int), "Detector temperature (\xb0C)": ("detector_temperature_c", float),
}


def _ref_len(v: bytes) -> int | None:
    """Length of the string a value refers to, if the value is a reference."""
    if v[3] == 0 and v[5:8] == b"\0\0\0" and 2 <= v[4] <= 120 and v[:3] != b"\0\0\0":
        return v[4] - 1
    return None


def _inline_text(v: bytes) -> str | None:
    s = v.split(b"\0", 1)[0]
    if s and all(32 <= c < 127 or c in (0xB0, 0xB5, 0xB9) for c in s) and not v[len(s):].strip(b"\0"):
        return s.decode("latin-1")
    return None


def _inline_number(v: bytes) -> float | int | None:
    d = float(np.frombuffer(v, "<f8")[0])
    if np.isfinite(d) and 1e-200 < abs(d) < 1e12:
        return d
    i = int(np.frombuffer(v, "<i8")[0])
    return i if 0 <= i < 10 ** 6 else None


def _settings(f: _File) -> dict | None:
    """LabSpec's acquisition and instrument settings saved in the file, as {key: value} for the names in SETTINGS."""
    keys = [int(q) for q in f.keys]
    tags = [f.tag(q) for q in keys]
    resolved: list = [None] * len(keys)
    pending: list[tuple[int, int]] = []                 # (record, length of the string it refers to)
    for k, q in enumerate(keys):
        v = f.b[q + 8:q + 16]
        if tags[k] in (b"namm", b"\xdbal}"):
            n = _ref_len(v)
            if n is not None:
                pending.append((k, n))
            else:
                resolved[k] = _inline_text(v)
                if resolved[k] is None and tags[k] == b"\xdbal}":
                    resolved[k] = _inline_number(v)
        end = (keys[k + 1] if k + 1 < len(keys) else len(f.b)) - 8
        data = f.b[q + 16:end]
        if pending and 0 < len(data) < 400:            # strings pooled after a record fill the references waiting for them
            for s in data.split(b"\0"):
                j = next((j for j, (_, n) in enumerate(pending) if s and n == len(s)), None)
                if j is not None:
                    resolved[pending.pop(j)[0]] = s.decode("latin-1")
    out: dict = {}
    for k in range(len(keys)):
        spec = SETTINGS.get(resolved[k]) if tags[k] == b"namm" and isinstance(resolved[k], str) else None
        if spec is None or spec[0] in out:
            continue
        if k + 2 < len(keys) and tags[k + 1] == b"\xdbal}" and tags[k + 2] == b"pos\x08":
            v = resolved[k + 1]                          # Instrument setup: name, value, number
        elif k > 0 and tags[k - 1] == b"\xdbal}":
            v = resolved[k - 1]                          # Acquisition options: value, name
        else:
            continue
        key, kind = spec
        try:
            if v is None:
                continue
            out[key] = round(float(v), 3) if kind is float else int(v) if kind is int else str(v).strip()
        except (TypeError, ValueError):
            continue
    return out or None


def _metadata(b: bytes, f: _File | None = None) -> dict:
    acquired = _acquired(b)
    return {"acquired_local": acquired.isoformat() if acquired else None,
            "acquired_unix_s": acquired.timestamp() if acquired else None,
            "full_time_s": _full_time_s(b), "stage_um": _stage_um(f) if f is not None else None,
            "settings": _settings(f) if f is not None else None}


def read_spectra(raw: bytes, file_mtime_unix_s: float | None = None) -> dict:
    """A .l6s or .l6m file as spectra, in the same shape as evidence_import.parse_labspec_export, plus what LS6 records:
    {"format": "LS6", "layout": "single"|"scan", "x", "x_unit", "spectra": [{"position", "y", "acquired_unix_s"}],
     "n_points", "n_spectra", "order", "position_axis", "position_unit", "timing", "meta"}."""
    f = _File(raw)
    x, x_unit, rec_y, Y = _spectral(f)
    if x_unit is not None and _unit(x_unit) != "cm-1":
        raise LS6Unreadable(f"the spectral axis is in {x_unit}, not Raman shift in cm-1 (set LabSpec's x unit to cm-1)")
    n, m = Y.shape
    meta = _metadata(raw, f)
    positions, axis, pos_unit = [None] * n, None, None
    if n > 1:
        for rec, start, length in f.blocks:
            if rec == rec_y or length != 4 * n:
                continue
            name, unit = f.labels(rec)
            if name in ("X", "Y", "Z"):
                p = f.floats(start, length)
                if p is not None:
                    positions, axis, pos_unit = [float(v) for v in p], name, _unit(unit)
                    break
        if axis is None:
            raise LS6Unreadable(f"a map of {n} spectra whose positions could not be found (2-D maps are not supported yet)")
    # when each spectrum was taken: the start LabSpec records plus an even share of the scan's duration
    start = meta["acquired_unix_s"]
    times: list[float | None] = [None] * n
    timing = None
    if start is not None:
        if n == 1:
            # a single spectrum is stamped "Acquired" as it ends (auto save writes it ~1 s later on the lab PC), so its
            # middle is half its full time earlier, like the mid-point time each scan point gets below
            full = meta["full_time_s"]
            times, timing = ([start - full / 2], "labspec_end_minus_half_full_time") if full else ([start], "labspec_acquired")
        else:
            full = meta["full_time_s"]
            dur = None
            if file_mtime_unix_s is not None and 0 < file_mtime_unix_s - start <= max(1.5 * (full or 0), (full or 0) + 600):
                dur, timing = file_mtime_unix_s - start, "labspec_start_to_file_written"     # auto save: written at the end
            elif full:
                dur, timing = float(full), "labspec_start_plus_full_time"
            if dur is not None:
                times = [start + (i + 0.5) * dur / n for i in range(n)]
    return {"format": "LS6", "layout": "single" if n == 1 else "scan", "x": [float(v) for v in x], "x_unit": "cm-1",
            "x_unit_stated": x_unit is not None,
            "spectra": [{"position": positions[i], "y": [float(v) for v in Y[i]], "acquired_unix_s": times[i]} for i in range(n)],
            "n_points": m, "n_spectra": n, "order": "ascending", "position_axis": axis, "position_unit": pos_unit,
            "timing": timing, "meta": meta}


def read_image(raw: bytes) -> dict:
    """A .l6v camera image: {"rgb": H x W x 3 uint8, "width_px", "height_px", "x_um": (first, last), "y_um": (first, last),
    "meta"}. The X and Y axes give the field of view in µm."""
    f = _File(raw)
    axes = {}
    for rec, start, length in f.blocks:
        name, unit = f.labels(rec)
        if name in ("X", "Y") and name not in axes:
            a = f.floats(start, length)
            if a is not None:
                axes[name] = a
    if "X" not in axes or "Y" not in axes:
        raise LS6Unreadable("no image axes were found (is this a camera image?)")
    w, h = len(axes["X"]), len(axes["Y"])
    for rec, start, length in f.blocks:
        if length == w * h * 4:
            px = np.frombuffer(raw, np.uint8, length, start).reshape(h, w, 4)
            rgb = np.ascontiguousarray(px[..., 2::-1])               # stored blue, green, red, unused
            return {"rgb": rgb, "width_px": w, "height_px": h,
                    "x_um": (float(axes["X"][0]), float(axes["X"][-1])), "y_um": (float(axes["Y"][0]), float(axes["Y"][-1])),
                    "um_per_px": abs(float(axes["X"][-1] - axes["X"][0])) / (w - 1) if w > 1 else None, "meta": _metadata(raw)}
    raise LS6Unreadable(f"no {w} x {h} pixel block was found")


def png_bytes(rgb: np.ndarray) -> bytes:
    import io

    from PIL import Image
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format="PNG", optimize=False)
    return buf.getvalue()
