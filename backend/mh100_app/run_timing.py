"""The shared run timeline: purge controller events, data gaps, and the run's timing files.

While a run records, run_control calls ``on_frame`` after each recorded frame:
- new lines of the Lab Controller's purge_events.jsonl become run events (commands, first airflow, faults,
  phases), each keeping the board's acquisition time and the Lab Controller's receipt time;
- new lines of its interlock_events.jsonl become "interlock_..." run events (trips, stops, resets, limit changes);
- new lines of cycling_events.jsonl become "cycling_..." run events; "cycling_result" keeps each cycle's outcome (nucleation.py);
- a feed that has produced no new reading for longer than its gap threshold becomes a "data_gap" run event,
  and "data_resumed" when readings return.

The run's clock is the host performance counter (clock.py), stored as ``started_qpc_s`` in the run's
"started" event. ``timing_rows`` / ``timing_summary`` build run/timing.csv and run/timing_summary.json.
"""
from __future__ import annotations

import csv
import io
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

from . import clock
from .lab_bridge import bridge_folder

logger = logging.getLogger("mh100.run_timing")

EVENTS_FILE = "purge_events.jsonl"
INTERLOCK_FILE = "interlock_events.jsonl"
CYCLING_FILE = "cycling_events.jsonl"
PURGE_KINDS = {
    "host_command": "purge_command",                  # what the operator asked for, as the Lab Controller sent it
    "command": "purge_command_applied",                # the board accepting it (board clock)
    "flow_confirmed": "purge_first_airflow",           # measured flow first reached the confirm threshold
    "fault": "purge_fault",
    "fault_cleared": "purge_fault_cleared",
    "valve": "purge_valve",
    "mode": "purge_mode",
    "phase": "purge_phase",
    "ready_to_cool": "purge_ready_to_cool",
    "purge_complete": "purge_complete",
    "recooled": "purge_recooled",
    "restart": "purge_restart",
    "host_lost": "purge_host_lost",
    "host_back": "purge_host_back",
    "events_lost": "purge_events_lost",
}
SOURCE_LABELS = {"temperature": "TE controller", "pump": "Syringe pump", "flow": "Flow meter",
                 "purge": "Stage purge controller", "interlock": "Safety interlock"}

# Per recording experiment: where the purge event file was read up to, and each feed's reading history.
_state: dict[str, dict] = {}


def _utc(unix_s) -> str | None:
    if not isinstance(unix_s, (int, float)):
        return None
    return datetime.fromtimestamp(unix_s, timezone.utc).isoformat(timespec="milliseconds")


def begin(eid: str) -> dict:
    """Called when a run starts recording. Returns what the "started" event keeps: the run clock's zero."""
    folder = bridge_folder()
    offsets = {}
    for name in (EVENTS_FILE, INTERLOCK_FILE, CYCLING_FILE):
        try:
            offsets[name] = (Path(folder) / name).stat().st_size if folder else 0
        except OSError:
            offsets[name] = 0
    started = {"started_qpc_s": clock.qpc_s(), "started_unix_s": time.time()}
    _state[eid] = {"offsets": offsets, "feeds": {}, **started}
    return {**started, "clock": "host performance counter (QueryPerformanceCounter), shared with the Lab Controller"}


def end(eid: str) -> None:
    _state.pop(eid, None)


def on_frame(eid: str, frame: dict, run_id: str, add_event) -> None:
    """One recorded frame: new purge events and feed gaps become run events (add_event takes the event dict)."""
    st = _state.get(eid)
    if st is None:
        return
    for item in _new_lines(st, EVENTS_FILE):
        add_event(purge_run_event(item, run_id))
    for item in _new_lines(st, INTERLOCK_FILE):
        add_event(interlock_run_event(item, run_id))
    for item in _new_lines(st, CYCLING_FILE):
        add_event(interlock_run_event(item, run_id, "cycling", "Lab Controller nucleation cycling"))
    for event in _gaps(st, frame, run_id):
        add_event(event)


