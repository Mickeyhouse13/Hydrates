"""Lab hardware control panel. `python app.py` for hardware, `python app.py --sim` for fakes, `python app.py --home` for saved
runs on a computer without instruments (nothing is connected)."""
from __future__ import annotations

import csv
import ctypes
import json
import math
import os
import queue
import sys
import threading
import time
import tkinter as tk
from collections import deque
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import commands as cmds
import cycling
import feed
import flow_meter
import interlock
import monitor
import purge_logic
import stage_purge
import syringe_pump
import temp_controller
from serialport import DeviceError, find_port, list_ports

POLL_SECONDS = 1.0
RECONNECT_FIRST_S, RECONNECT_MAX_S = 5, 60  # after a dropout, retry after 5 s, then 10, 20, 40, 60, 60...
EXIT_ALREADY_RUNNING = 3  # keep_running.pyw stops on this code and on 0 (window closed)
LOG_DIR = Path(__file__).with_name("logs")


class Worker(threading.Thread):
    """Owns one device: runs queued actions and polls it. All serial I/O happens here."""

    def __init__(self, opener, events: queue.Queue, observe=None):
        super().__init__(daemon=True)
        self.opener = opener
        self.events = events
        self.observe = observe  # gets every reading on this thread, before the window does
        self.actions: deque = deque()
        self.wake = threading.Event()
        self.quit = threading.Event()

    def submit(self, label: str, action, urgent: bool = False, cid: int | None = None) -> None:
        if urgent:
            while True:  # a stop must not be followed by an older queued start; popleft is atomic, iterating is not
                try:
                    dropped = self.actions.popleft()
                except IndexError:
                    break
                self.events.put(("dropped", (dropped[3], f"dropped from the queue by {label}")))
            self.actions.appendleft((label, action, True, cid))
        else:
            self.actions.append((label, action, False, cid))
        self.wake.set()

    def shutdown(self) -> None:
        self.quit.set()
        self.wake.set()

    def run(self) -> None:
        device = None
        try:
            device = self.opener()
            self.events.put(("connected", device.identify()))
            failures = 0
            while True:
                self.wake.clear()
                while self.actions:
                    label, action, urgent, cid = self.actions.popleft()
                    if self.quit.is_set() and not urgent:
                        self.events.put(("dropped", (cid, "dropped: disconnecting")))
                        continue  # disconnecting drops queued changes, but never a stop
                    try:
                        action(device)
                        self.events.put(("ack", cid))
                        self.events.put(("log", f"OK: {label}"))
                    except Exception as error:
                        self.events.put(("fail", (cid, str(error))))
                        self.events.put(("error", f"{label}: {error}"))
                if self.quit.is_set():
                    break
                try:
                    data = device.read()
                    # when the reply arrived, on the shared performance counter and the wall clock (feed.py)
                    data.setdefault("host_qpc_s", time.perf_counter())
                    data.setdefault("host_wall_unix_s", time.time())
                    if self.observe:
                        self.observe(data)
                    self.events.put(("data", data))
                    failures = 0
                except Exception as error:
                    failures += 1
                    self.events.put(("log", f"read failed: {error}"))
                    if failures >= 3:
                        raise
                    try:
                        device.identify()  # re-sync; a failure here counts toward the same three
                    except Exception as retry_error:
                        self.events.put(("log", f"re-sync failed: {retry_error}"))
                self.wake.wait(POLL_SECONDS)
        except Exception as error:
            self.events.put(("error", str(error)))
        finally:
            if device:
                device.close()
            self.events.put(("disconnected", None))


def red_button(parent, text: str, command) -> tk.Button:
    return tk.Button(parent, text=text, bg="#c62828", fg="white", font=("Segoe UI", 12, "bold"),
                     command=command)


