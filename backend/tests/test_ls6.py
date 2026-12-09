"""LabSpec 6 binary reader: spectra, scans with positions, units and times, camera images."""
from __future__ import annotations

import glob
import os
from datetime import datetime

import numpy as np
import pytest

from mh100_app import ls6

from .ls6_fixtures import axis, image_file, spectra_file

REAL = r"C:\Users\LabRAM\Desktop\Data_Erfan"


def test_single_spectrum_reads_axis_intensities_and_acquisition_time():
    x = axis()
    y = 100 + 900 * np.exp(-((x - 1285) / 3) ** 2)
    r = ls6.read_spectra(spectra_file(x, y))
    assert r["format"] == "LS6" and r["layout"] == "single" and r["n_spectra"] == 1 and r["n_points"] == len(x)
    assert np.allclose(r["x"], x) and np.allclose(r["spectra"][0]["y"], y, rtol=1e-6)
    assert r["x_unit"] == "cm-1" and r["x_unit_stated"] is True
    # "Acquired" is when the exposure ended; the spectrum's time is its middle
    ended = datetime(2026, 8, 5, 14, 28, 6).astimezone().timestamp()
    assert r["spectra"][0]["acquired_unix_s"] == ended - 165 and r["timing"] == "labspec_end_minus_half_full_time"
    r = ls6.read_spectra(spectra_file(x, y, full_time=None))
    assert r["spectra"][0]["acquired_unix_s"] == ended and r["timing"] == "labspec_acquired"


@pytest.mark.parametrize("fmt, text, seconds", [("mm:ss", "05:30", 330), ("hh:mm", "1:19", 4740), ("s", "25", 25)])
def test_full_time_in_each_format_labspec_writes(fmt, text, seconds):
    r = ls6.read_spectra(spectra_file(axis(), np.ones((3, 400)), [0, 10, 20], full_time=text, full_time_fmt=fmt))
    assert r["meta"]["full_time_s"] == seconds and r["timing"] == "labspec_start_plus_full_time"
    t = [s["acquired_unix_s"] for s in r["spectra"]]
    assert np.allclose(np.diff(t), seconds / 3)


def test_older_files_whose_positions_follow_the_unit_record_keep_their_unit():
    r = ls6.read_spectra(spectra_file(axis(), np.ones((3, 400)), [400, 500, 600], positions_on_unit=True))
    assert r["position_axis"] == "Z" and r["position_unit"] == "um" and [s["position"] for s in r["spectra"]] == [400, 500, 600]


def test_scan_reads_positions_unit_axis_and_spreads_the_times_over_the_scan():
    x = axis()
    Y = np.vstack([100 + k * np.ones_like(x) for k in range(5)]) + np.sin(x)[None, :]
    pos = [-200, -150, -100, -50, 0]
    r = ls6.read_spectra(spectra_file(x, Y, pos, full_time="05:00"))
    assert r["layout"] == "scan" and r["n_spectra"] == 5 and r["position_axis"] == "Z" and r["position_unit"] == "um"
    assert [s["position"] for s in r["spectra"]] == pos
    assert np.allclose(r["spectra"][3]["y"], Y[3], rtol=1e-6)
    t = [s["acquired_unix_s"] for s in r["spectra"]]
    assert r["timing"] == "labspec_start_plus_full_time" and np.allclose(np.diff(t), 60.0) and t[0] - r["meta"]["acquired_unix_s"] == 30.0
    # auto save writes the file as the scan ends: that end time is used when it agrees with LabSpec's duration
    written = r["meta"]["acquired_unix_s"] + 310
    r2 = ls6.read_spectra(spectra_file(x, Y, pos, full_time="05:00"), file_mtime_unix_s=written)
    assert r2["timing"] == "labspec_start_to_file_written" and np.allclose(np.diff([s["acquired_unix_s"] for s in r2["spectra"]]), 62.0)


