"""Dashboard pages: runs the read-only web app on this controller's feeds and shows it inside the window.

The page is drawn by Microsoft Edge, whose window is re-parented into this tab. Nothing here opens a COM port.
"""
from __future__ import annotations

import contextlib
import ctypes
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import tkinter as tk
from ctypes import wintypes
from pathlib import Path
from tkinter import ttk

REPO = Path(__file__).resolve().parent.parent
HOME_DATA = REPO / "home_data"  # home mode keeps its runs apart from the lab record (mh100_app.home_workspace)
LAB_DATA = REPO / "lab_data"  # the one lab record; the web app's own default (mh100_app.data_home)
FRONTEND = REPO / "frontend"
# What the dashboard is built from: a newer one of these means the built pages are out of date.
BUILD_INPUTS = ("index.html", "package.json", "package-lock.json", "vite.config.ts", "tsconfig.json",
                "tsconfig.app.json", "tsconfig.node.json")
TITLE = "MH-100"  # start of the web page's title
EDGE_PATHS = [Path(os.environ.get(v, "")) / r"Microsoft\Edge\Application\msedge.exe"
              for v in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]

user32 = ctypes.WinDLL("user32")
kernel32 = ctypes.WinDLL("kernel32")
EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
for _name, _args, _result in (
        ("EnumWindows", [EnumProc, wintypes.LPARAM], wintypes.BOOL),
        ("EnumChildWindows", [wintypes.HWND, EnumProc, wintypes.LPARAM], wintypes.BOOL),
        ("GetWindowTextW", [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
        ("GetClassNameW", [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
        ("GetWindowThreadProcessId", [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD),
        ("GetWindowRect", [wintypes.HWND, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL),
        ("SetParent", [wintypes.HWND, wintypes.HWND], wintypes.HWND),
        ("GetWindowLongW", [wintypes.HWND, ctypes.c_int], wintypes.LONG),
        ("SetWindowLongW", [wintypes.HWND, ctypes.c_int, wintypes.LONG], wintypes.LONG),
        ("GetClientRect", [wintypes.HWND, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL),
        ("SetThreadDpiAwarenessContext", [ctypes.c_void_p], ctypes.c_void_p),
        ("MoveWindow", [wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.BOOL], wintypes.BOOL),
        ("IsWindow", [wintypes.HWND], wintypes.BOOL),
        ("IsWindowVisible", [wintypes.HWND], wintypes.BOOL),
        ("ShowWindow", [wintypes.HWND, ctypes.c_int], wintypes.BOOL)):
    getattr(user32, _name).argtypes, getattr(user32, _name).restype = _args, _result
kernel32.CreateJobObjectW.restype = wintypes.HANDLE
kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.OpenProcess.argtypes, kernel32.OpenProcess.restype = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE
kernel32.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]


@contextlib.contextmanager
def physical_pixels():
    """Edge works in real pixels; this program is scaled by Windows. Size Edge's window in Edge's units."""
    previous = user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # per-monitor aware
    try:
        yield
    finally:
        user32.SetThreadDpiAwarenessContext(previous)


class _JobLimits(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD), ("IoCounters", ctypes.c_uint64 * 6),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


def new_job() -> int:
    """Processes put in the job end when it is closed, or when this program dies."""
    job = kernel32.CreateJobObjectW(None, None)
    limits = _JobLimits(LimitFlags=0x2000)  # KILL_ON_JOB_CLOSE
    kernel32.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
    return job


def server_env(feed_dir: Path, data_dir: Path, home: bool = False) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("MH100_LIVE_") and k != "MH100_HOME"}  # no second port owner
    if home:  # no instrument feed at all: the folder only carries which page is open
        env.update(MH100_HOME="1", MH100_DESKTOP_ROUTE=str(feed_dir), MH100_DATA_DIR=str(data_dir))
        return env
    env.update(MH100_MODE="LIVE", MH100_LIVE_CONTROLLER_FEED=str(feed_dir), MH100_DATA_DIR=str(data_dir))
    return env


def dashboard_is_current(frontend: Path = FRONTEND) -> bool:
    """True when the built pages are newer than every file they are built from."""
    index = frontend / "dist" / "index.html"
    if not index.is_file():
        return False
    built = index.stat().st_mtime
    inputs = [frontend / name for name in BUILD_INPUTS]
    inputs += [p for folder in ("src", "public") for p in (frontend / folder).rglob("*")
               if not ("test" in p.relative_to(frontend).parts or ".test." in p.name)]  # tests are not part of the pages
    return all(p.stat().st_mtime <= built for p in inputs if p.is_file())


def code_changed_since(when: float, repo: Path = REPO) -> bool:
    """True when any of the web app's Python files changed after `when` (a running web app keeps the code it started with)."""
    return any(p.stat().st_mtime > when for folder in (repo / "backend" / "mh100_app", repo / "src" / "mh100")
               for p in folder.rglob("*.py"))


def npm() -> str | None:
    fallback = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "nodejs" / "npm.cmd"
    return shutil.which("npm.cmd") or (str(fallback) if fallback.is_file() else None)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def find_window(match, parent=None) -> int | None:
    found = []

    def visit(hwnd, _):
        if match(hwnd):
            found.append(hwnd)
        return not found

    callback = EnumProc(visit)
    if parent:
        user32.EnumChildWindows(parent, callback, 0)
    else:
        user32.EnumWindows(callback, 0)
    return found[0] if found else None


SW_HIDE, SW_SHOW = 0, 5


class _GUID(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

    @classmethod
    def parse(cls, text: str) -> "_GUID":
        h = text.strip("{}").replace("-", "")
        return cls(int(h[:8], 16), int(h[8:12], 16), int(h[12:16], 16), (ctypes.c_ubyte * 8)(*bytes.fromhex(h[16:])))


class Taskbar:
    """ITaskbarList: removes a window's taskbar button without hiding the window. Hiding Edge's window instead stops Edge
    from drawing the page once it is shown inside the tab, so the window stays shown (parked off-screen) and only its
    button is taken away."""

    def __init__(self):
        self.obj = ctypes.c_void_p()
        ole32 = ctypes.WinDLL("ole32")
        ole32.CoInitialize(None)
        ole32.CoCreateInstance(ctypes.byref(_GUID.parse("56FDF344-FD6D-11d0-958A-006097C9A090")), None, 1,
                               ctypes.byref(_GUID.parse("56FDF342-FD6D-11d0-958A-006097C9A090")), ctypes.byref(self.obj))
        if self.obj:
            self._call(3, ctypes.HRESULT)  # HrInit

    def _call(self, index: int, restype, *args):
        vtable = ctypes.cast(ctypes.cast(self.obj, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        proto = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *[a[0] for a in args])
        return proto(vtable[index])(self.obj, *[a[1] for a in args])

    def remove(self, hwnd: int) -> None:
        if self.obj:
            self._call(5, ctypes.HRESULT, (wintypes.HWND, hwnd))  # DeleteTab


_taskbar: Taskbar | None = None


def taskbar() -> Taskbar:
    global _taskbar
    if _taskbar is None:
        _taskbar = Taskbar()
    return _taskbar


def in_job(job) -> "callable":
    """Matches windows of any process in the job. Edge often relaunches itself under a new process id; the relaunched
    process inherits the job, so this finds the dashboard's windows and never the user's own Edge windows."""
    known: dict[int, bool] = {}

    def match(hwnd) -> bool:
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        pid = owner.value
        if pid not in known:
            inside = wintypes.BOOL(False)
            handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            if handle:
                kernel32.IsProcessInJob(handle, job, ctypes.byref(inside))
                kernel32.CloseHandle(handle)
            known[pid] = bool(inside)
        return known[pid]
    return match


def owned_by(pid: int):
    def match(hwnd) -> bool:
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        return owner.value == pid
    return match


def hide_windows(mine) -> int:
    """Take the taskbar button away from every visible top-level window that `mine` matches. The windows stay shown
    (Edge's is parked off-screen), so Edge keeps drawing. Returns how many."""
    hidden = []

    def visit(hwnd, _):
        if mine(hwnd) and user32.IsWindowVisible(hwnd):
            taskbar().remove(hwnd)
            hidden.append(hwnd)
        return True

    user32.EnumWindows(EnumProc(visit), 0)
    return len(hidden)


def _text(function, hwnd) -> str:
    buffer = ctypes.create_unicode_buffer(256)
    function(hwnd, buffer, 256)
    return buffer.value


class MonitorTab(ttk.Frame):
    title = "Lab Monitor"

    def __init__(self, parent, feed_dir: Path, data_dir: Path, work_dir: Path, on_request=None, home: bool = False):
        super().__init__(parent)
        self.home = home
        self.retry = "Click a page on the left to try again." if home else "Use System > Update Connections to try again."
        self.on_request, self.path = on_request, "/"
        self.feed_dir, self.data_dir, self.work_dir = feed_dir, data_dir, work_dir
        self._request_seq = self._read_request().get("seq")
        self.job = self.server = self.browser = self.hwnd = self._timer = self.builder = None
        self.url = ""
        self.wanted = False          # a dashboard page has been asked for: show the view as soon as the server answers
        self.server_ready = False    # the web app answered on its port
        self.edge: Path | None = None
        self.started = 0.0           # when the current start began (time.monotonic), for the elapsed time shown
        self.code_time = 0.0         # wall time the running web app read its code
        self.failed = ""           # why the last start failed, until the next start
        self.build_note = ""  # shown above the dashboard when its pages could not be brought up to date
        self.message = tk.StringVar()
        self.notice = ttk.Label(self, textvariable=self.message, padding=6)
        self.view = tk.Frame(self, background="white")
        self.view.pack(fill="both", expand=True)
        self.view.bind("<Configure>", lambda _: self._fit())
        self.message.trace_add("write", lambda *_: self.notice.pack(fill="x", before=self.view)
                               if self.message.get() else self.notice.pack_forget())
        self.after(400, self._poll_requests)

    def navigate(self, path: str) -> None:
        """Show a dashboard page. The page moves itself without reloading, so the run and time window are kept."""
        self.path = path
        self.feed_dir.mkdir(parents=True, exist_ok=True)
        (self.feed_dir / "ui-route.json").write_text(json.dumps({"seq": time.time_ns(), "path": path}),
                                                     encoding="utf-8")
        self.open()

    def _read_request(self) -> dict:
        try:
            return json.loads((self.feed_dir / "ui-request.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _poll_requests(self) -> None:
        request = self._read_request()
        if request.get("seq") != self._request_seq:
            self._request_seq = request.get("seq")
            if self.on_request:
                self.on_request(request)
        self.after(400, self._poll_requests)

    def state(self) -> str:
        """running, starting, failed or stopped: for the Update Connections page."""
        if self.server_alive() and self.server_ready:
            return "running"
        if self._timer or self.builder:
            return "starting"
        return "failed" if self.failed else "stopped"

    def run_recording(self) -> bool | None:
        """True when the web app has a run running or paused (a restart would interrupt it); None when it cannot tell."""
        request = urllib.request.Request(self.url + "/api/lab-runs/active")
        if os.environ.get("MH100_API_KEY"):
            request.add_header("X-API-Key", os.environ["MH100_API_KEY"])
        try:
            with urllib.request.urlopen(request, timeout=2) as reply:
                run = json.loads(reply.read()).get("run")
        except (OSError, ValueError):
            return None
        return bool(run and run.get("status") in ("running", "paused"))

    def refresh(self) -> str:
        """Update Connections: bring the dashboard fully up to date and on screen. Starts the web app when it is not
        running; restarts it when its code or pages changed since it started (never while a run is recording); reopens
        a view that closed. Returns what was done."""
        if self._timer or self.builder:
            return "starting"
        if not (self.server_alive() and self.server_ready):
            self._start(show=True)
            return "starting"
        stale = [what for what, yes in (("code", code_changed_since(self.code_time)), ("pages", not dashboard_is_current())) if yes]
        if stale:
            recording = self.run_recording()
            if recording is False:
                self._start(show=True)
                return f"restarting with the updated {' and '.join(stale)}"
            why = "a run is recording" if recording else "could not check for a recording run"
            note = f"running; updated {' and '.join(stale)} wait for a restart ({why})"
        else:
            note = "running, up to date"
        if not (self.hwnd and user32.IsWindow(self.hwnd)):
            self.hwnd = None
            self._launch_browser()
            note += "; view reopened"
        return note

    def open_package(self, path: Path, done, waiting: bool = False) -> None:
        """Hand a run package to the web app, which verifies it. done(reply, error) runs in this window's thread; the file
        itself is only read. Waits for the web app when it is still starting."""
        if not self.server_ready:
            if not waiting:
                self.open()
            if self.state() in ("failed", "stopped"):
                done(None, self.failed or "The dashboard is not running.")
            else:
                self.after(300, self.open_package, path, done, True)
            return
        outcome: list = []

        def send() -> None:
            request = urllib.request.Request(f"{self.url}/api/packages/reopen?filename={urllib.parse.quote(Path(path).name)}",
                                             method="POST", headers={"Content-Type": "application/zip"})
            if os.environ.get("MH100_API_KEY"):
                request.add_header("X-API-Key", os.environ["MH100_API_KEY"])
            try:
                with open(path, "rb") as handle:
                    request.data = handle
                    request.add_header("Content-Length", str(os.path.getsize(path)))
                    with urllib.request.urlopen(request, timeout=1800) as reply:
                        outcome.append((json.loads(reply.read()), None))
            except urllib.error.HTTPError as error:             # refused: the web app says why
                try:
                    outcome.append((None, json.loads(error.read())["error"]))
                except (ValueError, KeyError, TypeError):
                    outcome.append((None, f"The package could not be opened ({error.code})."))
            except (OSError, ValueError) as error:
                outcome.append((None, f"The package could not be opened: {error}"))

        def wait() -> None:
            if not outcome:
                self.after(150, wait)
                return
            self.message.set(self.build_note)
            done(*outcome[0])

        self.message.set(f"Opening {Path(path).name}: checking every file in it…")
        threading.Thread(target=send, daemon=True).start()
        wait()

    def server_alive(self) -> bool:
        return self.server is not None and self.server.poll() is None

    def open(self) -> None:
        """Show the dashboard: start whatever is not running. A view that closed is reopened on the running web app; the
        web app is restarted only when it is no longer running."""
        self.wanted = True
        if self._timer:                                       # still starting: the view follows as soon as it answers
            self._starting_message()
            return
        if self.server_alive() and self.server_ready:
            if not (self.hwnd and user32.IsWindow(self.hwnd)):
                self.hwnd = None
                self._launch_browser()
            return
        self._start(show=True)

    def _start(self, show: bool) -> None:
        self.close()
        self.wanted = show
        self.failed = self.build_note = ""
        self.started = time.monotonic()
        edge = next((p for p in EDGE_PATHS if p.is_file()), None)
        if edge is None:
            self.failed = "Microsoft Edge was not found."
            return self.message.set(self.failed)
        self.edge = edge
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.job = new_job()
        if not dashboard_is_current():
            command = npm()
            if command:
                # The pages are rebuilt while the web app loads (its imports take several seconds): the web app reads the
                # pages from disk on each request, and the view opens only once both are done.
                # npm runs `node`, which the desktop icon's environment may not have on its PATH
                env = {**os.environ, "PATH": str(Path(command).parent) + os.pathsep + os.environ.get("PATH", "")}
                with open(self.work_dir / "build.log", "w") as log:
                    self.builder = self._spawn([command, "run", "build"], cwd=str(FRONTEND), stdout=log, stderr=log,
                                               env=env, creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                self.build_note = "The dashboard may be out of date: Node.js was not found to rebuild it."
        if self.builder and not (FRONTEND / "dist" / "index.html").is_file():
            self._starting_message()                             # never built: the web app needs the first build
            self._timer = self.after(500, self._await_build, edge, 1200)
            return
        self._start_server(edge)

    def _build_finished(self) -> bool:
        """True once no rebuild is running; notes a failed rebuild."""
        if self.builder is None:
            return True
        if self.builder.poll() is None:
            return False
        if self.builder.poll() != 0 or not dashboard_is_current():
            self.build_note = f"The dashboard may be out of date: rebuilding it failed. See {self.work_dir / 'build.log'}"
        self.builder = None
        return True

    def _await_build(self, edge: Path, tries: int) -> None:
        self._timer = None
        if not self._build_finished() and tries:
            self._starting_message()
            self._timer = self.after(500, self._await_build, edge, tries - 1)
            return
        self._start_server(edge)

    def _start_server(self, edge: Path) -> None:
        if not (FRONTEND / "dist" / "index.html").is_file():
            self.failed = f"The dashboard is not built and could not be built. See {self.work_dir / 'build.log'}"
            return self.message.set(self.failed)
        port = free_port()
        self.url = f"http://127.0.0.1:{port}"
        self.code_time = time.time()
        with open(self.work_dir / "monitor.log", "w") as log:
            self.server = self._spawn(
                [str(Path(sys.executable).with_name("python.exe")), "-m", "uvicorn", "mh100_app.main:app",
                 "--app-dir", str(REPO / "backend"), "--host", "127.0.0.1", "--port", str(port)],
                env=server_env(self.feed_dir, self.data_dir, self.home), stdout=log, stderr=log,
                creationflags=subprocess.CREATE_NO_WINDOW)
        self._starting_message()
        self._await_server(port, edge, 300)

    def _starting_message(self) -> None:
        if self.wanted:
            what = "Updating the dashboard pages" if self.builder else "Starting the dashboard"
            self.message.set(f"{what}… {time.monotonic() - self.started:.0f} s"
                             " (once per session: later pages open at once)")

    def _spawn(self, command, **options) -> subprocess.Popen:
        process = subprocess.Popen(command, **options)
        kernel32.AssignProcessToJobObject(self.job, int(process._handle))
        return process

    def _await_server(self, port: int, edge: Path, tries: int) -> None:
        self._timer = None
        if self.server.poll() is not None or not tries:
            self.failed = f"The web app did not start. See {self.work_dir / 'monitor.log'}"
            return self.message.set(f"{self.failed} {self.retry}")
        try:
            socket.create_connection(("127.0.0.1", port), 0.05).close()
        except OSError:
            self._starting_message()
            self._timer = self.after(200, self._await_server, port, edge, tries - 1)
            return
        if not self._build_finished():                          # answering, but the pages are still being rebuilt
            self._starting_message()
            self._timer = self.after(300, self._await_server, port, edge, tries)
            return
        self.server_ready = True
        if self.wanted:
            self._launch_browser()
        else:
            self.message.set("")

    def _launch_browser(self) -> None:
        self.message.set("Opening the dashboard view…")
        self.browser = self._spawn([
            str(self.edge), f"--app={self.url}{self.path}{'&' if '?' in self.path else '?'}embedded=1", f"--user-data-dir={self.work_dir / 'edge-view'}",
            # a view only: never sign the Windows account into this profile or sync into it
            "--disable-sync", "--disable-features=msImplicitSignin",
            "--no-first-run", "--no-default-browser-check", "--window-position=-32000,-32000"])
        self._await_window(400)

    def _await_window(self, tries: int) -> None:
        """Until the dashboard's window is placed in this tab, keep every Edge window hidden: the dashboard is part of this
        program's one window and must never show as a window or taskbar button of its own, not even while it loads."""
        self._timer = None
        mine = in_job(self.job)
        hide_windows(mine)
        hwnd = find_window(lambda h: mine(h) and _text(user32.GetWindowTextW, h).startswith(TITLE))
        if hwnd:
            self._embed(hwnd)
        elif tries:
            self._timer = self.after(50, self._await_window, tries - 1)
        else:
            self.message.set(f"Could not place the view in this tab. The dashboard is at {self.url}. {self.retry}")

    def _embed(self, hwnd: int) -> None:
        style = user32.GetWindowLongW(hwnd, -16) & 0xFFFFFFFF
        style = (style & ~0x80CF0000) | 0x40000000  # drop popup/caption/border, add WS_CHILD
        user32.SetWindowLongW(hwnd, -16, ctypes.c_long(style).value)
        user32.SetParent(hwnd, self.view.winfo_id())
        self.hwnd = hwnd
        self.message.set(self.build_note)
        self._fit()
        self.after(500, self._fit)  # Edge lays out its title bar after the move

    def _fit(self) -> None:
        """Size the Edge window so only the page shows; its own title bar sits above the visible area."""
        if not self.hwnd or not user32.IsWindow(self.hwnd):
            return
        with physical_pixels():
            self._place()

    def _place(self) -> None:
        area = wintypes.RECT()
        user32.GetClientRect(self.view.winfo_id(), ctypes.byref(area))
        width, height = area.right, area.bottom
        page = find_window(lambda h: _text(user32.GetClassNameW, h) == "Chrome_RenderWidgetHostHWND", self.hwnd)
        left = top = right = bottom = 0
        if page:
            outer, inner = wintypes.RECT(), wintypes.RECT()
            user32.GetWindowRect(self.hwnd, ctypes.byref(outer))
            user32.GetWindowRect(page, ctypes.byref(inner))
            left, top = inner.left - outer.left, inner.top - outer.top
            right, bottom = outer.right - inner.right, outer.bottom - inner.bottom
        user32.MoveWindow(self.hwnd, -left, -top, width + left + right, height + top + bottom, True)

    def close(self) -> None:
        if self._timer:
            self.after_cancel(self._timer)
        if self.job:
            kernel32.CloseHandle(self.job)  # ends the web app and Edge
        if self.server:
            self.server.wait(5)
        self.job = self.server = self.browser = self.hwnd = self._timer = self.builder = None
        self.server_ready = False
