"""Software safety interlock: watches every instrument's readings and stops hardware when a limit is crossed.

This is NOT a certified safety function and does not replace hardware protection. It runs on this PC: it cannot act when
the PC, this program or an instrument's USB link is down. Pressure relief, a pump pressure limit and gas detection must be
independent of it (docs/MH100_pressure_qualification_gate.md, PB-03 and PB-07).

Rules of the design:
- The only thing it ever sends is an instrument's own stop command. It never starts anything or writes a setpoint.
- It ships disarmed: every rule is evaluated and reported, nothing is sent. Arming is a deliberate, saved choice.
- A trip latches, also across a restart. While latched, start commands to the stopped instruments are refused, and the
  stop is repeated until a reading taken after the trip shows the instrument stopped.
- Reset is refused while the cause is still present, and restarts nothing.
- A missing reading is never "ok": the rule shows as not protecting. Losing an instrument that was last seen running is
  itself a trip.
- The stage purge is left alone: a cold stage must stay dry.

No GUI and no serial I/O here. Instrument threads call observe(); Runner calls tick() on its own thread, so an open dialog
or a busy window does not delay a trip.
"""
from __future__ import annotations

import json
import math
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

TICK_S = 0.5
RETRY_S = 3.0        # repeat a stop that no reading has confirmed yet
CLEAR_S = 5.0        # a condition must stay away this long before it counts as cleared
FULL_POWER_PCT = 90.0
MODES = ("off", "alarm", "trip")

OK, VIOLATED, NO_DATA, NO_LIMIT = "ok", "violated", "no data", "no limit set"
STOP_TEXT = {"temperature": "TE output off", "pump": "pump stop", "flow": "flow setpoint 0"}
# a reading that shows the instrument is stopped
SAFE: dict[str, Callable[[dict], bool]] = {
    "temperature": lambda r: r.get("output_on") is False,
    "pump": lambda r: r.get("running") is False,
    "flow": lambda r: _num(r.get("setpoint")) is not None and abs(r["setpoint"]) < 1e-4,
}
TE_FAULTS = ("high", "low", "over-current", "open sensor 1", "low input voltage")  # an unfitted sensor 2 is not one


def _num(value) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


@dataclass(frozen=True)
class Rule:
    id: str
    label: str
    stops: tuple           # instruments a trip stops
    check: Callable        # (engine, limit) -> (status, what was read)
    delay_s: float         # the condition must last this long
    mode: str = "trip"
    limit: float | None = None
    bounds: tuple | None = None   # allowed limits; None: the rule has no limit
    unit: str = ""
    note: str = ""
    source: str = "temperature"   # the instrument the rule reads
    sticky: bool = False          # the instrument may keep reporting it after the stop: reset acknowledges it


def _cold_block(engine) -> float | None:
    r = engine.reading("temperature")
    if r is None or r.get("units") != "°C" or "open sensor 1" in str(r.get("alarms")):
        return None
    return _num(r.get("temperature"))


def _te_high(engine, limit):
    t = _cold_block(engine)
    return (NO_DATA, "") if t is None else (VIOLATED if t > limit else OK, f"{t:.2f} °C")


def _te_low(engine, limit):
    t = _cold_block(engine)
    return (NO_DATA, "") if t is None else (VIOLATED if t < limit else OK, f"{t:.2f} °C")


def _te_alarm(engine, _):
    r = engine.reading("temperature")
    if r is None:
        return NO_DATA, ""
    found = [a for a in str(r.get("alarms") or "none").split(", ") if a in TE_FAULTS]
    return (VIOLATED, ", ".join(found)) if found else (OK, "none")


def _te_runaway(engine, limit):
    """At full power the cold block should approach its setpoint. Moving away from it is what a TE module does when its
    hot side is no longer cooled (the chiller reports nothing to this PC)."""
    r, t = engine.reading("temperature"), _cold_block(engine)
    setpoint, power = (_num(r.get("setpoint")), _num(r.get("power_pct"))) if r else (None, None)
    if t is None or setpoint is None or power is None:
        return NO_DATA, ""
    if not r.get("output_on") or abs(power) < FULL_POWER_PCT:
        engine.best_error = None
        return OK, f"{power:+.0f} % power"
    error = abs(t - setpoint)
    if engine.best_error is None or engine.best_error[0] != setpoint:
        engine.best_error = (setpoint, error)
    engine.best_error = (setpoint, min(engine.best_error[1], error))
    away = error - engine.best_error[1]
    return VIOLATED if away > limit else OK, f"{away:.1f} K away at {power:+.0f} % power"


