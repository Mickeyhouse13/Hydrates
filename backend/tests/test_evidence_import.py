"""Step 5: run-linked imaging and Raman evidence — import, validation, processing, observations, alignment, run package."""
from __future__ import annotations

import base64
import io
import json
import pathlib
import zipfile

import pytest
from PIL import Image

from mh100_app import evidence_import as ei

from .test_portal_api import finished_sim_run

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "labspec_sample_export.txt"


def b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def png_bytes(w=64, h=48, seed=0, fmt="PNG") -> bytes:
    buf = io.BytesIO()
    Image.new("L", (w, h), 30 + seed).save(buf, format=fmt)
    return buf.getvalue()


def files_in(storage, eid, sub):
    d = storage._exp_dir(eid) / sub
    return sorted(p.name for p in d.iterdir()) if d.is_dir() else []


async def frame(client, rid, **kw):
    body = {"request_id": kw.pop("request_id", "f-1"), "filename": "frame_A.png", "content_base64": b64(png_bytes()), **kw}
    return await client.post(f"/api/portal/runs/{rid}/evidence/frames", json=body)


async def spectrum(client, rid, raw: bytes | None = None, **kw):
    body = {"request_id": kw.pop("request_id", "s-1"), "filename": "sample.txt", "content_base64": b64(raw if raw is not None else FIXTURE.read_bytes()), **kw}
    return await client.post(f"/api/portal/runs/{rid}/evidence/raman", json=body)


def fixture_columns():
    xs, ys = [], []
    for line in FIXTURE.read_text().splitlines():
        if line.startswith("#") or line.startswith("Raman"):
            continue
        a, b = line.split("\t")
        xs.append(float(a))
        ys.append(float(b))
    return xs, ys


# -- frames --------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_frame_import_keeps_original_acquisition_and_import_time_apart(client, bus, storage):
    rid, eid, _, _ = await finished_sim_run(client, bus)
    raw = png_bytes()
    r = await client.post(f"/api/portal/runs/{rid}/evidence/frames", json={
        "request_id": "f-1", "filename": "C:\\scope\\frame A.png", "content_base64": b64(raw), "acquired_utc": "2026-03-03T10:00:00Z",
        "source_note": "Olympus bench scope"})
    assert r.status_code == 201, r.text
    ev = r.json()["evidence"]
    assert ev["origin"] == "import" and ev["run_id"] == rid and ev["experiment_id"] == eid
    assert ev["acquired_utc"].startswith("2026-03-03T10:00:00") and ev["acquisition_timestamp_source"] == "operator_entered"
    assert ev["imported_utc"] and ev["imported_utc"] != ev["acquired_utc"] and ev["captured_utc"] == ev["imported_utc"]
    assert ev["pixel_scale_calibrated"] is False and ev["calibration"] is None
    assert ev["time_basis"] == "unaligned" and ev["alignment"] is None and ev["chart_link"] is None
    assert ev["original_filename"] == "frame A.png" and ev["dimensions"]["width_px"] == 64
    assert ev["open_link"] == f"/experiments/{rid}?tab=evidence&item={ev['id'].replace('/', '%2F')}"
    stored = (storage._exp_dir(eid) / ev["original_file"]).read_bytes()
    assert stored == raw and ev["sha256"] == ei.sha256(raw)                      # original bytes, not re-encoded
    served = await client.get(f"/api/portal/runs/{rid}/evidence/file", params={"path": ev["id"]})
    assert served.status_code == 200 and served.content == raw