class DeviceTab(ttk.Frame):
    title = ""
    usb_key = ""
    device_class: type
    readings: tuple = ()  # (key, label, formatter)
    stop_text = ""
    stop_label = ""
    stop_action = None
    stop_check = None  # readback that shows the stop took effect
    stop_expect = ""
    on_light = None  # set by the app: refreshes the sidebar lights
    interlock: "interlock.Interlock | None" = None  # set by the app, with the name it knows this instrument by
    device_key = ""
    on_reading = None  # set by the app: also gets every reading, on the worker's thread

    def __init__(self, parent, simulator=None):
        super().__init__(parent, padding=10)
        self.simulator = simulator
        self.worker: Worker | None = None
        self.events: queue.Queue = queue.Queue()
        self.control_widgets: list = []
        self.last: dict = {}
        self._log_file = None
        self._log_writer = None
        self.connected_now = False  # plain copy of `connected` that other threads may read
        self.log_mirror = None  # set by the master tab
        self.feed: feed.Feed | None = None  # set by the app; read by the web app
        self.keep_connected = False  # True from Connect until Disconnect: a lost link is reopened
        self._retry = None
        self._retry_delay = RECONNECT_FIRST_S
        self.commands = cmds.Tracker()  # what became of each command sent to this instrument
        self.command_text = tk.StringVar(value="No commands sent yet")
        self.columnconfigure(1, weight=1)

        bar = ttk.Frame(self)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew")
        ttk.Label(bar, text="Port").pack(side="left")
        self.port = tk.StringVar(value="SIM" if simulator else find_port(self.usb_key) or "")
        ttk.Combobox(bar, textvariable=self.port, width=8, values=list_ports()).pack(side="left", padx=5)
        self.connect_button = ttk.Button(bar, text="Connect", command=self.toggle_connection)
        self.connect_button.pack(side="left")
        self.status = tk.StringVar(value="Disconnected")
        self.light = tk.Label(bar, text=LIGHT, font=("Segoe UI", 12))
        self.light.pack(side="left", padx=(10, 0))
        ttk.Label(bar, textvariable=self.status).pack(side="left", padx=(4, 10))
        self.status.trace_add("write", lambda *_: self._show_light())
        self._show_light()
        self.logging = tk.BooleanVar()
        ttk.Checkbutton(bar, text="Log to CSV", variable=self.logging).pack(side="right")

        panel = ttk.LabelFrame(self, text="Readings", padding=8)
        panel.grid(row=1, column=0, sticky="nsw", pady=8, padx=(0, 8))
        self.values: dict = {}
        for row, (key, label, _) in enumerate(self.readings):
            ttk.Label(panel, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12))
            var = tk.StringVar(value="–")
            ttk.Label(panel, textvariable=var, width=22, font=("Segoe UI", 10, "bold")).grid(
                row=row, column=1, sticky="w")
            self.values[key] = var

        controls = ttk.Frame(self)
        controls.grid(row=1, column=1, sticky="nsew", pady=8)
        self.build_controls(controls)

        self.log = tk.Text(self, height=6, state="disabled", wrap="word")
        self.log.grid(row=2, column=0, columnspan=2, sticky="nsew")
        self.rowconfigure(2, weight=1)
        self._set_enabled(False)
        self.after(100, self._drain)

    @property
    def connected(self) -> bool:
        return self.status.get().startswith("Connected")

    def _show_light(self) -> None:
        """Green while the instrument is connected, red otherwise."""
        self.light.configure(foreground=GREEN if self.connected else RED)
        if self.on_light:
            self.on_light()

    # Widgets
    def group(self, parent, title: str):
        frame = ttk.LabelFrame(parent, text=title, padding=8)
        frame.pack(fill="x", pady=(0, 6))
        return frame

    def entry(self, parent, row: int, column: int, default: str = "", width: int = 10):
        var = tk.StringVar(value=default)
        widget = ttk.Entry(parent, textvariable=var, width=width)
        widget.grid(row=row, column=column, padx=3, pady=2)
        self.control_widgets.append((widget, "normal"))
        return var

    def choice(self, parent, row: int, column: int, values, default: str, width: int = 8):
        var = tk.StringVar(value=default)
        widget = ttk.Combobox(parent, textvariable=var, values=list(values), width=width, state="readonly")
        widget.grid(row=row, column=column, padx=3, pady=2)
        self.control_widgets.append((widget, "readonly"))
        return var

    def button(self, parent, row: int, column: int, text: str, command):
        widget = ttk.Button(parent, text=text, command=command)
        widget.grid(row=row, column=column, padx=3, pady=2, sticky="ew")
        self.control_widgets.append((widget, "normal"))
        return widget

    def stop_button(self, parent):
        widget = red_button(parent, self.stop_text, self.stop)
        widget.pack(fill="x", pady=(0, 6))
        self.control_widgets.append((widget, "normal"))
        return widget

    # Actions
    def stop(self) -> None:
        self.send(self.stop_label, self.stop_action, urgent=True, check=self.stop_check, expect=self.stop_expect)

    def interlock_stop(self, source: str = "interlock") -> bool:
        """Called by the interlock or the cycler on another thread: queue this instrument's stop. False when there is no link."""
        worker = self.worker
        if not worker or not worker.is_alive() or not self.connected_now:
            return False
        worker.submit(f"{source}: {self.stop_label}", self.stop_action, urgent=True)
        return True

    def _guarded(self, action, setpoint_c: float | None = None):
        """A start is checked again when it is about to be sent: the interlock may have tripped while it waited."""
        def run(device):
            refusal = self.interlock.refusal(self.device_key, setpoint_c) if self.interlock else None
            if refusal:
                raise DeviceError(refusal)
            return action(device)
        return run

    def send(self, label: str, action, confirm: str = "", urgent: bool = False, check=None, expect: str = "",
             starts: bool = False, setpoint_c: float | None = None) -> bool:
        """check(reading) -> True once the instrument reads back the requested value; None when it has no readback.
        starts: this can start or energise the instrument, so the interlock may refuse it."""
        if not self.worker:
            return False
        if starts:
            refusal = self.interlock.refusal(self.device_key, setpoint_c) if self.interlock else None
            if refusal:
                self.write_log(f"NOT sent, {label}: {refusal}")
                return False
            action = self._guarded(action, setpoint_c)
        if confirm and not messagebox.askokcancel(self.title, confirm, icon="warning", parent=self):
            return False
        command = self.commands.sent(label, check, expect)
        self.worker.submit(label, action, urgent, command.id)
        self._show_commands()
        return True

    def _show_commands(self) -> None:
        recent = self.commands.recent()
        self.command_text.set("\n".join(c.text() for c in recent) if recent else "No commands sent yet")

    def number(self, var: tk.StringVar, name: str) -> float | None:
        try:
            value = float(var.get())
        except ValueError:
            value = math.nan
        if not math.isfinite(value):  # float() also accepts "nan" and "inf"
            self.write_log(f"{name}: enter a number")
            return None
        return value

    def toggle_connection(self) -> None:
        if self.worker or self._retry:
            self.disconnect()
        else:
            self.connect()

    def connect(self) -> None:
        """Connect, and keep reconnecting after any dropout until Disconnect. Connecting only reads."""
        self.keep_connected = True
        self._cancel_retry()
        self._retry_delay = RECONNECT_FIRST_S
        if not self.worker:
            self._start_worker()

    def disconnect(self) -> None:
        self.keep_connected = False
        self._cancel_retry()
        if self.interlock:
            self.interlock.detach(self.device_key)
        if self.worker:
            self.connect_button.configure(state="disabled")
            self.worker.shutdown()
        else:
            self.status.set("Disconnected")
            self.connect_button.configure(text="Connect", state="normal")

    def _cancel_retry(self) -> None:
        if self._retry:
            self.after_cancel(self._retry)
            self._retry = None

    def _start_worker(self) -> None:
        self._retry = None
        if self.simulator:
            opener = lambda: self.device_class(self.simulator())
        else:
            found = find_port(self.usb_key)  # Windows can give a re-plugged cable a new COM number
            if found:
                self.port.set(found)
            port = self.port.get()
            opener = lambda: self.device_class.open(port or None)
        self.events = queue.Queue()
        observe = None
        if self.interlock:
            self.interlock.attach(self.device_key)

            def observe(data, watcher=self.interlock, key=self.device_key, also=self.on_reading):
                watcher.observe(key, data)
                if also:
                    also(data)
        self.worker = Worker(opener, self.events, observe)
        self.status.set("Connecting…")
        self.connect_button.configure(text="Disconnect")
        self.worker.start()

    def _set_enabled(self, enabled: bool) -> None:
        for widget, state in self.control_widgets:
            widget.configure(state=state if enabled else "disabled")

    def write_log(self, message: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", f"{datetime.now():%H:%M:%S}  {message}\n")
        self.log.delete("1.0", "end-200l")
        self.log.see("end")
        self.log.configure(state="disabled")
        if self.log_mirror:
            self.log_mirror(f"{self.title}: {message}")

    def _drain(self) -> None:
        while not self.events.empty():
            kind, payload = self.events.get()
            if kind == "connected":
                self.connected_now = True
                self.status.set(f"Connected: {payload}")
                self._set_enabled(True)
                if self._retry_delay != RECONNECT_FIRST_S:
                    self.write_log(f"Reconnected on {self.port.get()}")
                self._retry_delay = RECONNECT_FIRST_S
                if self.feed:
                    self.feed.describe(identity=str(payload), port=self.port.get())
            elif kind == "data":
                self.commands.reading(payload)
                self._show(payload)
            elif kind == "ack":
                self.commands.acknowledged(payload)
            elif kind in ("fail", "dropped"):
                self.commands.failed(*payload)
            elif kind == "disconnected":
                self.commands.disconnected()
                self.connected_now = False
                self.worker = None
                self._set_enabled(False)
                for var in self.values.values():
                    var.set("–")  # never leave stale readings on screen
                self._close_log()
                if self.feed:
                    self.feed.close()
                if self.keep_connected:
                    delay = self._retry_delay
                    self._retry_delay = min(delay * 2, RECONNECT_MAX_S)
                    self.status.set(f"Not connected: retrying in {delay} s")
                    self.connect_button.configure(text="Disconnect", state="normal")  # stops the retries
                    self.write_log(f"Disconnected; retrying in {delay} s")
                    self._retry = self.after(delay * 1000, self._start_worker)
                else:
                    self.status.set("Disconnected")
                    self.connect_button.configure(text="Connect", state="normal")
                    self.write_log("Disconnected")
            else:
                self.write_log(payload if kind == "log" else f"ERROR {payload}")
        self.commands.tick()
        self._show_commands()
        self.after(100, self._drain)

    def _show(self, data: dict) -> None:
        self.last = data
        for key, _, formatter in self.readings:
            value = data.get(key)
            self.values[key].set("n/a" if value is None else formatter(value))
        if self.feed:
            try:
                self.feed.write(data)
            except OSError as error:
                self.write_log(f"ERROR web feed: {error}")
        if not self.logging.get():
            self._close_log()
            return
        try:
            if not self._log_writer:
                LOG_DIR.mkdir(exist_ok=True)
                name = f"{self.device_class.__name__}_{datetime.now():%Y%m%d_%H%M%S}.csv"
                self._log_file = open(LOG_DIR / name, "w", newline="", encoding="utf-8")
                self._log_writer = csv.DictWriter(self._log_file, ["time", *data], extrasaction="ignore")
                self._log_writer.writeheader()
                self.write_log(f"logging to logs/{name}")
            self._log_writer.writerow({"time": datetime.now().isoformat(timespec="milliseconds"), **data})
            self._log_file.flush()
        except OSError as error:
            self.logging.set(False)
            self.write_log(f"ERROR logging: {error}")

    def _close_log(self) -> None:
        if self._log_file:
            self._log_file.close()
        self._log_file = self._log_writer = None

    def build_controls(self, parent) -> None:
        raise NotImplementedError


def yes_no(value) -> str:
    return "YES" if value else "no"


class TemperatureTab(DeviceTab):
    title = "Temperature controller"
    usb_key = temp_controller.USB_KEY
    device_class = temp_controller.TemperatureController
    readings = (
        ("temperature", "Cold block (MP-2444)", lambda v: f"{v:.2f} °C"),  # copper cold block, not the rail
        ("setpoint", "Setpoint", lambda v: f"{v:.2f} °C"),
        ("power_pct", "Output power", lambda v: f"{v:+.0f} %"),
        ("output_on", "Output enabled", lambda v: "ON" if v else "off"),
        ("alarms", "Alarms", str),
        ("input2", "Sensor 2", lambda v: f"{v:.2f} °C"),
        ("set_type", "Setpoint source", str),
        ("control_type", "Control type", str),
        ("band", "Prop. band (±)", lambda v: f"{v:g} °C"),
        ("integral", "Integral", lambda v: f"{v:g} /min"),
        ("derivative", "Derivative", lambda v: f"{v:g} min"),
    )
    stop_text = "OUTPUT OFF"
    stop_label = "output off"
    stop_action = staticmethod(lambda d: d.set_output(False))
    stop_check = staticmethod(cmds.equals("output_on", False))
    stop_expect = "output off"

    def build_controls(self, parent) -> None:
        self.stop_button(parent)

        box = self.group(parent, "Setpoint (°C)")
        self.setpoint = self.entry(box, 0, 0)
        self.button(box, 0, 1, "Set", self.set_setpoint)
        self.button(box, 0, 2, "Enable output", self.enable_output)

        box = self.group(parent, "PID tuning")
        self.pid = []
        for column, (label, default) in enumerate((("Band ± °C", "2.5"), ("I /min", "5"), ("D min", "0"))):
            ttk.Label(box, text=label).grid(row=0, column=column)
            self.pid.append(self.entry(box, 1, column, default))
        self.button(box, 1, 3, "Apply", self.set_pid)

        box = self.group(parent, "Mode and alarms")
        self.button(box, 0, 0, "Computer setpoint", lambda: self.send(
            "computer setpoint", lambda d: d.use_computer_setpoint(),
            confirm="Take the setpoint from this computer?", check=cmds.equals("set_type", "computer"), expect="setpoint source computer"))
        self.button(box, 0, 1, "PID control", lambda: self.send(
            "PID control", lambda d: d.use_pid_control(), confirm="Switch to PID control?",
            check=cmds.equals("control_type", "PID"), expect="control type PID"))
        # no readback: an alarm whose cause persists comes straight back, so "alarms none" would not prove the reset
        self.button(box, 0, 2, "Reset alarms", lambda: self.send("reset alarms", lambda d: d.reset_alarms()))

    def set_setpoint(self) -> None:
        value = self.number(self.setpoint, "setpoint")
        if value is not None:
            self.send(f"setpoint {value:g} °C", lambda d: d.set_temperature(value),
                      confirm=f"Change the setpoint to {value:g} °C?", starts=True, setpoint_c=value,
                      check=cmds.near("setpoint", value, 0.006), expect=f"setpoint {value:g} °C")

    def enable_output(self) -> None:
        self.send("output on", lambda d: d.set_output(True), starts=True,
                  confirm="Enable the thermoelectric output?\nCheck that the heat sink cooling is running.",
                  check=cmds.equals("output_on", True), expect="output on")

    def cycle_setpoint(self, celsius: float, output_on: bool) -> bool:
        """Called by the cycler on another thread. The interlock can still refuse it when its turn comes."""
        worker = self.worker
        if not worker or not worker.is_alive() or not self.connected_now:
            return False
        worker.submit(f"cycling: setpoint {celsius:g} °C", self._guarded(lambda d: d.set_temperature(celsius), celsius))
        if output_on:
            worker.submit("cycling: output on", self._guarded(lambda d: d.set_output(True)))
        return True

    def set_pid(self) -> None:
        values = [self.number(var, "PID") for var in self.pid]
        if None not in values:
            band, integral, derivative = values
            self.send("PID {:g} / {:g} / {:g}".format(*values), lambda d: d.set_pid(*values),
                      confirm="Overwrite the PID tuning?", expect="PID {:g} / {:g} / {:g}".format(*values),
                      check=lambda r: all(cmds.near(k, v, 0.006)(r) for k, v in
                                          (("band", band), ("integral", integral), ("derivative", derivative))))


class PumpTab(DeviceTab):
    title = "Syringe pump"
    usb_key = syringe_pump.USB_KEY
    device_class = syringe_pump.SyringePump
    readings = (
        ("state", "State", str),
        ("rate_ul_min", "Current rate", lambda v: f"{v:.4g} µl/min"),
        ("volume_ul", "Volume delivered", lambda v: f"{v:.4g} µl"),
        ("elapsed_s", "Elapsed", lambda v: f"{v:.1f} s"),
        ("infuse_rate", "Infuse rate set", str),
        ("withdraw_rate", "Withdraw rate set", str),
        ("target_volume", "Target volume", str),
        ("target_time", "Target time", str),
        ("diameter", "Syringe diameter", str),
        ("syringe_volume", "Syringe volume", str),
        ("force", "Force", str),
        ("stalled", "Stalled", yes_no),
    )
    stop_text = "STOP PUMP"
    stop_label = "stop"
    stop_action = staticmethod(lambda d: d.stop())
    stop_check = staticmethod(cmds.equals("running", False))
    stop_expect = "not running"

    def build_controls(self, parent) -> None:
        self.stop_button(parent)

        box = self.group(parent, "Run")
        self.button(box, 0, 0, "Infuse ▶", lambda: self.run_pump("infuse"))
        self.button(box, 0, 1, "◀ Withdraw", lambda: self.run_pump("withdraw"))
        self.button(box, 0, 2, "Clear volume/time", lambda: self.send("clear counters", lambda d: d.clear_counters()))

        box = self.group(parent, "Flow rate")
        self.rates = {}
        for row, direction in enumerate(("infuse", "withdraw")):
            ttk.Label(box, text=direction.title()).grid(row=row, column=0, sticky="w")
            value = self.entry(box, row, 1)
            unit = self.choice(box, row, 2, syringe_pump.RATE_UNITS, "ml/min")
            self.rates[direction] = (value, unit)
            self.button(box, row, 3, "Set", lambda d=direction: self.set_rate(d))

        box = self.group(parent, "Target")
        ttk.Label(box, text="Volume").grid(row=0, column=0, sticky="w")
        self.target = self.entry(box, 0, 1)
        self.target_unit = self.choice(box, 0, 2, syringe_pump.VOLUME_UNITS, "ml")
        self.button(box, 0, 3, "Set", self.set_target_volume)
        ttk.Label(box, text="Time (s)").grid(row=1, column=0, sticky="w")
        self.target_time = self.entry(box, 1, 1)
        self.button(box, 1, 3, "Set", self.set_target_time)
        self.button(box, 1, 4, "Clear targets", lambda: self.send(
            "clear targets", lambda d: d.clear_target(), expect="targets not set",
            check=lambda r: "not set" in str(r.get("target_volume")) and "not set" in str(r.get("target_time"))))

        box = self.group(parent, "Syringe")
        ttk.Label(box, text="Diameter mm").grid(row=0, column=0, sticky="w")
        self.diameter = self.entry(box, 0, 1)
        self.button(box, 0, 3, "Set", lambda: self.set_value(
            self.diameter, "diameter", lambda d, v: d.set_diameter(v), readback="diameter"))
        ttk.Label(box, text="Volume").grid(row=1, column=0, sticky="w")
        self.syringe = self.entry(box, 1, 1)
        self.syringe_unit = self.choice(box, 1, 2, ("ul", "ml"), "ml")
        self.button(box, 1, 3, "Set", self.set_syringe_volume)
        ttk.Label(box, text="Force %").grid(row=2, column=0, sticky="w")
        self.force = self.entry(box, 2, 1)
        self.button(box, 2, 3, "Set", lambda: self.set_value(
            self.force, "force", lambda d, v: d.set_force(v), readback="force"))

    def run_pump(self, direction: str) -> None:
        rate = self.last.get(f"{direction}_rate") or "unknown"
        state = "infusing" if direction == "infuse" else "withdrawing"
        self.send(direction, lambda d: getattr(d, direction)(), starts=True,
                  confirm=f"Start {direction} at {rate}?\nSyringe diameter: {self.last.get('diameter')}",
                  check=cmds.equals("state", state), expect=state)

    def set_value(self, var, name: str, action, readback: str = "") -> None:
        """readback: the reading that reports this setting back as text with a unit, if the pump has one."""
        value = self.number(var, name)
        if value is not None:
            self.send(f"{name} {value:g}", lambda d: action(d, value),
                      check=cmds.numeric(readback, value) if readback else None, expect=f"{name} {value:g}" if readback else "")

    def set_rate(self, direction: str) -> None:
        var, unit_var = self.rates[direction]
        value, unit = self.number(var, "rate"), unit_var.get()
        if value is not None:
            confirm = (f"The pump is running. Change the {direction} rate to {value:g} {unit}?"
                       if self.last.get("running") else "")
            self.send(f"{direction} rate {value:g} {unit}", lambda d: d.set_rate(direction, value, unit),
                      confirm=confirm, check=cmds.numeric(f"{direction}_rate", value), expect=f"{direction} rate {value:g}")

    def set_target_volume(self) -> None:
        unit = self.target_unit.get()
        self.set_value(self.target, f"target volume ({unit})", lambda d, v: d.set_target_volume(v, unit), readback="target_volume")

    def set_target_time(self) -> None:
        self.set_value(self.target_time, "target time (s)", lambda d, v: d.set_target_time(v))

    def set_syringe_volume(self) -> None:
        unit = self.syringe_unit.get()
        self.set_value(self.syringe, f"syringe volume ({unit})", lambda d, v: d.set_syringe_volume(v, unit), readback="syringe_volume")


class FlowTab(DeviceTab):
    title = "Flow meter"
    usb_key = flow_meter.USB_KEY
    device_class = flow_meter.FlowMeter
    readings = (
        ("flow", "Mass flow", lambda v: f"{v:.3f}"),
        ("unit", "Flow unit", str),
        ("temperature", "Temperature", lambda v: f"{v:.2f} °C"),
        ("density", "Density", lambda v: f"{v:.1f} kg/m³"),
        ("counter", "Totalizer", lambda v: f"{v:.5g}"),
        ("counter_unit", "Totalizer unit", str),
        ("counter_mode", "Totalizer running", yes_no),
        ("setpoint", "Setpoint", lambda v: f"{v:.3f}"),
        ("control_mode_name", "Control mode", str),
        ("fluid", "Fluid", str),
        ("capacity", "Full scale", lambda v: f"{v:g}"),
    )
    modes = {"RS232 setpoint": 18, "Bus / RS232": 0, "Setpoint 0 %": 12, "Valve closed": 3,
             "Valve fully open": 8}
    stop_text = "SETPOINT ZERO"
    stop_label = "setpoint 0"
    stop_action = staticmethod(lambda d: d.set_setpoint(0.0))
    stop_check = staticmethod(cmds.near("setpoint", 0.0, 1e-4))
    stop_expect = "setpoint 0"

    def build_controls(self, parent) -> None:
        self.stop_button(parent)

        box = self.group(parent, "Totalizer")
        self.button(box, 0, 0, "Start", self.start_total)
        self.button(box, 0, 1, "Stop", self.stop_total)
        self.button(box, 0, 2, "Reset", self.reset_total)

        box = self.group(parent, "Control (only if a valve or pump is wired to the meter)")
        ttk.Label(box, text="Setpoint").grid(row=0, column=0, sticky="w")
        self.setpoint = self.entry(box, 0, 1)
        self.button(box, 0, 2, "Set", self.set_setpoint)
        ttk.Label(box, text="Mode").grid(row=1, column=0, sticky="w")
        self.mode = self.choice(box, 1, 1, self.modes, "RS232 setpoint", width=16)
        self.button(box, 1, 2, "Apply", self.set_mode)

    def start_total(self) -> None:
        self.send("start totalizer", lambda d: d.start_counter(), check=cmds.equals("counter_mode", 1), expect="totalizer running")

    def stop_total(self) -> None:
        self.send("stop totalizer", lambda d: d.stop_counter(), check=cmds.equals("counter_mode", 0), expect="totalizer stopped")

    def reset_total(self) -> None:
        self.send("reset totalizer", lambda d: d.reset_counter(), confirm="Reset the totalizer to zero?")

    def set_setpoint(self) -> None:
        value = self.number(self.setpoint, "setpoint")
        if value is not None:
            self.send(f"setpoint {value:g}", lambda d: d.set_setpoint(value), starts=value != 0,
                      confirm=f"Set the flow setpoint to {value:g} {self.last.get('unit', '')}?",
                      check=cmds.near("setpoint", value, max(abs(value) * 1e-3, 1e-4)), expect=f"setpoint {value:g}")

    def set_mode(self) -> None:
        name = self.mode.get()
        self.send(f"control mode: {name}", lambda d: d.set_control_mode(self.modes[name]),
                  starts=self.modes[name] not in (3, 12),  # closed and setpoint 0 % are always allowed
                  confirm=f"Change the control mode to '{name}'?",
                  check=cmds.equals("control_mode", self.modes[name]), expect=f"control mode {self.modes[name]}")


def celsius(value) -> str:
    return f"{value:.2f} °C"


class PurgeTab(DeviceTab):
    """Stage humidity: the purge controller board (firmware/stage_purge). It switches only the dry-air valve; the
    TE controller keeps its own sensor, setpoint and loop. The board keeps running its mode if this program closes."""
    title = "Stage purge"
    usb_key = stage_purge.USB_KEY
    device_class = stage_purge.StagePurge
    readings = (
        ("mode", "Mode", str),
        ("phase", "Auto phase", str),
        ("valve_cmd", "Valve command", lambda v: "OPEN" if v else "closed"),
        ("flow_slpm", "Measured flow", lambda v: f"{v:.2f} SLPM"),
        ("flow_confirmed", "Flow confirmed", yes_no),
        ("dry", "Stage dry", lambda v: "yes" if v else "NOT confirmed"),
        ("margin_k", "Smallest margin", lambda v: f"{v:+.1f} K"),
        ("margin_probe", "Set by", str),
        ("block_c", "Block surface temp.", celsius),
        ("air_c", "Cover air", celsius),
        ("air_rh_pct", "Cover RH", lambda v: f"{v:.1f} %"),
        ("dew_c", "Dew point (cover)", celsius),
        ("frost_c", "Frost point (cover)", celsius),
        ("room_dew_c", "Room dew point", celsius),
        ("faults", "Faults", lambda v: ", ".join(v) or "none"),
        ("host_lost", "Host link", lambda v: "LOST: board kept its mode" if v else "ok"),
        ("commissioned", "Auto commissioned", yes_no),
    )
    stop_text = "CLOSE PURGE VALVE"
    stop_label = "purge off"
    stop_action = staticmethod(lambda d: d.close_valve())
    stop_check = staticmethod(cmds.equals("valve_cmd", 0))
    stop_expect = "valve closed"
    PROBES = (("s1", "Block surface (s1)"), ("s2", "Surface 2"), ("s3", "Surface 3"),
              ("air", "Cover air T/RH"), ("room", "Room T/RH"), ("flow", "Purge flow"))
    probe_file = LOG_DIR / "stage_purge_probes.json"

    def build_controls(self, parent) -> None:
        self.stop_button(parent)

        box = self.group(parent, "Purge mode (kept by the board if this program closes)")
        self.button(box, 0, 0, "Manual low purge", self.manual)
        self.auto_button = ttk.Button(box, text="Auto", command=self.auto)
        self.auto_button.grid(row=0, column=1, padx=3, pady=2, sticky="ew")
        self.button(box, 0, 2, "Acknowledge faults", self.acknowledge)
        self.end_button = ttk.Button(box, text="End warm-up purge", command=self.end_warmup)
        self.end_button.grid(row=1, column=0, columnspan=2, padx=3, pady=2, sticky="ew")
        self.auto_note = tk.StringVar()
        ttk.Label(box, textvariable=self.auto_note, wraplength=380, foreground="#9a3412").grid(
            row=2, column=0, columnspan=3, sticky="w")

        box = self.group(parent, "Settings (stored on the board; defaults are NOT validated)")
        self.setting = self.choice(box, 0, 0, purge_logic.CONFIG, "margin_warn_k", width=18)
        self.setting_value = self.entry(box, 0, 1)
        self.button(box, 0, 2, "Set", self.set_setting)
        self.setting_now = tk.StringVar()
        ttk.Label(box, textvariable=self.setting_now).grid(row=1, column=0, columnspan=3, sticky="w")
        self.setting.trace_add("write", lambda *_: self._show_setting())

        box = self.group(parent, "Probe locations (saved with every reading)")
        saved = self.load_locations()
        self.locations = {}
        for i, (key, label) in enumerate(self.PROBES):
            row, column = divmod(i, 2)
            ttk.Label(box, text=label).grid(row=row, column=column * 2, sticky="w")
            self.locations[key] = tk.StringVar(value=saved.get(key, ""))
            ttk.Entry(box, textvariable=self.locations[key], width=24).grid(row=row, column=column * 2 + 1,
                                                                            padx=3, pady=2)
        ttk.Button(box, text="Save locations", command=self.save_locations).grid(
            row=3, column=0, columnspan=4, sticky="ew", pady=(4, 0))

        box = self.group(parent, "Auto commissioning (only after the bench test has passed)")
        self.button(box, 0, 0, "Commission Auto…", self.commission)
        self.button(box, 0, 1, "Withdraw commissioning", self.decommission)
        self._update_buttons()

    # What the board allows right now
    def _update_buttons(self) -> None:
        data = self.last if self.worker else {}
        faults = data.get("faults") or []
        if not self.worker:
            note = ""
        elif not data.get("commissioned"):
            note = "Auto is locked: not commissioned. Commission it only after the bench test passes."
        elif "RESTARTED" in faults:
            note = "The board restarted: acknowledge it, then choose Auto again."
        else:
            note = ""
        self.auto_note.set(note)
        self.auto_button.configure(state="normal" if self.worker and not note else "disabled")
        self.end_button.configure(state="normal" if self.worker and data.get("end_warmup_needed") else "disabled")

    def _set_enabled(self, enabled: bool) -> None:
        super()._set_enabled(enabled)
        if hasattr(self, "auto_button"):
            self._update_buttons()

    def _show(self, data: dict) -> None:
        super()._show(data)
        self._update_buttons()
        self._show_setting()

    def _show_setting(self) -> None:
        value = (self.last.get("config") or {}).get(self.setting.get()) if self.worker else None
        low, high = purge_logic.CONFIG[self.setting.get()][1:]
        self.setting_now.set(f"On the board: {'–' if value is None else f'{value:g}'}   (allowed {low:g} to {high:g})")

    # Commands. Each is also written to the purge event file as sent, beside the board's own events.
    def send(self, label: str, action, confirm: str = "", urgent: bool = False, check=None, expect: str = "") -> bool:
        sent = super().send(label, action, confirm, urgent, check, expect)
        if sent and self.feed:
            self.feed.event({"seq": None, "kind": "host_command", "detail": label, "device_ms": None,
                             "acq_qpc_s": None, "acq_wall_unix_s": None, "received_qpc_s": time.perf_counter(),
                             "received_wall_unix_s": time.time()})
        return sent

    def manual(self) -> None:
        self.send("purge MANUAL low", lambda d: d.set_mode("MANUAL"), expect="mode MANUAL, valve open",
                  check=lambda r: r.get("mode") == "MANUAL" and r.get("valve_cmd") == 1)

    def auto(self) -> None:
        prepurge = (self.last.get("config") or {}).get("t_prepurge_s", "?")
        self.send("purge AUTO", lambda d: d.set_mode("AUTO"), check=cmds.equals("mode", "AUTO"), expect="mode AUTO",
                  confirm=f"Start Auto purge?\nIt pre-purges for {prepurge} s of confirmed flow, then reports ready "
                          "to cool. Start the cooldown only after that.")

    def acknowledge(self) -> None:
        self.send("acknowledge faults", lambda d: d.acknowledge(), expect="restart acknowledged",
                  check=lambda r: "RESTARTED" not in (r.get("faults") or []))

    def end_warmup(self) -> None:
        self.send("end warm-up purge", lambda d: d.end_warmup(), check=cmds.equals("phase", "DONE"),
                  expect="Auto phase DONE, valve closed",
                  confirm="There is no room dew point, so the board cannot tell when the warm-up is over.\n"
                          "End the warm-up purge now? Check that the window and stage are clear and warm first.")

    def set_setting(self) -> None:
        name = self.setting.get()
        value = self.number(self.setting_value, name)
        if value is None:
            return
        try:
            stored = purge_logic.check_config(name, value)
        except ValueError as error:
            self.write_log(str(error))
            return
        self.send(f"{name} = {stored:g}", lambda d: d.set_config(name, stored), expect=f"{name} {stored:g}",
                  check=lambda r: abs((r.get("config") or {}).get(name, math.nan) - stored) < 1e-6)

    def commission(self) -> None:
        self.send("commission Auto", lambda d: d.commission(True), check=cmds.equals("commissioned", 1),
                  expect="Auto commissioned",
                  confirm="Commission Auto purge?\nOnly after the bench test has passed and its report is signed "
                          "off (docs/stage_humidity/BENCH_PROCEDURE.md). The setting is kept by the board.")

    def decommission(self) -> None:
        self.send("withdraw Auto commissioning", lambda d: d.commission(False), check=cmds.equals("commissioned", 0),
                  expect="Auto not commissioned",
                  confirm="Withdraw Auto commissioning? A board in Auto switches to Manual low purge.")

    # Probe locations: a file on this PC, sent with the instrument description
    def load_locations(self) -> dict:
        try:
            return json.loads(self.probe_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def save_locations(self) -> None:
        locations = {key: var.get().strip() for key, var in self.locations.items()}
        try:
            self.probe_file.parent.mkdir(exist_ok=True)
            self.probe_file.write_text(json.dumps(locations, indent=1), encoding="utf-8")
        except OSError as error:
            self.write_log(f"ERROR saving probe locations: {error}")
            return
        if self.feed:
            self.feed.describe(probes=locations)
        self.write_log("probe locations saved")


class MasterTab(ttk.Frame):
    """All devices on one page. Uses the device tabs' connections, values and actions."""

    def __init__(self, parent):
        super().__init__(parent, padding=10)
        self.devices: tuple = ()
        top = ttk.Frame(self)
        top.pack(fill="x")
        ttk.Button(top, text="Connect all", command=lambda: self.connect_all(True)).pack(side="left")
        ttk.Button(top, text="Disconnect all", command=lambda: self.connect_all(False)).pack(side="left", padx=5)
        red_button(top, "STOP ALL", self.stop_all).pack(side="right", ipadx=30)
        self.outcomes: dict = {}
        self.outcome_box = ttk.LabelFrame(self, text="Last Stop All", padding=6)
        self.outcome_box.pack(fill="x", pady=(8, 0))
        self.columns = ttk.Frame(self)
        self.columns.pack(fill="x", pady=8)
        self.log = tk.Text(self, height=6, state="disabled", wrap="word")
        self.log.pack(fill="both", expand=True)

    def attach(self, temp: TemperatureTab, pump: PumpTab, flow: FlowTab, purge: PurgeTab) -> None:
        self.devices = (temp, pump, flow)  # what STOP ALL stops; the purge is left as it is, so a cold stage stays dry
        self.connectable = (temp, pump, flow, purge)
        box = self._column(0, temp, ("temperature", "setpoint", "power_pct", "output_on", "alarms"))
        self._entry(box, temp, temp.setpoint, 0, 0)
        self._button(box, temp, "Set °C", temp.set_setpoint, 0, 1)
        self._button(box, temp, "Enable output", temp.enable_output, 1, 0, span=2)

        box = self._column(1, pump, ("state", "rate_ul_min", "volume_ul", "infuse_rate", "target_time"))
        value, unit = pump.rates["infuse"]
        self._entry(box, pump, value, 0, 0)
        combo = ttk.Combobox(box, textvariable=unit, values=list(syringe_pump.RATE_UNITS), width=8)
        self._place(pump, combo, "readonly", 0, 1)
        self._button(box, pump, "Set infuse rate", lambda: pump.set_rate("infuse"), 1, 0, span=2)
        self._button(box, pump, "Infuse ▶", lambda: pump.run_pump("infuse"), 2, 0)
        self._button(box, pump, "◀ Withdraw", lambda: pump.run_pump("withdraw"), 2, 1)

        box = self._column(2, flow, ("flow", "unit", "temperature", "counter", "counter_unit"))
        self._entry(box, flow, flow.setpoint, 0, 0)
        self._button(box, flow, "Set flow", flow.set_setpoint, 0, 1)
        self._button(box, flow, "Start total", flow.start_total, 1, 0)
        self._button(box, flow, "Stop total", flow.stop_total, 1, 1)
        self._button(box, flow, "Reset total", flow.reset_total, 2, 0, span=2)

        box = self._column(3, purge, ("mode", "valve_cmd", "flow_slpm", "margin_k", "faults"))
        self._button(box, purge, "Manual low purge", purge.manual, 0, 0)
        self._button(box, purge, "Auto", purge.auto, 0, 1)
        self._button(box, purge, "Acknowledge faults", purge.acknowledge, 1, 0, span=2)
        purge.log_mirror = lambda message: self.write_log(message)

        for row, tab in enumerate(self.devices):
            tab.log_mirror = lambda message, tab=tab: self.device_log(tab, message)
            ttk.Label(self.outcome_box, text=tab.title, width=24).grid(row=row, column=0, sticky="w")
            self.outcomes[tab] = tk.StringVar(value="not used yet")
            ttk.Label(self.outcome_box, textvariable=self.outcomes[tab]).grid(row=row, column=1, sticky="w")

    def _column(self, index: int, tab: DeviceTab, keys: tuple):
        """One device panel; returns the frame for its controls."""
        self.columns.columnconfigure(index, weight=1, uniform="device")
        panel = ttk.LabelFrame(self.columns, text=tab.title, padding=8)
        panel.grid(row=0, column=index, sticky="nsew", padx=3)
        ttk.Label(panel, textvariable=tab.status, wraplength=230).pack(anchor="w")
        grid = ttk.Frame(panel)
        grid.pack(fill="x", pady=4)
        labels = {key: label for key, label, _ in tab.readings}
        for row, key in enumerate(keys):
            ttk.Label(grid, text=labels[key]).grid(row=row, column=0, sticky="w", padx=(0, 8))
            ttk.Label(grid, textvariable=tab.values[key], font=("Segoe UI", 10, "bold")).grid(
                row=row, column=1, sticky="w")
        stop = red_button(panel, tab.stop_text, tab.stop)
        stop.pack(side="bottom", fill="x", pady=(6, 0))
        # every command to this instrument: pending, acknowledged, verified by readback, failed or timed out
        outcomes = ttk.LabelFrame(panel, text="Command outcomes", padding=4)
        outcomes.pack(side="bottom", fill="x", pady=(6, 0))
        ttk.Label(outcomes, textvariable=tab.command_text, wraplength=260, justify="left",
                  font=("Segoe UI", 8)).pack(anchor="w")
        self._register(tab, stop, "normal")
        ttk.Checkbutton(panel, text="Log to CSV", variable=tab.logging).pack(side="bottom", anchor="w")
        controls = ttk.Frame(panel)
        controls.pack(fill="x", pady=4)
        controls.columnconfigure((0, 1), weight=1)
        return controls

    def _register(self, tab: DeviceTab, widget, state: str) -> None:
        tab.control_widgets.append((widget, state))  # enabled while that device is connected
        widget.configure(state="disabled")

    def _place(self, tab, widget, state, row, column, span=1) -> None:
        widget.grid(row=row, column=column, columnspan=span, sticky="ew", padx=2, pady=2)
        self._register(tab, widget, state)

    def _entry(self, parent, tab, var, row, column) -> None:
        self._place(tab, ttk.Entry(parent, textvariable=var, width=10), "normal", row, column)

    def _button(self, parent, tab, text, command, row, column, span=1) -> None:
        self._place(tab, ttk.Button(parent, text=text, command=command), "normal", row, column, span)

    def connect_all(self, connect: bool) -> None:
        for tab in self.connectable:
            tab.connect() if connect else tab.disconnect()

    def stop_all(self) -> None:
        for tab in self.devices:
            if tab.worker:
                self.outcomes[tab].set(f"{tab.stop_label}: sent, waiting for the instrument")
                tab.stop()
            else:
                self.outcomes[tab].set("NOT stopped: not connected")
                self.write_log(f"WARNING {tab.title} is not connected and was NOT stopped")

    def device_log(self, tab, message: str) -> None:
        text = message.removeprefix(f"{tab.title}: ")
        if self.outcomes[tab].get().endswith("waiting for the instrument"):
            now = f"{datetime.now():%H:%M:%S}"
            if text == f"OK: {tab.stop_label}":
                self.outcomes[tab].set(f"{tab.stop_label}: confirmed {now}")
            elif text.startswith(f"ERROR {tab.stop_label}:"):  # not an earlier action's error
                self.outcomes[tab].set(f"FAILED {now}: {text.removeprefix('ERROR ')}")
            elif text.startswith("Disconnected"):
                self.outcomes[tab].set(f"NOT confirmed {now}: the connection closed first")
        self.write_log(message)

    def write_log(self, message: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", f"{datetime.now():%H:%M:%S}  {message}\n")
        self.log.delete("1.0", "end-200l")
        self.log.see("end")
        self.log.configure(state="disabled")


class InterlockTab(ttk.Frame):
    """Control > Safety Interlock: the limits, what each rule reads now, arming, and the latched trip with its reset."""
    title = "Safety interlock"
    COLORS = {"tripped": ("#c62828", "white"), "stopped": ("#c62828", "white"), "alarm": ("#f08c00", "black"),
              "armed": ("#2f9e44", "white"), "disarmed": ("#e2e8f0", "#1e293b")}

    def __init__(self, parent, guard: interlock.Interlock, feed_out=None, on_state=None):
        super().__init__(parent, padding=10)
        self.guard, self.feed, self.on_state = guard, feed_out, on_state
        self.banner = tk.Label(self, anchor="w", justify="left", padx=12, pady=8, font=("Segoe UI", 12, "bold"), wraplength=1000)
        self.banner.pack(fill="x")
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=8)
        self.arm_button = ttk.Button(bar, text="Arm…", command=self.arm)
        self.disarm_button = ttk.Button(bar, text="Disarm…", command=self.disarm)
        self.reset_button = ttk.Button(bar, text="Reset trip", command=self.reset)
        self.test_button = ttk.Button(bar, text="Proof test…", command=self.test)
        for button in (self.arm_button, self.disarm_button, self.reset_button, self.test_button):
            button.pack(side="left", padx=(0, 6))
        self.message = tk.StringVar()
        ttk.Label(bar, textvariable=self.message, foreground="#9a3412", wraplength=600).pack(side="left", padx=8)

        table = ttk.Frame(self)
        table.pack(fill="x")
        for column, head in enumerate(("Rule", "Now", "State", "Limit", "", "Action", "", "Stops")):
            ttk.Label(table, text=head, font=("Segoe UI", 9, "bold")).grid(row=0, column=column, sticky="w", padx=4)
        self.rows = {}
        for i, rule in enumerate(interlock.RULES):
            setting = guard.settings[rule.id]
            ttk.Label(table, text=rule.label).grid(row=2 * i + 1, column=0, sticky="w", padx=4)
            now, state = ttk.Label(table, width=24), ttk.Label(table, width=14, font=("Segoe UI", 9, "bold"))
            now.grid(row=2 * i + 1, column=1, sticky="w", padx=4)
            state.grid(row=2 * i + 1, column=2, sticky="w", padx=4)
            limit = tk.StringVar(value="" if setting["limit"] is None else f"{setting['limit']:g}")
            if rule.bounds:
                ttk.Entry(table, textvariable=limit, width=8).grid(row=2 * i + 1, column=3, padx=4)
                ttk.Label(table, text=rule.unit).grid(row=2 * i + 1, column=4, sticky="w")
            mode = tk.StringVar(value=setting["mode"])
            ttk.Combobox(table, textvariable=mode, values=interlock.MODES, width=7, state="readonly").grid(row=2 * i + 1, column=5, padx=4)
            ttk.Button(table, text="Apply", width=7, command=lambda rule=rule: self.apply(rule)).grid(row=2 * i + 1, column=6, padx=4)
            ttk.Label(table, text=", ".join(interlock.STOP_TEXT[d] for d in rule.stops)).grid(row=2 * i + 1, column=7, sticky="w", padx=4)
            if rule.note:
                ttk.Label(table, text=rule.note, foreground="#64748b", font=("Segoe UI", 8), wraplength=900).grid(
                    row=2 * i + 2, column=0, columnspan=8, sticky="w", padx=(16, 4))
            self.rows[rule.id] = (now, state, limit, mode)
        ttk.Label(self, foreground="#64748b", wraplength=1000, justify="left", text=(
            "Software protection only: it cannot act when this PC, this program or an instrument's USB link is down, and closing "
            "this window ends it. Pressure relief, a pump pressure limit and gas detection must work without it. The starting "
            "limits are not validated; set them for your experiment before arming. A trip only stops instruments; the stage purge "
            "is left running.")).pack(fill="x", pady=(10, 0))
        self.refresh()

    def _say(self, problem: str, done: str) -> None:
        self.message.set(problem[:1].upper() + problem[1:] if problem else done)
        self.paint()

    def apply(self, rule) -> None:
        _, _, limit, mode = self.rows[rule.id]
        text, value = limit.get().strip(), None
        if rule.bounds and text:
            try:
                value = float(text)
            except ValueError:
                value = math.nan
            if not math.isfinite(value):
                return self._say(f"{rule.label}: enter a number", "")
        self._say(self.guard.configure(rule.id, mode.get(), value), f"{rule.label}: saved")

    def unsaved(self) -> list[str]:
        """Rules whose limit or action was edited here but not applied: arming would use the old value."""
        out = []
        for rule in interlock.RULES:
            setting, (_, _, limit, mode) = self.guard.settings[rule.id], self.rows[rule.id]
            saved = "" if setting["limit"] is None else f"{setting['limit']:g}"
            try:
                same = limit.get().strip() == saved or float(limit.get()) == setting["limit"]
            except ValueError:
                same = False
            if not same or mode.get() != setting["mode"]:
                out.append(rule.label)
        return out

    def arm(self) -> None:
        if self.unsaved():
            return self._say("not armed, press Apply first for: " + ", ".join(self.unsaved()), "")
        missing = self.guard.unprotected()
        text = "Arm the interlock?\nThese rules stop the instruments they name without asking:\n" + "\n".join(
            f"  {rule.label}" + (f": {s['limit']:g} {rule.unit}" if s["limit"] is not None else "")
            for rule in interlock.RULES if (s := self.guard.settings[rule.id])["mode"] == "trip")
        if missing:
            text += "\n\nNOT protected right now:\n" + "\n".join(missing)
        if messagebox.askokcancel(self.title, text, icon="warning", parent=self):
            self._say(self.guard.arm(), "Armed")

    def disarm(self) -> None:
        if messagebox.askokcancel(self.title, "Disarm the interlock?\nLimits are still shown, but nothing will be stopped.",
                                  icon="warning", parent=self):
            self._say(self.guard.disarm(), "Disarmed")

    def reset(self) -> None:
        self._say(self.guard.reset(), "Reset. Nothing was restarted.")

    def test(self) -> None:
        if messagebox.askokcancel(self.title, "Proof test: this really stops the TE output, the pump and the flow setpoint.\n"
                                  "Do not run it during an experiment. Continue?", icon="warning", parent=self):
            self._say(self.guard.test(), "Proof test tripped: check that every stop is confirmed, then reset")

    def refresh(self) -> None:
        self.paint()
        if self.feed:
            status, kind, text = self.describe()
            status.update(state_text=text.split("\n")[0], first_cause=status["trips"][0]["cause"] if status["trips"] else None,
                          alarm_text="; ".join(status["alarms"]) or None, unprotected_text="; ".join(self.guard.unprotected()) or None)
            try:
                self.feed.write(status)
            except OSError as error:
                self.message.set(f"Web feed: {error}")
        self.after(1000, self.refresh)

    def describe(self) -> tuple[dict, str, str]:
        status = self.guard.status()
        if not status["running"]:
            kind, text = "stopped", "INTERLOCK NOT RUNNING: nothing is protected"
        elif status["tripped"]:
            first = status["trips"][0]
            kind, text = "tripped", f"TRIPPED {datetime.fromtimestamp(first['unix_s']):%H:%M:%S}: {first['cause']}"
            for device, outcome in status["outcomes"].items():
                text += f"\n{interlock.STOP_TEXT[device]}: {outcome}"
        elif status["alarms"]:
            kind, text = "alarm", ("Armed" if status["armed"] else "NOT ARMED") + ", over a limit: " + "; ".join(status["alarms"])
        elif status["armed"]:
            kind, text = "armed", "Armed"
        else:
            kind, text = "disarmed", "Not armed: limits are watched, nothing is stopped"
        if status["problem"]:
            text += f"\n{status['problem']}"
        return status, kind, text

    def paint(self) -> None:
        status, kind, text = self.describe()
        background, foreground = self.COLORS[kind]
        self.banner.configure(text=text, background=background, foreground=foreground)
        for rule_id, (now, state, _, _) in self.rows.items():
            rule = status["rules"][rule_id]
            label, color = (("off", "#64748b") if rule["mode"] == "off" else ("OVER LIMIT", RED) if rule["active"]
                            else ("not protected", "#b45309") if rule["status"] in (interlock.NO_DATA, interlock.NO_LIMIT)
                            else ("checking…", "#b45309") if rule["status"] == interlock.VIOLATED else ("ok", GREEN))
            now.configure(text=rule["value"] or rule["status"])
            state.configure(text=label, foreground=color)
        tripped, armed = status["tripped"], status["armed"]
        self.arm_button.configure(state="disabled" if armed else "normal")
        self.disarm_button.configure(state="normal" if armed and not tripped else "disabled")
        self.reset_button.configure(state="normal" if tripped else "disabled")
        self.test_button.configure(state="normal" if armed and not tripped else "disabled")
        if self.on_state:
            short = {"stopped": "Interlock NOT RUNNING", "tripped": "Interlock TRIPPED", "alarm": "Interlock: over a limit",
                     "armed": "Interlock armed", "disarmed": "Interlock not armed"}[kind]
            self.on_state(short, background, foreground)


class CyclingTab(ttk.Frame):
    """Control > Nucleation Cycling: the program, its progress and every cycle's outcome (cycling.py). Simulation only."""
    title = "Nucleation cycling"
    PHASES = {"idle": "Not running", "cooling": "Cooling to the target", "holding": "Watching for hydrate", "growing": "Hydrate formed: letting it grow",
              "melting": "Melting", "done": "Finished", "stopped": "Stopped", "aborted": "ABORTED"}

    def __init__(self, parent, cycler: cycling.Cycler):
        super().__init__(parent, padding=10)
        self.cycler, self.shown = cycler, None
        self.banner = tk.Label(self, anchor="w", justify="left", padx=12, pady=8, font=("Segoe UI", 12, "bold"), wraplength=1000)
        self.banner.pack(fill="x")
        if not cycler.simulated:
            ttk.Label(self, foreground="#9a3412", wraplength=1000, text="Not available: " + cycling.SIMULATION_ONLY
                      + ". To try it, close this window and start the controller with --sim.").pack(fill="x", pady=(8, 0))
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, pady=8)
        box = ttk.LabelFrame(body, text="Program", padding=8)
        box.pack(side="left", fill="y", padx=(0, 8))
        self.fields = {}
        for row, (name, (label, default, _, _, unit)) in enumerate(cycling.FIELDS.items()):
            ttk.Label(box, text=label).grid(row=row, column=0, sticky="w", pady=2)
            self.fields[name] = tk.StringVar(value=f"{default:g}")
            ttk.Entry(box, textvariable=self.fields[name], width=8).grid(row=row, column=1, padx=4)
            ttk.Label(box, text=unit).grid(row=row, column=2, sticky="w")
        self.start_button = ttk.Button(box, text="Start…", command=self.start)
        self.start_button.grid(row=len(cycling.FIELDS), column=0, columnspan=3, sticky="ew", pady=(8, 2))
        red_button(box, "STOP CYCLING", lambda: cycler.stop()).grid(row=len(cycling.FIELDS) + 1, column=0, columnspan=3, sticky="ew")
        self.message = tk.StringVar()
        ttk.Label(box, textvariable=self.message, foreground="#9a3412", wraplength=340).grid(
            row=len(cycling.FIELDS) + 2, column=0, columnspan=3, sticky="w", pady=(6, 0))
        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True)
        self.totals = tk.StringVar()
        ttk.Label(right, textvariable=self.totals, wraplength=620, justify="left").pack(fill="x", pady=(0, 6))
        self.table = ttk.Treeview(right, show="headings", columns=("cycle", "outcome", "watched", "peak", "limit"))
        for column, head, width in (("cycle", "Cycle", 60), ("outcome", "Outcome", 190), ("watched", "Watched before it (s)", 150),
                                    ("peak", "Peak warming (K)", 130), ("limit", "Smallest detectable (K)", 160)):
            self.table.heading(column, text=head)
            self.table.column(column, width=width, anchor="w")
        self.table.pack(fill="both", expand=True)
        self.refresh()

    def start(self) -> None:
        try:
            values = {name: float(var.get()) for name, var in self.fields.items()}
        except ValueError:
            return self.message.set("Enter a number in every field")
        program = cycling.Program(**values)
        refused = self.cycler.refusals(program)
        if refused:
            return self.message.set("Not started: " + "; ".join(refused))
        if messagebox.askokcancel(self.title, f"Start {program.cycles:g} cycles between {program.target_c:g} and {program.melt_c:g} °C?\n"
                                  "This sets the setpoint and turns the TE output on and, at the end, off.", icon="warning", parent=self):
            problem = self.cycler.start(program)
            self.message.set(f"Not started: {problem}" if problem else "")
        return None

    def refresh(self) -> None:
        s = self.cycler.status()
        running = self.cycler.running
        text = self.PHASES[s["phase"]]
        if running:
            text = f"Cycle {s['cycle']} of {s['program'].cycles:g}: {text.lower()} ({s['in_phase_s']:.0f} s)"
        elif s["message"]:
            text += f": {s['message']}"
        if s["output_off"]:
            text += f"\nTE output off: {s['output_off']}"
        if s["problem"]:
            text += f"\n{s['problem']}"
        bad = s["phase"] == "aborted" or bool(s["output_off"] and s["output_off"].startswith("NOT"))
        self.banner.configure(text=text, background="#c62828" if bad else "#1c7ed6" if running else "#e2e8f0",
                              foreground="white" if bad or running else "#1e293b")
        self.start_button.configure(state="disabled" if running or not self.cycler.simulated else "normal")
        n = s["n"]
        self.totals.set(f"{n['nucleated']} formed, {n['censored']} with nothing formed, {n['void']} not counted (formed before watching began). "
                        + (f"About {s['mean_s']:.0f} s of watching per formation. " if s["mean_s"] else "")
                        + "Record a run to get the survival curve and its uncertainty in the Experimental Portal (Stage thermal).")
        key = (self.cycler.run_id, len(s["results"]))
        if key != self.shown:
            self.shown = key
            self.table.delete(*self.table.get_children())
            names = {"nucleated": "formed", "censored": "nothing formed", "void": "not counted"}
            for r in reversed(s["results"]):
                self.table.insert("", "end", values=(r["cycle"], names[r["outcome"]], f"{r['watched_s']:.0f}" if r["outcome"] != "void" else "–",
                                                     "–" if r["peak_k"] is None else f"{r['peak_k']:.3f}", f"{r['detection_limit_k']:.3f}"))
        self.after(500, self.refresh)


