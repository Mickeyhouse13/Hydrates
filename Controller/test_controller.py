"""python -m unittest -v   (no hardware is touched)"""
import contextlib
import csv
import json
import importlib.machinery
import importlib.util
import queue
import tempfile
import os
import time
import unittest
from pathlib import Path
from unittest import mock

import app
import commands as cmds
import cycling
import flow_meter as fm
import interlock
import monitor
import temp_controller as tc
from flow_meter import FlowMeter
from serialport import DeviceError
import feed
import stage_purge as sp
from simulators import SimFlowMeter, SimStagePurge, SimSyringePump, SimTemperatureController, SimThermalStage
from syringe_pump import SyringePump
from temp_controller import TemperatureController


class ProtocolVectors(unittest.TestCase):
    def test_temperature_packets_match_manual_and_bench(self):
        self.assertEqual(tc.encode("29", 0), b"*0029000000004b\r")
        self.assertEqual(tc.encode("1c", 1000), b"*001c000003e8b4\r")
        self.assertEqual(tc.encode("1c", -150), b"*001cffffff6aef\r")
        self.assertEqual(tc.decode(b"*ffffff32c9^"), -206)
        with self.assertRaises(DeviceError):
            tc.decode(b"*ffffff3200^")

    def test_flow_frames_match_bench(self):
        self.assertEqual(fm.read_request("flow"), b":06800421402140\r\n")
        self.assertEqual(fm.read_request("unit"), b":078004017F017F07\r\n")
        body = fm.unframe(b":0C8002017F07672F6820202020\r\n")
        self.assertEqual(fm.parse_value("unit", body), "g/h")
        model = fm.unframe(b":1980027162004D4C3132305630302D4141442D43432D302D5300\r\n")
        self.assertEqual(fm.parse_value("model", model), "ML120V00-AAD-CC-0-S")


class Drivers(unittest.TestCase):
    def test_temperature(self):
        device = TemperatureController(SimTemperatureController())
        device.set_temperature(-7.5)
        device.set_output(True)
        device.set_pid(3, 4, 0.5)
        device.reset_alarms()
        data = device.read()
        self.assertEqual((data["setpoint"], data["output_on"], data["band"]), (-7.5, True, 3.0))
        with self.assertRaises(DeviceError):
            device.set_temperature(200)

    def test_pump(self):
        sim = SimSyringePump()
        device = SyringePump(sim)
        device.set_rate("infuse", 0.5, "ml/min")
        device.set_target_volume(2, "ml")
        device.infuse()
        self.assertTrue(device.read()["running"])
        device.stop()
        self.assertFalse(device.read()["running"])
        self.assertIn(b"irate 0.5 m/m", sim.sent)
        self.assertIn(b"tvolume 2 ml", sim.sent)
        with self.assertRaises(DeviceError):
            device.set_diameter(-1)
        with self.assertRaises(DeviceError):
            device.command("bogus")

    def test_pump_reply_split_after_hours_field(self):
        class Chunked(SimSyringePump):
            def read_some(self):
                head, self._tx = self._tx[:4], self._tx[4:]
                return head

        sim = Chunked()
        sim.settings["ttime"] = "00:02:00"
        self.assertEqual(SyringePump(sim).command("ttime"), "00:02:00")

    def test_flow(self):
        device = FlowMeter(SimFlowMeter())
        device.set_setpoint(2.5)
        device.set_control_mode(18)
        device.reset_counter()
        device.start_counter()
        data = device.read()
        self.assertEqual((data["setpoint"], data["control_mode"], data["counter"], data["counter_mode"]),
                         (2.5, 18, 0.0, 1))
        with self.assertRaises(DeviceError):
            device.set_setpoint(50)


class _FakeDevice:
    def __init__(self, read_fails=0, resync_fails=False, read_delay=0.0):
        self.read_fails, self.resync_fails, self.read_delay = read_fails, resync_fails, read_delay
        self.identified, self.stopped = 0, False

    def identify(self):
        self.identified += 1
        if self.identified > 1 and self.resync_fails:
            raise DeviceError("timeout waiting for reply")
        return "fake"

    def read(self):
        time.sleep(self.read_delay)
        if self.read_fails:
            self.read_fails -= 1
            raise DeviceError("timeout waiting for reply")
        return {}

    def stop(self):
        self.stopped = True

    def close(self):
        pass


class WorkerThread(unittest.TestCase):
    def run_worker(self, device, until):
        events = queue.Queue()
        worker = app.Worker(lambda: device, events)
        worker.start()
        kinds, deadline = [], time.monotonic() + 5
        while until not in kinds and time.monotonic() < deadline:
            with contextlib.suppress(queue.Empty):
                kinds.append(events.get(timeout=0.1)[0])
        return worker, kinds

    def test_stop_then_disconnect_still_sends_the_stop(self):
        device = _FakeDevice(read_delay=0.3)
        events = queue.Queue()
        worker = app.Worker(lambda: device, events)
        worker.start()
        time.sleep(0.1)  # inside the first read
        worker.submit("start", lambda d: self.fail("a queued change ran after Disconnect"))
        worker.submit("stop", lambda d: d.stop(), urgent=True)
        worker.shutdown()
        worker.join(5)
        self.assertTrue(device.stopped)

    def test_one_failed_read_and_resync_does_not_disconnect(self):
        worker, kinds = self.run_worker(_FakeDevice(read_fails=1, resync_fails=True), until="data")
        worker.shutdown()
        self.assertNotIn("disconnected", kinds)
        self.assertIn("data", kinds)

    def test_three_failed_reads_disconnect(self):
        worker, kinds = self.run_worker(_FakeDevice(read_fails=99), until="disconnected")
        self.assertIn("disconnected", kinds)


class KeepRunning(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).with_name("keep_running.pyw")
        loader = importlib.machinery.SourceFileLoader("keep_running", str(path))
        self.module = importlib.util.module_from_spec(importlib.util.spec_from_loader("keep_running", loader))
        loader.exec_module(self.module)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.module.LOG = Path(folder.name) / "restarts.log"

    def test_restarts_after_a_crash_and_stops_when_closed(self):
        with mock.patch.object(self.module.subprocess, "call", side_effect=[1, 1, 0]) as call:
            self.assertEqual(self.module.run([], sleep=lambda s: None), 0)
        self.assertEqual(call.call_count, 3)
        self.assertIn("restarting", self.module.LOG.read_text(encoding="utf-8"))

    def test_second_copy_is_not_restarted(self):
        with mock.patch.object(self.module.subprocess, "call", return_value=app.EXIT_ALREADY_RUNNING) as call:
            self.assertEqual(self.module.run([], sleep=lambda s: None), app.EXIT_ALREADY_RUNNING)
        self.assertEqual(call.call_count, 1)