@pytest.mark.asyncio
async def test_frame_without_acquisition_time_is_not_filled_in(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    ev = (await frame(client, rid)).json()["evidence"]
    assert ev["acquired_utc"] is None and ev["acquisition_timestamp_source"] is None and ev["imported_utc"]


@pytest.mark.asyncio
async def test_frame_retry_does_not_duplicate_and_conflicting_reuse_is_rejected(client, bus, storage):
    rid, eid, *_ = await finished_sim_run(client, bus)
    first = await frame(client, rid)
    again = await frame(client, rid)
    assert first.status_code == 201 and again.status_code == 200 and again.json()["duplicate"] is True
    assert again.json()["evidence"]["id"] == first.json()["evidence"]["id"]
    assert len([n for n in files_in(storage, eid, "images") if n.endswith(".png")]) == 1
    other = await client.post(f"/api/portal/runs/{rid}/evidence/frames", json={"request_id": "f-1", "filename": "x.png", "content_base64": b64(png_bytes(seed=9))})
    assert other.status_code == 409 and other.json()["code"] == "request_id_conflict"
    assert len([n for n in files_in(storage, eid, "images") if n.endswith(".png")]) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("raw,code,status", [
    (b"GIF89a" + b"\x00" * 40, "invalid_image", 422),
    (b"not an image at all", "invalid_image", 422),
])
async def test_frame_rejections_leave_nothing(client, bus, storage, raw, code, status):
    rid, eid, *_ = await finished_sim_run(client, bus)
    r = await client.post(f"/api/portal/runs/{rid}/evidence/frames", json={"request_id": "bad", "filename": "x.png", "content_base64": b64(raw)})
    assert r.status_code == status and r.json()["code"] == code
    assert files_in(storage, eid, "images") == []
    assert (await client.get(f"/api/portal/runs/{rid}/evidence")).json()["evidence"] == []


@pytest.mark.asyncio
async def test_frame_unsupported_format_size_and_encoding(client, bus, storage, monkeypatch):
    rid, eid, *_ = await finished_sim_run(client, bus)
    buf = io.BytesIO()
    Image.new("L", (8, 8)).save(buf, format="GIF")
    r = await client.post(f"/api/portal/runs/{rid}/evidence/frames", json={"filename": "x.gif", "content_base64": b64(buf.getvalue())})
    assert r.status_code == 422 and r.json()["code"] == "unsupported_image_format" and "PNG and JPEG" in r.json()["error"]
    monkeypatch.setattr(ei, "MAX_IMAGE_BYTES", 100)
    big = await client.post(f"/api/portal/runs/{rid}/evidence/frames", json={"filename": "x.png", "content_base64": b64(png_bytes(200, 200))})
    assert big.status_code == 413 and big.json()["code"] == "file_too_large"
    bad = await client.post(f"/api/portal/runs/{rid}/evidence/frames", json={"filename": "x.png", "content_base64": "%%%"})
    assert bad.status_code == 422 and bad.json()["code"] in ("invalid_encoding", "file_too_large")
    assert files_in(storage, eid, "images") == []


@pytest.mark.asyncio
async def test_frame_jpeg_is_accepted(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    r = await client.post(f"/api/portal/runs/{rid}/evidence/frames", json={"request_id": "j", "filename": "f.jpg", "content_base64": b64(png_bytes(fmt="JPEG"))})
    assert r.status_code == 201 and r.json()["evidence"]["file"].endswith(".jpg") and r.json()["evidence"]["media"] == "image/jpeg"


@pytest.mark.asyncio
async def test_calibration_is_verified_only_with_scale_uncertainty_and_reference(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    partial = await frame(client, rid, request_id="c1", calibration={"um_per_px": 1.2})
    assert partial.status_code == 422 and partial.json()["code"] == "incomplete_calibration"
    ok = await frame(client, rid, request_id="c2", calibration={"um_per_px": 1.2, "um_per_px_sigma": 0.05, "reference": "stage micrometer 2026-02-01"})
    ev = ok.json()["evidence"]
    assert ev["pixel_scale_calibrated"] is True and ev["calibration"]["reference"] == "stage micrometer 2026-02-01"


@pytest.mark.asyncio
async def test_evidence_must_belong_to_the_requested_run(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    r = await frame(client, rid, run_id="run-someone-else")
    assert r.status_code == 422 and r.json()["code"] == "run_mismatch"
    assert (await frame(client, "nope")).status_code == 404


# -- observations --------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_frame_marks_keep_pixel_coordinates_and_validate_against_the_frame(client, bus):
    rid, eid, *_ = await finished_sim_run(client, bus)
    item = (await frame(client, rid)).json()["evidence"]["id"]
    on = await client.post(f"/api/portal/runs/{rid}/observations", json={"request_id": "o1", "evidence_id": item, "kind": "candidate_onset", "x_px": 12.345, "y_px": 20})
    fr = await client.post(f"/api/portal/runs/{rid}/observations", json={"request_id": "o2", "evidence_id": item, "kind": "front_position", "x_px": 40, "y_px": 10, "note": "front edge"})
    assert on.status_code == 201 and fr.status_code == 201
    d = on.json()["observation"]
    assert d["data"] == {"x_px": 12.35, "y_px": 20.0, "image_width_px": 64, "image_height_px": 48} and d["status"] == "operator_marked"
    assert on.json()["chart_link"] is None
    dup = await client.post(f"/api/portal/runs/{rid}/observations", json={"request_id": "o1", "evidence_id": item, "kind": "candidate_onset", "x_px": 12.345, "y_px": 20})
    assert dup.status_code == 200 and dup.json()["duplicate"] is True
    assert len((await client.get(f"/api/portal/runs/{rid}/observations")).json()["observations"]) == 2
    out = await client.post(f"/api/portal/runs/{rid}/observations", json={"evidence_id": item, "kind": "front_position", "x_px": 640, "y_px": 10})
    assert out.status_code == 422 and out.json()["code"] == "outside_frame"
    nan = await client.post(f"/api/portal/runs/{rid}/observations", json={"evidence_id": item, "kind": "front_position", "x_px": "NaN", "y_px": 10})
    assert nan.status_code == 422
    ev = (await client.get(f"/api/portal/runs/{rid}/evidence")).json()["evidence"][0]
    assert [o["kind"] for o in ev["observations"]] == ["candidate_onset", "front_position"]


@pytest.mark.asyncio
async def test_observation_cannot_point_at_another_runs_evidence(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    item = (await frame(client, rid)).json()["evidence"]["id"]
    r = await client.post(f"/api/portal/runs/{rid}/observations", json={"evidence_id": "images/not_here.png", "kind": "candidate_onset", "x_px": 1, "y_px": 1})
    assert r.status_code == 404 and r.json()["code"] == "evidence_not_found"
    wrong = await client.post(f"/api/portal/runs/{rid}/observations", json={"evidence_id": item, "kind": "peak", "position_cm1": 2904})
    assert wrong.status_code == 404


# -- LabSpec text --------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_labspec_preview_matches_fixture_and_saves_nothing(client, bus, storage):
    rid, eid, *_ = await finished_sim_run(client, bus)
    r = await client.post(f"/api/portal/runs/{rid}/evidence/raman/preview", json={"filename": "s.txt", "content_base64": b64(FIXTURE.read_bytes())})
    assert r.status_code == 200
    p = r.json()["preview"]
    xs, ys = fixture_columns()
    assert p["x"] == xs and p["y"] == ys and p["n_points"] == 201 and p["delimiter"] == "tab" and p["x_unit"] == "cm-1" and p["units_stated"]
    assert p["header"]["Laser (nm)"] == "532" and p["header"]["Accumulations"] == "3" and p["y_unit"] == "counts"
    assert files_in(storage, eid, "raman") == []


@pytest.mark.asyncio
async def test_labspec_import_keeps_original_raw_and_metadata(client, bus, storage):
    rid, eid, *_ = await finished_sim_run(client, bus)
    r = await spectrum(client, rid, acquired_utc="2026-03-03T10:42:17+00:00", sample_location="capillary 2, 3 mm from inlet")
    assert r.status_code == 201, r.text
    ev = r.json()["evidence"]
    assert ev["source"] == "labspec_text_export" and ev["origin"] == "import"
    assert ev["sample_location"] == "capillary 2, 3 mm from inlet" and ev["instrument_metadata"]["Spectrometer"] == "LabRAM HR Evolution"
    assert ev["header_acquired_text"] == "Tue Mar 03 10:42:17 2026"            # reported as written; NOT turned into an acquisition time
    assert ev["acquisition_timestamp_source"] == "operator_entered" and ev["acquired_utc"].startswith("2026-03-03T10:42:17")
    assert (storage._exp_dir(eid) / ev["original_file"]).read_bytes() == FIXTURE.read_bytes()
    served = await client.get(f"/api/portal/runs/{rid}/evidence/file", params={"path": ev["id"]})
    rows = [l.split(",") for l in served.text.splitlines()[1:]]
    xs, ys = fixture_columns()
    assert served.text.splitlines()[0] == "wavenumber_cm1,intensity" and [float(a) for a, _ in rows] == xs and [float(b) for _, b in rows] == ys
    names = files_in(storage, eid, "raman")
    assert len([n for n in names if n.endswith(".csv")]) == 1 and any(n.endswith(".original.txt") for n in names)


@pytest.mark.asyncio
async def test_labspec_without_acquisition_or_location_does_not_invent_them(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    ev = (await spectrum(client, rid)).json()["evidence"]
    assert ev["acquired_utc"] is None and ev["sample_location"] is None


@pytest.mark.asyncio
async def test_labspec_retry_is_idempotent(client, bus, storage):
    rid, eid, *_ = await finished_sim_run(client, bus)
    a, b = await spectrum(client, rid), await spectrum(client, rid)
    assert a.status_code == 201 and b.status_code == 200 and b.json()["duplicate"] is True
    assert len([n for n in files_in(storage, eid, "raman") if n.endswith(".csv")]) == 1


GOOD = "\n".join(f"{2850 + i}\t{100 + i}" for i in range(10))


@pytest.mark.asyncio
@pytest.mark.parametrize("text,code", [
    ("Raman shift (cm-1)\tIntensity\n" + GOOD.replace("2853\t103", "2853\tnan"), "nonfinite_value"),
    ("Raman shift (cm-1)\tIntensity\n" + GOOD.replace("2853\t103", "2853\tinf"), "nonfinite_value"),
    ("Raman shift (cm-1)\tIntensity\n" + GOOD.replace("2853\t103", "2853\t103\t9"), "wrong_column_count"),
    ("Raman shift (cm-1)\tIntensity\n" + GOOD.replace("2853\t103", "2853\tabc"), "non_numeric_value"),
    ("Raman shift (cm-1)\tIntensity\n" + GOOD.replace("2853\t103", "2849\t103"), "non_monotonic_axis"),
    ("Wavelength (nm)\tIntensity\n" + GOOD, "unsupported_unit"),
    ("Time\tCounts\n" + GOOD, "unsupported_header"),
    ("Raman shift (cm-1)\tIntensity\n2850\t1\n2851\t2\n2852\t3", "too_few_points"),
    ("", "empty_file"),
    ("Raman shift (cm-1);Intensity\n" + "\n".join(f"{2850 + i};1,5" for i in range(10)), "decimal_comma"),
])
async def test_malformed_labspec_is_rejected_with_a_clear_error_and_no_record(client, bus, storage, text, code):
    rid, eid, *_ = await finished_sim_run(client, bus)
    raw = text.encode()
    if not raw:
        r = await client.post(f"/api/portal/runs/{rid}/evidence/raman", json={"filename": "e.txt", "content_base64": ""})
        assert r.status_code == 422 and r.json()["code"] == "missing_file"
    else:
        r = await spectrum(client, rid, raw)
        assert r.status_code == 422 and r.json()["code"] == code, r.text
        assert r.json()["error"]
    assert files_in(storage, eid, "raman") == []
    assert (await client.get(f"/api/portal/runs/{rid}/evidence")).json()["evidence"] == []


@pytest.mark.asyncio
async def test_labspec_failed_import_leaves_existing_evidence_intact(client, bus, storage):
    rid, eid, *_ = await finished_sim_run(client, bus)
    assert (await spectrum(client, rid)).status_code == 201
    before = files_in(storage, eid, "raman")
    bad = await spectrum(client, rid, b"Raman shift (cm-1)\tIntensity\n1\t2\n3\tx\n", request_id="s-2")
    assert bad.status_code == 422
    assert files_in(storage, eid, "raman") == before
    assert len((await client.get(f"/api/portal/runs/{rid}/evidence")).json()["evidence"]) == 1


@pytest.mark.asyncio
async def test_headerless_two_column_file_needs_unit_confirmation(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    raw = GOOD.replace("\t", ",").encode()
    pv = (await client.post(f"/api/portal/runs/{rid}/evidence/raman/preview", json={"content_base64": b64(raw)})).json()["preview"]
    assert pv["delimiter"] == "comma" and pv["units_stated"] is False and pv["x_unit"] is None and pv["warnings"]
    refused = await spectrum(client, rid, raw)
    assert refused.status_code == 422 and refused.json()["code"] == "units_not_stated"
    ok = await spectrum(client, rid, raw, assume_cm1=True)
    assert ok.status_code == 201 and ok.json()["evidence"]["spectrum"]["units_assumed"] is True


@pytest.mark.asyncio
async def test_accepted_formats_are_published(client):
    f = (await client.get("/api/portal/evidence/formats")).json()
    assert f["raman"]["delimiters"] == ["tab", "semicolon", "comma", "space(s)"] and "cm-1" in f["raman"]["x_units"] and f["image"]["formats"] == ["PNG", "JPEG"]


# -- processing + peaks --------------------------------------------------------------------------------

PROC = {"baseline": {"method": "polynomial", "order": 2, "iterations": 40}, "peaks": {"prominence_fraction": 0.1, "min_separation_cm1": 4}}


@pytest.mark.asyncio
async def test_processing_preview_then_save_keeps_raw_and_records_method_and_parameters(client, bus, storage):
    rid, eid, *_ = await finished_sim_run(client, bus)
    ev = (await spectrum(client, rid)).json()["evidence"]
    raw_before = (storage._exp_dir(eid) / ev["file"]).read_bytes()
    pv = await client.post(f"/api/portal/runs/{rid}/evidence/raman/process", json={"evidence_id": ev["id"], "processing": PROC})
    assert pv.status_code == 200 and pv.json()["saved"] is False
    assert not [n for n in files_in(storage, eid, "raman") if ".processed." in n]
    peaks = sorted(round(p["position_cm1"]) for p in pv.json()["suggested_peaks"])
    assert 2904 in peaks and 2915 in peaks
    saved = await client.post(f"/api/portal/runs/{rid}/evidence/raman/process", json={"evidence_id": ev["id"], "processing": PROC, "save": True, "request_id": "p1"})
    assert saved.status_code == 201 and saved.json()["saved"] is True
    assert (storage._exp_dir(eid) / ev["file"]).read_bytes() == raw_before          # raw spectrum untouched
    proc = saved.json()["evidence"]["processing"]
    assert len(proc) == 1 and proc[0]["method"] == "polynomial_baseline_subtraction" and proc[0]["input_sha256"] == ei.sha256(raw_before)
    meta = json.loads((storage._exp_dir(eid) / proc[0]["file"].replace(".csv", ".json")).read_text())
    assert meta["parameters"]["baseline"] == {"method": "polynomial", "order": 2, "iterations": 40} and meta["software"]["numpy"]
    again = await client.post(f"/api/portal/runs/{rid}/evidence/raman/process", json={"evidence_id": ev["id"], "processing": PROC, "save": True, "request_id": "p1"})
    assert again.status_code == 200 and again.json()["duplicate"] is True
    assert len(again.json()["evidence"]["processing"]) == 1
    other = await client.post(f"/api/portal/runs/{rid}/evidence/raman/process", json={"evidence_id": ev["id"], "processing": {"baseline": {"method": "none"}}, "save": True, "request_id": "p1"})
    assert other.status_code == 409
    listed = (await client.get(f"/api/portal/runs/{rid}/evidence")).json()["evidence"]
    assert len(listed) == 1                                                          # the processed file is not a second spectrum


@pytest.mark.asyncio
async def test_invalid_processing_parameters_are_rejected(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    ev = (await spectrum(client, rid)).json()["evidence"]
    r = await client.post(f"/api/portal/runs/{rid}/evidence/raman/process", json={"evidence_id": ev["id"], "processing": {"baseline": {"method": "polynomial", "order": 99}}})
    assert r.status_code == 422 and r.json()["code"] == "invalid_processing"
    nf = await client.post(f"/api/portal/runs/{rid}/evidence/raman/process", json={"evidence_id": "raman/none.csv", "processing": PROC})
    assert nf.status_code == 404


@pytest.mark.asyncio
async def test_peak_markers_distinguish_manual_suggested_and_confirmed(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    ev = (await spectrum(client, rid)).json()["evidence"]
    man = (await client.post(f"/api/portal/runs/{rid}/observations", json={"request_id": "m", "evidence_id": ev["id"], "kind": "peak", "position_cm1": 2904.2, "intensity": 2300, "view": "raw"})).json()["observation"]
    sug = (await client.post(f"/api/portal/runs/{rid}/observations", json={"request_id": "g", "evidence_id": ev["id"], "kind": "peak", "position_cm1": 2915, "origin": "algorithm_suggestion", "view": "processed"})).json()["observation"]
    assert man["status"] == "manual" and sug["status"] == "suggested" and sug["data"]["origin"] == "algorithm_suggestion"
    need = await client.post(f"/api/portal/runs/{rid}/observations/{man['id']}/review", json={"status": "confirmed"})
    assert need.status_code == 422 and need.json()["code"] == "assignment_required"
    conf = (await client.post(f"/api/portal/runs/{rid}/observations/{man['id']}/review", json={"status": "confirmed", "assignment": "sI large-cavity C-H stretch"})).json()["observation"]
    assert conf["status"] == "confirmed" and conf["assignment"] == "sI large-cavity C-H stretch" and conf["reviewed_utc"]
    listed = (await client.get(f"/api/portal/runs/{rid}/evidence")).json()["evidence"][0]["observations"]
    assert {o["id"]: o["status"] for o in listed} == {man["id"]: "confirmed", sug["id"]: "suggested"}
    assert (await client.post(f"/api/portal/runs/{rid}/observations/9999/review", json={"status": "rejected"})).status_code == 404


# -- alignment ------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_only_explicitly_aligned_evidence_links_to_the_chart_and_both_stay_in_the_run(client, bus):
    rid, eid, *_ = await finished_sim_run(client, bus)
    aligned = await frame(client, rid, request_id="a", acquired_utc="2026-03-03T10:00:00Z", alignment={"offset_s": 0.3})
    assert aligned.status_code == 201, aligned.text
    plain = await frame(client, rid, request_id="u")
    a, u = aligned.json()["evidence"], plain.json()["evidence"]
    assert a["time_basis"] == "elapsed" and a["alignment"]["offset_s"] == 0.3 and a["alignment"]["original_timestamp_utc"].startswith("2026-03-03T10:00:00")
    assert a["alignment"]["x"] == 0.3 and a["alignment"]["set_utc"]
    assert a["chart_link"].startswith("/thermal?") and f"run={rid}" in a["chart_link"] and "basis=elapsed" in a["chart_link"] and "evidence=" in a["chart_link"]
    assert u["chart_link"] is None and u["alignment"] is None and u["time_basis"] == "unaligned"
    obs = await client.post(f"/api/portal/runs/{rid}/observations", json={"evidence_id": a["id"], "kind": "candidate_onset", "x_px": 5, "y_px": 5})
    assert obs.json()["chart_link"] == a["chart_link"]
    tl = (await client.get(f"/api/portal/runs/{rid}/timeline")).json()["timeline"]
    linked = {i["detail"]["file"]: i["detail"]["chart_link"] for i in tl if i["kind"] == "evidence_imported"}
    assert linked[a["file"]] and linked[u["file"]] is None
    assert [i for i in tl if i["kind"] == "evidence_observation"][0]["detail"]["open_link"]
    detail = (await client.get(f"/api/portal/runs/{eid}")).json()["record"]
    assert detail["evidence_counts"]["images"] == 2 and detail["run_id"] == rid                  # same run, reached from the experiment id


@pytest.mark.asyncio
async def test_alignment_outside_the_recorded_data_is_refused(client, bus, storage):
    rid, eid, *_ = await finished_sim_run(client, bus)
    r = await frame(client, rid, alignment={"offset_s": 99999})
    assert r.status_code == 422 and r.json()["code"] == "alignment_outside_data"
    assert files_in(storage, eid, "images") == []


@pytest.mark.asyncio
async def test_naive_timestamps_are_refused_not_assumed(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    r = await frame(client, rid, acquired_utc="2026-03-03T10:00:00")
    assert r.status_code == 422 and r.json()["code"] == "timestamp_without_zone"


# -- package -------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_package_carries_original_evidence_observations_and_provenance(client, bus, storage):
    rid, eid, *_ = await finished_sim_run(client, bus)
    img = (await frame(client, rid, acquired_utc="2026-03-03T10:00:00Z", alignment={"offset_s": 0.2})).json()["evidence"]
    sp = (await spectrum(client, rid)).json()["evidence"]
    await client.post(f"/api/portal/runs/{rid}/observations", json={"request_id": "o", "evidence_id": img["id"], "kind": "front_position", "x_px": 9, "y_px": 9})
    await client.post(f"/api/portal/runs/{rid}/evidence/raman/process", json={"evidence_id": sp["id"], "processing": PROC, "save": True, "request_id": "pp"})
    r = await client.get(f"/api/portal/runs/{rid}/package")
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = set(z.namelist())
    ev = lambda f: "evidence/" + f
    assert {ev(img["file"]), ev(img["file"].replace(".png", ".json")), ev(sp["file"]), ev(sp["original_file"]), ev(sp["file"].replace(".csv", ".json"))} <= names
    assert any(".processed." in n and n.endswith(".csv") and n.startswith("evidence/raman/") for n in names) and "run/evidence_observations.json" in names
    assert z.read(ev(sp["original_file"])) == FIXTURE.read_bytes()
    man = json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json"))
    entry = next(e for e in man["included_artifacts"] if e.get("evidence_id") == img["id"])
    assert entry["alignment"]["offset_s"] == 0.2 and entry["imported_utc"] and entry["sha256"] == img["sha256"] and entry["observations"]
    assert man["evidence_observations"][0]["kind"] == "front_position" and man["hardware_commands_issued"] is False
    obs = json.loads(z.read("run/evidence_observations.json"))
    assert obs[0]["data"]["x_px"] == 9.0 and obs[0]["run_id"] == rid


@pytest.mark.asyncio
async def test_legacy_captured_evidence_stays_readable(client, bus, storage):
    from .test_portal_api import add_evidence
    rid, eid, *_ = await finished_sim_run(client, bus)
    add_evidence(storage, eid)
    ev = (await client.get(f"/api/portal/runs/{rid}/evidence")).json()["evidence"]
    assert {e["kind"] for e in ev} == {"image", "raman"} and all(e["origin"] == "capture" and e["alignment"] is None and e["observations"] == [] for e in ev)
    assert all(e["chart_link"] is None for e in ev)


@pytest.mark.asyncio
async def test_import_and_review_work_with_the_instrument_disconnected(client, bus):
    rid, *_ = await finished_sim_run(client, bus)
    bus.camera = None
    bus.raman = None
    assert (await frame(client, rid)).status_code == 201
    assert (await spectrum(client, rid)).status_code == 201
    assert len((await client.get(f"/api/portal/runs/{rid}/evidence")).json()["evidence"]) == 2