CONTROL_KEYS = ("master", "temperature", "pump", "flow", "purge")
LIGHT, GREEN, RED = "\u25cf", "#2f9e44", "#e03131"  # the connection light beside each instrument
# Sidebar: (group, ((key, label), ...)). Keys starting with "/" are dashboard pages.
# The web app's Rev B Stage Files page is left out on purpose: it is design documentation
# (docs/revb/STAGE_FILES.md), not something the bench operator needs.
NAVIGATION = (
    ("Monitor", (("/", "Overview"), ("/pt-trajectory", "P–T Trajectory"), ("/thermal", "Thermal & Pressure"),
                 ("/thermal/humidity", "Stage Humidity"), ("/hydrodynamics", "Hydrodynamics"), ("/raman-microscope", "Raman & Microscope"))),
    ("Experiment", (("/protocols", "Protocols & Run Control"), ("/experiments", "Experimental Portal"),
                    ("/packages", "Open Run Package"))),
    ("Control", tuple(zip(CONTROL_KEYS, ("Master Control", "Temperature Controller", "Syringe Pump", "Flow Meter",
                                         "Stage Purge"))) + (("interlock", "Safety Interlock"), ("cycling", "Nucleation Cycling"))),
    ("Analysis", (("/hydrate", "Hydrate Growth"), ("/formation", "Formation Kinetics"),
                  ("/reactor-map", "Reactor Map"), ("/kinetics", "Kinetics & Figure Studio"),
                  ("/comparison", "Method Comparison"))),
    ("System", (("connections", "Update Connections"), ("/setup", "Instrument Setup"), ("/status", "System Status"))),
)


