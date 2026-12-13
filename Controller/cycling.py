"""Automated nucleation cycling: cool, hold until hydrate forms, melt, repeat. SIMULATION ONLY.

One capillary gives one induction time per cooldown; nucleation is random, so a rate needs many. The cycler steps the TE
setpoint between a target below the equilibrium temperature and a melt temperature above it, and times each formation from
the warming of the probe on the capillary wall (the TE controller's input 2), as backend/mh100_app/heat_release.py does.

It refuses to run on real instruments: there is no switch for that in this program. Before one is added the rig needs a fitted and
tested probe, a proof-tested interlock, a check of how much gas the melt releases, and a way to make the output safe when
this PC stops (the TE controller keeps its last setpoint). See docs/nucleation_cycling.md.

Rules:
- It runs only while the safety interlock is armed, with every TE rule set to trip, and stops when that is no longer so.
- Every ending turns the TE output off: finished, stopped by the operator, an interlock trip, a lost reading or probe, a
  setpoint or output changed by anyone else, a step that takes too long, or a crash (done at the next start).
- Every command is checked by readback.

One hold, after the block has stayed within BAND_K of the target for settle_s:
  baseline   the first baseline_s of (wall - block): its mean and spread
  watching   a CUSUM for warming. An alarm is a formation; its time is where the excursion began. Waiting is counted from
             GUARD_S after the baseline, so a formation in the baseline's last seconds is not taken for an instant one.
  outcomes   "nucleated"; "censored" (max_hold_s of watching without a warming); "void" (hydrate formed, or something else
             moved the signal, before watching began: the baseline drifts, the warming starts inside the guard time, or the
             signal falls below its baseline as the tail of an earlier formation does).
A void hold says nothing about the waiting time, so it is left out. That does not bias the rate if nucleation is memoryless:
the waiting time from any moment then has the same distribution. The web app's Weibull fit tests that assumption.

No GUI and no serial I/O here. observe() is called with every TE reading, tick() twice a second.
"""
from __future__ import annotations

import json
import math
import os
import statistics
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

BAND_K = 0.2
READBACK_S = 10.0          # a command must be read back within this
LOST_S = 10.0              # no reading for this long ends the run
PROBE_LOST_S = 10.0
RETRY_S = 3.0
CUSUM_K, CUSUM_H = 1.0, 10.0
NOISE_FLOOR_K = 0.005      # input 2 reads in 0.01 K steps
MIN_BASELINE_READINGS = 15
DRIFT_Z = 4.0              # the two halves of a steady baseline differ by less than this many standard errors
GUARD_S = 15.0
LIMIT_MARGIN_K = 2.0       # stay this far inside the interlock's temperature limits
TE_RULES = ("te_high", "te_low", "te_alarm", "te_runaway", "te_lost")
SIMULATION_ONLY = ("cycling runs on simulated instruments only: it is not released for the real rig "
                   "(docs/nucleation_cycling.md lists what is missing)")

# name: (label, default, minimum, maximum, unit)
FIELDS = {
    "t_eq_c": ("Equilibrium temperature (entered, not measured)", 8.0, -5.0, 30.0, "°C"),
    "target_c": ("Cold target", 3.0, -15.0, 25.0, "°C"),
    "melt_c": ("Melt temperature", 18.0, 0.0, 35.0, "°C"),
    "cycles": ("Cycles", 20, 1, 500, ""),
    "max_hold_s": ("Longest watch per cycle", 1800.0, 60.0, 86400.0, "s"),
    "settle_s": ("Settling before the baseline", 60.0, 10.0, 1800.0, "s"),
    "baseline_s": ("Baseline", 60.0, 30.0, 600.0, "s"),
    "grow_s": ("Growth after formation", 60.0, 0.0, 3600.0, "s"),
    "melt_s": ("Melt hold", 600.0, 10.0, 86400.0, "s"),
    "step_timeout_s": ("Longest time to reach a temperature", 1800.0, 60.0, 7200.0, "s"),
}


