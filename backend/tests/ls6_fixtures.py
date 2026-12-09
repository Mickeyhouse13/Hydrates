"""Small LabSpec 6 files laid out like the real ones (see mh100_app/ls6.py), for tests that cannot use the lab PC's data."""
from __future__ import annotations

import struct

import numpy as np

_SEP = b"\x09\x10\x00\x00\x11\x22\x33\x04"          # the type code and id LabSpec writes between records


def _rec(tag: bytes, value: bytes = b"", data: bytes = b"") -> bytes:
    return _SEP + tag + b"\xf7\x7f\x00\x00" + value.ljust(8, b"\0")[:8] + data


def _f32(a) -> bytes:
    return np.asarray(a, "<f4").tobytes()


def _text(acquired: str | None, full_time: str | None, full_time_fmt: str = "mm:ss") -> bytes:
    """The text LabSpec stores: "Full time" in the format its label names ((mm:ss), (hh:mm) as text; (s) as a float64
    in the record before the label), and "Acquired"."""
    out = b""
    if full_time and full_time_fmt == "s":
        out += _rec(b"\xdbal}", struct.pack("<d", float(full_time))) + _rec(b"namm", b"", b"\x0d\0\0\0Full time(s)\0")
    elif full_time:
        out += _rec(b"namm", b"", full_time.encode() + b"\0\0\0\0Full time(" + full_time_fmt.encode() + b")\0")
    if acquired:
        out += _rec(b"\xe1\xd3a{", b"", b"Acquired\0" + acquired.encode() + b"\0" * 7)
    return out


def axis(n: int = 400, start: float = 1000.0, step: float = 2.0) -> np.ndarray:
    return start + step * np.arange(n)


def spectra_file(x, Y, positions=None, axis_name: str = "Z", x_unit: bytes = b"1/cm",
                 acquired: str | None = "05.08.2026 14:28:06", full_time: str | None = "05:30", full_time_fmt: str = "mm:ss",
                 positions_on_unit: bool = False, stage_um: dict | None = None, settings: dict | None = None) -> bytes:
    """An .l6s (one row in Y) or .l6m (one row per position). positions_on_unit: lay the positions out as older files do,
    straight after the uni| record with no record of their own."""
    Y = np.atleast_2d(np.asarray(Y, float))
    parts = [b"LabSpec6" + b"\0" * 24,
             _rec(b"typm", b"Intens"), _rec(b"uni|", b"Cnt"), _rec(b"\xdb\xd4l}", struct.pack("<II", 1, Y.size), _f32(Y)),
             _rec(b"typm", b"Spectr"), _rec(b"uni|", x_unit), _rec(b"temx", b"", _f32(x))]
    if positions is not None and positions_on_unit:
        parts += [_rec(b"typm", axis_name.encode()), _rec(b"uni|", b"\xb5m", _f32(positions))]
    elif positions is not None:
        parts += [_rec(b"typm", axis_name.encode()), _rec(b"uni|", b"\xb5m"), _rec(b"\xe3tam", b"", _f32(positions))]
    for ax, v in (stage_um or {}).items():           # as LabSpec lays it out: pos, unit, name, then the value
        parts += [_rec(b"pos\x08"), _rec(b"uni|", b"\xb5m"), _rec(b"namm", f"{ax.upper()} (".encode() + b"\xb5m)"),
                  _rec(b"\xdbal}", struct.pack("<d", v))]
    if settings:
        parts.append(_settings(settings))
    parts.append(_text(acquired, full_time, full_time_fmt))
    return b"".join(parts)


def _ref(s: str) -> bytes:
    """A reference to a pooled string, as LabSpec writes one: 3 address bytes, 0, length + 1, 0 0 0."""
    return b"\x9a,=\x00" + bytes([len(s) + 1]) + b"\0\0\0"


def _val(v) -> tuple[bytes, bytes]:
    """(the 8 bytes of a value record, the string to pool after it, if any)."""
    if isinstance(v, str):
        return (v.encode("latin-1"), b"") if len(v) <= 7 else (_ref(v), v.encode("latin-1") + b"\0")
    if isinstance(v, int):
        return struct.pack("<q", v), b""
    return struct.pack("<d", v), b""


def _settings(settings: dict) -> bytes:
    """The settings in LabSpec's two layouts. Acquisition options: value, then name. Instrument setup (keys starting
    "inst:"): name, value, then a pos record. Strings longer than 7 characters are pooled in a later data block."""
    out = b""
    for name, v in settings.items():
        inst = name.startswith("inst:")
        name = name[5:] if inst else name
        val, pooled_v = _val(v)
        nm, pooled_n = (name.encode("latin-1"), b"") if len(name) <= 7 else (_ref(name), name.encode("latin-1") + b"\0")
        if inst:
            out += (_rec(b"namm", nm) + _rec(b"\xdbal}", val) + _rec(b"pos\x08", struct.pack("<d", 0.0))
                    + _rec(b"uni|", b"", pooled_n + pooled_v))
        else:
            out += _rec(b"\xdbal}", val) + _rec(b"namm", nm, pooled_v + pooled_n)
    return out


def image_file(w: int = 40, h: int = 30, um_half: float = 20.0, acquired: str | None = "05.08.2026 14:28:06") -> tuple[bytes, np.ndarray]:
    """An .l6v camera image, and the RGB picture it holds."""
    rng = np.random.default_rng(1)
    rgb = rng.integers(0, 0x70, (h, w, 3), dtype=np.uint8)
    px = np.zeros((h, w, 4), np.uint8)
    px[..., 0], px[..., 1], px[..., 2] = rgb[..., 2], rgb[..., 1], rgb[..., 0]     # blue, green, red, unused
    raw = b"".join([b"LabSpec6" + b"\0" * 24, _rec(b"\xe3tam", b"", px.tobytes()),
                    _rec(b"typm", b"X"), _rec(b"uni|", b"\xb5m"), _rec(b"\xe3tam", b"", _f32(np.linspace(um_half, -um_half, w))),
                    _rec(b"typm", b"Y"), _rec(b"uni|", b"\xb5m"), _rec(b"\xe3tam", b"", _f32(np.linspace(um_half, -um_half, h))),
                    _text(acquired, None)])
    return raw, rgb