class ConnectionsTab(ttk.Frame):
    """System > Update Connections: one click brings everything online. Every instrument that is not connected is
    connected now (connecting only reads: no setpoint or output is changed), any pending retry is replaced by an
    immediate attempt, and the dashboard's web app and view are started again if they are not running. Opening the
    page does the same. The table then follows each connection live."""
    title = "Update Connections"
    STATE_TEXT = {"running": "Running", "starting": "Starting…", "failed": "Not running", "stopped": "Not running"}

    def __init__(self, parent, devices, dashboard):
        super().__init__(parent, padding=12)
        self.devices, self.dashboard = devices, dashboard
        top = ttk.Frame(self)
        top.pack(fill="x")
        ttk.Label(top, text="Update Connections", font=("Segoe UI", 14, "bold")).pack(side="left")
        ttk.Button(top, text="Update all connections", command=self.update_all).pack(side="right")
        ttk.Label(self, text="Connects every instrument that is not connected, starts the dashboard if it is not running, and "
                             "restarts it when its code or pages were updated (never while a run is recording). "
                             "Connecting only reads: no setpoint, output or valve is changed.",
                  foreground="#64748b", wraplength=760).pack(fill="x", pady=(4, 10))
        table = ttk.Frame(self)
        table.pack(fill="x")
        for col, head in enumerate(("", "Connection", "Status", "Port")):
            ttk.Label(table, text=head, font=("Segoe UI", 9, "bold")).grid(row=0, column=col, sticky="w", padx=6, pady=2)
        self.rows = []
        for i, tab in enumerate(devices, start=1):
            light = tk.Label(table, text=LIGHT, font=("Segoe UI", 11))
            light.grid(row=i, column=0, padx=6)
            ttk.Label(table, text=tab.title).grid(row=i, column=1, sticky="w", padx=6)
            ttk.Label(table, textvariable=tab.status, width=56).grid(row=i, column=2, sticky="w", padx=6)
            port = ttk.Label(table, text="")
            port.grid(row=i, column=3, sticky="w", padx=6)
            self.rows.append((tab, light, port))
        n = len(devices) + 1
        self.web_light = tk.Label(table, text=LIGHT, font=("Segoe UI", 11))
        self.web_light.grid(row=n, column=0, padx=6)
        ttk.Label(table, text="Dashboard (web app)").grid(row=n, column=1, sticky="w", padx=6)
        self.web_status = ttk.Label(table, text="", width=56)
        self.web_status.grid(row=n, column=2, sticky="w", padx=6)
        self.result = tk.StringVar()
        ttk.Label(self, textvariable=self.result, foreground="#1e293b", wraplength=760).pack(fill="x", pady=(10, 0))
        self.refresh()

    def update_all(self) -> list[str]:
        """Bring every connection up; returns what was done, also shown on the page."""
        done = []
        for tab in self.devices:
            if tab.connected:
                done.append(f"{tab.title}: already connected")
            else:
                tab.connect()                       # cancels a pending retry and tries now
                done.append(f"{tab.title}: connecting")
        done.append(f"Dashboard: {self.dashboard.refresh()}")
        self.result.set(f"Updated {datetime.now():%H:%M:%S}. " + "; ".join(done) + ".")
        return done

    def refresh(self) -> None:
        self.paint()
        self.after(500, self.refresh)

    def paint(self) -> None:
        for tab, light, port in self.rows:
            light.configure(foreground=GREEN if tab.connected else RED)
            port.configure(text="simulated" if tab.simulator else (tab.port.get() or "auto"))
        state = self.dashboard.state()
        self.web_light.configure(foreground=GREEN if state == "running" else "#f08c00" if state == "starting" else RED)
        why = f": {self.dashboard.failed}" if state == "failed" else ""
        self.web_status.configure(text=self.STATE_TEXT[state] + why + (f" at {self.dashboard.url}" if state == "running" else ""))