@dataclass(frozen=True)
class Program:
    t_eq_c: float = 8.0
    target_c: float = 3.0
    melt_c: float = 18.0
    cycles: int = 20
    max_hold_s: float = 1800.0
    settle_s: float = 60.0
    baseline_s: float = 60.0
    grow_s: float = 60.0
    melt_s: float = 600.0
    step_timeout_s: float = 1800.0

    def problem(self) -> str:
        for name, (label, _, low, high, unit) in FIELDS.items():
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
                return f"{label} must be {low:g} to {high:g} {unit}".rstrip()
        if int(self.cycles) != self.cycles:
            return "Cycles must be a whole number"
        if self.target_c >= self.t_eq_c:
            return "the cold target must be below the equilibrium temperature"
        if self.melt_c < self.t_eq_c + 1.0:
            return "the melt temperature must be at least 1 K above the equilibrium temperature"
        return ""


class Watcher:
    """Formation in one hold, reading by reading."""

    def __init__(self, baseline_s: float):
        self.baseline_s = baseline_s
        self.points: list[tuple[float, float]] = []
        self.mean = self.sigma = None
        self.start = None                 # when watching began
        self.up = self.down = 0.0
        self.zero = None                  # the last time the warming sum was zero
        self.peak = 0.0

    def add(self, t: float, r: float) -> str:
        """"baseline", "watching", "nucleated" or "void"."""
        if self.start is None:
            self.points.append((t, r))
            if t - self.points[0][0] < self.baseline_s or len(self.points) < MIN_BASELINE_READINGS:
                return "baseline"
            values = [v for _, v in self.points]
            # the noise from reading to reading: unlike the spread of the values, a drift does not inflate it
            steps = [b - a for a, b in zip(values, values[1:])]
            self.mean = statistics.fmean(values)
            self.sigma = max(math.sqrt(statistics.fmean(d * d for d in steps) / 2), NOISE_FLOOR_K)
            self.zero, self.start = t, t + GUARD_S
            half = len(values) // 2
            drift = statistics.fmean(values[half:]) - statistics.fmean(values[:half])
            return "void" if abs(drift) > DRIFT_Z * self.sigma * 2 / math.sqrt(len(values)) else "watching"
        z = (r - self.mean) / self.sigma
        self.peak = max(self.peak, r - self.mean)
        self.up, self.down = max(0.0, self.up + z - CUSUM_K), max(0.0, self.down - z - CUSUM_K)
        if self.up > CUSUM_H:
            return "nucleated" if self.zero >= self.start else "void"
        if self.down > CUSUM_H:
            return "void"
        if self.up == 0.0:
            self.zero = t
        return "watching"