def test_refuses_what_it_cannot_read_rather_than_guessing():
    with pytest.raises(ls6.LS6Unreadable, match="not a LabSpec 6 file"):
        ls6.read_spectra(b"just text\n1\t2\n")
    with pytest.raises(ls6.LS6Unreadable, match="no spectral axis"):
        ls6.read_spectra(b"LabSpec6" + b"\0" * 400)
    with pytest.raises(ls6.LS6Unreadable, match="in nm"):
        ls6.read_spectra(spectra_file(axis(), np.ones(400), x_unit=b"nm"))
    x = axis()
    with pytest.raises(ls6.LS6Unreadable, match="2-D maps"):
        ls6.read_spectra(spectra_file(x, np.ones((4, len(x))), positions=None))


def test_camera_image_decodes_to_rgb_with_its_field_of_view():
    raw, rgb = image_file(40, 30, um_half=20.0)
    r = ls6.read_image(raw)
    assert (r["width_px"], r["height_px"]) == (40, 30) and np.array_equal(r["rgb"], rgb)
    assert r["x_um"] == (20.0, -20.0) and r["um_per_px"] == pytest.approx(40 / 39)
    png = ls6.png_bytes(r["rgb"])
    assert png.startswith(b"\x89PNG")


# -- the lab PC's own files: LS6 against LabSpec's TXT export of the same acquisition ----------------------------

def _twins():
    out = []
    for f in glob.glob(os.path.join(REAL, "**", "*.l6m"), recursive=True):
        t = f[:-4] + ".txt"
        if os.path.exists(t):
            out.append((f, t))
    return out


@pytest.mark.skipif(not os.path.isdir(REAL), reason="the lab PC's LabSpec data is not on this machine")
def test_real_scans_match_labspecs_own_txt_export():
    twins = _twins()
    assert twins, "expected LS6 scans saved with a TXT export beside them"
    for f, t in twins:
        r = ls6.read_spectra(open(f, "rb").read(), os.path.getmtime(f))
        rows = [line.rstrip("\n").split("\t") for line in open(t, encoding="latin-1")]
        tx = np.array([float(v) for v in rows[0][1:] if v.strip()])
        body = [row for row in rows[1:] if row and row[0].strip()]
        assert np.allclose(r["x"], tx, atol=2e-3), f
        assert np.allclose([s["position"] for s in r["spectra"]], [float(row[0]) for row in body]), f
        assert np.allclose(np.array([s["y"] for s in r["spectra"]]), [[float(v) for v in row[1:len(tx) + 1]] for row in body], rtol=1e-4, atol=0.06), f
        assert r["position_unit"] == "um" and r["position_axis"] == "Z" and r["timing"]


@pytest.mark.skipif(not os.path.isdir(REAL), reason="the lab PC's LabSpec data is not on this machine")
def test_every_real_scan_has_its_unit_and_a_time_per_point_and_every_file_its_full_time():
    for f in glob.glob(os.path.join(REAL, "**", "*.l6[sm]"), recursive=True):
        try:
            r = ls6.read_spectra(open(f, "rb").read(), os.path.getmtime(f))
        except ls6.LS6Unreadable as e:
            assert "2-D maps" in str(e), f
            continue
        assert r["meta"]["full_time_s"], f
        if r["layout"] == "scan":
            assert r["position_unit"] == "um" and r["timing"] in ("labspec_start_to_file_written", "labspec_start_plus_full_time"), f


@pytest.mark.skipif(not os.path.isdir(REAL), reason="the lab PC's LabSpec data is not on this machine")
def test_real_gas_co2_doublet_and_camera_images():
    from mh100_app.raman_peaks import measure
    d = os.path.join(REAL, "05.08.2026_Capillary_370 psi_0.1mlmin")
    for f in sorted(glob.glob(os.path.join(d, "*.l6s")))[:3]:
        r = ls6.read_spectra(open(f, "rb").read())
        co2 = measure(r["x"], r["spectra"][0]["y"])["co2"]
        if co2["measured"] and co2["found"]:
            assert 1280 < co2["lower"]["position_cm1"] < 1290 and 1383 < co2["upper"]["position_cm1"] < 1393
    for f in sorted(glob.glob(os.path.join(d, "*.l6v")))[:2]:
        img = ls6.read_image(open(f, "rb").read())
        assert (img["width_px"], img["height_px"]) == (784, 688) and img["rgb"][..., 1].mean() > 0
