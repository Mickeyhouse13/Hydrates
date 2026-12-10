"""One lab record: every launch uses lab_data, and only one app may have a data folder open."""
import pathlib
import subprocess
import sys

import pytest

from mh100_app import data_home

REPO = pathlib.Path(__file__).resolve().parents[2]


def test_default_is_lab_data_and_the_controller_agrees(monkeypatch):
    monkeypatch.delenv("MH100_DATA_DIR", raising=False)
    assert pathlib.Path(data_home.data_dir()) == REPO / "lab_data"
    source = (REPO / "Controller" / "monitor.py").read_text(encoding="utf-8")
    assert 'LAB_DATA = REPO / "lab_data"' in source
    assert "monitor.LAB_DATA" in (REPO / "Controller" / "app.py").read_text(encoding="utf-8")


def test_environment_still_chooses(monkeypatch, tmp_path):
    monkeypatch.setenv("MH100_DATA_DIR", str(tmp_path))
    assert data_home.data_dir() == str(tmp_path)


def test_a_second_app_cannot_open_the_same_folder(tmp_path):
    data_home.claim(tmp_path)
    data_home.claim(tmp_path)  # the same app asking again is fine
    other = subprocess.run([sys.executable, "-c", "import sys; from mh100_app import data_home\n"
                            "try:\n data_home.claim(sys.argv[1])\nexcept data_home.FolderInUse as e:\n print(e); sys.exit(7)",
                            str(tmp_path)], cwd=REPO / "backend", capture_output=True, text=True, timeout=60)
    assert other.returncode == 7 and "already open in another MH-100 app" in other.stdout
    free = tmp_path / "other"
    done = subprocess.run([sys.executable, "-c", "import sys; from mh100_app import data_home; data_home.claim(sys.argv[1])",
                           str(free)], cwd=REPO / "backend", timeout=60)
    assert done.returncode == 0


def test_folder_in_use_is_an_error_type():
    assert issubclass(data_home.FolderInUse, RuntimeError)
    with pytest.raises(TypeError):
        data_home.claim()  # type: ignore[call-arg]