class Cycler:
    def __init__(self, guard, simulated: bool, folder: Path | None = None, on_event: Callable[[dict], None] | None = None,
                 clock: Callable[[], float] = time.monotonic):
        self.guard, self.simulated, self.folder, self.on_event, self.clock = guard, simulated, folder, on_event, clock
        self.lock = threading.RLock()
        # set by the app: both queue a command on the TE worker and return False when there is no link
        self.send_setpoint: Callable[[float, bool], bool] = lambda celsius, output_on: False
        self.send_off: Callable[[], bool] = lambda: False
        self.program: Program | None = None
        self.phase, self.message, self.problem = "idle", "", ""
        self.cycle = 0
        self.results: list[dict] = []
        self.run_id = ""
        self.last: tuple[float, dict] | None = None
        self.expected: float | None = None
        self.sent_at = self.phase_at = self.in_band = self.probe_at = 0.0
        self.verified = False
        self.watcher: Watcher | None = None
        self.off: dict | None = None      # delivery of the final "output off"
        self._queue: list[dict] = []
        self._recover()

    @property
    def running(self) -> bool:
        return self.phase in ("cooling", "holding", "growing", "melting")

    # Operator
    def refusals(self, program: Program) -> list[str]:
        if not self.simulated:
            return [SIMULATION_ONLY]
        with self.lock:
            out = []
            if self.running:
                out.append("already running")
            if self.off and self.off["outcome"] != "confirmed":
                out.append("the last run's output off is not confirmed yet")
            if program.problem():
                out.append(program.problem())
            out += self._unsafe()
            reading = self._reading()
            if reading is None:
                out.append("the temperature controller is not connected")
            elif self._wall(reading) is None:
                out.append("no capillary-wall probe on the controller's sensor 2 input")
            low, high = (self.guard.settings[r]["limit"] for r in ("te_low", "te_high"))
            if low is not None and program.target_c < low + LIMIT_MARGIN_K:
                out.append(f"the cold target is within {LIMIT_MARGIN_K:g} K of the interlock's cold limit ({low:g} °C)")
            if high is not None and program.melt_c > high - LIMIT_MARGIN_K:
                out.append(f"the melt temperature is within {LIMIT_MARGIN_K:g} K of the interlock's warm limit ({high:g} °C)")
            return out

    def start(self, program: Program) -> str:
        with self.lock:
            refused = self.refusals(program)
            if refused:
                return "; ".join(refused)
            self.program, self.results, self.cycle, self.off = program, [], 0, None
            self.run_id = f"{time.strftime('%Y%m%d_%H%M%S')}"
            self.message = ""
            self._save()
            if self.problem:              # without the marker a crash could not be cleaned up
                return self.problem
            self._event("start", f"{program.cycles:g} cycles, {program.target_c:g} °C / {program.melt_c:g} °C", asdict(program))
            self._next_cycle(self.clock())
        self._flush()
        return ""

    def stop(self, why: str = "stopped by the operator") -> None:
        with self.lock:
            if self.running:
                self._finish("stopped", why)
        self._flush()

    # Readings and time
    def observe(self, data: dict) -> None:
        with self.lock:
            now = self.clock()
            self.last = (now, data)
            try:
                if self.running:
                    self._step(now, data)
                self._deliver_off(now)
            except Exception as error:
                self._broken(error)
        self._flush()

    def tick(self) -> None:
        with self.lock:
            now = self.clock()
            try:
                if self.running:
                    unsafe = self._unsafe()
                    if unsafe:
                        self._finish("aborted", "; ".join(unsafe))
                    elif self.last is None or now - self.last[0] > LOST_S:
                        self._finish("aborted", "no reading from the temperature controller")
                self._deliver_off(now)
            except Exception as error:
                self._broken(error)
        self._flush()

    def _broken(self, error: Exception) -> None:
        self.problem = f"{type(error).__name__}: {error}"
        if self.running:
            self._finish("aborted", f"internal error: {self.problem}")

    def _unsafe(self) -> list[str]:
        status = self.guard.status()
        if not status["running"]:
            return ["the safety interlock is not running"]
        if status["tripped"]:
            return ["the safety interlock has tripped: " + status["trips"][0]["cause"]]
        if not status["armed"]:
            return ["the safety interlock is not armed"]
        loose = [r for r in TE_RULES if status["rules"][r]["mode"] != "trip"]
        return ["these interlock rules must be set to trip: " + ", ".join(loose)] if loose else []

    def _reading(self) -> dict | None:
        return self.last[1] if self.last and self.clock() - self.last[0] <= LOST_S else None

    @staticmethod
    def _wall(data: dict) -> float | None:
        value = data.get("input2")
        if "open sensor 2" in str(data.get("alarms")) or not isinstance(value, (int, float)) or not -50 < value < 80:
            return None
        return float(value)

    def _command(self, celsius: float, now: float) -> None:
        self.expected, self.sent_at, self.verified, self.in_band = celsius, now, False, None
        if not self.send_setpoint(celsius, self.cycle == 1 and self.phase == "cooling"):
            self._finish("aborted", "the temperature controller is not connected")

    def _enter(self, phase: str, now: float) -> None:
        self.phase, self.phase_at = phase, now

    def _next_cycle(self, now: float) -> None:
        self.cycle += 1
        self.watcher = Watcher(self.program.baseline_s)
        self.probe_at, self.arrived_wall = now, None
        self._enter("cooling", now)
        self._event("cycle", f"cycle {self.cycle} of {self.program.cycles:g}: cooling to {self.program.target_c:g} °C")
        self._command(self.program.target_c, now)

    def _step(self, now: float, data: dict) -> None:
        p = self.program
        block, setpoint = data.get("temperature"), data.get("setpoint")
        if data.get("units") != "°C" or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in (block, setpoint)):
            return self._finish("aborted", "no valid cold-block temperature")
        as_sent = abs(setpoint - self.expected) < 0.006 and data.get("output_on") is True
        if not self.verified:
            if as_sent:
                self.verified = True
            elif now - self.sent_at > READBACK_S:
                return self._finish("aborted", f"setpoint {self.expected:g} °C with the output on was not read back")
            return None
        if not as_sent:   # an interlock trip also turns the output off: name that cause when it is the one
            return self._finish("aborted", "; ".join(self._unsafe()) or "the setpoint or output was changed by something else")
        wall = self._wall(data)
        if wall is not None:
            self.probe_at = now
        elif now - self.probe_at > PROBE_LOST_S:
            return self._finish("aborted", "the capillary-wall probe stopped reading")

        near = abs(block - self.expected) <= BAND_K
        if self.phase in ("cooling", "melting"):
            self.in_band = (self.in_band if self.in_band is not None else now) if near else None
            wait = p.settle_s if self.phase == "cooling" else p.melt_s
            if self.in_band is None and now - self.phase_at > p.step_timeout_s + (p.melt_s if self.phase == "melting" else 0):
                return self._finish("aborted", f"did not reach {self.expected:g} °C in time")
            if self.in_band is None or now - self.in_band < wait:
                return None
            if self.phase == "cooling":
                self.arrived = self.in_band
                return self._enter("holding", now)
            if self.cycle >= p.cycles:
                return self._finish("done", f"{int(p.cycles)} cycles finished")
            return self._next_cycle(now)
        if self.phase == "growing":
            if wall is not None:
                self.watcher.peak = max(self.watcher.peak, wall - block - self.watcher.mean)
            if now - self.phase_at >= p.grow_s:
                self._result("nucleated", now)
            return None
        if not near:
            return self._finish("aborted", f"the block left {self.expected:g} ± {BAND_K:g} °C during the hold")
        if wall is None:
            return None
        state = self.watcher.add(now, wall - block)
        if state == "nucleated":
            self.onset = self.watcher.zero
            self._event("formation", f"cycle {self.cycle}: warming seen {self.onset - self.watcher.start:.0f} s into the watch")
            return self._enter("growing", now)
        if state == "void":
            return self._result("void", now)
        if state == "watching" and now - self.watcher.start >= p.max_hold_s:
            return self._result("censored", now)
        return None

    def _result(self, outcome: str, now: float) -> None:
        w, end = self.watcher, self.onset if outcome == "nucleated" else now
        row = {"cycle": self.cycle, "outcome": outcome, "watched_s": round(max(0.0, end - w.start), 1),
               "after_arrival_s": round(end - self.arrived, 1), "blind_s": round(w.start - self.arrived, 1),
               "peak_k": round(w.peak, 4) if outcome == "nucleated" else None, "noise_k": round(w.sigma, 4),
               "detection_limit_k": round(3 * w.sigma, 4), "ended_unix_s": round(time.time(), 1)}
        self.results.append(row)
        text = {"nucleated": f"formed after {row['watched_s']:g} s of watching", "censored": f"nothing formed in {row['watched_s']:g} s",
                "void": "not counted: it looks like hydrate formed before watching began"}[outcome]
        self._event("result", f"cycle {self.cycle}: {text}", {**row, "program": asdict(self.program), "cycling_run": self.run_id,
                                                                   "simulated": self.simulated})
        self._save()
        self._enter("melting", now)
        self._command(self.program.melt_c, now)

    # Ending: always output off
    def _finish(self, phase: str, why: str) -> None:
        self.phase, self.message, self.expected = phase, why, None
        self.off = {"sent_at": None, "since": self.clock(), "outcome": "sending"}
        self._deliver_off(self.clock())
        self._event(phase, why)
        self._save()

    def _deliver_off(self, now: float) -> None:
        o = self.off
        if not o or o["outcome"] == "confirmed":
            return
        if self.last and self.last[0] > o["since"] and now - self.last[0] <= LOST_S and self.last[1].get("output_on") is False:
            o["outcome"] = "confirmed"
            self._event("output_off", "TE output off: confirmed by readback")
            self._save()
            return
        if o["sent_at"] is None or now - o["sent_at"] >= RETRY_S:
            o["sent_at"] = now
            try:
                sent = self.send_off()
            except Exception:
                sent = False
            o["outcome"] = "sent, not confirmed yet" if sent else "NOT delivered: not connected"

    def status(self) -> dict:
        with self.lock:
            now = self.clock()
            return {"phase": self.phase, "cycle": self.cycle, "message": self.message, "problem": self.problem,
                    "in_phase_s": now - self.phase_at if self.running else None, "results": [dict(r) for r in self.results],
                    "output_off": self.off["outcome"] if self.off else None, "program": self.program, **summary(self.results)}

    # Files
    def _event(self, kind: str, detail: str, data: dict | None = None) -> None:
        self._queue.append({"seq": None, "kind": kind, "detail": detail, "data": data, "received_qpc_s": time.perf_counter(),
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
        """The run's results, and while the output may be on, a marker that a crash leaves behind."""
        if not self.folder:
            return
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            body = {"run": self.run_id, "simulated": self.simulated, "phase": self.phase, "message": self.message,
                    "program": asdict(self.program) if self.program else None, "results": self.results}
            if self.run_id:
                _write(self.folder / f"cycles_{self.run_id}.json", body)
            marker = self.folder / "active.json"
            if self.off and self.off["outcome"] == "confirmed":
                marker.unlink(missing_ok=True)
            else:
                _write(marker, {"run": self.run_id})
            self.problem = ""
        except OSError as error:
            self.problem = f"results could not be saved: {error}"

    def _recover(self) -> None:
        if self.folder and (self.folder / "active.json").exists():
            self.phase, self.message = "aborted", "the program ended during a cycling run; turning the TE output off"
            self.off = {"sent_at": None, "since": self.clock(), "outcome": "sending"}
            self._event("aborted", self.message)


def _write(path: Path, body: dict) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temporary, path)


def summary(results: list[dict]) -> dict:
    """Counts and the constant-rate estimate: formations divided by the total time watched. The web app fits the full
    survival curve with confidence intervals (backend/mh100_app/nucleation.py)."""
    n = {k: sum(r["outcome"] == k for r in results) for k in ("nucleated", "censored", "void")}
    watched = sum(r["watched_s"] for r in results if r["outcome"] != "void")
    return {"n": n, "watched_s": watched, "mean_s": watched / n["nucleated"] if n["nucleated"] else None}


def simulate(program: Program, stage, guard=None, speed_s: float = 1.0) -> Cycler:
    """Run a whole program against a simulated stage on its own clock, through the real driver and wire protocol."""
    import interlock
    from temp_controller import TemperatureController

    device = TemperatureController(stage)
    now = lambda: stage.now
    guard = guard or interlock.Interlock(clock=now)
    queue: list = []
    guard.stops["temperature"] = lambda: queue.append(lambda: device.set_output(False)) or True
    cycler = Cycler(guard, True, clock=now)

    def send(celsius, output_on):
        queue.append(lambda: device.set_temperature(celsius))
        if output_on:
            queue.append(lambda: device.set_output(True))
        return True

    cycler.send_setpoint = send
    cycler.send_off = lambda: (queue.clear(), queue.append(lambda: device.set_output(False))) and True

    def second():
        stage.now += speed_s
        while queue:
            queue.pop(0)()
        data = device.read()
        guard.observe("temperature", data)
        guard.tick()
        cycler.observe(data)
        cycler.tick()

    second()
    refused = guard.arm() or cycler.start(program)
    if refused:
        raise ValueError(refused)
    while cycler.running:
        second()
    for _ in range(5):
        second()
    return cycler


if __name__ == "__main__":
    import sys

    from simulators import SimThermalStage
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    run = simulate(Program(cycles=n), SimThermalStage(virtual=True, seed=1, nucleation_mean_s=600.0))
    s = run.status()
    print(f"{s['phase']}: {s['message']}; {s['n']}; mean {s['mean_s']:.0f} s of watching per formation (simulated: 600 s)")
