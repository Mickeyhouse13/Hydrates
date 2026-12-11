"""Stage purge decision logic: the reference model of firmware/stage_purge/purge_logic.cpp.

No hardware, no clock of its own: every call gets the device time in ms. The firmware port follows this file
line for line, and both are checked against firmware/stage_purge/test_vectors.json.

Saturation basis (Sonntag 1990 / WMO 2008 Magnus coefficients):
- the humidity sensor reports RH over liquid water, also below 0 degC;
- a surface at or above 0 degC is compared with the dew point (water);
- a surface below 0 degC is compared with the frost point (ice).
margin = surface temperature - that point; the smallest margin over working surface probes is reported with its probe.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

# Magnus coefficients over water and over ice, hPa and degC
EW = (6.112, 17.62, 243.12)
EI = (6.112, 22.46, 272.62)

MODES = ("OFF", "MANUAL", "AUTO")
PHASES = ("IDLE", "MANUAL", "PREPURGE", "READY", "COLD", "CLEARING", "DONE")
STATUSES = ("ok", "stale", "fail", "absent")
FAULTS = ("RESTARTED", "BLOCK_PROBE", "SURFACE_PROBE", "AIR_PROBE", "ROOM_PROBE", "FLOW_SENSOR",
          "NO_FLOW", "FLOW_WHEN_CLOSED", "CONFIG_DEFAULTS")
FAULT_TEXT = {
    "RESTARTED": "controller restarted: valve closed, Auto disarmed until acknowledged",
    "BLOCK_PROBE": "block surface probe stale or failed",
    "SURFACE_PROBE": "an extra surface probe is stale or failed",
    "AIR_PROBE": "cover air T/RH probe stale or failed",
    "ROOM_PROBE": "room T/RH probe stale or failed",
    "FLOW_SENSOR": "purge flow sensor stale or failed",
    "NO_FLOW": "valve commanded open but no airflow measured",
    "FLOW_WHEN_CLOSED": "airflow measured with the valve closed",
    "CONFIG_DEFAULTS": "settings memory was empty or corrupt: defaults loaded",
}
SURFACES = ("s1", "s2", "s3")  # s1 is the block surface probe beside the capillary; it is always required

# name: (default, minimum, maximum). Defaults are placeholders, NOT validated: set them from sensor accuracy and the
# bench results (docs/stage_humidity/BENCH_PROCEDURE.md) before Auto is commissioned.
CONFIG = {
    "margin_warn_k": (3.0, 0.5, 20.0),     # "dry" needs the smallest margin at or above this
    "margin_hyst_k": (0.5, 0.0, 5.0),      # once dry, it stays dry until margin < warn - hyst
    "clear_margin_k": (2.0, 0.0, 20.0),    # warm-up purge ends when every surface >= room dew point + this
    "cold_c": (10.0, -30.0, 40.0),         # without a room dew point: a surface below this means the stage is cooled
    "t_prepurge_s": (600, 0, 7200),        # Auto pre-purge, counted only while flow is confirmed
    "t_clear_s": (120, 0, 3600),           # surfaces must stay clear this long before Auto closes the valve
    "flow_confirm_slpm": (0.2, 0.01, 10.0),
    "flow_leak_slpm": (0.1, 0.01, 10.0),
    "t_confirm_s": (10, 1, 300),
    "host_timeout_s": (30, 2, 3600),
    "sensor_stale_s": (5, 2, 60),
    "surfaces_fitted": (1, 1, 3),
    "room_fitted": (0, 0, 1),
    "u_surface_k": (0.3, 0.0, 5.0),        # standard uncertainty of a surface probe after its offset check
    "u_air_k": (0.2, 0.0, 5.0),
    "u_rh_pct": (1.8, 0.0, 10.0),
    "flow_zero_v": (1.0, 0.0, 5.0),        # Omron D6F analog: 1 V at no flow ... VERIFY against the model bought
    "flow_span_v": (4.0, 0.1, 5.0),        # ... 5 V at full scale (linear map; replace if the model is not linear)
    "flow_fs_slpm": (10.0, 0.1, 100.0),
}
INTEGER_CONFIG = {"t_prepurge_s", "t_clear_s", "t_confirm_s", "host_timeout_s", "sensor_stale_s",
                  "surfaces_fitted", "room_fitted"}


def defaults() -> dict:
    return {name: spec[0] for name, spec in CONFIG.items()}


def check_config(name: str, value: float):
    """The value as stored, or ValueError."""
    if name not in CONFIG:
        raise ValueError(f"unknown setting {name}")
    if not math.isfinite(value):
        raise ValueError(f"{name}: not a number")
    low, high = CONFIG[name][1:]
    if not low <= value <= high:
        raise ValueError(f"{name}: {value:g} outside {low:g}..{high:g}")
    return int(round(value)) if name in INTEGER_CONFIG else float(value)


# Psychrometrics
def saturation_hpa(t_c: float, over_ice: bool = False) -> float:
    a, b, c = EI if over_ice else EW
    return a * math.exp(b * t_c / (c + t_c))


def vapour_pressure_hpa(t_air_c: float, rh_pct: float) -> float:
    return max(rh_pct, 0.01) / 100.0 * saturation_hpa(t_air_c)  # RH is reported over water


def condensation_point(e_hpa: float, over_ice: bool = False) -> float:
    a, b, c = EI if over_ice else EW
    x = math.log(e_hpa / a)
    return c * x / (b - x)


def dew_point(t_air_c: float, rh_pct: float) -> float:
    return condensation_point(vapour_pressure_hpa(t_air_c, rh_pct))


def frost_point(t_air_c: float, rh_pct: float) -> float:
    return condensation_point(vapour_pressure_hpa(t_air_c, rh_pct), over_ice=True)


def surface_margin(t_surface: float, dew: float, frost: float) -> float:
    return t_surface - (frost if t_surface < 0.0 else dew)


@dataclass
class Reading:
    value: float = math.nan
    status: str = "absent"
    rh: float = math.nan  # air and room probes only

    @property
    def ok(self) -> bool:
        return self.status == "ok"


@dataclass
class PurgeLogic:
    config: dict = field(default_factory=defaults)
    commissioned: bool = False
    mode: str = "OFF"
    phase: str = "IDLE"
    valve: int = 0
    faults: int = 1 << FAULTS.index("RESTARTED")  # every power-up starts here
    dry: int = 0
    host_lost: int = 0
    last_host_ms: int = 0
    events: list = field(default_factory=list)
    out: dict = field(default_factory=dict)
    _valve_since: int = 0
    _low_since: int | None = None
    _leak_since: int | None = None
    _flow_confirmed: int = 0
    _prepurge_ms: int = 0
    _last_ms: int | None = None
    _clear_since: int | None = None

    def boot(self, now_ms: int, config_defaults: bool = False) -> None:
        if config_defaults:
            self._set_fault("CONFIG_DEFAULTS", True, now_ms, quiet=True)
        self.last_host_ms = now_ms
        self.event(now_ms, "restart", "valve closed, mode OFF")

    # Events
    def event(self, now_ms: int, kind: str, detail: str = "") -> None:
        self.events.append({"t_ms": now_ms, "kind": kind, "detail": detail})

    def has(self, name: str) -> bool:
        return bool(self.faults & (1 << FAULTS.index(name)))

    def _set_fault(self, name: str, on: bool, now_ms: int, quiet: bool = False) -> None:
        bit = 1 << FAULTS.index(name)
        if on and not self.faults & bit:
            self.faults |= bit
            if not quiet:
                self.event(now_ms, "fault", name)
        elif not on and self.faults & bit:
            self.faults &= ~bit
            self.event(now_ms, "fault_cleared", name)

    def _set_valve(self, value: int, now_ms: int, why: str) -> None:
        if value != self.valve:
            self.valve = value
            self._valve_since = now_ms
            self._low_since = self._leak_since = None
            self._flow_confirmed = 0
            self.event(now_ms, "valve", f"{'open' if value else 'closed'}: {why}")

    def _set_phase(self, phase: str, now_ms: int) -> None:
        if phase != self.phase:
            self.phase = phase
            self.event(now_ms, "phase", phase)

    # Commands: (ok, reply text)
    def host_contact(self, now_ms: int) -> None:
        """Any valid line from the host, reads included."""
        if self.host_lost:
            self.host_lost = 0
            self.event(now_ms, "host_back")
        self.last_host_ms = now_ms

    def command(self, now_ms: int, name: str, arg: str = "") -> tuple[bool, str]:
        self.host_contact(now_ms)
        if name == "MODE":
            if arg not in MODES:
                return False, "unknown mode"
            if arg == "AUTO":
                if not self.commissioned:
                    return False, "Auto is not commissioned"
                if self.has("RESTARTED"):
                    return False, "acknowledge the restart first"
            self.event(now_ms, "command", f"MODE {arg}")
            if arg != self.mode or arg == "AUTO":
                self.mode = arg
                self.event(now_ms, "mode", arg)
                if arg == "AUTO":
                    self._prepurge_ms, self._clear_since = 0, None
                    self._set_phase("PREPURGE", now_ms)
            return True, f"MODE {arg}"
        if name == "ACK":
            self._set_fault("RESTARTED", False, now_ms)
            self._set_fault("CONFIG_DEFAULTS", False, now_ms)
            return True, "ACK"
        if name == "END_WARMUP":
            if self.mode != "AUTO" or self.phase not in ("COLD", "CLEARING") or self._room_ok:
                return False, "only in Auto warm-up without a room dew point"
            if self._cold:
                return False, "a surface is still below cold_c or its probe has failed"
            self.event(now_ms, "warmup_end_confirmed", "operator")
            self._set_phase("DONE", now_ms)
            return True, "END_WARMUP"
        if name == "COMMISSION":
            self.commissioned = True
            self.event(now_ms, "commissioned")
            return True, "COMMISSION"
        if name == "DECOMMISSION":
            self.commissioned = False
            self.event(now_ms, "decommissioned")
            if self.mode == "AUTO":  # keep purging: closing the valve could frost a cold stage
                self.mode = "MANUAL"
                self.event(now_ms, "mode", "MANUAL")
            return True, "DECOMMISSION"
        if name == "CFG":
            key, _, text = arg.partition("=")
            try:
                value = check_config(key, float(text))
            except ValueError as error:
                return False, str(error)
            self.config[key] = value
            self.event(now_ms, "config", f"{key}={value:g}")
            return True, f"CFG {key}={value:g}"
        return False, "unknown command"

    _room_ok = False
    _cold = True

    # One control step, once a second, with the latest readings
    def step(self, now_ms: int, surfaces: list, air: Reading, room: Reading, flow: Reading) -> dict:
        cfg = self.config
        dt = 0 if self._last_ms is None else now_ms - self._last_ms
        self._last_ms = now_ms
        fitted = surfaces[:cfg["surfaces_fitted"]]
        self._room_ok = bool(cfg["room_fitted"]) and room.ok

        # Probe faults
        self._set_fault("BLOCK_PROBE", not fitted[0].ok, now_ms)
        self._set_fault("SURFACE_PROBE", any(not s.ok for s in fitted[1:]), now_ms)
        self._set_fault("AIR_PROBE", not air.ok, now_ms)
        self._set_fault("ROOM_PROBE", bool(cfg["room_fitted"]) and not room.ok, now_ms)
        self._set_fault("FLOW_SENSOR", not flow.ok, now_ms)

        # Host link: the firmware carries on with its mode either way
        if not self.host_lost and now_ms - self.last_host_ms > cfg["host_timeout_s"] * 1000:
            self.host_lost = 1
            self.event(now_ms, "host_lost", f"no command for {cfg['host_timeout_s']} s; continuing {self.mode}")

        # Dew and frost point, margins
        dew = frost = room_dew = math.nan
        margins = [math.nan] * len(surfaces)
        if air.ok:
            dew, frost = dew_point(air.value, air.rh), frost_point(air.value, air.rh)
            for i, s in enumerate(fitted):
                if s.ok:
                    margins[i] = surface_margin(s.value, dew, frost)
        if self._room_ok:
            room_dew = dew_point(room.value, room.rh)
        valid = [(m, i) for i, m in enumerate(margins) if not math.isnan(m)]
        min_margin, probe = min(valid) if valid else (math.nan, -1)
        unc = math.nan
        if probe >= 0:
            e_unc = abs(dew_point(air.value, min(air.rh + cfg["u_rh_pct"], 100.0)) - dew)
            t_unc = abs(dew_point(air.value + cfg["u_air_k"], air.rh) - dew)
            unc = math.sqrt(cfg["u_surface_k"] ** 2 + e_unc ** 2 + t_unc ** 2)

        # Mode decides the valve
        probe_fault = self.has("BLOCK_PROBE") or self.has("SURFACE_PROBE")
        clear_at = room_dew + cfg["clear_margin_k"] if self._room_ok else cfg["cold_c"]
        surface_values = [s.value for s in fitted if s.ok]
        cold = probe_fault or any(v < clear_at for v in surface_values)
        self._cold = cold
        if self.mode == "OFF":
            self._set_phase("IDLE", now_ms)
            self._set_valve(0, now_ms, "mode OFF")
        elif self.mode == "MANUAL":
            self._set_phase("MANUAL", now_ms)
            self._set_valve(1, now_ms, "manual low purge")
        else:
            if self.phase == "PREPURGE":
                self._set_valve(1, now_ms, "Auto pre-purge")
                if self._flow_confirmed:
                    self._prepurge_ms += dt
                if self._prepurge_ms >= cfg["t_prepurge_s"] * 1000:
                    self.event(now_ms, "ready_to_cool", f"pre-purged {self._prepurge_ms / 1000:.0f} s with flow")
                    self._set_phase("READY", now_ms)
            elif self.phase == "READY":
                self._set_valve(1, now_ms, "Auto: waiting for cooldown")
                if any(v < clear_at for v in surface_values):
                    self._set_phase("COLD", now_ms)
            elif self.phase in ("COLD", "CLEARING"):
                self._set_valve(1, now_ms, "Auto: cold stage")
                if self._room_ok and not cold:
                    if self._clear_since is None:
                        self._clear_since = now_ms
                        self._set_phase("CLEARING", now_ms)
                    if now_ms - self._clear_since >= cfg["t_clear_s"] * 1000:
                        self.event(now_ms, "purge_complete", f"surfaces >= room dew point + {cfg['clear_margin_k']:g} K")
                        self._set_phase("DONE", now_ms)
                else:
                    self._clear_since = None
                    self._set_phase("COLD", now_ms)
            if self.phase == "DONE":
                # Hysteresis: the valve closed once every surface cleared clear_at; it reopens only when one falls
                # margin_hyst_k below that, so a reading hovering at the threshold cannot cycle the valve.
                if probe_fault or any(v < clear_at - cfg["margin_hyst_k"] for v in surface_values):
                    self.event(now_ms, "recooled", "probe fault" if probe_fault else "a surface is cold again")
                    self._clear_since = None
                    self._set_phase("COLD", now_ms)
                    self._set_valve(1, now_ms, "Auto: cold again")
                else:
                    self._set_valve(0, now_ms, "Auto: warm-up purge complete")
            if probe_fault and self.valve == 0:
                self._set_valve(1, now_ms, "Auto: probe fault, holding purge")

        # Flow checks: separate from the valve command
        confirm_ms = cfg["t_confirm_s"] * 1000
        if flow.ok and self.valve:
            if flow.value >= cfg["flow_confirm_slpm"]:
                self._low_since = None
                if not self._flow_confirmed:
                    self._flow_confirmed = 1
                    self.event(now_ms, "flow_confirmed", f"{flow.value:.2f} SLPM")
                self._set_fault("NO_FLOW", False, now_ms)
            else:
                self._low_since = now_ms if self._low_since is None else self._low_since
                if now_ms - max(self._low_since, self._valve_since) >= confirm_ms:
                    self._set_fault("NO_FLOW", True, now_ms)
                    self._flow_confirmed = 0
        elif not self.valve:
            self._set_fault("NO_FLOW", False, now_ms)
        if flow.ok and not self.valve and flow.value >= cfg["flow_leak_slpm"]:
            self._leak_since = now_ms if self._leak_since is None else self._leak_since
            if now_ms - max(self._leak_since, self._valve_since) >= confirm_ms:
                self._set_fault("FLOW_WHEN_CLOSED", True, now_ms)
        else:
            self._leak_since = None
            if flow.ok:
                self._set_fault("FLOW_WHEN_CLOSED", False, now_ms)

        # "Dry" is never shown while anything is wrong
        if self.faults or math.isnan(min_margin):
            self.dry = 0
        elif self.dry:
            self.dry = int(min_margin >= cfg["margin_warn_k"] - cfg["margin_hyst_k"])
        else:
            self.dry = int(min_margin >= cfg["margin_warn_k"])

        self.out = {"mode": self.mode, "phase": self.phase, "valve": self.valve, "faults": self.faults,
                    "dry": self.dry, "dew": dew, "frost": frost, "room_dew": room_dew, "margins": margins,
                    "margin": min_margin, "margin_probe": probe + 1 if probe >= 0 else 0, "margin_unc": unc,
                    "flow_confirmed": self._flow_confirmed, "host_lost": self.host_lost,
                    "commissioned": int(self.commissioned),
                    "end_warmup_needed": int(self.mode == "AUTO" and self.phase in ("COLD", "CLEARING")
                                             and not self._room_ok)}
        return self.out


def fault_names(mask: int) -> list[str]:
    return [name for i, name in enumerate(FAULTS) if mask & (1 << i)]
