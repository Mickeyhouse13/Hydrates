"""Read-only reader for the TE Technology software's timestamped temperature/setpoint log.

The TE software on the lab's ThinkCentre owns COM9 (controller address 99); MH-100 never opens that port. It only
READS the log file the TE software writes. The log's real layout has NOT been verified yet (no untouched sample was
available), so nothing is guessed: the column mapping is REQUIRED configuration (`resolve_te_log_config`) and the
tests use a labelled FIXTURE. Until a real sample is inspected (docs/commissioning/TE_LOG_CONTRACT.md) the mapping is
Pending and the channels carry only what the configured columns say.

Behaviour:
  * only complete, newline-terminated rows are used (a half-written last line is ignored);
  * the latest valid row is reported; a file that shrinks or whose header changes is a restart/replace (state reset);
  * the SOURCE timestamp (when parseable, zone known) and the backend RECEIPT time (when this row was first seen) are
    kept separately on every sample; a source clock far from the host clock is flagged, and the reading marked STALE;
  * a row that does not change for `stale_after_s` (or a missing/unreadable file) is STALE/missing -- never a live value.
"""
from __future__ import annotations

import math
from collections import deque
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Mapping

from ..models import InstrumentStatus, Kind, Quality, Sample
from .base import SensorAdapter, missing_sample

CH_CONTROL = "te_control_temp_c"
CH_SETPOINT = "te_setpoint_c"
TE_LOG_CHANNELS = (CH_CONTROL, CH_SETPOINT)
TAIL_BYTES = 64 * 1024
MAX_ROWS_PER_POLL = 2000
MAX_PENDING = 200_000
DELIMITERS = (",", "\t", ";")


class TeLogConfigError(ValueError):
    pass


@dataclass(frozen=True)
class TeLogConfig:
    path: str
    time_col: str
    temp_col: str
    setpoint_col: str
    delimiter: str | None = None        # None = detect from the header among , TAB ;
    time_format: str | None = None      # strptime format; None = ISO-8601 or epoch seconds
    tz: str | None = None               # IANA zone for naive timestamps; None = naive timestamps carry no absolute time
    stale_after_s: float = 30.0
    clock_tolerance_s: float = 120.0


def resolve_te_log_config(env: Mapping[str, str], live: bool) -> TeLogConfig | None:
    path = (env.get("MH100_LIVE_TE_LOG_PATH") or "").strip()
    if not live or not path:
        return None
    cols = {k: (env.get(f"MH100_LIVE_TE_LOG_{k}") or "").strip() for k in ("TIME_COL", "TEMP_COL", "SETPOINT_COL")}
    missing = [f"MH100_LIVE_TE_LOG_{k}" for k, v in cols.items() if not v]
    if missing:
        raise TeLogConfigError("the TE log column mapping is not verified yet; set " + ", ".join(missing) +
                               " from an inspected real log (docs/commissioning/TE_LOG_CONTRACT.md)")
    def num(name, default):
        raw = (env.get(name) or "").strip()
        try:
            return float(raw) if raw else default
        except ValueError:
            raise TeLogConfigError(f"{name} must be a number")
    delim = env.get("MH100_LIVE_TE_LOG_DELIMITER")
    delim = {"tab": "\t", "\\t": "\t"}.get((delim or "").lower(), delim) or None
    return TeLogConfig(path, cols["TIME_COL"], cols["TEMP_COL"], cols["SETPOINT_COL"], delim,
                       (env.get("MH100_LIVE_TE_LOG_TIME_FORMAT") or None), (env.get("MH100_LIVE_TE_LOG_TZ") or None),
                       num("MH100_LIVE_TE_LOG_STALE_AFTER_S", 30.0), num("MH100_LIVE_TE_LOG_CLOCK_TOLERANCE_S", 120.0))


def resolve_te_source(env: Mapping[str, str], live: bool) -> str | None:
    """Which TE source runs: "log" (TE software owns COM9), "serial" (this app owns the port) or None. Never both."""
    if not live:
        return None
    log = bool((env.get("MH100_LIVE_TE_LOG_PATH") or "").strip())
    port = bool((env.get("MH100_LIVE_TE_CONTROLLER_PORT") or "").strip())
    if log and port:
        raise TeLogConfigError("MH100_LIVE_TE_LOG_PATH and MH100_LIVE_TE_CONTROLLER_PORT are mutually exclusive: the TE software "
                               "owns COM9 on this setup, so MH-100 reads its log and never opens the port as well")
    return "log" if log else "serial" if port else None


def parse_timestamp(raw: str, fmt: str | None, tz: str | None) -> float | None:
    """Unix seconds (UTC), or None when the text cannot be parsed or has no known zone."""
    raw = raw.strip()
    try:
        if fmt:
            dt = datetime.strptime(raw, fmt)
        else:
            try:
                return float(raw) if math.isfinite(float(raw)) and float(raw) > 1e8 else None
            except ValueError:
                dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            if not tz:
                return None
            from zoneinfo import ZoneInfo
            dt = dt.replace(tzinfo=ZoneInfo(tz))
        return dt.astimezone(timezone.utc).timestamp()
    except Exception:
        return None