class Shell(tk.Tk):
    """The window every mode shares: the header with Open Run Package, the sidebar, and the dashboard's page."""

    def __init__(self, title: str):
        # Draw in real pixels on scaled displays; the embedded dashboard (Edge) does, and the two must agree.
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        super().__init__()
        self.scale = self.winfo_fpixels("1i") / 96
        self.title(title)
        self.minsize(self.px(1000), self.px(680))
        self.geometry(f"{min(self.px(1360), self.winfo_screenwidth())}x{min(self.px(820), self.winfo_screenheight())}")
        self.nav: dict = {}
        self.lights: dict = {}
        self.device_pages: dict = {}
        self.control_pages: dict = {}
        self.current = None

    def _window(self, where: str = "Local workstation") -> tk.Frame:
        bar = self._header(where)
        self.side = tk.Frame(self, background="white", width=self.px(215))
        self.side.pack(side="left", fill="y")
        self.side.pack_propagate(False)
        tk.Frame(self, background="#e2e8f0", width=1).pack(side="left", fill="y")
        self.content = ttk.Frame(self)
        self.content.pack(side="left", fill="both", expand=True)
        return bar

    def _sidebar(self, navigation) -> None:
        for group, items in navigation:
            tk.Label(self.side, text=group.upper(), background="white", foreground="#64748b", anchor="w",
                     font=("Segoe UI", 8, "bold")).pack(fill="x", padx=14, pady=(8, 1))
            for key, label in items:
                row = tk.Frame(self.side, background="white")
                row.pack(fill="x")
                item = tk.Label(row, text=label, background="white", foreground="#1e293b", anchor="w",
                                font=("Segoe UI", 10), padx=14, pady=2, cursor="hand2")
                if key in self.device_pages:  # an instrument: its connection light, green when connected, red when not
                    light = tk.Label(row, text=LIGHT, background="white", font=("Segoe UI", 10), padx=0, cursor="hand2")
                    light.pack(side="left", padx=(14, 0))
                    light.bind("<Button-1>", lambda _, key=key: self.show(key))
                    item.configure(padx=6)
                    self.lights[key] = light
                item.pack(side="left", fill="x", expand=True)
                item.bind("<Button-1>", lambda _, key=key: self.show(key))
                self.nav[key] = item

    def px(self, size: int) -> int:
        """A length designed at 100 % display scaling, in this screen's pixels."""
        return round(size * self.scale)

    def _header(self, where: str = "Local workstation") -> tk.Frame:
        bar = tk.Frame(self, background="white")
        bar.pack(fill="x")
        tk.Label(bar, text="MH", background="#1c7ed6", foreground="white", font=("Segoe UI", 10, "bold"),
                 padx=6, pady=3).pack(side="left", padx=(14, 8), pady=6)
        tk.Label(bar, text="Lab Controller", background="white", font=("Segoe UI", 14, "bold")).pack(side="left")
        tk.Label(bar, text="MH-100", background="white", foreground="#475569",
                 font=("Segoe UI", 11)).pack(side="left", padx=12)
        tk.Label(bar, text=where, background="#e7f1fb", foreground="#1c5d99",
                 font=("Segoe UI", 9), padx=8).pack(side="right", padx=14)
        tk.Button(bar, text="Open Run Package…", command=self.choose_package, font=("Segoe UI", 9), relief="flat", background="#1c7ed6",
                  foreground="white", activebackground="#1864ab", activeforeground="white", cursor="hand2", padx=10).pack(side="right")
        tk.Frame(self, background="#e2e8f0", height=1).pack(fill="x")
        return bar

    def _highlight(self, key: str) -> None:
        for name, item in self.nav.items():
            item.configure(background="#e7f1fb" if name == key else "white",
                           foreground="#1c5d99" if name == key else "#1e293b")
            if name in self.lights:
                self.lights[name].configure(background="#e7f1fb" if name == key else "white")

    def choose_package(self) -> None:
        path = filedialog.askopenfilename(parent=self, title="Open Run Package", filetypes=[("Run package", "*.zip"), ("All files", "*.*")])
        if path:
            self.show("/packages")
            self.monitor_tab.open_package(Path(path), self._package_opened)

    def _package_opened(self, reply: dict | None, error: str | None) -> None:
        """Say what happened, then show the package."""
        if reply is None:
            messagebox.showerror("Open Run Package", f"{error}\n\nNothing was added, and runs already here were not changed.", parent=self)
            return
        package, workspace = reply["package"], reply.get("workspace")
        self.monitor_tab.navigate(f"/packages?package={package['id']}")
        name = package["run"].get("serial") or package["run"].get("run_id") or ""
        if workspace is None:
            messagebox.showinfo("Open Run Package", f"{name}\n\nOpened read-only. It is not added to this computer's lab record.", parent=self)
            return
        missing = sorted({d.get("run_name") or d["run_id"] for d in (package.get("home") or {}).get("dependencies") or [] if not d["in_workspace"]})
        text = "\n\n".join([name, workspace["message"], *(workspace.get("notes") or []),
                            *([f"Some of its figures also need runs that are not here: {', '.join(missing)}. Open their packages to draw those figures."]
                              if missing else [])])
        (messagebox.showinfo if workspace["status"] in ("added", "already") else messagebox.showwarning)("Open Run Package", text, parent=self)

    def show(self, key: str) -> None:
        raise NotImplementedError


