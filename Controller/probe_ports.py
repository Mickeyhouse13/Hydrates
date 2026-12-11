"""Find the TE controller and the Bronkhorst flow meter on whatever COM ports Windows gives them.

The device scripts (temp_controller.py, flow_meter.py) look for one specific USB cable. If a cable is replaced, they stop
finding the instrument even though it works. This script asks each named port the instruments' READ-ONLY identify questions
at their known baud rates and says which instrument answered:

    python probe_ports.py              list the ports and what Windows calls them; sends nothing
    python probe_ports.py COM5 COM7    probe those ports

Only read commands are sent: TE "read temperature" (command 01) and Bronkhorst "read model / serial" (process 113).
COM4 (the Tango stage) is never probed. Close the Lab Controller's connection to a port first, or it reports "in use".
"""
from __future__ import annotations

import sys
import winreg

import flow_meter
import temp_controller
from serialport import DeviceError, SerialPort, list_ports

NEVER = {"COM4"}                       # the Tango XY stage
TE_BAUDS = (115200, 9600)              # the bench unit answers at 115200; the manual lists 9600
FLOW_BAUDS = (38400,)


def describe() -> dict[str, str]:
    """COM port -> the USB device behind it (from the registry; opens nothing)."""
    out: dict[str, str] = {}
    for bus in ("USB", "FTDIBUS"):
        try:
            root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SYSTEM\CurrentControlSet\Enum\{bus}")
        except OSError:
            continue
        with root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                dev = winreg.EnumKey(root, i)
                with winreg.OpenKey(root, dev) as d:
                    for j in range(winreg.QueryInfoKey(d)[0]):
                        inst = winreg.EnumKey(d, j)
                        try:
                            with winreg.OpenKey(d, rf"{inst}\Device Parameters") as p:
                                port = winreg.QueryValueEx(p, "PortName")[0]
                        except OSError:
                            continue
                        out[port] = rf"{bus}\{dev}\{inst}"
    return out


def try_te(port: str) -> str | None:
    for baud in TE_BAUDS:
        try:
            dev = temp_controller.TemperatureController(SerialPort(port, baud))
        except DeviceError as e:
            return f"cannot open: {e}"
        try:
            t = dev._transact(temp_controller.READ["temperature"]) / 100
            return f"TE Technology TC-36-25 at {baud} baud, temperature {t:.2f} °C"
        except DeviceError:
            pass
        finally:
            dev.close()
    return None


def try_flow(port: str) -> str | None:
    for baud in FLOW_BAUDS:
        try:
            dev = flow_meter.FlowMeter(SerialPort(port, baud))
        except DeviceError as e:
            return f"cannot open: {e}"
        try:
            return f"Bronkhorst {dev.identify()} at {baud} baud"
        except DeviceError:
            pass
        finally:
            dev.close()
    return None


def main(args: list[str]) -> None:
    usb = describe()
    ports = list_ports()
    print("Ports Windows has now:", ", ".join(ports) or "none")
    for p in ports:
        print(f"  {p:6} {usb.get(p, 'not a USB serial device')}{'  (never probed)' if p in NEVER else ''}")
    for name, key in (("TE controller", temp_controller.USB_KEY), ("flow meter", flow_meter.USB_KEY)):
        found = next((p for p, k in usb.items() if k.upper() == key.upper() and p in ports), None)
        print(f"{name}: expected cable {key} -> {found or 'not connected'}")
    for p in args:
        p = p.upper()
        if p in NEVER:
            print(f"{p}: skipped (never probed)")
            continue
        if p not in ports:
            print(f"{p}: Windows has no such port now")
            continue
        te = try_te(p)
        if te and te.startswith("cannot open"):
            print(f"{p}: {te}")
            continue
        print(f"{p}: {te or try_flow(p) or 'no answer to the TE or Bronkhorst read commands'}")


if __name__ == "__main__":
    main(sys.argv[1:])