def _decode(b: bytes) -> str:
    if b.startswith((b"\xff\xfe", b"\xfe\xff")):
        return b.decode("utf-16", errors="replace")
    return b.decode("utf-8-sig", errors="replace")


class LiveTELogReader(SensorAdapter):
    id = "live-te-log"
    kind = "sensor"
    channels = TE_LOG_CHANNELS

    def __init__(self, cfg: TeLogConfig, *, clock: Callable[[], float] = time.monotonic, wall: Callable[[], float] = time.time):
        super().__init__()
        self.cfg, self._clock, self._wall = cfg, clock, wall
        self.path = Path(cfg.path)
        self.name = f"TE Technology log reader ({self.path.name}, read-only; column mapping unverified)"
        self.source = f"{self.id}:{self.path.name}"
        self._header: list[str] | None = None
        self._size = 0
        self._row_key: tuple | None = None
        self._cur: dict | None = None        # latest row: values, source_unix_s, received_unix_s, seen_mono
        self.restarts = 0
        self.possible_gap = False
        self.gaps = 0
        self._pending: deque = deque()
        self.last_error: str | None = None
        self.clock_discrepancy_s: float | None = None

    async def connect(self):
        self._connected = self.path.is_file()

    def _split(self, line: str, delim: str) -> list[str]:
        import csv
        return next(csv.reader([line], delimiter=delim), [])

    def _read_rows(self) -> list[dict]:
        st = self.path.stat()
        with open(self.path, "rb") as f:                                   # read-only
            head = f.readline(8192)
            if st.st_size <= TAIL_BYTES:
                f.seek(0); data = f.read(); partial_front = False
            else:
                f.seek(st.st_size - TAIL_BYTES); data = f.read(); partial_front = True
        text = _decode(data)
        lines = text.split("\n")
        if not text.endswith("\n"):
            lines = lines[:-1]                                              # incomplete trailing row: not used
        if partial_front:
            lines = lines[1:]
        lines = [ln.rstrip("\r") for ln in lines]
        header_line = _decode(head).split("\n")[0].rstrip("\r")
        if not header_line:
            raise ValueError("empty file / no header")
        delim = self.cfg.delimiter or next((d for d in DELIMITERS if d in header_line), None)
        if delim is None:
            raise ValueError("cannot detect the delimiter from the header")
        header = [h.strip() for h in self._split(header_line, delim)]
        for col in (self.cfg.time_col, self.cfg.temp_col, self.cfg.setpoint_col):
            if col not in header:
                raise ValueError(f"configured column {col!r} not in log header {header}")
        if self._header is not None and (header != self._header or st.st_size < self._size):
            self.restarts += 1                                              # continuity is judged by _new_rows (gap event), not cleared here
        self._header, self._size = header, st.st_size
        ti, ci, si = (header.index(c) for c in (self.cfg.time_col, self.cfg.temp_col, self.cfg.setpoint_col))
        rows: list[dict] = []
        for line in lines:
            if not line.strip() or line == header_line:
                continue
            cells = [c.strip() for c in self._split(line, delim)]
            if len(cells) != len(header):
                continue                                                    # partial / malformed row
            try:
                temp, sp = float(cells[ci]), float(cells[si])
            except ValueError:
                continue
            if not (math.isfinite(temp) and math.isfinite(sp)):
                continue
            rows.append({"time_text": cells[ti], "temp": temp, "setpoint": sp,
                         "source_unix_s": parse_timestamp(cells[ti], self.cfg.time_format, self.cfg.tz)})
        return rows

    async def read(self, t_s):
        try:
            rows = self._read_rows()
            row = rows[-1] if rows else None
            self.last_error = None if row else "no complete valid row yet"
        except (OSError, ValueError) as exc:
            self.last_error, row = f"{type(exc).__name__}: {exc}", None
            self._connected = False
            return {ch: missing_sample(t_s, ch, self.source) for ch in self.channels} if self._cur is None else self._samples(t_s)
        self._connected = True
        recv = self._wall()
        if rows:
            latest = rows[-1]
            new = self._new_rows(rows, recv)                                # data rows and/or a gap event, oldest first
            self._row_key = (latest["time_text"], latest["temp"], latest["setpoint"])
            self._pending.extend(new)
            if len(self._pending) > MAX_PENDING:                            # backlog beyond any sane size: say so, never drop silently
                dropped = len(self._pending) - MAX_PENDING
                for _ in range(dropped):
                    self._pending.popleft()
                self._pending.appendleft(self._gap(recv, f"backlog overflow: {dropped} oldest unrecorded rows were discarded"))
            if self._cur is None or new:
                self._cur = {**latest, "received_unix_s": recv, "seen_mono": self._clock(), "rows": []}
                self.last_update_s = t_s
        if self._cur is not None:
            # Drain across polls: the per-poll cap limits work, it never discards rows.
            batch = [self._pending.popleft() for _ in range(min(MAX_ROWS_PER_POLL, len(self._pending)))]
            self._cur["rows"] = batch
        return self._samples(t_s)

    @staticmethod
    def _gap(recv: float, note: str) -> dict:
        return {"event": "gap", "note": note, "receipt_unix_s": recv}

    def _new_rows(self, rows: list[dict], recv: float) -> list[dict]:
        """Complete rows after the last one already reported. First poll: only the latest row (a backend restart must not
        replay history; the export also collapses repeats). If the last reported row cannot be found (file replaced, or more
        rows than the tail window), continuity cannot be proven: a gap event is saved ahead of the rows that ARE available."""
        stamp = lambda r: {**r, "event": "row", "receipt_unix_s": recv}
        if self._row_key is None:
            return [stamp(r) for r in rows[-1:]]
        keys = [(r["time_text"], r["temp"], r["setpoint"]) for r in rows]
        for i in range(len(keys) - 1, -1, -1):
            if keys[i] == self._row_key:
                return [stamp(r) for r in rows[i + 1:]]
        self.possible_gap = True
        self.gaps += 1
        return [self._gap(recv, "log replaced or rewritten, or more rows than the read window: continuity with the previously "
                                "recorded rows could not be established; rows between may be missing")] + [stamp(r) for r in rows]

    def _samples(self, t_s) -> dict[str, Sample]:
        c = self._cur
        if c is None:
            return {ch: missing_sample(t_s, ch, self.source) for ch in self.channels}
        stale = (self._clock() - c["seen_mono"]) > self.cfg.stale_after_s
        self.clock_discrepancy_s = None
        if c["source_unix_s"] is not None:
            diff = c["received_unix_s"] - c["source_unix_s"]               # receipt minus source: ~0 when clocks agree
            if abs(diff) > self.cfg.clock_tolerance_s:
                self.clock_discrepancy_s = diff
                stale = True                                                # cannot trust freshness from a skewed/old clock
        q = Quality.STALE if stale else Quality.OK
        ctrl = self._sample(t_s, CH_CONTROL, c["temp"], c, q)
        ctrl.rows = c.get("rows")      # [] = nothing new this poll; absent (None) only in records made before this field existed
        return {CH_CONTROL: ctrl, CH_SETPOINT: self._sample(t_s, CH_SETPOINT, c["setpoint"], c, q)}

    def _sample(self, t_s, ch, v, c, q):
        return Sample(t_s=t_s, channel=ch, value=v, kind=Kind.MEASURED, quality=q, source=self.source,
                      received_unix_s=c["received_unix_s"], source_unix_s=c["source_unix_s"])

    def status(self, now_s, stale_after_s=5.0):
        st = super().status(now_s, stale_after_s)
        bits = ["read-only file handoff; the TE software owns COM9; column mapping/units/clock UNVERIFIED until a real log is inspected"]
        if self.clock_discrepancy_s is not None:
            bits.append(f"CLOCK DISCREPANCY: host receipt differs from the log timestamp by {self.clock_discrepancy_s:+.0f} s")
        if self._cur is not None and self._cur["source_unix_s"] is None:
            bits.append("log timestamp has no verified time zone, so absolute source time is not recorded")
        if self.possible_gap:
            bits.append("a gap in the recorded rows is possible (the last reported row was not found in the log tail)")
        if self.restarts:
            bits.append(f"{self.restarts} file restart(s) handled")
        if self.last_error:
            bits.append(f"last error: {self.last_error}")
        return InstrumentStatus(**{**st.model_dump(), "detail": "; ".join(bits)})


