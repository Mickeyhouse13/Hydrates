"""Tests for LiveRaman (backend/mh100_app/adapters/live.py), added 2026-11-17 to advance the "data
integration" lab milestone. This is the one LIVE adapter in the module that is a real parser/file-watcher
rather than a NotImplemented stub -- because the file FORMAT it reads is documented
(docs/integration_architecture.md Sec.1: LabSpec 6 .txt export, tab-separated wavenumber/intensity), unlike
the sensor bus / TE controller / camera adapters, whose underlying PROTOCOLS are genuinely undocumented.

These tests only prove the parser is correct against synthetic files matching the documented format --
they are NOT a substitute for running it against a real LabSpec 6 export, which this repo has no way to
do. Every test and the adapter's own status() detail say so explicitly.
"""
from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "backend"))

from mh100_app.adapters.live import LiveRaman
from mh100_app.models import Kind


def _write_txt(dir_: pathlib.Path, name: str, rows: list[tuple[float, float]], header: bool = True) -> pathlib.Path:
    p = dir_ / name
    lines = []
    if header:
        lines.append("# LabSpec 6 export (synthetic, for test only -- not a real export)")
    lines += [f"{x}\t{y}" for x, y in rows]
    p.write_text("\n".join(lines) + "\n")
    return p


@pytest.mark.asyncio
async def test_disconnected_with_no_watch_dir_configured():
    """Same honest default as every other LIVE adapter: no configuration means 'disconnected', never a
    fabricated value."""
    r = LiveRaman(watch_dir=None)
    await r.connect()
    assert r.connected is False
    assert await r.spectrum(0.0) is None


@pytest.mark.asyncio
async def test_disconnected_when_watch_dir_does_not_exist(tmp_path):
    r = LiveRaman(watch_dir=tmp_path / "does_not_exist")
    await r.connect()
    assert r.connected is False


@pytest.mark.asyncio
async def test_connects_and_returns_none_on_an_empty_watch_folder(tmp_path):
    r = LiveRaman(watch_dir=tmp_path)
    await r.connect()
    assert r.connected is True
    assert await r.spectrum(0.0) is None


@pytest.mark.asyncio
async def test_parses_a_synthetic_txt_file_matching_the_documented_format(tmp_path):
    rows = [(2880.0 + i, 10.0 + 0.5 * i) for i in range(20)]
    _write_txt(tmp_path, "spectrum_0001.txt", rows)
    r = LiveRaman(watch_dir=tmp_path)
    await r.connect()
    spec = await r.spectrum(123.0)
    assert spec is not None
    assert spec.x_cm1 == [row[0] for row in rows]
    assert spec.y == [row[1] for row in rows]
    assert spec.kind == Kind.MEASURED
    assert spec.source == "live-raman"


@pytest.mark.asyncio
async def test_parser_skips_a_header_line_and_blank_lines(tmp_path):
    p = tmp_path / "spectrum_0002.txt"
    p.write_text("Wavenumber\tIntensity\n\n2900.0\t15.2\n2901.0\t15.9\n")
    r = LiveRaman(watch_dir=tmp_path)
    await r.connect()
    spec = await r.spectrum(0.0)
    assert spec is not None
    assert spec.x_cm1 == [2900.0, 2901.0]
    assert spec.y == [15.2, 15.9]


@pytest.mark.asyncio
async def test_picks_the_most_recently_modified_txt_file(tmp_path):
    _write_txt(tmp_path, "older.txt", [(2900.0, 1.0), (2901.0, 1.1)])
    newer = _write_txt(tmp_path, "newer.txt", [(2950.0, 2.0), (2951.0, 2.1)])
    # make sure mtimes are unambiguous regardless of filesystem timestamp resolution
    import os
    import time
    time.sleep(0.01)
    os.utime(newer, None)
    r = LiveRaman(watch_dir=tmp_path)
    await r.connect()
    spec = await r.spectrum(0.0)
    assert spec.x_cm1 == [2950.0, 2951.0]


@pytest.mark.asyncio
async def test_a_file_stamped_a_moment_ahead_of_the_clock_is_still_read(tmp_path):
    """Windows can stamp a just-written file a few ms after time.time(); that file is the newest spectrum, not a
    file "from the future". (This made two tests above fail at random.)"""
    import os
    import time
    p = _write_txt(tmp_path, "now.txt", [(2900.0, 1.0), (2901.0, 1.1)])
    ahead = time.time() + 0.05
    os.utime(p, (ahead, ahead))
    r = LiveRaman(watch_dir=tmp_path)
    await r.connect()
    spec = await r.spectrum(0.0)
    assert spec is not None and spec.x_cm1 == [2900.0, 2901.0]


@pytest.mark.asyncio
async def test_spc_files_are_ignored_by_the_default_pattern(tmp_path):
    """The .spc (Thermo Galactic binary) export path is explicitly unimplemented -- a .spc file sitting in
    the watch folder alongside no .txt file must not be mistaken for parseable data."""
    (tmp_path / "spectrum.spc").write_bytes(b"\x00\x01binary-not-parsed")
    r = LiveRaman(watch_dir=tmp_path)
    await r.connect()
    assert await r.spectrum(0.0) is None


@pytest.mark.asyncio
async def test_status_detail_states_it_has_never_run_against_real_hardware(tmp_path):
    r = LiveRaman(watch_dir=tmp_path)
    await r.connect()
    st = r.status(now_s=0.0)
    assert "never run against a real LabSpec" in st.detail
    assert ".spc" in st.detail