def _lost(device: str, running: Callable[[dict], bool]):
    def check(engine, limit):
        last = engine.last.get(device)
        if last is None:
            return NO_DATA, ""
        age = engine.clock() - last[0]
        return VIOLATED if age > limit and running(last[1]) else OK, f"last reading {age:.0f} s ago"
    return check


def _pump_stall(engine, _):
    r = engine.reading("pump")
    return (NO_DATA, "") if r is None else (VIOLATED, "stalled") if r.get("stalled") else (OK, str(r.get("state") or ""))


def _frost(engine, limit):
    r = engine.reading("purge")
    margin = _num(r.get("margin_k")) if r else None
    return (NO_DATA, "") if margin is None else (VIOLATED if margin < limit else OK, f"{margin:+.1f} K")


def _external(device: str, key: str, unit: str):
    """A dedicated sensor. Never fitted: not protecting. Fitted, then silent or invalid: treated as over the limit."""
    def check(engine, limit):
        if engine.last.get(device) is None:
            return NO_DATA, ""
        r = engine.reading(device)
        value = _num(r.get(key)) if r else None
        if value is None:
            return VIOLATED, "sensor signal lost"
        return VIOLATED if value > limit else OK, f"{value:g} {unit}"
    return check


# Limits are starting values, NOT validated: the operator sets them for the experiment before arming.
RULES = (
    Rule("te_high", "Cold block too warm", ("temperature",), _te_high, 3, limit=40.0, bounds=(0.0, 80.0), unit="°C"),
    Rule("te_low", "Cold block too cold", ("temperature",), _te_low, 3, limit=-15.0, bounds=(-20.0, 20.0), unit="°C"),
    Rule("te_alarm", "TE controller fault alarm", ("temperature",), _te_alarm, 2,
         note="Sensor 1 open, over-current, low supply voltage, or the controller's own high/low alarm."),
    Rule("te_runaway", "Moving away from setpoint at full power", ("temperature",), _te_runaway, 10, limit=2.0,
         bounds=(0.5, 20.0), unit="K", note="The sign of lost hot-side cooling: the chiller reports nothing to this PC."),
    Rule("te_lost", "TE controller link lost with output on", ("temperature",),
         _lost("temperature", lambda r: r.get("output_on") is not False), 0, limit=10.0, bounds=(5.0, 120.0), unit="s",
         note="The stop can only be delivered once the link is back; until then the output stays as it was."),
    Rule("pump_stall", "Syringe pump stalled", ("pump",), _pump_stall, 0, source="pump", sticky=True,
         note="A blocked line or the end of travel."),
    Rule("pump_lost", "Syringe pump link lost while running", ("pump",),
         _lost("pump", lambda r: r.get("running") is not False), 0, limit=10.0, bounds=(5.0, 120.0), unit="s",
         source="pump", note="The stop can only be delivered once the link is back; until then the pump keeps running."),
    Rule("frost", "Stage dew/frost margin too small", ("temperature",), _frost, 10, mode="alarm", limit=1.0,
         bounds=(0.0, 10.0), unit="K", source="purge", note="Needs the stage purge board."),
    Rule("pressure_high", "Reactor pressure too high", ("pump", "flow"), _external("pressure", "pressure_bar", "bar"), 0,
         bounds=(0.1, 200.0), unit="bar", source="pressure", note="No pressure reading reaches this program, and no maximum working pressure "
                                             "is defined yet. Needs a pump limit and relief that do not rely on software."),
    Rule("gas_high", "Methane detected", ("pump", "flow"), _external("gas", "ch4_pct_lel", "% LEL"), 0,
         bounds=(1.0, 50.0), unit="% LEL", source="gas", note="No detector is fitted. The output is left on: warming the stage melts "
                                                "hydrate and releases more gas."),
)
BY_ID = {rule.id: rule for rule in RULES}