def _new_lines(st: dict, name: str) -> list[dict]:
    folder = bridge_folder()
    if not folder:
        return []
    path, start = Path(folder) / name, st["offsets"][name]
    try:
        size = path.stat().st_size
    except OSError:
        return []
    if size < start:                 # the file was replaced: read it from the start
        start = 0
    if size == start:
        return []
    with open(path, "rb") as f:
        f.seek(start)
        chunk = f.read(size - start)
    end_at = chunk.rfind(b"\n") + 1  # only complete lines; a partial last line is read next time
    st["offsets"][name] = start + end_at
    out = []
    for line in chunk[:end_at].decode("utf-8", "replace").splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            out.append(item)
    return out


def purge_run_event(item: dict, run_id: str) -> dict:
    """One purge_events.jsonl line as a run event. Its time is when the board acquired it, else when it was received."""
    kind = str(item.get("kind") or "event")
    acquired, received = item.get("acq_wall_unix_s"), item.get("received_wall_unix_s")
    host = kind == "host_command"
    detail = {"text": item.get("detail"), "source": "Lab Controller" if host else "stage purge controller",
              "board_seq": item.get("seq"), "device_ms": item.get("device_ms"),
              "acquired_utc": _utc(acquired), "received_utc": _utc(received),
              "acq_qpc_s": item.get("acq_qpc_s"), "received_qpc_s": item.get("received_qpc_s"),
              "time_basis": "host_send" if host else "device_acquisition" if acquired is not None else "host_receipt"}
    when = acquired if isinstance(acquired, (int, float)) else received
    key = (f"purge:{item.get('seq')}:{item.get('device_ms')}" if item.get("seq") is not None
           else f"purge:{kind}:{item.get('received_qpc_s')}")
    return {"run_id": run_id, "ts_utc": _utc(when) or datetime.now(timezone.utc).isoformat(),
            "kind": PURGE_KINDS.get(kind, f"purge_{kind}"), "step_index": None, "detail": detail, "dedupe_key": key}


def interlock_run_event(item: dict, run_id: str, prefix: str = "interlock", source: str = "Lab Controller safety interlock") -> dict:
    """One interlock (or cycling) event line as a run event, timed when the Lab Controller decided it."""
    kind, when = str(item.get("kind") or "event"), item.get("received_wall_unix_s")
    detail = {"text": item.get("detail"), "source": source, "received_utc": _utc(when),
              "received_qpc_s": item.get("received_qpc_s"), "time_basis": "host_decision"}
    if isinstance(item.get("data"), dict):
        detail["data"] = item["data"]
    return {"run_id": run_id, "ts_utc": _utc(when) or datetime.now(timezone.utc).isoformat(), "kind": f"{prefix}_{kind}",
            "step_index": None, "detail": detail, "dedupe_key": f"{prefix}:{kind}:{item.get('received_qpc_s')}:{item.get('detail')}"}


def _feed_name(source: str) -> str:
    """controller_feed sources are '<name>.csv' paths; the instrument name is the file stem."""
    return Path(source.split(":", 1)[-1]).stem if source else ""


def _gaps(st: dict, frame: dict, run_id: str) -> list[dict]:
    now = frame.get("sampled_qpc_s") or clock.qpc_s()
    seen: dict[str, dict] = {}
    for s in (frame.get("values") or {}).values():
        if isinstance(s, dict) and s.get("read_seq") is not None:
            seen.setdefault(_feed_name(s.get("source") or ""), s)
    out = []
    for name, s in seen.items():
        feed = st["feeds"].setdefault(name, {"last": None, "intervals": [], "gap": None})
        taken = s.get("acquired_qpc_s") or s.get("received_qpc_s")
        if s.get("repeat") is False and taken is not None:
            if feed["last"] is not None and taken > feed["last"]:
                feed["intervals"] = (feed["intervals"] + [taken - feed["last"]])[-30:]
            if feed["gap"] is not None:
                out.append(_gap_event(run_id, "data_resumed", name, feed, now, taken))
                feed["gap"] = None
            feed["last"] = taken
    for name, feed in st["feeds"].items():
        if feed["last"] is None or feed["gap"] is not None:
            continue
        limit = clock.gap_threshold_s(feed["intervals"])
        if now - feed["last"] > limit:
            feed["gap"] = {"since_qpc_s": feed["last"], "threshold_s": limit}
            out.append(_gap_event(run_id, "data_gap", name, feed, now, None))
    return out


