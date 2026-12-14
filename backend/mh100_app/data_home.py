"""Where MH-100 keeps its records: one folder for recording, review and export.

The Lab Controller's dashboard and any web app started without MH100_DATA_DIR both use LAB_DATA. Only one app
may have a data folder open at a time: two would watch the same LabSpec folder and record every file twice.

Home mode (MH100_HOME=1) keeps its own folder, HOME_DATA unless MH100_DATA_DIR says otherwise, and never opens LAB_DATA.
"""
from __future__ import annotations

import os
import pathlib

REPO = pathlib.Path(__file__).resolve().parents[2]
LAB_DATA = REPO / "lab_data"
HOME_DATA = REPO / "home_data"
LOCK_NAME = ".in_use.lock"

_held: dict[str, object] = {}


class FolderInUse(RuntimeError):
    pass


def is_home() -> bool:
    return os.environ.get("MH100_HOME") == "1"


def data_dir() -> str:
    folder = os.environ.get("MH100_DATA_DIR") or str(HOME_DATA if is_home() else LAB_DATA)
    if is_home() and pathlib.Path(folder).resolve() == LAB_DATA.resolve():
        raise FolderInUse(f"Home mode keeps its own data folder and never opens the lab record ({LAB_DATA}). Choose another folder.")
    return folder


def claim(folder: str | os.PathLike) -> None:
    """Hold the folder for this process until it ends; refuse if another process holds it."""
    path = pathlib.Path(folder).resolve()
    if str(path) in _held:
        return
    path.mkdir(parents=True, exist_ok=True)
    handle = open(path / LOCK_NAME, "a+b")
    try:
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise FolderInUse(f"The data folder {path} is already open in another MH-100 app (the Lab Controller "
                          "or a web app). Close that one first: two apps would record the same runs and files twice.")
    _held[str(path)] = handle
