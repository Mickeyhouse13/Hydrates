"""Step 8: the lab-data acceptance tools. Proven on synthetic stand-ins (known values), including cases that must FAIL, so a real-data PASS means something.
No real instrument file is used or implied."""
from __future__ import annotations

import base64
import io
import json
import math
import pathlib
import zipfile

import pytest

from mh100_app import lab_acceptance as la
from mh100_app import scale_calibration as sc

from .test_evidence_import import FIXTURE, spectrum
from .test_front_analysis import CAL, V_TRUE_UM_S, build
from .test_portal_api import finished_sim_run


# -- scale calibration -----------------------------------------------------------------------------------------

def test_scale_from_a_target_of_known_pitch_is_recovered_with_its_uncertainty_parts():
    pitch, um_px = 10.0, 0.25                                   # ticks every 10 µm at 0.25 µm/px = 40 px apart
    pts = [[100 + 40.0 * k, 50.0] for k in range(6)]
    r = sc.calibrate(pts, pitch, 0.05, "stage micrometer, x20, 2026-03-03")
    assert r["um_per_px"] == pytest.approx(um_px) and r["px_per_pitch"] == pytest.approx(40.0)
    assert r["sigma_from_marks_um_per_px"] == pytest.approx(0.0, abs=1e-12)                        # perfect marks: no scatter term
    assert r["um_per_px_sigma"] == pytest.approx(um_px * 0.05 / pitch)                              # only the target's own uncertainty
    assert r["usable_as_verified_scale"] and r["calibration_reference"].startswith("stage micrometer")


def test_marking_scatter_enters_the_uncertainty_and_a_tilted_target_gives_the_same_scale():
    jitter = [0.4, -0.3, 0.2, -0.4, 0.3, -0.2]
    c, s = math.cos(math.radians(20)), math.sin(math.radians(20))
    pts = [[100 + 40 * k * c + j * s, 50 + 40 * k * s - j * c] for k, j in enumerate(jitter)]       # jitter perpendicular to a 20-degree line
    flat = sc.calibrate([[100 + 40.0 * k + j, 50.0] for k, j in enumerate(jitter)], 10.0, 0.0)
    tilt = sc.calibrate(pts, 10.0, 0.0, "x")
    assert flat["um_per_px"] == pytest.approx(0.25, rel=0.01) and flat["sigma_from_marks_um_per_px"] > 0
    assert tilt["um_per_px"] == pytest.approx(0.25, rel=0.02)
    assert not sc.calibrate(pts, 10.0, 0.1)["usable_as_verified_scale"]                             # no reference: not usable as verified


def test_calibration_refuses_bad_marks():
    for bad in ([[0, 0], [1, 0]], [[0, 0], [0, 0], [0, 0]], [[0, 0], [40, 0], [20, 0]]):
        with pytest.raises(sc.CalibrationError):
            sc.calibrate(bad, 10.0, 0.0)
    with pytest.raises(sc.CalibrationError):
        sc.calibrate([[0, 0], [40, 0], [80, 0]], -1, 0)


# -- Raman -------------------------------------------------------------------------------------------------------

async def package_of(client, rid) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO((await client.get(f"/api/portal/runs/{rid}/package")).content))


def write_zip(tmp_path, z: zipfile.ZipFile, replace: dict[str, bytes] | None = None) -> pathlib.Path:
    out = tmp_path / "pkg.zip"
    with zipfile.ZipFile(out, "w") as w:
        for n in z.namelist():
            w.writestr(n, (replace or {}).get(n, z.read(n)))
    return out


@pytest.mark.asyncio
async def test_raman_acceptance_passes_on_a_faithful_package_and_fails_on_any_change(client, bus, tmp_path):
    rid, *_ = await finished_sim_run(client, bus)
    assert (await spectrum(client, rid)).status_code == 201
    z = await package_of(client, rid)
    pkg = write_zip(tmp_path, z)
    res = la.raman(FIXTURE, pkg)
    assert all(r["status"] == "PASS" for r in res), res
    assert "byte-for-byte" in res[1]["name"] and res[3]["max_dx"] == 0.0 and res[3]["max_dy"] == 0.0
    names = z.namelist()
    csv_name = next(n for n in names if n.startswith("evidence/raman/") and n.endswith(".csv") and ".processed." not in n)
    orig_name = next(n for n in names if n.endswith(".original.txt"))
    tampered_csv = write_zip(tmp_path, z, {csv_name: z.read(csv_name).replace(b"505.0", b"505.1", 1)})
    assert [r["name"] for r in la.raman(FIXTURE, tampered_csv) if r["status"] == "FAIL"] == ["saved wavenumber and intensity equal the source"]
    edited = tmp_path / "other.txt"
    edited.write_bytes(FIXTURE.read_bytes().replace(b"506.000", b"506.001"))
    assert any(r["status"] == "FAIL" and "byte-for-byte" in r["name"] for r in la.raman(edited, pkg))      # a different export is not the preserved original
    renamed = write_zip(tmp_path, z, {orig_name: z.read(orig_name) + b"\n"})
    assert any(r["status"] == "FAIL" and "byte-for-byte" in r["name"] for r in la.raman(FIXTURE, renamed))