class Interlock:
    def __init__(self, folder: Path | None = None, on_event: Callable[[dict], None] | None = None,
                 clock: Callable[[], float] = time.monotonic):
        self.lock = threading.RLock()
        self.clock = clock
        self.on_event = on_event
        self.file = folder / "interlock.json" if folder else None
        self.stops: dict[str, Callable[[], bool]] = {}   # device -> sends its stop; False when there is no link
        self.last: dict[str, tuple[float, dict]] = {}    # device -> (when, reading)
        self.detached: set[str] = set()                  # disconnected by the operator
        self.best_error = None
        self.armed = False
        self.settings = {r.id: {"mode": r.mode, "limit": r.limit} for r in RULES}
        self.trips: list[dict] = []                      # latched causes, first one first
        self.pending: dict[str, dict] = {}               # latched instrument -> delivery of its stop
        self.state = {r.id: {"status": NO_DATA, "value": "", "since": None, "ok_since": None, "active": False,
                             "acknowledged": False}
                      for r in RULES}
        self.problem = ""                                # settings could not be read or saved
        self.failed = ""                                 # rules that could not be evaluated
        self.beat = clock()
        self._queue: list[dict] = []
        self._load()

    # Readings, from the instrument threads
    def attach(self, device: str) -> None:
        with self.lock:
            self.detached.discard(device)

    def observe(self, device: str, data: dict) -> None:
        with self.lock:
            if device not in self.detached:
                self.last[device] = (self.clock(), data)

    def detach(self, device: str) -> None:
        """The operator disconnected it: it is no longer watched, which is not the same as losing it."""
        with self.lock:
            last = self.last.pop(device, None)
            self.detached.add(device)
            for rule in RULES:
                if rule.source == device:
                    self.state[rule.id].update(active=False, since=None, ok_since=None, status=NO_DATA, value="")
            if last and self.armed and device in SAFE and not SAFE[device](last[1]):
                self._event("not_watched", f"{device} disconnected by the operator while still active")
        self._flush()

    def reading(self, device: str) -> dict | None:
        """The newest reading, or None when it is too old to judge by."""
        last = self.last.get(device)
        return last[1] if last and self.clock() - last[0] <= 10.0 else None

    # Evaluation
    def tick(self) -> None:
        with self.lock:
            now = self.clock()
            failed = []
            for rule in RULES:
                try:
                    self._evaluate(rule, now)
                except Exception as error:      # one rule must not take the others down with it
                    self.state[rule.id]["status"] = NO_DATA
                    failed.append(f"{rule.label}: {type(error).__name__}: {error}")
            self._deliver(now)
            self.failed = "; ".join(failed)
            self.beat = now
        self._flush()

    def _evaluate(self, rule: Rule, now: float) -> None:
        setting, st = self.settings[rule.id], self.state[rule.id]
        if rule.bounds and setting["limit"] is None:
            status, value = NO_LIMIT, ""
        else:
            status, value = rule.check(self, setting["limit"])
        st["status"], st["value"] = status, value
        if status == VIOLATED:
            st["ok_since"] = None
            st["since"] = now if st["since"] is None else st["since"]
        elif status == OK:
            st["ok_since"] = now if st["ok_since"] is None else st["ok_since"]
            st["acknowledged"] = False
            if not st["active"] or now - st["ok_since"] >= CLEAR_S:
                st["since"] = None
        else:
            st["ok_since"] = None
        if setting["mode"] == "off":
            st["active"] = False
            return
        if status == VIOLATED and not st["active"] and now - st["since"] >= rule.delay_s:
            st["active"] = True
            if not (self.armed and setting["mode"] == "trip"):
                self._event("alarm", self._cause(rule, st) + ("" if self.armed else " (interlock not armed: nothing stopped)"))
        elif st["active"] and st["since"] is None:
            st["active"] = False
            self._event("alarm_cleared", rule.label)
        if st["active"] and not st["acknowledged"] and self.armed and setting["mode"] == "trip" and rule.id not in {t["rule"] for t in self.trips}:
            self._trip(rule.id, self._cause(rule, st), rule.stops, now)

    def _cause(self, rule: Rule, st: dict) -> str:
        limit = self.settings[rule.id]["limit"]
        return rule.label + (f": {st['value']}" if st["value"] else "") + (
            f" (limit {limit:g} {rule.unit})" if rule.bounds and limit is not None else "")

    def _trip(self, rule_id: str, cause: str, stops: tuple, now: float) -> None:
        self.trips.append({"rule": rule_id, "cause": cause, "unix_s": time.time(), "stops": list(stops)})
        for device in stops:
            self.pending.setdefault(device, {"sent_at": None, "tripped_at": now, "outcome": "sending"})
        self._deliver(now)                # stop first, write files afterwards
        self._event("trip", f"{cause}; stopping: {', '.join(STOP_TEXT[d] for d in stops)}")
        self._save()

    def _deliver(self, now: float) -> None:
        for device, p in self.pending.items():
            last = self.last.get(device)
            if last and last[0] > p["tripped_at"] and now - last[0] <= 10.0 and SAFE[device](last[1]):
                if p["outcome"] != "confirmed":
                    p["outcome"] = "confirmed"
                    self._event("stop_confirmed", f"{STOP_TEXT[device]}: confirmed by readback")
                continue
            if p["outcome"] == "confirmed":
                if not last or last[0] <= p["tripped_at"] or SAFE[device](last[1]):
                    continue               # no reading since: the lost-link rules cover that
                p["outcome"], p["sent_at"] = "sending", None   # running again while latched
            if p["sent_at"] is not None and now - p["sent_at"] < RETRY_S:
                continue
            p["sent_at"] = now
            send = self.stops.get(device)
            try:
                sent = bool(send and send())
            except Exception:
                sent = False
            outcome = "sent, not confirmed yet" if sent else "NOT delivered: not connected"
            if outcome != p["outcome"] and not sent:
                self._event("stop_failed", f"{STOP_TEXT[device]}: {outcome}")
            p["outcome"] = outcome

    # What the rest of the program asks
    def refusal(self, device: str, setpoint_c: float | None = None) -> str | None:
        """Why a start command or a setpoint must not be sent now, or None."""
        with self.lock:
            for trip in self.trips:
                if device in trip["stops"]:
                    return f"interlock tripped ({trip['cause']}): reset it on the Safety Interlock page first"
            if setpoint_c is not None and self.armed:
                low, high = self.settings["te_low"], self.settings["te_high"]
                if (low["mode"] == "trip" and setpoint_c < low["limit"]) or (high["mode"] == "trip" and setpoint_c > high["limit"]):
                    return f"interlock limits are {low['limit']:g} to {high['limit']:g} °C"
        return None

    def unprotected(self) -> list[str]:
        with self.lock:
            return [f"{r.label}: {self.state[r.id]['status']}" for r in RULES
                    if self.settings[r.id]["mode"] != "off" and self.state[r.id]["status"] in (NO_DATA, NO_LIMIT)]

    def status(self) -> dict:
        with self.lock:
            active = [r.label for r in RULES if self.state[r.id]["active"]]
            return {"armed": self.armed, "tripped": bool(self.trips), "trips": [dict(t) for t in self.trips],
                    "alarms": active, "outcomes": {d: p["outcome"] for d, p in self.pending.items()},
                    "problem": "; ".join(filter(None, (self.problem, self.failed))), "running": self.clock() - self.beat < 5.0,
                    "rules": {r.id: {**self.settings[r.id], "status": self.state[r.id]["status"],
                                     "value": self.state[r.id]["value"], "active": self.state[r.id]["active"]} for r in RULES}}

    # Operator actions. Each returns "" when done, or why it was refused.
    def arm(self) -> str:
        with self.lock:
            now_bad = [r for r in RULES if self.settings[r.id]["mode"] == "trip"
                       and (self.state[r.id]["status"] == VIOLATED or self.state[r.id]["active"])]
            bad = [r.label for r in now_bad if not r.sticky]
            if bad:
                return "not armed, already over a limit: " + ", ".join(bad)
            for rule in now_bad:
                self.state[rule.id]["acknowledged"] = True
            self.armed = True
            self._event("armed", f"{sum(s['mode'] == 'trip' for s in self.settings.values())} rules set to trip")
            self._save()
        self._flush()
        return ""

    def disarm(self) -> str:
        with self.lock:
            if self.trips:
                return "reset the trip first"
            self.armed = False
            self._event("disarmed", "limits are reported, nothing is stopped")
            self._save()
        self._flush()
        return ""

    def reset(self) -> str:
        with self.lock:
            causes = [BY_ID[t["rule"]] for t in self.trips if t["rule"] in BY_ID]
            # no data is not proof that the cause is gone
            still = [r.label for r in causes if not r.sticky and r.source not in self.detached
                     and (self.state[r.id]["active"] or self.state[r.id]["status"] != OK)]
            if still:
                return "cause still present or not readable: " + ", ".join(still)
            waiting = [STOP_TEXT[d] for d, p in self.pending.items() if p["outcome"] != "confirmed" and d in self.last]
            if waiting:
                return "stop not confirmed yet: " + ", ".join(waiting)
            if self.trips:
                for rule in causes:
                    self.state[rule.id]["acknowledged"] = rule.sticky
                self._event("trip_reset", "; ".join(t["cause"] for t in self.trips) + "; nothing was restarted")
            self.trips, self.pending = [], {}
            self._save()
        self._flush()
        return ""

    def test(self) -> str:
        """Proof test: a real trip of every instrument the interlock can stop."""
        with self.lock:
            if not self.armed:
                return "arm the interlock first"
            if self.trips:
                return "already tripped"
            self._trip("test", "Proof test by the operator", tuple(SAFE), self.clock())
        self._flush()
        return ""

    def configure(self, rule_id: str, mode: str, limit: float | None) -> str:
        rule = BY_ID[rule_id]
        if mode not in MODES:
            return f"mode must be one of {', '.join(MODES)}"
        if rule.bounds is None:
            limit = None
        elif limit is not None and not rule.bounds[0] <= limit <= rule.bounds[1]:
            return f"{rule.label}: the limit must be {rule.bounds[0]:g} to {rule.bounds[1]:g} {rule.unit}"
        with self.lock:
            if self.trips:
                return "reset the trip first"
            new = {"mode": mode, "limit": limit}
            pair = {**self.settings, rule_id: new}
            if pair["te_low"]["limit"] is None or pair["te_high"]["limit"] is None:
                return f"{rule.label}: enter a limit"
            if pair["te_low"]["limit"] >= pair["te_high"]["limit"]:
                return "the cold limit must be below the warm limit"
            if rule.limit is not None and limit is None:
                return f"{rule.label}: enter a limit"
            if new != self.settings[rule_id]:
                old = self.settings[rule_id]
                self.settings[rule_id] = new
                show = lambda s: s["mode"] + ("" if s["limit"] is None else f" {s['limit']:g} {rule.unit}")
                self._event("changed", f"{rule.label}: {show(old)} -> {show(new)}")
                self._save()
        self._flush()
        return ""

    # Files. Nothing here may stop a trip from being delivered.
    def _event(self, kind: str, detail: str) -> None:
        self._queue.append({"seq": None, "kind": kind, "detail": detail, "device_ms": None, "acq_qpc_s": None,
                            "acq_wall_unix_s": None, "received_qpc_s": time.perf_counter(),
                            "received_wall_unix_s": time.time()})

    def _flush(self) -> None:
        with self.lock:
            items, self._queue = self._queue, []
        for item in items:
            try:
                if self.on_event:
                    self.on_event(item)
            except Exception as error:
                self.problem = f"events could not be recorded: {error}"

    def _save(self) -> None:
        if not self.file:
            return
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.file.with_suffix(".tmp")
            temporary.write_text(json.dumps({"armed": self.armed, "settings": self.settings, "trips": self.trips},
                                            ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(temporary, self.file)
            self.problem = ""
        except OSError as error:
            self.problem = f"settings could not be saved: {error}"

    def _load(self) -> None:
        if not self.file or not self.file.exists():
            return
        try:
            saved = json.loads(self.file.read_text(encoding="utf-8"))
            settings = {}
            for rule in RULES:
                s = saved["settings"].get(rule.id)
                if s is None:                     # a rule added since: its default applies
                    continue
                limit = s["limit"]
                inside = limit is None if rule.bounds is None else (
                    rule.limit is None if limit is None else rule.bounds[0] <= float(limit) <= rule.bounds[1])
                if s["mode"] not in MODES or not inside:
                    raise ValueError(f"bad setting for {rule.id}")
                settings[rule.id] = {"mode": s["mode"], "limit": limit}
            trips = [{"rule": str(t["rule"]), "cause": str(t["cause"]), "unix_s": float(t["unix_s"]),
                      "stops": [d for d in t["stops"] if d in SAFE]} for t in saved["trips"]]
            armed = saved["armed"] is True
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            self.problem = f"saved settings could not be read, so defaults apply and it is NOT armed: {error}"
            return
        self.settings.update(settings)
        self.armed, self.trips = armed, trips
        for trip in trips:                        # still latched: the stop is sent again when the instrument connects
            for device in trip["stops"]:
                self.pending.setdefault(device, {"sent_at": None, "tripped_at": self.clock(), "outcome": "sending"})


class Runner(threading.Thread):
    """Calls tick() twice a second, on its own thread: for the interlock, and for the cycler (cycling.py)."""

    def __init__(self, interlock):
        super().__init__(daemon=True, name=type(interlock).__name__)
        self.interlock = interlock
        self.quit = threading.Event()

    def run(self) -> None:
        while not self.quit.wait(TICK_S):
            try:
                self.interlock.tick()
            except Exception as error:     # keep evaluating; status() shows "not running" because the beat stopped
                self.interlock.problem = f"evaluation failed: {type(error).__name__}: {error}"