def log_events(frames: list[dict]) -> list[dict]:
    """Recorded frames -> data rows and gap events in recorded order. Each distinct source row is listed once; records made
    before `rows` existed fall back to the frame's latest value."""
    out, seen = [], set()
    for f in frames:
        v = f.get("values") or {}
        c, s = v.get(CH_CONTROL), v.get(CH_SETPOINT)
        if not isinstance(c, dict) or not isinstance(s, dict):
            continue
        items = c.get("rows")
        if items is None:
            if c.get("value") is None or s.get("value") is None:
                continue
            items = [{"event": "row", "time_text": None, "temp": c["value"], "setpoint": s["value"],
                      "source_unix_s": c.get("source_unix_s"), "receipt_unix_s": c.get("received_unix_s")}]
        for r in items:
            base = {"t_s": f.get("t_s"), "frame_wall_unix_s": f.get("sampled_wall_unix_s"), "receipt_unix_s": r.get("receipt_unix_s"),
                    "quality": c.get("quality"), "source": c.get("source")}
            if r.get("event") == "gap":
                out.append({**base, "event": "gap", "note": r.get("note"), "source_unix_s": None, "source_time_text": None,
                            "control_temperature_c": None, "setpoint_c": None})
                continue
            key = (r.get("time_text"), r.get("source_unix_s"), r["temp"], r["setpoint"], None if r.get("time_text") else r.get("receipt_unix_s"))
            if key in seen:
                continue
            seen.add(key)
            out.append({**base, "event": "row", "note": None, "source_unix_s": r.get("source_unix_s"), "source_time_text": r.get("time_text"),
                        "control_temperature_c": r["temp"], "setpoint_c": r["setpoint"]})
    return out


def log_rows(frames: list[dict]) -> list[dict]:
    return [e for e in log_events(frames) if e["event"] == "row"]