class Monitor(unittest.TestCase):
    def test_web_app_gets_the_feeds_and_no_serial_port(self):
        with mock.patch.dict(monitor.os.environ, {"MH100_LIVE_PHD_PORT": "COM3"}):
            env = monitor.server_env(Path("feed"), Path("data"))
        self.assertNotIn("MH100_LIVE_PHD_PORT", env)
        self.assertEqual((env["MH100_MODE"], env["MH100_LIVE_CONTROLLER_FEED"]), ("LIVE", "feed"))

    def test_built_pages_older_than_their_sources_are_rebuilt(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertFalse(monitor.dashboard_is_current(root))  # never built
            (root / "src").mkdir()
            (root / "dist").mkdir()
            source, index = root / "src" / "App.tsx", root / "dist" / "index.html"
            source.write_text("x")
            index.write_text("<html>")
            os.utime(source, (1000, 1000))
            os.utime(index, (2000, 2000))
            self.assertTrue(monitor.dashboard_is_current(root))
            os.utime(source, (3000, 3000))  # a source edited after the build
            self.assertFalse(monitor.dashboard_is_current(root))
            (root / "package.json").write_text("{}")
            os.utime(source, (1000, 1000))
            self.assertFalse(monitor.dashboard_is_current(root))  # so does a changed build setting

    def test_real_runs_go_to_the_lab_record(self):
        self.assertEqual(monitor.LAB_DATA, monitor.REPO / "lab_data")


class Gui(unittest.TestCase):
    def test_buttons_drive_the_simulated_devices(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.object(app, "LOG_DIR", Path(folder.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        window = app.App(simulate=True)
        window.withdraw()
        temp, pump, flow, purge = window.tabs

        def wait(condition):
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                window.update()
                if condition():
                    return
                time.sleep(0.02)
            self.fail("GUI did not reach the expected state")

        try:
            for tab in window.tabs:
                tab.toggle_connection()
            wait(lambda: all(tab.last for tab in window.tabs))
            with mock.patch.object(app.messagebox, "askokcancel", return_value=True):
                temp.setpoint.set("12.5")
                temp.set_setpoint()
                pump.run_pump("infuse")
                flow.setpoint.set("1.5")
                flow.set_setpoint()
                wait(lambda: temp.last["setpoint"] == 12.5 and pump.last["running"]
                     and flow.last["setpoint"] == 1.5)
            pump.worker.submit("stop", lambda d: d.stop(), urgent=True)
            wait(lambda: not pump.last["running"])
            with mock.patch.object(app.messagebox, "askokcancel", return_value=False):
                temp.setpoint.set("30")
                temp.set_setpoint()  # cancelled: nothing may be sent
            self.assertFalse(temp.worker.actions)
            for text in ("nan", "inf", "abc"):  # float() accepts the first two
                pump.rates["infuse"][0].set(text)
                pump.set_rate("infuse")
            self.assertFalse(pump.worker.actions)
            outcome = window.master_tab.outcomes[pump]
            outcome.set("stop: sent, waiting for the instrument")
            window.master_tab.device_log(pump, "Syringe pump: ERROR infuse rate 9 ml/min: Argument error")
            self.assertTrue(outcome.get().endswith("waiting for the instrument"))  # not the stop's error
            window.master_tab.device_log(pump, "Syringe pump: OK: stop")
            self.assertIn("confirmed", outcome.get())
            with mock.patch.object(app.messagebox, "askokcancel", return_value=True):
                temp.enable_output()
                pump.run_pump("infuse")
                wait(lambda: temp.last["output_on"] and pump.last["running"])
            window.master_tab.stop_all()
            wait(lambda: not temp.last["output_on"] and not pump.last["running"]
                 and flow.last["setpoint"] == 0)
            flow._retry_delay = 0  # retry at once instead of after 5 s
            flow.worker.shutdown()  # the link drops without the operator pressing Disconnect
            wait(lambda: "Reconnected" in flow.log.get("1.0", "end") and flow.worker)
            self.assertIn("Disconnected; retrying in 0 s", flow.log.get("1.0", "end"))
            flow.disconnect()
            wait(lambda: not flow.worker)
            window.update()
            self.assertIsNone(flow._retry)  # an operator's Disconnect is final
            self.assertEqual(flow.status.get(), "Disconnected")
            flow.connect()
            wait(lambda: flow.worker and flow.last)
            window.master_tab.connect_all(False)
            wait(lambda: not any(tab.worker for tab in window.tabs))
        finally:
            window.close()
        columns = {"temperature": "te_control_temp_c", "pump": "pump_rate_h2o_ul_min",
                   "flow": "bronkhorst_water_mass_flow", "purge": "stage_block_surface_c"}
        for name, column in columns.items():
            with open(Path(folder.name) / "feed-sim" / f"{name}.csv", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertTrue(rows[-1][column])
            self.assertRegex(rows[-1]["time"], r"[+-]\d\d:\d\d$")  # time zone included
            # every reading carries the shared host clock and its own number, so none is mistaken for another
            # (a page connected only briefly may have written a single row)
            qpc = [float(r["host_qpc_s"]) for r in rows]
            self.assertTrue(all(b > a for a, b in zip(qpc, qpc[1:])), name)
            self.assertEqual([int(r["read_seq"]) for r in rows], list(range(1, len(rows) + 1)))


class CommandOutcomes(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.t = cmds.Tracker(clock=lambda: self.now, ack_timeout_s=5, verify_timeout_s=3)

    def test_each_outcome(self):
        verified = self.t.sent("setpoint 5 °C", cmds.near("setpoint", 5.0, 0.006), "setpoint 5 °C")
        no_readback = self.t.sent("reset alarms")
        refused = self.t.sent("diameter -1", cmds.numeric("diameter", -1))
        unanswered = self.t.sent("infuse", cmds.equals("state", "infusing"))
        ignored = self.t.sent("setpoint 2", cmds.near("setpoint", 2.0, 1e-4), "setpoint 2")
        self.t.reading({"setpoint": 5.0})               # an old reading: nothing was acknowledged yet
        self.assertEqual(verified.state, cmds.PENDING)
        for c in (verified, no_readback, ignored):
            self.t.acknowledged(c.id)
        self.t.failed(refused.id, "value must be greater than zero")
        self.t.reading({"setpoint": 5.0, "state": "idle"})
        self.assertEqual((verified.state, no_readback.state, refused.state), (cmds.VERIFIED, cmds.ACKNOWLEDGED, cmds.FAILED))
        self.assertIn("no readback", no_readback.text())
        self.now = 4.0
        self.t.tick()
        self.assertEqual(ignored.state, cmds.TIMED_OUT)
        self.assertIn("readback did not show setpoint 2", ignored.text())
        self.assertEqual(unanswered.state, cmds.PENDING)
        self.now = 6.0
        self.t.tick()
        self.assertEqual(unanswered.state, cmds.TIMED_OUT)
        self.assertIn("no answer from the instrument", unanswered.detail)
        # a final outcome is never overwritten
        self.t.failed(verified.id, "late error")
        self.assertEqual(verified.state, cmds.VERIFIED)

    def test_a_closed_link_fails_what_was_waiting(self):
        waiting = self.t.sent("output on", cmds.equals("output_on", True))
        accepted = self.t.sent("setpoint 3", cmds.near("setpoint", 3, 0.01))
        self.t.acknowledged(accepted.id)
        self.t.disconnected()
        self.assertEqual((waiting.state, accepted.state), (cmds.FAILED, cmds.FAILED))
        self.assertIn("readback", accepted.detail)

    def test_text_readbacks_match_the_number_not_the_unit_spelling(self):
        self.assertTrue(cmds.numeric("infuse_rate", 0.5)({"infuse_rate": "0.5 ml/min"}))
        self.assertTrue(cmds.numeric("infuse_rate", 0.5)({"infuse_rate": "0.5 m/m"}))
        self.assertTrue(cmds.numeric("force", 80)({"force": "80%"}))
        self.assertFalse(cmds.numeric("infuse_rate", 0.5)({"infuse_rate": "0.25 ml/min"}))
        self.assertFalse(cmds.numeric("target_volume", 2)({"target_volume": "Target volume not set"}))


class IgnoresSetpoint(SimFlowMeter):
    """A meter that answers every write but keeps its old setpoint, as one on analog control would."""
    def reply(self, line):
        before = self.reg[fm.PARAMS["setpoint"][:2]][1]
        out = super().reply(line)
        self.reg[fm.PARAMS["setpoint"][:2]][1] = before
        return out


class MasterCommandOutcomes(unittest.TestCase):
    def test_mixed_outcomes_on_simulated_devices(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.object(app, "LOG_DIR", Path(folder.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        window = app.App(simulate=True)
        window.withdraw()
        temp, pump, flow, purge = window.tabs
        flow.simulator = IgnoresSetpoint
        flow.commands.verify_timeout_s = 0.6

        def wait(condition, what):
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                window.update()
                if condition():
                    return
                time.sleep(0.02)
            self.fail(f"not reached: {what}")

        try:
            window.master_tab.connect_all(True)
            wait(lambda: all(tab.last for tab in window.tabs), "all connected")
            with mock.patch.object(app.messagebox, "askokcancel", return_value=True):
                temp.setpoint.set("12.5")
                temp.set_setpoint()                                       # verified by readback
                temp.send("reset alarms", lambda d: d.reset_alarms())     # acknowledged: no readback
                pump.rates["infuse"][0].set("0.5")
                pump.set_rate("infuse")                                   # verified ("0.5 m/m")
                pump.diameter.set("-1")
                pump.set_value(pump.diameter, "diameter", lambda d, v: d.set_diameter(v), readback="diameter")  # refused
                flow.setpoint.set("1.5")
                flow.set_setpoint()                                       # accepted, never read back: times out
            states = lambda: {c.label: c.state for tab in window.tabs for c in tab.commands.commands}
            expected = {"setpoint 12.5 °C": cmds.VERIFIED, "reset alarms": cmds.ACKNOWLEDGED,
                                      "infuse rate 0.5 ml/min": cmds.VERIFIED, "diameter -1": cmds.FAILED,
                        "setpoint 1.5": cmds.TIMED_OUT}
            wait(lambda: states() == expected, f"mixed outcomes, have {states()}")
            self.assertEqual(temp.commands.commands[0].label, "reset alarms")  # newest first
            # Master Control shows each instrument's outcomes in its own column
            self.assertIn("setpoint 12.5 °C: verified by readback", temp.command_text.get())
            self.assertIn("reset alarms: acknowledged (no readback for this command)", temp.command_text.get())
            self.assertIn("diameter -1: FAILED (value must be greater than zero)", pump.command_text.get())
            self.assertIn("setpoint 1.5: TIMED OUT (accepted, but the readback did not show setpoint 1.5", flow.command_text.get())
            # a stop clears what is still queued: those commands are reported dropped, not left pending
            pump.worker.submit("slow", lambda d: time.sleep(0.4))
            queued = pump.commands.sent("infuse rate 0.3 ml/min", cmds.numeric("infuse_rate", 0.3))
            pump.worker.submit(queued.label, lambda d: d.set_rate("infuse", 0.3, "ml/min"), cid=queued.id)
            pump.stop()
            wait(lambda: pump.commands.commands[0].state == cmds.VERIFIED, "stop verified")
            self.assertEqual(queued.state, cmds.FAILED)
            self.assertIn("dropped from the queue by stop", queued.detail)
        finally:
            window.close()


TEMP = {"temperature": 5.0, "setpoint": 5.0, "power_pct": 20.0, "output_on": True, "alarms": "none", "units": "°C"}
PUMP = {"running": True, "stalled": False, "state": "infusing"}


class InterlockRules(unittest.TestCase):
    """The interlock on a fake clock with fake instruments: a stop takes effect at the next reading."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.now, self.events, self.sent = 100.0, [], []
        self.readings = {"temperature": dict(TEMP), "pump": dict(PUMP), "flow": {"setpoint": 1.5}}
        self.linked = set(self.readings)
        self.guard = self.make()

    def make(self):
        guard = interlock.Interlock(self.folder, self.events.append, clock=lambda: self.now)
        guard.stops = {d: lambda d=d: self.stop(d) for d in self.readings}
        return guard

    def stop(self, device):
        if device not in self.linked:
            return False
        self.sent.append(device)
        self.readings[device].update({"temperature": {"output_on": False, "power_pct": 0.0}, "pump": {"running": False},
                                      "flow": {"setpoint": 0.0}}[device])
        return True

    def run_s(self, seconds):
        for _ in range(int(seconds)):
            self.now += 1
            for device in self.linked:
                self.guard.observe(device, dict(self.readings[device]))
            self.guard.tick()

    def kinds(self):
        return [e["kind"] for e in self.events]

    def arm(self):
        self.run_s(2)
        self.assertEqual(self.guard.arm(), "")

    def test_disarmed_reports_but_never_stops(self):
        self.assertFalse(self.guard.armed)
        self.readings["temperature"]["temperature"] = 60.0
        self.run_s(10)
        self.assertEqual(self.sent, [])
        self.assertIn("alarm", self.kinds())
        self.assertIn("already over a limit", self.guard.arm())
        self.assertFalse(self.guard.armed)

    def test_a_trip_stops_only_what_the_rule_names_latches_and_needs_a_clean_reset(self):
        self.arm()
        self.readings["temperature"]["temperature"] = 60.0
        self.run_s(2)
        self.assertEqual(self.sent, [])               # shorter than the rule's delay
        self.run_s(3)
        self.assertEqual(self.sent, ["temperature"])
        self.assertEqual(self.guard.status()["outcomes"], {"temperature": "confirmed"})
        self.assertIn("interlock tripped", self.guard.refusal("temperature"))
        self.assertIsNone(self.guard.refusal("pump"))
        self.assertIn("still present", self.guard.reset())
        self.readings["temperature"]["temperature"] = 20.0
        self.run_s(2)
        self.assertIn("still present", self.guard.reset())   # back inside, but not for long enough
        self.run_s(5)
        self.assertTrue(self.guard.status()["tripped"])      # it does not reset itself
        self.assertEqual(self.guard.reset(), "")
        self.assertIsNone(self.guard.refusal("temperature"))
        self.assertEqual(self.sent, ["temperature"])         # and nothing was restarted
        self.run_s(5)
        self.assertFalse(self.guard.status()["tripped"])

    def test_one_bad_reading_does_not_trip(self):
        self.arm()
        self.readings["temperature"]["temperature"] = 60.0
        self.run_s(1)
        self.readings["temperature"]["temperature"] = 5.0
        self.run_s(10)
        self.assertEqual(self.sent, [])

    def test_restarted_by_hand_while_latched_is_stopped_again(self):
        self.arm()
        self.readings["pump"]["stalled"] = True
        self.run_s(3)
        self.assertEqual(self.sent, ["pump"])
        self.readings["pump"]["running"] = True       # from the pump's own touchscreen
        self.run_s(2)
        self.assertEqual(self.sent, ["pump", "pump"])
        self.assertFalse(self.readings["pump"]["running"])

    def test_a_stall_flag_that_stays_set_can_be_reset_and_does_not_trip_again(self):
        self.arm()
        self.readings["pump"]["stalled"] = True
        self.run_s(3)
        self.assertEqual(self.guard.reset(), "")
        self.run_s(5)
        self.assertFalse(self.guard.status()["tripped"])
        self.readings["pump"].update(stalled=False, running=True)
        self.run_s(7)
        self.readings["pump"]["stalled"] = True       # a new stall trips again
        self.run_s(2)
        self.assertTrue(self.guard.status()["tripped"])

    def test_lost_link_trips_and_the_stop_is_delivered_when_it_returns(self):
        self.arm()
        self.linked.remove("temperature")
        self.run_s(14)
        self.assertTrue(self.guard.status()["tripped"])
        self.assertIn("NOT delivered", self.guard.status()["outcomes"]["temperature"])
        self.assertIn("stop_failed", self.kinds())
        self.assertIn("still present", self.guard.reset())
        self.linked.add("temperature")
        self.run_s(8)
        self.assertEqual(self.sent, ["temperature"])
        self.assertEqual(self.guard.reset(), "")

    def test_a_lost_link_with_the_output_off_is_not_a_trip(self):
        self.readings["temperature"]["output_on"] = False
        self.arm()
        self.linked.remove("temperature")
        self.run_s(30)
        self.assertFalse(self.guard.status()["tripped"])

    def test_disconnecting_on_purpose_is_recorded_not_tripped(self):
        self.arm()
        self.linked.remove("pump")
        self.guard.detach("pump")
        self.run_s(30)
        self.assertFalse(self.guard.status()["tripped"])
        self.assertIn("not_watched", self.kinds())

    def test_disconnecting_after_a_trip_does_not_block_the_reset(self):
        self.arm()
        self.readings["temperature"]["temperature"] = 60.0
        self.run_s(5)
        self.linked.remove("temperature")
        self.guard.detach("temperature")
        self.run_s(2)
        self.assertEqual(self.guard.reset(), "")
        self.run_s(5)
        self.assertFalse(self.guard.status()["tripped"])

    def test_runaway_is_moving_away_at_full_power_not_slow_cooling(self):
        self.arm()
        self.readings["temperature"].update(setpoint=-7.0, power_pct=-100.0, temperature=20.0)
        for _ in range(60):                            # a long cooldown at full power is normal
            self.readings["temperature"]["temperature"] -= 0.2
            self.run_s(1)
        self.run_s(300)                                # so is a plateau
        self.assertEqual(self.sent, [])
        for _ in range(40):                            # the hot side is no longer cooled: the block warms at full power
            self.readings["temperature"]["temperature"] += 0.2
            self.run_s(1)
        self.assertEqual(self.sent, ["temperature"])
        self.assertIn("full power", self.guard.status()["trips"][0]["cause"])

    def test_controller_faults_trip_but_an_unfitted_second_sensor_does_not(self):
        self.readings["temperature"]["alarms"] = "open sensor 2"
        self.arm()
        self.run_s(10)
        self.assertEqual(self.sent, [])
        self.readings["temperature"]["alarms"] = "open sensor 1, open sensor 2"
        self.run_s(4)
        self.assertEqual(self.sent, ["temperature"])

    def test_missing_sensors_are_reported_as_not_protected_never_ok(self):
        self.run_s(2)
        missing = " ".join(self.guard.unprotected())
        for label in ("Reactor pressure", "Methane", "dew/frost"):
            self.assertIn(label, missing)
        self.assertEqual(self.guard.configure("pressure_high", "trip", 60.0), "")
        self.run_s(2)
        self.assertIn("Reactor pressure too high: no data", self.guard.unprotected())

    def test_a_fitted_sensor_trips_over_its_limit_and_when_it_goes_silent(self):
        self.assertEqual(self.guard.configure("gas_high", "trip", 10.0), "")
        self.readings["gas"] = {"ch4_pct_lel": 2.0}
        self.linked.add("gas")
        self.arm()
        self.run_s(5)
        self.assertEqual(self.sent, [])
        self.linked.remove("gas")
        self.run_s(13)
        self.assertEqual(sorted(self.sent), ["flow", "pump"])   # not the TE output: warming would release more gas
        self.assertTrue(self.readings["temperature"]["output_on"])

    def test_a_trip_survives_a_restart_and_the_stop_is_sent_again(self):
        self.arm()
        self.linked.clear()
        self.run_s(14)                                 # tripped on lost links; nothing could be delivered
        self.assertEqual(self.sent, [])
        self.guard = self.make()
        self.assertTrue(self.guard.armed)
        self.assertIsNotNone(self.guard.refusal("pump"))
        self.linked.update(("temperature", "pump"))
        self.run_s(8)
        self.assertEqual(sorted(self.sent), ["pump", "temperature"])

    def test_unreadable_settings_are_loud_and_not_armed(self):
        self.arm()
        for text in ("{broken", "[]", json.dumps({"armed": True, "trips": [], "settings": {"te_high": {"mode": "trip", "limit": 900}}})):
            (self.folder / "interlock.json").write_text(text, encoding="utf-8")
            guard = self.make()
            self.assertFalse(guard.armed)
            self.assertIn("NOT armed", guard.status()["problem"])
            self.assertEqual(guard.settings["te_high"]["limit"], 40.0)

    def test_limits_are_checked_and_bound_the_setpoint_when_armed(self):
        self.assertIn("must be", self.guard.configure("te_high", "trip", 200.0))
        self.assertIn("enter a limit", self.guard.configure("te_high", "trip", None))
        self.assertIn("below the warm limit", self.guard.configure("te_low", "trip", 20.0) or self.guard.configure("te_high", "trip", 15.0))
        self.assertEqual(self.guard.configure("te_low", "trip", -10.0), "")
        self.assertIsNone(self.guard.refusal("temperature", -12.0))
        self.arm()
        self.assertIn("-10 to 40", self.guard.refusal("temperature", -12.0))
        self.assertIsNone(self.guard.refusal("temperature", -7.0))

    def test_one_broken_rule_does_not_disable_the_others(self):
        self.arm()
        self.readings["purge"] = {"margin_k": 3.0}
        self.linked.add("purge")
        self.readings["temperature"]["power_pct"] = 95.0
        self.guard.best_error = (5.0, "broken")        # makes the runaway rule raise
        self.readings["pump"]["stalled"] = True
        self.run_s(3)
        self.assertEqual(self.sent, ["pump"])
        self.assertIn("full power", self.guard.status()["problem"])
        self.assertIn("Moving away from setpoint at full power: no data", self.guard.unprotected())

    def test_a_failing_event_file_does_not_stop_the_stop(self):
        self.arm()
        self.guard.on_event = mock.Mock(side_effect=OSError("disk full"))
        self.readings["pump"]["stalled"] = True
        self.run_s(2)
        self.assertEqual(self.sent, ["pump"])
        self.assertIn("disk full", self.guard.status()["problem"])

    def test_proof_test_stops_everything_and_needs_every_confirmation(self):
        self.assertIn("arm", self.guard.test())
        self.arm()
        self.assertEqual(self.guard.test(), "")
        self.assertIn("not confirmed", self.guard.reset())
        self.run_s(3)
        self.assertEqual(sorted(self.sent), ["flow", "pump", "temperature"])
        self.assertEqual(self.guard.reset(), "")

    def test_a_stopped_evaluation_is_visible(self):
        self.run_s(1)
        self.assertTrue(self.guard.status()["running"])
        self.now += 10
        self.assertFalse(self.guard.status()["running"])


class InterlockGui(unittest.TestCase):
    def test_it_stops_the_simulated_instruments_even_while_the_window_is_busy(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.object(app, "LOG_DIR", Path(folder.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        window = app.App(simulate=True)
        window.withdraw()
        temp, pump, flow, _ = window.tabs
        temp.simulator = SimTemperatureController   # its readings stay where the test puts them
        page = window.interlock_tab

        def wait(condition, what, seconds=12):
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                window.update()
                if condition():
                    return
                time.sleep(0.02)
            self.fail(f"not reached: {what}")

        try:
            for tab in (temp, pump, flow):
                tab.connect()
            wait(lambda: temp.last and pump.last and flow.last, "connected")
            with mock.patch.object(app.messagebox, "askokcancel", return_value=True):
                temp.enable_output()
                pump.run_pump("infuse")
                wait(lambda: temp.last["output_on"] and pump.last["running"], "running")
                high = page.rows["te_high"][2]
                high.set("30")                         # typed but not applied: arming would silently use 40
                page.arm()
                self.assertFalse(window.guard.armed)
                self.assertIn("Cold block too warm", page.message.get())
                page.apply(interlock.BY_ID["te_high"])
                page.arm()
                wait(lambda: window.guard.armed, "armed")
                self.assertEqual(window.guard.settings["te_high"]["limit"], 30.0)
                self.assertEqual(window.interlock_light["text"], "Interlock armed")
                temp.setpoint.set("60")
                temp.set_setpoint()
                self.assertIn("NOT sent", temp.log.get("1.0", "end"))      # outside the limits
                temp.worker.submit("heat", lambda d: d.io.reg.update({tc.READ["temperature"]: 6000}))
                deadline = time.monotonic() + 10       # the window is frozen: no update() here
                while time.monotonic() < deadline and window.guard.status()["outcomes"].get("temperature") != "confirmed":
                    time.sleep(0.05)
                self.assertEqual(window.guard.status()["outcomes"], {"temperature": "confirmed"})
                wait(lambda: not temp.last["output_on"], "output off shown")
                self.assertTrue(pump.last["running"])
                page.paint()
                self.assertEqual(window.interlock_light["text"], "Interlock TRIPPED")
                temp.enable_output()
                self.assertIn("NOT sent, output on", temp.log.get("1.0", "end"))
                # a start already waiting in the queue when the trip happens is refused when its turn comes
                sent = []
                with self.assertRaises(DeviceError):
                    temp._guarded(sent.append)(None)
                self.assertEqual(sent, [])
                temp.worker.submit("cool", lambda d: d.io.reg.update({tc.READ["temperature"]: 2000}))
                wait(lambda: page.guard.reset() == "", "reset")
                page.disarm()
            wait(lambda: not window.guard.armed and (Path(folder.name) / "feed-sim" / "interlock.csv").exists(), "disarmed")
        finally:
            with mock.patch.object(app.messagebox, "askokcancel", return_value=True):
                window.close()
        events = (Path(folder.name) / "feed-sim" / "interlock_events.jsonl").read_text(encoding="utf-8")
        for kind in ("armed", "trip", "stop_confirmed", "trip_reset", "disarmed"):
            self.assertIn(f'"kind": "{kind}"', events)


class CyclingRules(unittest.TestCase):
    """The cycler against the simulated stage, through the real driver, on a virtual clock."""
    FAST = dict(settle_s=10, baseline_s=30, grow_s=5, melt_s=20, max_hold_s=300, step_timeout_s=200)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.stage = SimThermalStage(virtual=True, seed=3, nucleation_mean_s=200.0)
        self.device = TemperatureController(self.stage)
        self.queue, self.events, self.linked = [], [], True
        self.guard = interlock.Interlock(clock=lambda: self.stage.now)
        self.guard.stops["temperature"] = lambda: self.put(lambda: self.device.set_output(False))
        self.cycler = self.make()
        self.run_s(2)

    def put(self, *actions):
        if self.linked:
            self.queue += actions
        return self.linked

    def make(self, simulated=True):
        c = cycling.Cycler(self.guard, simulated, self.folder, self.events.append, clock=lambda: self.stage.now)
        c.send_setpoint = lambda t, on: self.put(lambda: self.device.set_temperature(t), *([lambda: self.device.set_output(True)] if on else []))
        c.send_off = lambda: self.put(lambda: self.device.set_output(False))
        return c

    def run_s(self, seconds, until=None):
        for _ in range(int(seconds)):
            self.stage.now += 1
            if self.linked:
                while self.queue:
                    self.queue.pop(0)()
                data = self.device.read()
                self.guard.observe("temperature", data)
                self.cycler.observe(data)
            self.guard.tick()
            self.cycler.tick()
            if until and until():
                return
        if until:
            self.fail("not reached")

    def start(self, **program):
        self.assertEqual(self.guard.arm(), "")
        self.assertEqual(self.cycler.start(cycling.Program(**{**self.FAST, **program})), "")

    def output_on(self):
        return self.device.read()["output_on"]

    def assert_safe(self, phase, why):
        status = self.cycler.status()
        self.assertEqual((status["phase"], status["output_off"]), (phase, "confirmed"), status)
        self.assertIn(why, status["message"])
        self.assertFalse(self.output_on())
        self.assertFalse((self.folder / "active.json").exists())

    def test_it_never_starts_on_real_instruments(self):
        self.assertEqual(self.guard.arm(), "")
        real = self.make(simulated=False)
        self.assertIn("simulated instruments only", real.start(cycling.Program()))
        self.run_s(5)
        self.assertEqual(real.phase, "idle")
        self.assertFalse(self.output_on())

    def test_it_refuses_without_the_interlock_a_probe_or_a_sensible_program(self):
        self.assertIn("not armed", self.cycler.start(cycling.Program()))
        self.guard.configure("te_runaway", "alarm", 2.0)
        self.guard.arm()
        self.assertIn("te_runaway", self.cycler.start(cycling.Program()))
        self.guard.configure("te_runaway", "trip", 2.0)
        for wrong, why in (({"target_c": 9.0}, "below the equilibrium"), ({"melt_c": 8.5}, "at least 1 K"), ({"cycles": 2.5}, "whole"),
                           ({"max_hold_s": float("nan")}, "must be"), ({"target_c": -14.0}, "cold limit")):
            self.assertIn(why, self.cycler.start(cycling.Program(**wrong)))
        self.cycler.last = (self.stage.now, {**self.cycler.last[1], "alarms": "open sensor 2"})
        self.assertIn("no capillary-wall probe", self.cycler.start(cycling.Program()))
        self.assertFalse(self.output_on())

    def test_a_program_finishes_with_the_output_off_and_every_cycle_recorded(self):
        self.start(cycles=6)
        self.run_s(6 * 700, until=lambda: not self.cycler.running)
        self.run_s(5)
        self.assert_safe("done", "6 cycles")
        results = [e["data"] for e in self.events if e["kind"] == "result"]
        self.assertEqual([r["cycle"] for r in results], [1, 2, 3, 4, 5, 6])
        saved = json.loads(next(self.folder.glob("cycles_*.json")).read_text(encoding="utf-8"))
        self.assertEqual((len(saved["results"]), saved["simulated"], saved["phase"]), (6, True, "done"))

    def test_each_outcome_matches_when_the_hydrate_really_formed(self):
        cycler = cycling.simulate(cycling.Program(cycles=60, melt_s=60), SimThermalStage(virtual=True, seed=2, nucleation_mean_s=600.0))
        n = cycler.status()["n"]
        self.assertTrue(n["nucleated"] > 30 and n["void"] > 3, n)
        self.assertTrue(400 < cycler.status()["mean_s"] < 900, cycler.status()["mean_s"])

    def test_formation_during_the_baseline_is_void_not_nothing(self):
        for formed_at in (-20, 5, 15, 25, 29):
            w, states = cycling.Watcher(30), []
            for t in range(400):
                age = t - formed_at
                warming = 0.07 * (1 - 2.718 ** (-age / 8)) * 2.718 ** (-age / 180) if age > 0 else 0.0
                states.append(w.add(t, round(0.3 + warming + 0.004 * ((t * 7) % 5 - 2) / 2, 2)))
                if states[-1] not in ("baseline", "watching"):
                    break
            self.assertEqual(states[-1], "void", formed_at)

    def test_every_way_of_going_wrong_ends_with_the_output_off(self):
        def trip():
            self.guard.test()

        def changed():
            self.put(lambda: self.device.set_temperature(6.0))

        def off_by_hand():
            self.put(lambda: self.device.set_output(False))

        def probe():
            self.stage.reg[tc.READ["alarms"]] = 1 << 5
        for wrong, why in ((trip, "interlock has tripped"), (changed, "changed by something else"), (off_by_hand, "changed by something else"),
                           (probe, "probe stopped reading"), (lambda: self.guard.disarm(), "not armed")):
            with self.subTest(why):
                self.setUp()
                self.start()
                self.run_s(25)
                self.assertTrue(self.output_on())
                wrong()
                self.run_s(20)
                self.assert_safe("aborted", why)
        self.setUp()
        self.cycler.send_setpoint = lambda t, on: True
        self.start()
        self.run_s(15)
        self.assert_safe("aborted", "not read back")

    def test_a_lost_link_ends_it_and_the_output_goes_off_when_it_returns(self):
        self.start()
        self.run_s(25)
        self.linked = False
        self.run_s(12)
        self.assertEqual(self.cycler.phase, "aborted")
        self.assertIn("NOT delivered", self.cycler.status()["output_off"])
        self.linked = True
        self.assertTrue(self.output_on())
        self.run_s(8)
        self.assert_safe("aborted", "")

    def test_after_a_crash_the_next_start_turns_the_output_off(self):
        self.start()
        self.run_s(25)
        self.assertTrue((self.folder / "active.json").exists())
        self.cycler = self.make()             # the program was killed and started again
        self.assertFalse(self.cycler.running)
        self.run_s(5)
        self.assert_safe("aborted", "ended during a cycling run")

    def test_stop(self):
        self.start()
        self.run_s(25)
        self.cycler.stop()
        self.run_s(3)
        self.assert_safe("stopped", "operator")


class CyclingGui(unittest.TestCase):
    def open(self, simulate):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.object(app, "LOG_DIR", Path(folder.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        window = app.App(simulate=simulate)
        window.withdraw()
        return window, Path(folder.name)

    def test_the_real_controller_cannot_start_it(self):
        window, _ = self.open(False)          # nothing is connected: App() alone opens no port
        try:
            page = window.control_pages["cycling"]
            page.refresh()
            self.assertEqual(str(page.start_button["state"]), "disabled")
            page.start()
            self.assertIn("simulated instruments only", page.message.get())
        finally:
            window.close()

    def test_start_stop_and_close_on_simulated_instruments(self):
        window, folder = self.open(True)
        temp, page = window.tabs[0], window.control_pages["cycling"]
        sim = SimThermalStage(seed=1)
        temp.simulator = lambda: sim

        def wait(condition, what):
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                window.update()
                if condition():
                    return
                time.sleep(0.02)
            self.fail(f"not reached: {what}")

        try:
            temp.connect()
            wait(lambda: temp.last, "connected")
            page.start()
            self.assertIn("not armed", page.message.get())
            with mock.patch.object(app.messagebox, "askokcancel", return_value=True):
                self.assertEqual(window.guard.arm(), "")
                page.start()
                wait(lambda: temp.last.get("output_on") and temp.last["setpoint"] == 3.0, "cooling")
                window.cycler.stop()
                wait(lambda: window.cycler.status()["output_off"] == "confirmed", "output off")
                page.start()
                wait(lambda: temp.last.get("output_on"), "cooling again")
                window.close()                # closing also turns it off
        except BaseException:
            window.close()
            raise
        self.assertEqual(sim.reg[tc.READ["output"]], 0)
        events = (folder / "feed-sim" / "cycling_events.jsonl").read_text(encoding="utf-8")
        self.assertIn("the Lab Controller was closed", events)
        self.assertIn('"kind": "output_off"', events)


if __name__ == "__main__":
    unittest.main()


class StagePurgeDriver(unittest.TestCase):
    """The purge controller protocol, driven against the simulated board on a fake clock."""

    def setUp(self):
        self.t = 100.0
        self.sim = SimStagePurge(clock=lambda: self.t)
        self.device = sp.StagePurge(self.sim, clock=lambda: self.t + 0.004, wall=lambda: 1.8e9 + self.t)
        self.device.identify()

    def tick(self, seconds=1):
        for _ in range(seconds):
            self.t += 1
            data = self.device.read()
        return data

    def test_lines_carry_a_checksum_and_bad_ones_are_refused(self):
        self.assertEqual(sp.decode(sp.encode("READ")), "READ")
        with self.assertRaises(DeviceError):
            sp.decode(b"READ *00")
        self.sim.write(b"MODE MANUAL *00\n")
        self.assertIn(b"ERR crc", self.sim.read_some())
        self.assertEqual(self.sim.logic.mode, "OFF")

    def test_power_up_is_closed_and_off_and_auto_needs_commissioning_and_acknowledgement(self):
        data = self.device.read()
        self.assertEqual((data["mode"], data["valve_cmd"], data["faults"]), ("OFF", 0, ["RESTARTED"]))
        self.assertIn("restart", [e["kind"] for e in data["events"]])
        self.assertFalse(data["dry"])  # never shown while a fault stands
        with self.assertRaisesRegex(DeviceError, "not commissioned"):
            self.device.set_mode("AUTO")
        self.device.commission(True)
        with self.assertRaisesRegex(DeviceError, "acknowledge"):
            self.device.set_mode("AUTO")
        self.device.acknowledge()
        self.device.set_mode("AUTO")
        self.assertEqual(self.tick()["phase"], "PREPURGE")

    def test_manual_purge_events_have_device_and_host_times(self):
        self.device.read()
        self.device.acknowledge()
        self.device.set_mode("MANUAL")
        events = []
        for _ in range(5):
            events += self.tick()["events"]
        kinds = [e["kind"] for e in events]
        self.assertLess(kinds.index("command"), kinds.index("valve"))
        self.assertLess(kinds.index("valve"), kinds.index("flow_confirmed"))
        confirmed = events[kinds.index("flow_confirmed")]
        valve = events[kinds.index("valve")]
        self.assertGreater(confirmed["device_ms"], valve["device_ms"])        # airflow follows the command
        self.assertLessEqual(confirmed["acq_qpc_s"], confirmed["received_qpc_s"])  # acquired before it arrived
        data = self.tick()
        self.assertEqual((data["valve_cmd"], data["flow_confirmed"], data["dry"]), (1, 1, 1))
        # with a steady link delay the mapping can only bound the acquisition time by the receipt time
        self.assertLessEqual(data["acq_qpc_s"], data["host_qpc_s"])
        self.assertIsNotNone(data["clock_unc_ms"])

    def test_stale_or_failed_probe_is_blank_never_repeated(self):
        self.device.read()
        self.device.acknowledge()
        self.sim.fail.add("s1")
        data = self.tick()
        self.assertIsNone(data["block_c"])
        self.assertIsNone(data["margin_k"])
        self.assertIn("BLOCK_PROBE", data["faults"])
        self.assertFalse(data["dry"])
        row = feed.purge_row(data)
        self.assertIsNone(row["stage_block_surface_c"])
        self.assertEqual(row["purge_fault_count"], 1)

    def test_valve_commanded_without_airflow_is_a_fault(self):
        self.device.read()
        self.device.acknowledge()
        self.sim.restrictor_slpm = 0.0  # the needle valve is shut
        self.device.set_mode("MANUAL")
        data = self.tick(12)
        self.assertEqual(data["valve_cmd"], 1)
        self.assertIn("NO_FLOW", data["faults"])
        self.assertFalse(data["flow_confirmed"])

    def test_restart_closes_the_valve_and_disarms_auto(self):
        self.device.read()
        self.device.commission(True)
        self.device.acknowledge()
        self.device.set_mode("AUTO")
        self.assertEqual(self.tick(3)["valve_cmd"], 1)
        self.sim.restart()  # power cycle: settings and commissioning are kept
        data = self.tick()
        self.assertEqual((data["mode"], data["valve_cmd"], data["commissioned"]), ("OFF", 0, 1))
        self.assertIn("RESTARTED", data["faults"])
        self.assertIn("restart", [e["kind"] for e in data["events"]])  # event numbering started again

    def test_link_loss_keeps_the_mode(self):
        self.device.read()
        self.device.acknowledge()
        self.device.set_mode("MANUAL")
        self.t += 45  # no host for longer than host_timeout_s
        data = self.device.read()
        self.assertEqual((data["mode"], data["valve_cmd"]), ("MANUAL", 1))
        self.assertIn("host_lost", [e["kind"] for e in data["events"]])

    def test_settings_are_read_back(self):
        self.device.set_config("t_prepurge_s", 120)
        self.assertEqual(self.device.config["t_prepurge_s"], 120)
        with self.assertRaises(ValueError):
            self.device.set_config("margin_warn_k", 0.1)

    def test_clock_map_restarts_with_the_board(self):
        clock = sp.ClockMap()
        clock.add(5000, 10.010)
        clock.add(6000, 11.004)
        self.assertAlmostEqual(clock.to_host(6000), 11.004)
        self.assertAlmostEqual(clock.uncertainty_ms(), 6.0)
        clock.add(100, 12.0)  # board restarted
        self.assertAlmostEqual(clock.to_host(100), 12.0)


class PurgeFeed(unittest.TestCase):
    def test_events_go_to_their_own_file_beside_the_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = feed.Feed(Path(tmp) / "purge.csv", feed.purge_row)
            out.write({"block_c": 1.5, "mode": "MANUAL", "faults": [], "host_qpc_s": 5.0, "host_wall_unix_s": 1.8e9,
                       "events": [{"seq": 1, "kind": "valve", "detail": "open"}]})
            out.close()
            with open(Path(tmp) / "purge.csv", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual((rows[0]["stage_block_surface_c"], rows[0]["purge_mode_code"]), ("1.5", "1"))
            self.assertEqual((rows[0]["host_qpc_s"], rows[0]["read_seq"]), ("5.000000", "1"))
            self.assertIn('"kind": "valve"', (Path(tmp) / "purge_events.jsonl").read_text(encoding="utf-8"))


class PurgeGui(unittest.TestCase):
    def test_purge_page_locks_auto_until_commissioned(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.object(app, "LOG_DIR", Path(folder.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch.object(app.PurgeTab, "probe_file", Path(folder.name) / "probes.json")
        patcher.start()
        self.addCleanup(patcher.stop)
        window = app.App(simulate=True)
        window.withdraw()
        purge = window.tabs[3]

        def wait(condition, what):
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                window.update()
                if condition():
                    return
                time.sleep(0.02)
            self.fail(f"not reached: {what}")

        try:
            purge.connect()
            wait(lambda: purge.last, "connected")
            self.assertEqual(str(purge.auto_button["state"]), "disabled")
            self.assertIn("not commissioned", purge.auto_note.get())
            purge.acknowledge()
            purge.manual()
            wait(lambda: purge.last.get("valve_cmd") == 1, "manual purge")
            with mock.patch.object(app.messagebox, "askokcancel", return_value=True):
                purge.commission()
                wait(lambda: purge.last.get("commissioned") == 1, "commissioned")
                self.assertEqual(str(purge.auto_button["state"]), "normal")
                purge.auto()
                wait(lambda: purge.last.get("phase") == "PREPURGE", "Auto pre-purge")
            window.master_tab.stop_all()  # STOP ALL leaves the purge alone: a cold stage must stay dry
            window.update()
            self.assertEqual(purge.last.get("mode"), "AUTO")
            purge.stop()
            wait(lambda: purge.last.get("valve_cmd") == 0, "valve closed")
            purge.locations["s1"].set("block, 2 mm from capillary")
            purge.save_locations()
            states = {c.label: c.state for c in purge.commands.commands}
            self.assertEqual(states["purge off"], cmds.VERIFIED)
            self.assertEqual(states["commission Auto"], cmds.VERIFIED)
        finally:
            window.close()
        described = json.loads((Path(folder.name) / "feed-sim" / "purge.json").read_text(encoding="utf-8"))
        self.assertEqual(described["probes"]["s1"], "block, 2 mm from capillary")
        events = (Path(folder.name) / "feed-sim" / "purge_events.jsonl").read_text(encoding="utf-8")
        for kind in ("host_command", "flow_confirmed", "phase"):
            self.assertIn(f'"kind": "{kind}"', events)


class ProbePorts(unittest.TestCase):
    """probe_ports.py names which instrument answers on a port, using only read commands, and never touches COM4."""

    def run_main(self, args, ports, transports):
        import io
        import probe_ports as pp
        opened = []

        def fake_port(port, baud):
            opened.append((port, baud))
            t = transports.get(port)
            if t is None:
                raise DeviceError("no device")
            return t(baud)
        out = io.StringIO()
        with mock.patch.object(pp, "list_ports", return_value=ports), mock.patch.object(pp, "describe", return_value={}), \
                mock.patch.object(pp, "SerialPort", side_effect=fake_port), contextlib.redirect_stdout(out):
            pp.main(args)
        return out.getvalue(), opened

    def test_listing_alone_opens_nothing(self):
        text, opened = self.run_main([], ["COM4", "COM6"], {})
        self.assertEqual(opened, [])
        self.assertIn("COM4", text)

    def test_identifies_each_instrument_and_skips_com4(self):
        silent = type("Silent", (SimTemperatureController,), {"write": lambda self, data, char_delay=0.0: None})
        text, opened = self.run_main(["COM4", "COM6", "COM7"], ["COM4", "COM6", "COM7"], {
            "COM6": lambda baud: SimTemperatureController(),
            "COM7": lambda baud: silent() if baud != 38400 else SimFlowMeter()})
        self.assertNotIn("COM4", {p for p, _ in opened})
        self.assertIn("COM4: skipped", text)
        self.assertIn("COM6: TE Technology TC-36-25 at 115200 baud", text)
        self.assertIn("COM7: Bronkhorst", text)


class DashboardStaysInsideTheWindow(unittest.TestCase):
    """The dashboard is part of the Lab Controller's one window: its Edge view never shows as a window or taskbar button."""

    def test_taskbar_button_is_removed_but_the_window_stays_shown(self):
        import os
        import tkinter as tk
        root = tk.Tk()
        try:
            root.geometry("80x60+-32000+-32000")
            root.update()
            frame = ctypes_parent(root.winfo_id())
            self.assertTrue(monitor.user32.IsWindowVisible(frame))
            self.assertIsNotNone(monitor.taskbar().obj.value)                    # the Windows taskbar interface is available
            with mock.patch.object(monitor.Taskbar, "remove") as remove:
                self.assertGreaterEqual(monitor.hide_windows(monitor.owned_by(os.getpid())), 1)
            self.assertIn(frame, [c.args[0] for c in remove.call_args_list])
            monitor.taskbar().remove(frame)                                          # the real call works on a real window
            self.assertTrue(monitor.user32.IsWindowVisible(frame))               # never hidden: Edge must keep drawing
        finally:
            root.destroy()

    def test_every_poll_hides_edge_and_the_found_view_is_embedded_and_shown(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as d:
                tab = monitor.MonitorTab(root, Path(d), Path(d), Path(d))
                tab.browser, tab.job = mock.Mock(pid=4242), "job"
                found = iter([None, None, 777])
                with mock.patch.object(monitor, "hide_windows") as hide, \
                        mock.patch.object(monitor, "find_window", side_effect=lambda *a, **k: next(found)), \
                        mock.patch.object(tab, "_embed") as embed, mock.patch.object(tab, "after", return_value="t") as later, \
                        mock.patch.object(monitor, "in_job", return_value="matcher") as job_match:
                    tab._await_window(5)
                    for _ in range(2):
                        self.assertEqual(later.call_args.args[0], 50)                     # polls every 50 ms while loading
                        tab._await_window(5)
                self.assertEqual([c.args for c in hide.call_args_list], [("matcher",)] * 3)   # hidden on every poll while loading
                job_match.assert_called_with("job")                                   # Edge's windows are found by the job, not one pid
                embed.assert_called_once_with(777)
                with mock.patch.object(monitor.user32, "SetWindowLongW"), mock.patch.object(monitor.user32, "GetWindowLongW", return_value=0), \
                        mock.patch.object(monitor.user32, "SetParent"), mock.patch.object(monitor.user32, "ShowWindow") as show, \
                        mock.patch.object(tab, "_fit"), mock.patch.object(tab, "after"):
                    tab._embed(777)
                show.assert_not_called()                                              # Edge's window is never hidden or re-shown
        finally:
            root.destroy()


class JobMatch(unittest.TestCase):
    def test_a_window_of_a_process_in_the_job_matches_and_one_outside_does_not(self):
        import os
        import subprocess
        import tkinter as tk
        job = monitor.new_job()
        child = subprocess.Popen(["cmd", "/c", "ping -n 30 127.0.0.1 >nul"], creationflags=subprocess.CREATE_NO_WINDOW)
        root = tk.Tk()
        try:
            monitor.kernel32.AssignProcessToJobObject(job, int(child._handle))
            root.update()
            mine = monitor.in_job(job)
            self.assertFalse(mine(ctypes_parent(root.winfo_id())))      # this test's own window: not in the job
            outside = monitor.in_job(monitor.new_job())
            self.assertFalse(outside(ctypes_parent(root.winfo_id())))
            me = monitor.kernel32.CreateJobObjectW(None, None)                  # a plain job: nothing is ended when it closes
            monitor.kernel32.AssignProcessToJobObject(me, monitor.kernel32.GetCurrentProcess())
            self.assertTrue(monitor.in_job(me)(ctypes_parent(root.winfo_id())))  # once this process is in the job, its window matches
        finally:
            root.destroy()
            monitor.kernel32.CloseHandle(job)


def ctypes_parent(hwnd):
    import ctypes
    from ctypes import wintypes
    get = ctypes.windll.user32.GetParent
    get.argtypes, get.restype = [wintypes.HWND], wintypes.HWND
    return get(hwnd)


class ConnectionLights(unittest.TestCase):
    """Each instrument shows a green light while connected and a red one otherwise, on its page and in the sidebar."""

    def test_lights_follow_the_connection(self):
        with mock.patch.object(app.monitor.MonitorTab, "navigate"), mock.patch.object(app.monitor.MonitorTab, "_poll_requests"):
            window = app.App(simulate=True)
        try:
            window.withdraw()
            self.assertEqual(set(window.lights), {"temperature", "pump", "flow", "purge"})        # every instrument, nothing else
            self.assertNotIn("/stage", window.nav)                                                 # stage files stay in the repository
            temp = window.device_pages["temperature"]
            colour = lambda w: str(w.cget("foreground"))
            self.assertEqual((colour(temp.light), colour(window.lights["temperature"])), (app.RED, app.RED))
            temp.status.set("Connected: TE Technology TC-36-25")
            self.assertEqual((colour(temp.light), colour(window.lights["temperature"])), (app.GREEN, app.GREEN))
            self.assertEqual(colour(window.lights["flow"]), app.RED)                                # each light is its own instrument's
            temp.status.set("Not connected: retrying in 5 s")
            self.assertEqual((colour(temp.light), colour(window.lights["temperature"])), (app.RED, app.RED))
        finally:
            window.destroy()


class UpdateConnections(unittest.TestCase):
    """System > Update Connections: opening it (or its button) connects every instrument that is not connected and starts
    the dashboard again when it is not running. Connecting only reads."""

    def test_opening_the_page_connects_what_is_down_and_restarts_a_stopped_dashboard(self):
        with mock.patch.object(app.monitor.MonitorTab, "navigate"), mock.patch.object(app.monitor.MonitorTab, "_poll_requests"):
            window = app.App(simulate=True)
        try:
            window.withdraw()
            self.assertIn("connections", window.nav)                                       # listed under System
            self.assertEqual([k for k, _ in dict(app.NAVIGATION)["System"]][0], "connections")
            temp, pump, flow, purge = window.tabs
            temp.status.set("Connected: TE Technology TC-36-25")                           # already up: left alone
            with mock.patch.object(app.DeviceTab, "connect") as connect, \
                    mock.patch.object(window.monitor_tab, "refresh", return_value="starting") as refresh:
                window.show("connections")
            self.assertEqual(connect.call_count, 3)                                          # pump, flow and purge: not temperature
            refresh.assert_called_once()                                                     # the dashboard is brought up too
            self.assertIn("Temperature controller: already connected", window.connections_tab.result.get())
            self.assertIn("Dashboard: starting", window.connections_tab.result.get())
        finally:
            window.destroy()

    def test_simulated_instruments_come_online(self):
        with mock.patch.object(app.monitor.MonitorTab, "navigate"), mock.patch.object(app.monitor.MonitorTab, "_poll_requests"), \
                mock.patch.object(app.monitor.MonitorTab, "open"):
            window = app.App(simulate=True)
        try:
            window.withdraw()
            for tab in window.tabs:
                tab.disconnect()
            with mock.patch.object(window.monitor_tab, "refresh", return_value="running, up to date"):
                window.show("connections")
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline and not all(t.connected for t in window.tabs):
                window.update()
                time.sleep(0.02)
            self.assertTrue(all(t.connected for t in window.tabs), [t.status.get() for t in window.tabs])
            with mock.patch.object(window.monitor_tab, "state", return_value="running"):
                window.connections_tab.paint()
            self.assertEqual({str(light.cget("foreground")) for _, light, _ in window.connections_tab.rows}, {app.GREEN})
        finally:
            for tab in window.tabs:
                tab.disconnect()
            window.destroy()


class HomeMode(unittest.TestCase):
    """Lab Controller at home: saved runs only. No instrument page, no serial port, and a data folder of its own."""

    def window(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for patch in (mock.patch.object(app, "LOG_DIR", Path(folder.name)), mock.patch.object(app.monitor.MonitorTab, "open"),
                      mock.patch.object(app.monitor.MonitorTab, "_poll_requests"), mock.patch.object(app, "Worker", side_effect=AssertionError("a device was opened")),
                      mock.patch.object(app, "find_port", side_effect=AssertionError("a port was looked up"))):
            patch.start()
            self.addCleanup(patch.stop)
        window = app.HomeApp(Path(folder.name) / "data")
        self.addCleanup(window.destroy)
        window.withdraw()
        return window

    def test_home_has_no_instrument_pages_and_keeps_its_own_folder(self):
        window = self.window()
        self.assertFalse(set(window.nav) & {*app.CONTROL_KEYS, "interlock", "cycling", "connections", "/setup", "/protocols", "/thermal"})
        self.assertTrue({"/packages", "/experiments", "/hydrate", "/kinetics"} <= set(window.nav))
        self.assertEqual((window.lights, window.control_pages), ({}, {}))
        with mock.patch.dict(monitor.os.environ, {"MH100_LIVE_PHD_PORT": "COM3"}):
            env = monitor.server_env(Path("route"), Path("data"), home=True)
            lab = monitor.server_env(Path("feed"), Path("data"))
        self.assertEqual((env["MH100_HOME"], env["MH100_DATA_DIR"], env["MH100_DESKTOP_ROUTE"]), ("1", "data", "route"))
        self.assertFalse([k for k in env if k.startswith("MH100_LIVE_")])
        self.assertNotIn("MH100_HOME", lab)
        self.assertNotEqual(monitor.HOME_DATA, monitor.LAB_DATA)

    def test_opening_a_package_says_what_happened(self):
        window = self.window()
        package = {"id": "abc", "run": {"run_id": "r1", "serial": "MH100-1"},
                   "home": {"dependencies": [{"run_id": "r2", "run_name": "SBA-15 run", "in_workspace": False}]}}
        with mock.patch.object(app, "messagebox") as box, mock.patch.object(window.monitor_tab, "navigate") as go:
            window._package_opened({"package": package, "workspace": {"status": "added", "message": "Added to your home workspace."}}, None)
            self.assertIn("SBA-15 run", box.showinfo.call_args[0][1])
            go.assert_called_once_with("/packages?package=abc")
            window._package_opened({"package": package, "workspace": {"status": "conflict", "message": "Not added: already has run r1."}}, None)
            self.assertIn("Not added", box.showwarning.call_args[0][1])
            window._package_opened(None, "The package is damaged.")
            self.assertIn("were not changed", box.showerror.call_args[0][1])
            window._package_opened({"package": package | {"home": None}, "workspace": None}, None)     # on the lab computer
            self.assertIn("not added to this computer's lab record", box.showinfo.call_args[0][1])

    def test_the_file_is_sent_whole_and_a_refusal_is_passed_on(self):
        import http.server
        import threading
        got = []

        class Web(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                got.append((self.path, self.rfile.read(int(self.headers["Content-Length"]))))
                self.send_response(200 if len(got) == 1 else 422)
                self.end_headers()
                self.wfile.write(b'{"package": {"id": "abc"}}' if len(got) == 1 else b'{"error": "The package is damaged."}')

            def log_message(self, *_):
                pass

        web = http.server.HTTPServer(("127.0.0.1", 0), Web)
        self.addCleanup(web.server_close)
        self.addCleanup(web.shutdown)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        window = self.window()
        tab = window.monitor_tab
        tab.url, tab.server_ready = f"http://127.0.0.1:{web.server_port}", True
        path = Path(tab.work_dir).parent / "my run.zip"
        path.write_bytes(b"PK" * 5000)
        answers = []
        for n in (1, 2):
            tab.open_package(path, lambda *a: answers.append(a))
            deadline = time.monotonic() + 10
            while len(answers) < n and time.monotonic() < deadline:
                window.update()
                time.sleep(0.02)
        self.assertEqual(got[0], ("/api/packages/reopen?filename=my%20run.zip", b"PK" * 5000))
        self.assertEqual(answers, [({"package": {"id": "abc"}}, None), (None, "The package is damaged.")])
        tab.server_ready, tab.failed = False, "The web app did not start."                              # it never came up
        tab.open_package(path, lambda *a: answers.append(a))
        self.assertEqual(answers[-1], (None, "The web app did not start."))


class DashboardStart(unittest.TestCase):
    """The web app starts once per session; a view that closed reopens on it, and pages being rebuilt do not hold up the
    web app's own start."""

    def _tab(self, root, d):
        return monitor.MonitorTab(root, Path(d), Path(d), Path(d))

    def test_a_closed_view_reopens_on_the_running_web_app(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as d:
                tab = self._tab(root, d)
                tab.server, tab.server_ready, tab.hwnd = mock.Mock(**{"poll.return_value": None}), True, None
                with mock.patch.object(tab, "_launch_browser") as launch, mock.patch.object(tab, "_start") as start:
                    tab.open()
                launch.assert_called_once()
                start.assert_not_called()                                    # the web app is not restarted
                self.assertEqual(tab.state(), "running")
                tab.server.poll.return_value = 1                             # the web app ended
                with mock.patch.object(tab, "_launch_browser"), mock.patch.object(tab, "_start") as start:
                    tab.open()
                start.assert_called_once_with(show=True)
                tab.server = None
        finally:
            root.destroy()

    def test_the_view_waits_for_a_rebuild_and_shows_the_time_spent(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as d:
                tab = self._tab(root, d)
                tab.server, tab.wanted, tab.started = mock.Mock(**{"poll.return_value": None}), True, time.monotonic() - 4
                tab.builder = mock.Mock(**{"poll.return_value": None})
                with mock.patch.object(monitor.socket, "create_connection"), mock.patch.object(tab, "after", return_value="t") as later, \
                        mock.patch.object(tab, "_launch_browser") as launch:
                    tab._await_server(1234, Path("edge.exe"), 5)
                    launch.assert_not_called()                               # answering, but pages still building
                    self.assertEqual(later.call_args.args[2:], (1234, Path("edge.exe"), 5))
                    self.assertRegex(tab.message.get(), r"Updating the dashboard pages… [45] s")
                    tab.builder.poll.return_value = 0
                    with mock.patch.object(monitor, "dashboard_is_current", return_value=True):
                        tab._await_server(1234, Path("edge.exe"), 5)
                    launch.assert_called_once()
                self.assertTrue(tab.server_ready)
                tab.server = None
        finally:
            root.destroy()

    def test_refresh_restarts_for_updates_but_never_during_a_recording(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as d:
                tab = self._tab(root, d)
                tab.server, tab.server_ready, tab.hwnd = mock.Mock(**{"poll.return_value": None}), True, 1
                with mock.patch.object(monitor.user32, "IsWindow", return_value=True), \
                        mock.patch.object(monitor, "dashboard_is_current", return_value=True), \
                        mock.patch.object(tab, "_start") as start, mock.patch.object(tab, "_launch_browser"):
                    with mock.patch.object(monitor, "code_changed_since", return_value=False):
                        self.assertEqual(tab.refresh(), "running, up to date")
                    with mock.patch.object(monitor, "code_changed_since", return_value=True):
                        with mock.patch.object(tab, "run_recording", return_value=True):
                            self.assertIn("a run is recording", tab.refresh())
                        with mock.patch.object(tab, "run_recording", return_value=None):
                            self.assertIn("could not check", tab.refresh())
                        start.assert_not_called()                                 # never restarted mid-run or unsure
                        with mock.patch.object(tab, "run_recording", return_value=False):
                            self.assertEqual(tab.refresh(), "restarting with the updated code")
                        start.assert_called_once_with(show=True)
                tab.server = None
                with mock.patch.object(tab, "_start") as start:
                    self.assertEqual(tab.refresh(), "starting")                  # not running: started
                start.assert_called_once_with(show=True)
        finally:
            root.destroy()

    def test_code_changes_are_seen(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            (repo / "backend" / "mh100_app").mkdir(parents=True)
            (repo / "src" / "mh100").mkdir(parents=True)
            (repo / "src" / "mh100" / "a.py").write_text("x")
            when = time.time() + 1
            self.assertFalse(monitor.code_changed_since(when, repo))
            os.utime(repo / "src" / "mh100" / "a.py", (when + 5, when + 5))
            self.assertTrue(monitor.code_changed_since(when, repo))

    def test_test_files_do_not_make_the_pages_stale(self):
        with tempfile.TemporaryDirectory() as d:
            fe = Path(d)
            (fe / "dist").mkdir()
            (fe / "src" / "test").mkdir(parents=True)
            (fe / "src" / "App.tsx").write_text("x")
            (fe / "dist" / "index.html").write_text("x")
            time.sleep(0.05)
            (fe / "src" / "test" / "App.test.tsx").write_text("x")
            (fe / "src" / "x.test.ts").write_text("x")
            self.assertTrue(monitor.dashboard_is_current(fe))
            (fe / "src" / "App.tsx").write_text("y")
            self.assertFalse(monitor.dashboard_is_current(fe))


class CapillaryProbe(unittest.TestCase):
    """The TE controller's input 2 carries the capillary-wall probe: recorded when a probe reports, missing otherwise."""

    def row(self, input2, alarms="none"):
        return feed.temperature_row({"units": "°C", "alarms": alarms, "temperature": 4.0, "setpoint": 4.0, "output_on": True,
                                     "power_pct": 31.2, "input2": input2})

    def test_probe_reading_is_recorded(self):
        self.assertEqual(self.row(4.31)["capillary_wall_c"], 4.31)

    def test_open_or_implausible_input_is_missing_never_a_value(self):
        self.assertIsNone(self.row(4.31, alarms="open sensor 2")["capillary_wall_c"])
        self.assertIsNone(self.row(-273.0)["capillary_wall_c"])
        self.assertIsNone(self.row(None)["capillary_wall_c"])
        self.assertEqual(self.row(4.31, alarms="open sensor 2")["te_control_temp_c"], 4.0)   # the stage reading is unaffected