# -- known speed ---------------------------------------------------------------------------------------------------

async def speed_package(client, bus, tmp_path):
    rid, *_ = await finished_sim_run(client, bus)
    frames, marks = await build(client, rid)
    a = await client.post(f"/api/portal/runs/{rid}/front-analyses", json={"request_id": "a", "mark_ids": marks, "shared_reference": True})
    assert a.status_code == 201, a.text
    z = await package_of(client, rid)
    reopened = (await client.get(f"/api/portal/runs/{rid}/front-analyses")).json()
    return rid, a.json()["analysis"]["id"], z, write_zip(tmp_path, z), reopened


@pytest.mark.asyncio
async def test_known_speed_acceptance_reports_difference_and_uncertainty_and_can_fail(client, bus, tmp_path):
    rid, aid, z, pkg, reopened = await speed_package(client, bus, tmp_path)
    frames_dir = tmp_path / "originals"
    frames_dir.mkdir()
    for n in z.namelist():
        if n.startswith("evidence/images/") and n.endswith(".png"):
            side = json.loads(z.read(n[:-4] + ".json"))
            (frames_dir / side["import"]["filename"]).write_bytes(z.read(n))
    ref = {"speed_um_s": V_TRUE_UM_S, "speed_sigma_um_s": 0.5, "method": "stage translated at a known rate"}
    res = la.speed(pkg, ref, frames_dir, expected_um_per_px=CAL["um_per_px"], reopened=reopened)
    assert all(r["status"] == "PASS" for r in res), res
    rate = next(r for r in res if r["name"].startswith("fitted rate"))
    assert rate["difference_um_s"] == pytest.approx(0.0, abs=1e-9) and rate["combined_sigma_um_s"] == pytest.approx(math.hypot(1.0, 0.5))
    assert "+0.000 µm/s" in rate["detail"] or "-0.000 µm/s" in rate["detail"]
    off = la.speed(pkg, {**ref, "speed_um_s": V_TRUE_UM_S * 1.2}, frames_dir)
    assert next(r for r in off if r["name"].startswith("fitted rate"))["status"] == "FAIL"                    # a 20 % disagreement is not accepted
    wrong_scale = la.speed(pkg, ref, expected_um_per_px=3.0)
    assert any(r["status"] == "FAIL" and "calibrated scale" in r["name"] for r in wrong_scale)
    # a frame that is not the file the operator provided
    (frames_dir / sorted(p.name for p in frames_dir.iterdir())[0]).write_bytes(b"not the original")
    assert any(r["status"] == "FAIL" and "original files" in r["name"] for r in la.speed(pkg, ref, frames_dir))
    # an analysis that reopens differently
    bad = json.loads(json.dumps(reopened))
    bad["analyses"][0]["result"]["physical"]["v_um_s"] += 1
    assert any(r["status"] == "FAIL" and "reopened" in r["name"] for r in la.speed(pkg, ref, reopened=bad))
    # a package whose frame bytes changed after import
    img = next(n for n in z.namelist() if n.startswith("evidence/images/") and n.endswith(".png"))
    swapped = write_zip(tmp_path, z, {img: z.read(img) + b"x"})
    assert any(r["status"] == "FAIL" and "original files" in r["name"] for r in la.speed(swapped, ref))


@pytest.mark.asyncio
async def test_cli_exit_codes_and_markdown_block(client, bus, tmp_path, capsys):
    rid, aid, z, pkg, _ = await speed_package(client, bus, tmp_path)
    ref = tmp_path / "ref.json"
    ref.write_text(json.dumps({"speed_um_s": V_TRUE_UM_S, "speed_sigma_um_s": 0.5, "method": "known"}))
    assert la.main(["speed", "--package", str(pkg), "--reference", str(ref), "--markdown"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("### Check 3") and "| fitted rate agrees with the independent reference | **PASS** |" in out
    ref.write_text(json.dumps({"speed_um_s": 80.0, "speed_sigma_um_s": 0.5}))
    assert la.main(["speed", "--package", str(pkg), "--reference", str(ref)]) == 1
    marks = tmp_path / "marks.json"
    marks.write_text(json.dumps({"points_px": [[100 + 40.0 * k, 50] for k in range(5)], "pitch_um": 10, "pitch_sigma_um": 0.05, "reference": "stage micrometer"}))
    assert la.main(["calibrate", "--marks", str(marks), "--expected-um-per-px", "0.25"]) == 0
    assert la.main(["calibrate", "--marks", str(marks), "--expected-um-per-px", "0.30"]) == 1
