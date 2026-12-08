"""python -m unittest -v   (no hardware is touched)"""
import csv
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import app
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


class Monitor(unittest.TestCase):
    def test_web_app_gets_the_feeds_and_no_serial_port(self):
        with mock.patch.dict(monitor.os.environ, {"MH100_LIVE_PHD_PORT": "COM3"}):
            env = monitor.server_env(Path("feed"), Path("data"))
        self.assertNotIn("MH100_LIVE_PHD_PORT", env)
        self.assertEqual((env["MH100_MODE"], env["MH100_LIVE_CONTROLLER_FEED"]), ("LIVE", "feed"))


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
            with mock.patch.object(app.messagebox, "askokcancel", return_value=True):
                temp.enable_output()
                pump.run_pump("infuse")
                wait(lambda: temp.last["output_on"] and pump.last["running"])
            window.master_tab.stop_all()
            wait(lambda: not temp.last["output_on"] and not pump.last["running"]
                 and flow.last["setpoint"] == 0)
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


if __name__ == "__main__":
    unittest.main()
