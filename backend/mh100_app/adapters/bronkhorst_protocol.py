"""Bronkhorst ML120 / mini CORI-FLOW RS232 ProPar-ASCII protocol: READ-ONLY encode/decode (no I/O).

Source: Bronkhorst manual 9.17.027 (RS232 interface). Frame: ':' + length(2 hex = bytes that follow) + payload hex +
CR LF. Only command 04 (read parameter) is ever built here; there is deliberately no encoder for write (01/02/03)
commands, so the adapter cannot change setpoints, fluid, control mode or anything else.

Request layout (one parameter): node, 04, process, type|index, process, type|index [, string length].
Verified against the manual's own examples (see tests); NOT yet verified against the real instrument.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

NODE = 0x80          # "node 128" always answers on an RS232-connected instrument
CMD_READ = 0x04
CMD_ANSWER = 0x02
CMD_STATUS = 0x00
T_INT, T_FLOAT, T_STRING = 0x20, 0x40, 0x60
MAX_REPLY_BYTES = 128


class ProtocolError(ValueError):
    pass


@dataclass(frozen=True)
class Param:
    name: str
    process: int
    index: int
    ptype: int
    length: int = 0   # string bytes requested (0 = whole)


FMEASURE = Param("fmeasure", 33, 0, T_FLOAT)
TEMPERATURE = Param("temperature", 33, 7, T_FLOAT)
CAPACITY_UNIT = Param("capacity_unit", 1, 31, T_STRING, 7)
FLUID_NAME = Param("fluid_name", 1, 17, T_STRING, 10)
SERIAL = Param("serial", 113, 3, T_STRING, 0)
MODEL = Param("model", 113, 2, T_STRING, 0)
FIRMWARE = Param("firmware", 113, 5, T_STRING, 0)
USERTAG = Param("usertag", 113, 6, T_STRING, 0)
ALLOWED = (FMEASURE, TEMPERATURE, CAPACITY_UNIT, FLUID_NAME, SERIAL, MODEL, FIRMWARE, USERTAG)


def encode_read(p: Param) -> bytes:
    if p not in ALLOWED:
        raise ProtocolError("parameter not on the read-only allow-list")
    body = bytes([NODE, CMD_READ, p.process, p.ptype | p.index, p.process, p.ptype | p.index])
    if p.ptype == T_STRING:
        body += bytes([p.length])
    return b":" + f"{len(body):02X}".encode() + body.hex().upper().encode() + b"\r\n"


def reply_complete(buf: bytes) -> bool:
    return buf.endswith(b"\r\n") and buf.lstrip(b"\r\n").startswith(b":")


def _payload(raw: bytes) -> bytes:
    line = raw.strip(b"\r\n \x00")
    if not line.startswith(b":") or len(line) < 5:
        raise ProtocolError("no ':' frame start")
    try:
        n = int(line[1:3], 16)
        data = bytes.fromhex(line[3:].decode("ascii"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ProtocolError(f"not hex: {exc}")
    if len(data) != n:
        raise ProtocolError(f"length byte {n} != {len(data)} payload bytes")
    return data


def decode_reply(raw: bytes, p: Param):
    """Return float | str for the requested parameter; raise ProtocolError on anything else."""
    if len(raw) > MAX_REPLY_BYTES:
        raise ProtocolError("reply too long")
    data = _payload(raw)
    if len(data) == 1:   # ':01' + code error frame
        raise ProtocolError(f"instrument error frame code {data[0]:02X}")
    if len(data) < 4:
        raise ProtocolError("reply too short")
    cmd = data[1]
    if cmd == CMD_STATUS:
        raise ProtocolError(f"status message {data[2:].hex().upper()}")
    if cmd != CMD_ANSWER:
        raise ProtocolError(f"unexpected command {cmd:02X}")
    proc, spec, rest = data[2], data[3], data[4:]
    if proc != p.process or spec != (p.ptype | p.index):
        raise ProtocolError("reply is for a different parameter")
    if p.ptype == T_FLOAT:
        if len(rest) != 4:
            raise ProtocolError("float needs 4 bytes")
        v = struct.unpack(">f", rest)[0]
        if v != v or v in (float("inf"), float("-inf")):
            raise ProtocolError("non-finite float")
        return v
    if not rest:
        raise ProtocolError("empty string reply")
    n, s = rest[0], rest[1:]
    # Length 0 means "null-terminated": the ML120 answers serial and model queries that way.
    if (n == 0 and not s.endswith(b"\x00")) or (n and n != len(s)):
        raise ProtocolError("string length mismatch")
    return s.split(b"\x00")[0].decode("ascii", "replace").strip()


# capacity-unit string -> multiplier to g/h (mass flow only; anything else is NOT converted)
_TO_G_PER_H = {"g/h": 1.0, "mg/h": 1e-3, "kg/h": 1e3, "g/min": 60.0, "mg/min": 0.06, "g/s": 3600.0, "mg/s": 3.6}


def to_g_per_h(value: float, unit: str) -> float | None:
    k = _TO_G_PER_H.get(unit.strip().lower().replace(" ", "").replace("µ", "u"))
    return None if k is None else value * k