def _gap_event(run_id: str, kind: str, name: str, feed: dict, now_qpc: float, resumed_qpc: float | None) -> dict:
    last_unix = time.time() - (clock.qpc_s() - feed["last"])   # feed["last"] is still the reading before the gap
    detail = {"instrument": name, "source": SOURCE_LABELS.get(name, name), "last_reading_utc": _utc(last_unix),
              "threshold_s": round(feed["gap"]["threshold_s"], 3)}
    if kind == "data_resumed" and resumed_qpc is not None:
        detail["gap_s"] = round(resumed_qpc - feed["gap"]["since_qpc_s"], 3)
    return {"run_id": run_id, "ts_utc": datetime.now(timezone.utc).isoformat(), "kind": kind, "step_index": None,
            "detail": detail, "dedupe_key": None}


# ---------------------------------------------------------------------------
# Saved runs: the timing of each reading, and the files of the evidence package
# ---------------------------------------------------------------------------

def started_qpc(events: list[dict]) -> float | None:
    for e in events:
        if e.get("kind") == "started":
            value = (e.get("detail") or {}).get("started_qpc_s")
            if isinstance(value, (int, float)):
                return float(value)
    return None


def reading_times(s: dict, start_qpc: float | None) -> dict:
    """The times one recorded reading carries. Older recordings (before the run clock) have none of the counter times."""
    acquired, received = s.get("acquired_qpc_s"), s.get("received_qpc_s")
    source_unix = s.get("source_unix_s")
    taken = acquired if acquired is not None else received
    received_unix = (source_unix + (received - acquired) if isinstance(source_unix, (int, float)) and acquired is not None
                     and received is not None else source_unix)
    return {"basis": s.get("timestamp_basis"), "acquired_utc": _utc(source_unix), "received_utc": _utc(received_unix),
            "t_reading_run_s": round(taken - start_qpc, 4) if taken is not None and start_qpc is not None else None,
            "device_time_ms": s.get("device_time_ms"), "read_seq": s.get("read_seq"), "repeat": s.get("repeat"),
            "latency_s": s.get("latency_s"), "delayed": s.get("delayed"), "clock_unc_ms": s.get("clock_unc_ms")}


def _readings(tele: dict):
    """Each NEW reading of a Lab Controller run once, in recorded order: (sample, channel, reading)."""
    for sample in tele.get("samples") or []:
        for ch, r in (sample.get("channels") or {}).items():
            if r.get("repeat"):
                continue
            yield sample, ch, r


def _event_run_s(e: dict, start_qpc: float | None, start_unix: float | None) -> float | None:
    d = e.get("detail") or {}
    qpc = d.get("acq_qpc_s") if d.get("acq_qpc_s") is not None else d.get("received_qpc_s")
    if qpc is not None and start_qpc is not None:
        return round(qpc - start_qpc, 4)
    try:
        ts = datetime.fromisoformat(e["ts_utc"].replace("Z", "+00:00")).timestamp()
    except (KeyError, ValueError, AttributeError):
        return None
    return round(ts - start_unix, 4) if start_unix is not None else None


TIMING_COLUMNS = ["t_run_s", "row", "channel_or_event", "unit", "value", "quality", "time_basis", "acquired_utc",
                  "received_utc", "device_time_ms", "read_seq", "latency_s", "delayed", "clock_unc_ms", "source"]


def timing_rows(tele: dict, events: list[dict], start_unix: float | None) -> list[list]:
    """Every new reading and every run event on one time axis: run seconds on the host counter where the reading has
    it, otherwise from its UTC time. Sorted by that time; ties keep recorded order."""
    start_qpc = started_qpc(events)
    units = tele.get("channel_units") or {}
    rows: list[tuple[float, int, list]] = []
    for i, (sample, ch, r) in enumerate(_readings(tele)):
        t = r.get("t_reading_run_s")
        if t is None:
            t = sample.get("t_run_s")
        rows.append((t if t is not None else float("inf"), i, [
            t, "reading", ch, units.get(ch, ""), r.get("value"), r.get("quality"), r.get("basis") or "host_receipt (no counter)",
            r.get("acquired_utc") or r.get("collected_utc"), r.get("received_utc"), r.get("device_time_ms"), r.get("read_seq"),
            r.get("latency_s"), r.get("delayed"), r.get("clock_unc_ms"), r.get("source")]))
    base = len(rows)
    for j, e in enumerate(events):
        d = e.get("detail") or {}
        t = _event_run_s(e, start_qpc, start_unix)
        text = d.get("text") or d.get("instrument") or d.get("reason") or ""
        rows.append((t if t is not None else float("inf"), base + j, [
            t, "event", e["kind"], "", text, "", d.get("time_basis") or "run event (host UTC)",
            d.get("acquired_utc") or e.get("ts_utc"), d.get("received_utc"), d.get("device_ms"), d.get("board_seq"),
            "", "", "", d.get("source") or "run"]))
    rows.sort(key=lambda r: (r[0], r[1]))
    return [r[2] for r in rows]


