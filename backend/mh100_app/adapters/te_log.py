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

import hashlib
import json
import math
import uuid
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
    checkpoint_path: str | None = None   # where the reader's cursor is persisted so a backend restart resumes; None = no resume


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
    ckpt = (env.get("MH100_LIVE_TE_LOG_CHECKPOINT") or "").strip() or None
    delim = env.get("MH100_LIVE_TE_LOG_DELIMITER")
    delim = {"tab": "\t", "\\t": "\t"}.get((delim or "").lower(), delim) or None
    return TeLogConfig(path, cols["TIME_COL"], cols["TEMP_COL"], cols["SETPOINT_COL"], delim,
                       (env.get("MH100_LIVE_TE_LOG_TIME_FORMAT") or None), (env.get("MH100_LIVE_TE_LOG_TZ") or None),
                       num("MH100_LIVE_TE_LOG_STALE_AFTER_S", 30.0), num("MH100_LIVE_TE_LOG_CLOCK_TOLERANCE_S", 120.0), ckpt)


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


CHUNK_BYTES = 1024 * 1024
TAIL_SCAN_BYTES = 16 * 1024


def _decode(b: bytes) -> str:
    return b.decode("utf-8-sig", errors="replace")


class LiveTELogReader(SensorAdapter):
    """Tracks progress by BYTE OFFSET in the log, not by row content, so identical-looking rows (same timestamp text, same values)
    are still distinct rows. A row's identity is `<generation>:<offset>` (generation = one continuous file lifetime).

    * Cursor = offset just past the last row handed to the recorder in a poll; it advances only through rows actually returned
      (at most MAX_ROWS_PER_POLL per poll; a larger backlog drains over the following polls, nothing is discarded).
    * Each poll first verifies the last consumed line is still where it was (size and a hash of its bytes). If not (truncated,
      replaced, rotated, header changed) a GAP EVENT is handed off, a new generation starts and the new file is read from its start.
    * The cursor is checkpointed (atomic file write) at the START of the next poll, i.e. once the previous batch was handed off; a
      restart resumes from it (re-delivered rows are dropped by row id at export). A checkpoint that cannot be verified -> gap event.
    * No checkpoint = a fresh start: only the newest row is reported (history is not replayed, and no gap is claimed).
    Logs must be single-byte/UTF-8 text with newline-terminated rows (UTF-16 is not supported and fails closed)."""
    id = "live-te-log"
    kind = "sensor"
    channels = TE_LOG_CHANNELS

    def __init__(self, cfg: TeLogConfig, *, clock: Callable[[], float] = time.monotonic, wall: Callable[[], float] = time.time):
        super().__init__()
        self.cfg, self._clock, self._wall = cfg, clock, wall
        self.path = Path(cfg.path)
        self.name = f"TE Technology log reader ({self.path.name}, read-only; column mapping unverified)"
        self.source = f"{self.id}:{self.path.name}"
        self._cur: dict | None = None        # latest row: values, source_unix_s, received_unix_s, seen_mono, rows (this poll's batch)
        self._header_line: str | None = None
        self._gen: str | None = None
        self._cursor = 0                     # byte offset just past the last handed-off row
        self._last: tuple[int, int, str] | None = None   # (start offset, length, sha1) of the last consumed line
        self._latest_id: str | None = None
        self._ckpt_dirty = False
        self._ckpt_loaded = False
        self.restarts = 0
        self.gaps = 0
        self.possible_gap = False
        self.skipped_rows = 0
        self.last_error: str | None = None
        self.clock_discrepancy_s: float | None = None

    async def connect(self):
        self._connected = self.path.is_file()

    # --- checkpoint ---------------------------------------------------------------------------------------------
    def _save_checkpoint(self):
        p = self.cfg.checkpoint_path
        if not p or self._gen is None:
            return
        try:
            tmp = Path(p + ".tmp")
            tmp.write_text(json.dumps({"path": str(self.path), "gen": self._gen, "cursor": self._cursor, "last": list(self._last) if self._last else None,
                                       "header": self._header_line, "latest_id": self._latest_id}), encoding="utf-8")
            os.replace(tmp, p)
        except OSError as exc:
            self.last_error = f"checkpoint not saved: {exc}"

    def _load_checkpoint(self) -> dict | None:
        p = self.cfg.checkpoint_path
        if not p or not Path(p).is_file():
            return None
        try:
            c = json.loads(Path(p).read_text(encoding="utf-8"))
            return c if c.get("path") == str(self.path) else None
        except (OSError, ValueError):
            return None

    # --- file access ----------------------------------------------------------------------------------------------
    def _parse_header(self, f) -> tuple[str, list[str], str, int]:
        head = f.read(8192)
        if head.startswith((b"\xff\xfe", b"\xfe\xff")):
            raise ValueError("UTF-16 logs are not supported (byte-offset tracking needs a single-byte/UTF-8 log)")
        nl = head.find(b"\n")
        if nl < 0:
            raise ValueError("no complete header line yet")
        header_line = _decode(head[:nl]).rstrip("\r")
        if not header_line.strip():
            raise ValueError("empty header")
        delim = self.cfg.delimiter or next((d for d in DELIMITERS if d in header_line), None)
        if delim is None:
            raise ValueError("cannot detect the delimiter from the header")
        header = [h.strip() for h in self._split(header_line, delim)]
        for col in (self.cfg.time_col, self.cfg.temp_col, self.cfg.setpoint_col):
            if col not in header:
                raise ValueError(f"configured column {col!r} not in log header {header}")
        return header_line, header, delim, nl + 1

    def _split(self, line: str, delim: str) -> list[str]:
        import csv
        return next(csv.reader([line], delimiter=delim), [])

    def _row_from(self, line: str, header: list[str], delim: str, header_line: str) -> dict | None:
        if not line.strip() or line == header_line:
            return None
        cells = [c.strip() for c in self._split(line, delim)]
        if len(cells) != len(header):
            return {"bad": True}
        ti, ci, si = (header.index(c) for c in (self.cfg.time_col, self.cfg.temp_col, self.cfg.setpoint_col))
        try:
            temp, sp = float(cells[ci]), float(cells[si])
        except ValueError:
            return {"bad": True}
        if not (math.isfinite(temp) and math.isfinite(sp)):
            return {"bad": True}
        return {"time_text": cells[ti], "temp": temp, "setpoint": sp, "source_unix_s": parse_timestamp(cells[ti], self.cfg.time_format, self.cfg.tz)}

    @staticmethod
    def _gap(recv: float, note: str) -> dict:
        return {"event": "gap", "note": note, "receipt_unix_s": recv}

    def _continuity_ok(self, f, size: int, header_line: str) -> bool:
        if self._last is None:
            return size >= self._cursor
        start, length, digest = self._last
        if size < start + length or header_line != self._header_line:
            return False
        f.seek(start)
        return hashlib.sha1(f.read(length)).hexdigest() == digest

    def _poll_file(self, recv: float) -> list[dict]:
        """Returns this poll's handoff batch (gap events and rows, oldest first) and updates cursor/latest. Raises OSError/ValueError."""
        events: list[dict] = []
        with open(self.path, "rb") as f:                                     # read-only
            size = os.fstat(f.fileno()).st_size
            header_line, header, delim, data_start = self._parse_header(f)
            if not self._ckpt_loaded:
                self._ckpt_loaded = True
                ck = self._load_checkpoint()
                if ck is not None:
                    self._gen, self._cursor, self._header_line = ck["gen"], int(ck["cursor"]), ck.get("header")
                    self._last = tuple(ck["last"]) if ck.get("last") else None
                    self._latest_id = ck.get("latest_id")
            fresh = self._gen is None
            if not fresh and not self._continuity_ok(f, size, header_line):
                self.restarts += 1; self.gaps += 1; self.possible_gap = True
                events.append(self._gap(recv, "log replaced, truncated or rewritten: continuity with the previously recorded rows could not "
                                              "be established; rows between may be missing"))
                fresh = None                                                # new generation, read the new file from its start
                self._cursor, self._last = data_start, None
            if self._gen is None or fresh is None:
                self._gen = uuid.uuid4().hex[:12]
                self._header_line = header_line
                if fresh:                                                   # first ever start: report only the newest row
                    self._cursor = self._start_of_last_row(f, size, data_start)
            elif header_line != self._header_line:
                self._header_line = header_line
            rows_out, skipped = [], 0
            f.seek(self._cursor)
            buf = f.read(CHUNK_BYTES)
            pos = 0
            while len(rows_out) < MAX_ROWS_PER_POLL:
                nl = buf.find(b"\n", pos)
                if nl < 0:
                    break                                                   # incomplete trailing row: wait for it
                raw = buf[pos:nl + 1]
                line = _decode(raw).rstrip("\r\n")
                start = self._cursor + pos
                row = self._row_from(line, header, delim, header_line)
                pos = nl + 1
                if row is None:
                    self._last = (start, len(raw), hashlib.sha1(raw).hexdigest())
                    continue
                if row.get("bad"):
                    skipped += 1
                    self._last = (start, len(raw), hashlib.sha1(raw).hexdigest())
                    continue
                self._last = (start, len(raw), hashlib.sha1(raw).hexdigest())
                rows_out.append({**row, "event": "row", "row_id": f"{self._gen}:{start}", "receipt_unix_s": recv})
            self._cursor += pos
            if skipped:
                self.skipped_rows += skipped
                events.append(self._gap(recv, f"{skipped} complete log line(s) could not be parsed and were skipped"))
            events.extend(rows_out)
            self._ckpt_dirty = bool(events)
            # live value = the newest complete row in the file (the batch itself when it reaches the end of the file)
            latest = rows_out[-1] if rows_out and self._cursor >= self._complete_end(f, size) else self._tail_latest(f, size, header, delim, header_line)
            if latest is not None:
                latest = {**latest, "row_id": latest.get("row_id") or self._latest_id}
                self._latest_row = latest
        return events

    def _complete_end(self, f, size: int) -> int:
        """Offset just past the last newline in the file (end of the last COMPLETE line)."""
        base = max(0, size - TAIL_SCAN_BYTES)
        f.seek(base)
        tail = f.read()
        i = tail.rfind(b"\n")
        return base + i + 1 if i >= 0 else base

    def _start_of_last_row(self, f, size: int, data_start: int) -> int:
        end = self._complete_end(f, size)
        if end <= data_start:
            return data_start
        base = max(data_start, end - TAIL_SCAN_BYTES)
        f.seek(base)
        body = f.read(end - base)[:-1]                                      # drop the final newline
        j = body.rfind(b"\n")
        return base + j + 1 if j >= 0 else base

    def _tail_latest(self, f, size, header, delim, header_line) -> dict | None:
        end = self._complete_end(f, size)
        base = max(0, end - TAIL_SCAN_BYTES)
        f.seek(base)
        chunk = f.read(end - base)
        offs, lines, off = [], chunk.split(b"\n")[:-1], base
        for ln in lines:
            offs.append(off); off += len(ln) + 1
        for i in range(len(lines) - 1, -1, -1):
            if base > 0 and i == 0:
                break
            r = self._row_from(_decode(lines[i]).rstrip("\r"), header, delim, header_line)
            if r and not r.get("bad"):
                return {**r, "row_id": f"{self._gen}:{offs[i]}"}
        return None

    async def read(self, t_s):
        if self._ckpt_dirty:                                                # previous batch was handed off: now it is safe to persist
            self._save_checkpoint()
            self._ckpt_dirty = False
        recv = self._wall()
        self._latest_row = None
        try:
            batch = self._poll_file(recv)
            self.last_error = None
        except (OSError, ValueError) as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            self._connected = False
            return {ch: missing_sample(t_s, ch, self.source) for ch in self.channels} if self._cur is None else self._samples(t_s)
        self._connected = True
        latest = self._latest_row
        if latest is not None and (latest.get("row_id") != self._latest_id or self._cur is None):
            self._latest_id = latest["row_id"]
            self._cur = {**latest, "received_unix_s": recv, "seen_mono": self._clock(), "rows": []}
            self.last_update_s = t_s
        if self._cur is not None:
            self._cur["rows"] = batch
        return self._samples(t_s)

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
                out.append({**base, "event": "gap", "note": r.get("note"), "source_unix_s": None, "source_time_text": None, "row_id": None,
                            "control_temperature_c": None, "setpoint_c": None})
                continue
            # Identity = the source row (generation:byte offset). Records made before row ids existed fall back to content.
            key = r["row_id"] if r.get("row_id") else (r.get("time_text"), r.get("source_unix_s"), r["temp"], r["setpoint"],
                                                        None if r.get("time_text") else r.get("receipt_unix_s"))
            if key in seen:
                continue
            seen.add(key)
            out.append({**base, "event": "row", "note": None, "row_id": r.get("row_id"), "source_unix_s": r.get("source_unix_s"), "source_time_text": r.get("time_text"),
                        "control_temperature_c": r["temp"], "setpoint_c": r["setpoint"]})
    return out


def log_rows(frames: list[dict]) -> list[dict]:
    return [e for e in log_events(frames) if e["event"] == "row"]
