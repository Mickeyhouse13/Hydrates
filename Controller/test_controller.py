"""python -m unittest -v   (no hardware is touched)"""
import contextlib
import csv
import importlib.machinery
import importlib.util
import queue
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import app
import commands as cmds
import flow_meter as fm
import monitor
import temp_controller as tc
from flow_meter import FlowMeter
from serialport import DeviceError
from simulators import SimFlowMeter, SimSyringePump, SimTemperatureController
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
        temp, pump, flow = window.tabs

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
                   "flow": "bronkhorst_water_mass_flow"}
        for name, column in columns.items():
            with open(Path(folder.name) / "feed-sim" / f"{name}.csv", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertTrue(rows[-1][column])
            self.assertRegex(rows[-1]["time"], r"[+-]\d\d:\d\d$")  # time zone included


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
        temp, pump, flow = window.tabs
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


if __name__ == "__main__":
    unittest.main()