def timing_csv(tele: dict, events: list[dict], start_unix: float | None) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(TIMING_COLUMNS)
    for row in timing_rows(tele, events, start_unix):
        w.writerow(["" if v is None else v for v in row])
    return buf.getvalue().encode("utf-8")


def _stats(values: list[float]) -> dict:
    if not values:
        return {"median": None, "p95": None, "max": None}
    return {"median": round(clock.percentile(values, 0.5), 4), "p95": round(clock.percentile(values, 0.95), 4),
            "max": round(max(values), 4)}


def timing_summary(tele: dict, events: list[dict], evidence: list[dict] | None = None) -> dict:
    """Per channel: how often it was updated, the gaps, the delays and the timing uncertainty. Plus how each LabSpec
    spectrum was timed: by its own acquisition time, or only by when its file arrived."""
    start_qpc = started_qpc(events)
    per: dict[str, dict] = {}
    for sample, ch, r in _readings(tele):
        if r.get("quality") != "ok" or r.get("value") is None:
            continue
        t = r.get("t_reading_run_s")
        if t is None:
            t = sample.get("t_run_s")
        c = per.setdefault(ch, {"times": [], "latency": [], "delayed": 0, "unc": [], "basis": set()})
        if t is not None:
            c["times"].append(t)
        if r.get("latency_s") is not None:
            c["latency"].append(r["latency_s"])
        c["delayed"] += 1 if r.get("delayed") else 0
        if r.get("clock_unc_ms") is not None:
            c["unc"].append(r["clock_unc_ms"])
        c["basis"].add(r.get("basis") or "host_receipt (no counter)")
    channels = {}
    for ch, c in per.items():
        times = sorted(c["times"])
        intervals = [b - a for a, b in zip(times, times[1:]) if b > a]
        limit = clock.gap_threshold_s(intervals)
        gaps = [{"from_s": round(a, 3), "to_s": round(b, 3), "duration_s": round(b - a, 3)}
                for a, b in zip(times, times[1:]) if b - a > limit]
        channels[ch] = {"unit": (tele.get("channel_units") or {}).get(ch), "n_valid_readings": len(c["times"]),
                        "update_interval_s": _stats(intervals), "gap_threshold_s": round(limit, 3), "gaps": gaps,
                        "latency_s": _stats(c["latency"]), "n_delayed": c["delayed"],
                        "delayed_after_s": clock.DELAYED_AFTER_S,
                        "clock_uncertainty_ms_max": round(max(c["unc"]), 3) if c["unc"] else None,
                        "time_basis": sorted(c["basis"])}
    spectra = [e for e in evidence or [] if e.get("kind") == "raman"]
    arrival = [e for e in spectra if e.get("arrival_time_only")]
    return {
        "run_id": tele.get("run_id"),
        "clock": {"kind": "host performance counter (QueryPerformanceCounter), shared by the Lab Controller and the web app",
                  "started_qpc_s": start_qpc,
                  "note": None if start_qpc is not None else "This run predates the run clock: reading times are the "
                                                             "web app's frame times, to about half a second."},
        "channels": channels,
        "events": {"n": len(events), "purge": sum(1 for e in events if str(e.get("kind", "")).startswith("purge_")),
                   "data_gaps": sum(1 for e in events if e.get("kind") == "data_gap")},
        "labspec": {"n_spectra": len(spectra), "n_arrival_time_only": len(arrival),
                    "note": "Arrival-time-only spectra are timed by when their file appeared, not when LabSpec acquired them."
                    if arrival else None},
        "uncertainty_note": "A reading's time is its acquisition time where the instrument reports one (stage purge "
                            "controller), mapped to the host counter within clock_uncertainty_ms; otherwise the time the "
                            "Lab Controller received the reply. Neither the TE controller, pump nor flow meter reports "
                            "its own acquisition time.",
    }
