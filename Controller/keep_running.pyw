"""Runs the Lab Controller and starts it again if it stops unexpectedly. The desktop icon runs this.

Closing the Lab Controller window ends both. Any other exit (a crash, the process being killed) restarts
the controller after a short wait. Restarting only reconnects and reads; it changes no instrument setting.
Arguments are passed on to app.py, e.g. `pythonw keep_running.pyw --sim`.
"""
from __future__ import annotations

import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE / "app.py"
LOG = HERE / "logs" / "restarts.log"
STOP_CODES = (0, 3)  # 0: the window was closed; 3: app.EXIT_ALREADY_RUNNING
QUICK_S, SLOW_S, STEADY_S = 5, 60, 120  # a run shorter than STEADY_S counts as a failed start


def note(message: str) -> None:
    LOG.parent.mkdir(exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as handle:
        handle.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {message}\n")


def alert(message: str) -> None:
    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk()
    root.withdraw()
    messagebox.showerror("Lab Controller", message, parent=root)
    root.destroy()


def run(argv: list[str], sleep=time.sleep) -> int:
    failures = 0
    while True:
        if not APP.is_file():
            alert(f"{APP} is missing.\n\nThe Hydrates checkout is probably on a branch without the "
                  "Lab Controller. Switch it back, then open the Lab Controller again.")
            return 1
        started = time.monotonic()
        LOG.parent.mkdir(exist_ok=True)
        with open(LOG.with_name("controller-errors.log"), "a", encoding="utf-8") as errors:
            code = subprocess.call([sys.executable, str(APP), *argv], cwd=HERE, stderr=errors)
        if code in STOP_CODES:
            return code
        failures = 0 if time.monotonic() - started > STEADY_S else failures + 1
        wait = QUICK_S if failures < 3 else SLOW_S  # back off if it keeps failing at start-up
        note(f"Lab Controller exited with code {code}; restarting in {wait} s")
        sleep(wait)


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