class App(Shell):
    def __init__(self, simulate: bool = False):
        super().__init__("Lab Controller" + (" (SIMULATION)" if simulate else ""))
        sims = (None, None, None, None)
        if simulate:
            import simulators
            sims = (lambda: simulators.SimThermalStage(nucleation_mean_s=300.0), simulators.SimSyringePump, simulators.SimFlowMeter,
                    simulators.SimStagePurge)
        bar = self._window()
        self.interlock_light = tk.Label(bar, text="", font=("Segoe UI", 9, "bold"), padx=8, cursor="hand2")  # on every page
        self.interlock_light.pack(side="right")
        self.interlock_light.bind("<Button-1>", lambda _: self.show("interlock"))

        self.master_tab = MasterTab(self.content)
        self.tabs = [tab_class(self.content, sim)
                     for tab_class, sim in zip((TemperatureTab, PumpTab, FlowTab, PurgeTab), sims)]
        self.master_tab.attach(*self.tabs)
        feed_dir = LOG_DIR / ("feed-sim" if simulate else "feed")  # simulated data never mixes with real
        for tab, (name, to_row) in zip(self.tabs, (("temperature", feed.temperature_row), ("pump", feed.pump_row),
                                                   ("flow", feed.flow_row), ("purge", feed.purge_row))):
            tab.feed = feed.Feed(feed_dir / f"{name}.csv", to_row)
        self.tabs[3].feed.describe(probes=self.tabs[3].load_locations())
        # The interlock keeps its own settings and latched trips per mode: a simulated trip never touches the real one.
        interlock_feed = feed.Feed(feed_dir / "interlock.csv", feed.interlock_row)
        interlock_feed.describe(identity="Lab Controller software interlock", port="SIM" if simulate else "")
        self.guard = interlock.Interlock(LOG_DIR / ("interlock-sim" if simulate else "interlock"), interlock_feed.event)
        for key, tab in zip(CONTROL_KEYS[1:], self.tabs):
            tab.interlock, tab.device_key = self.guard, key
            if key in interlock.SAFE:
                self.guard.stops[key] = tab.interlock_stop
        self.interlock_runner = interlock.Runner(self.guard)
        self.interlock_runner.start()
        # Nucleation cycling: refuses to start unless this is a simulation (cycling.py).
        temperature = self.tabs[0]
        self.cycler = cycling.Cycler(self.guard, simulate, LOG_DIR / ("cycling-sim" if simulate else "cycling"),
                                     feed.Feed(feed_dir / "cycling.csv", None).event)
        self.cycler.send_setpoint = temperature.cycle_setpoint
        self.cycler.send_off = lambda: temperature.interlock_stop("cycling")
        temperature.on_reading = self.cycler.observe
        self.cycler_runner = interlock.Runner(self.cycler)
        self.cycler_runner.start()
        self.interlock_tab = InterlockTab(self.content, self.guard, interlock_feed, self._show_interlock)
        # Real runs are recorded in the one lab record (lab_data). Simulated runs stay out of it, in their own folder,
        # so a simulation can run beside the real controller without both recording into the same folder.
        data_dir = LOG_DIR / "monitor-data-sim" if simulate else monitor.LAB_DATA
        # Own folder per mode: a shared Edge profile would make the second Edge hand its window to the first.
        work_dir = LOG_DIR / ("monitor-sim" if simulate else "monitor")
        self.monitor_tab = monitor.MonitorTab(self.content, feed_dir, data_dir, work_dir, self._web_request)
        self.connections_tab = ConnectionsTab(self.content, self.tabs, self.monitor_tab)
        self.control_pages = {**dict(zip(CONTROL_KEYS, (self.master_tab, *self.tabs))), "connections": self.connections_tab,
                              "interlock": self.interlock_tab, "cycling": CyclingTab(self.content, self.cycler)}
        self.device_pages = dict(zip(CONTROL_KEYS[1:], self.tabs))
        self._sidebar(NAVIGATION)
        for tab in self.tabs:
            tab.on_light = self._update_lights
        self._update_lights()
        self.show("master")
        self.protocol("WM_DELETE_WINDOW", self.close)

    def _show_interlock(self, text: str, background: str, foreground: str) -> None:
        self.interlock_light.configure(text=text, background=background, foreground=foreground)

    def _update_lights(self) -> None:
        for key, light in self.lights.items():
            light.configure(foreground=GREEN if self.device_pages[key].connected else RED)

    def show(self, key: str) -> None:
        """Switch pages. Device sessions live in the pages and are never reopened by this."""
        page = self.control_pages.get(key, self.monitor_tab)
        if page is not self.current:
            if self.current:
                self.current.pack_forget()
            page.pack(fill="both", expand=True)
            self.current = page
        self._highlight(key)
        if page is self.connections_tab:                 # opening the page is the click that brings everything online
            self.connections_tab.update_all()
        if page is self.monitor_tab:
            self.monitor_tab.navigate(key)

    def _web_request(self, request: dict) -> None:
        """A link inside the dashboard: open a control page, or follow the page's own navigation."""
        if request.get("page") in self.control_pages:
            self.show(request["page"])
        elif request.get("path") in self.nav and self.current is self.monitor_tab:
            self._highlight(request["path"])

    def close(self) -> None:
        running = [t for t in self.tabs if t.worker and (t.last.get("running") or t.last.get("output_on")
                                                         or t.last.get("valve_cmd") or t.last.get("mode") == "AUTO")]
        if running and not messagebox.askokcancel(
                "Close", "Hardware is still active and will keep running:\n"
                + "\n".join(t.title for t in running)
                + ("\n\nThe safety interlock ends with this window." if self.guard.armed else ""), icon="warning"):
            return
        self.cycler.stop("the Lab Controller was closed")  # queues the output off before the links close
        for tab in self.tabs:
            tab.keep_connected = False  # closing ends the reconnect attempts too
            tab._cancel_retry()
        workers = [t.worker for t in self.tabs if t.worker]
        for worker in workers:
            worker.shutdown()
        deadline = time.monotonic() + 2
        for worker in workers:
            worker.join(max(0, deadline - time.monotonic()))
        self.cycler_runner.quit.set()
        self.cycler_runner.join(2)
        self.interlock_runner.quit.set()
        self.interlock_runner.join(2)
        self.interlock_tab.feed.close()
        for tab in self.tabs:
            tab.feed.close()
        self.monitor_tab.close()
        self.destroy()


HOME_NAVIGATION = (
    ("Home", (("/packages", "Open Run Package"), ("/experiments", "Experimental Portal"))),
    ("Saved run", (("/pt-trajectory", "P–T Trajectory"), ("/raman-microscope", "Raman & Microscope"),
                   ("/hydrodynamics", "Hydrodynamics"))),
    ("Analysis", dict(NAVIGATION)["Analysis"]),
    ("System", (("/status", "System Status"),)),
)


class HomeApp(Shell):
    """Lab Controller on a computer without the instruments: saved runs only. No serial port, interlock or control page exists in
    this window; runs arrive as packages and live in their own data folder."""

    def __init__(self, data_dir: Path | None = None):
        super().__init__("Lab Controller - Home")
        data_dir = data_dir or Path(os.environ.get("MH100_DATA_DIR") or monitor.HOME_DATA)
        self._window("Home workspace · no instruments connected")
        self.monitor_tab = monitor.MonitorTab(self.content, LOG_DIR / "home", data_dir, LOG_DIR / "monitor-home", self._web_request, home=True)
        self.monitor_tab.pack(fill="both", expand=True)
        self._sidebar(HOME_NAVIGATION)
        self.show("/packages")
        self.protocol("WM_DELETE_WINDOW", self.close)

    def show(self, key: str) -> None:
        self._highlight(key)
        self.monitor_tab.navigate(key)

    def _web_request(self, request: dict) -> None:
        if request.get("path") in self.nav:
            self._highlight(request["path"])

    def close(self) -> None:
        self.monitor_tab.close()
        self.destroy()


def single_instance(mode: str = "") -> bool:
    """Only one controller may own the COM ports (and the feed files) at a time."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    name = "Local\\MH100LabController" + mode
    single_instance.handle = kernel32.CreateMutexW(None, False, name)  # held until the process ends
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def main() -> None:
    simulate, home = "--sim" in sys.argv, "--home" in sys.argv
    if not single_instance("-home" if home else "-sim" if simulate else ""):
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo("Lab Controller", "The Lab Controller is already running.", parent=root)
        sys.exit(EXIT_ALREADY_RUNNING)
    if home:
        app = HomeApp()
        app.state("zoomed")
        app.mainloop()
        return
    # While the controller runs, Windows must not sleep: a sleeping PC drops the USB serial links.
    # The display may still turn off. The setting ends with this process.
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    app = App(simulate=simulate)
    app.state("zoomed")
    # Launch is one press of System > Update Connections: every instrument is connected (connecting only reads; a missing
    # one is retried until it appears) and the dashboard is started out of sight, so its pages are ready when opened.
    app.after(300, app.connections_tab.update_all)
    app.mainloop()


if __name__ == "__main__":
    main()
