import math

import numpy as np
import pytest

from mh100.imaging import requirements as rq, analysis as an, raman, sync, video_io
from mh100.imaging.metadata import Calibration, Quantity, Report, FrameMeta


# ---------- requirement calculators ----------
def test_rayleigh_resolution_matches_the_design_note():
    assert rq.rayleigh_um(550, 0.65) == pytest.approx(0.516, abs=0.001)


def test_frame_displacement_at_chens_fastest_rate():
    assert rq.frame_displacement_um(rq.V_FAST, 30) == pytest.approx(6.54, abs=0.01)
    assert rq.frame_displacement_um(rq.V_FAST, 100) == pytest.approx(1.96, abs=0.01)


def test_front_leaves_the_field_in_seconds():
    f50 = rq.object_field_mm(22, 50)
    assert f50 == pytest.approx(0.44)
    assert rq.time_to_leave_fov_s(f50 * 1e3, rq.V_FAST) == pytest.approx(2.24, abs=0.02)
    assert rq.time_to_leave_fov_s(rq.object_field_mm(22, 10) * 1e3, rq.V_FAST) == pytest.approx(11.2, abs=0.1)   # OFN 22 assumed for 10x
    assert rq.fields_to_tile(30, f50) == pytest.approx(68.2, abs=0.1)


def test_exposure_limit_and_sampling():
    assert rq.max_exposure_ms(1.0, rq.V_FAST) == pytest.approx(5.09, abs=0.02)
    assert rq.max_object_pixel_um(rq.rayleigh_um(550, 0.65)) == pytest.approx(0.258, abs=0.002)
    assert rq.required_magnification(12.8, 30.0) == pytest.approx(0.427, abs=0.001)


def test_velocity_uncertainty_formula_against_monte_carlo():
    rng = np.random.default_rng(3)
    n, fps, sx = 30, 30.0, 1.0
    t = np.arange(n) / fps
    v = [np.polyfit(t, 100 * t + rng.normal(0, sx, n), 1)[0] for _ in range(4000)]
    assert np.std(v) == pytest.approx(rq.velocity_uncertainty_um_s(sx, n, fps), rel=0.06)
    assert rq.frames_for_velocity_precision(sx, fps, 2.0) > 3


def test_data_rates():
    r = rq.data_rate_mb_s(1920, 1200, 8, 100)
    assert r == pytest.approx(230.4, abs=0.1)
    assert rq.storage_gb(r, 1) == pytest.approx(829.4, abs=0.5)           # why continuous 100 fps raw recording is not feasible
    assert rq.induction_storage_gb(24, 1.0, 1920, 1200, 8, 60, 100, 5) < 0.1 * rq.storage_gb(r, 1) * 24


def test_unknown_objectives_stay_unknown():
    assert rq.OBJECTIVES["5x"].na is None and rq.OBJECTIVES["5x"].wd_mm is None
    assert rq.OBJECTIVES["10x"].ofn_mm is None
    assert rq.OBJECTIVES["50x"].na == 0.65


# ---------- metadata / direct vs inferred ----------
def test_inferred_quantity_requires_basis_and_kinds_are_validated():
    with pytest.raises(ValueError):
        Quantity("hydrate_present", 1.0, None, "-", "inferred")
    with pytest.raises(ValueError):
        Quantity("x", 1.0, None, "-", "maybe")
    r = Report()
    r.add(Quantity("v", 10.0, 1.0, "um/s", "direct"))
    r.add(Quantity("hydrate_present", 1.0, None, "-", "inferred", "optical contrast only"))
    assert [q.name for q in r.direct()] == ["v"] and [q.name for q in r.inferred()] == ["hydrate_present"]
    assert '"direct"' in r.to_json() and '"inferred"' in r.to_json()


def test_calibration_uncertainty_propagation():
    c = Calibration(2.0, 0.02)
    assert c.to_um(100) == pytest.approx(200.0)
    assert c.sigma_um(100, 0.3) == pytest.approx(math.hypot(100 * 0.02, 0.3 * 2.0))


# ---------- analysis on synthetic video with known truth ----------
CAL = Calibration(2.0, 0.02, objective="synthetic")
ROI = an.ROI(5, 55, 5, 250)


@pytest.fixture(scope="module")
def video():
    return an.synthetic_front_video(n_frames=400, fps=30.0, v_px_s=12.0, t_start_s=3.0, noise=2.0, blur=1.5, seed=1)


def test_nucleation_detected_within_a_few_frames(video):
    frames, metas, truth = video
    k, thr, s = an.detect_nucleation(frames, ROI, baseline_n=20)
    assert k is not None and abs(k - 90) <= 3                  # 3.0 s x 30 fps


def test_no_false_detection_on_noise_only():
    for seed in range(5):
        frames, metas, _ = an.synthetic_front_video(n_frames=200, v_px_s=0.0, t_start_s=1e9, noise=2.0, seed=seed)
        assert an.detect_nucleation(frames, ROI)[0] is None


def test_front_position_accuracy_and_velocity(video):
    frames, metas, truth = video
    k = 95
    ts, xs, st = an.track_front(frames[k:], metas[k:], ROI, CAL)
    err_px = xs / CAL.um_per_px - truth[k:]
    assert np.sqrt(np.mean(err_px**2)) < 0.5                    # sub-pixel tracking
    fit = an.fit_velocity(ts, xs)
    assert fit["v_um_s"] == pytest.approx(24.0, abs=3 * fit["sigma_v_um_s"] + 0.05)
    assert fit["theil_sen_um_s"] == pytest.approx(24.0, abs=0.8)


def test_full_analysis_report_separates_direct_and_inferred(video):
    frames, metas, truth = video
    rep = an.analyze(frames, metas, ROI, CAL)
    names_d = {q.name for q in rep.direct()}
    assert {"optical_detection_time", "front_velocity", "projected_changed_area_final"} <= names_d
    v = next(q for q in rep.direct() if q.name == "front_velocity")
    assert v.value == pytest.approx(24.0, abs=max(3 * v.sigma, 0.5))
    inf = rep.inferred()
    assert len(inf) == 1 and "NOT confirmed" in inf[0].basis and inf[0].kind == "inferred"
    assert rep.hardware["camera"] is None and rep.hardware["relay"] is None            # unknowns stay unknown


def test_drift_correction_recovers_velocity():
    frames, metas, truth = an.synthetic_front_video(n_frames=400, v_px_s=12.0, t_start_s=3.0, noise=1.5, seed=2, drift_px_per_s=1.0)
    ref = an.ROI(5, 55, 255, 295)
    k = 95
    ts, xs_raw, _ = an.track_front(frames[k:], metas[k:], ROI, CAL)
    ts, xs_cor, _ = an.track_front(frames[k:], metas[k:], ROI, CAL, ref_roi=ref)
    v_raw = an.fit_velocity(ts, xs_raw)["v_um_s"]
    v_cor = an.fit_velocity(ts, xs_cor)["v_um_s"]
    assert abs(v_raw - 24.0) > 1.5                               # uncorrected drift biases the velocity by ~2 um/s
    assert abs(v_cor - 24.0) < 1.0


def test_estimate_shift_sign_and_subpixel():
    rng = np.random.default_rng(0)
    base = rng.normal(0, 1, (128, 128))
    from scipy import ndimage as ndi
    img = ndi.shift(ndi.gaussian_filter(base, 1.5, mode="wrap"), (0.0, 2.4), order=3, mode="wrap")
    dy, dx = an.estimate_shift(ndi.gaussian_filter(base, 1.5, mode="wrap"), img)
    assert dx == pytest.approx(2.4, abs=0.2) and abs(dy) < 0.2          # texture-limited sub-pixel accuracy ~0.1 px


def test_fit_velocity_exact_and_robust_to_outliers():
    t = np.arange(20) / 30.0
    x = 40.0 * t + 5
    assert an.fit_velocity(t, x)["v_um_s"] == pytest.approx(40.0)
    x2 = x.copy(); x2[7] += 80; x2[13] -= 60
    f = an.fit_velocity(t, x2)
    assert abs(f["theil_sen_um_s"] - 40.0) < abs(f["v_um_s"] - 40.0) + 1e-9 and abs(f["theil_sen_um_s"] - 40.0) < 1.5
    with pytest.raises(ValueError):
        an.fit_velocity([0, 1], [0, 1])


def test_morphology_disk_and_ellipse():
    yy, xx = np.mgrid[:80, :80]
    disk = (xx - 40) ** 2 + (yy - 40) ** 2 <= 15**2
    m = an.morphology(disk, Calibration(0.5, 0.0))
    assert m["area_um2"] == pytest.approx(math.pi * (15 * 0.5) ** 2, rel=0.05)
    assert m["solidity"] > 0.92 and m["aspect"] == pytest.approx(1.0, abs=0.1)
    ell = ((xx - 40) / 30.0) ** 2 + ((yy - 40) / 8.0) ** 2 <= 1
    assert an.morphology(ell, Calibration(1.0, 0.0))["aspect"] > 3
    assert an.morphology(np.zeros((5, 5), bool), Calibration(1.0, 0.0))["area_um2"] == 0.0


# ---------- Raman classification (inference) ----------
def test_raman_classification_cases():
    c = raman.classify(*raman.synthetic_spectrum(hydrate_amp=120, gas_amp=0, noise=1.0, seed=1))
    assert c.label == "hydrate" and c.kind == "inferred"
    assert raman.classify(*raman.synthetic_spectrum(hydrate_amp=0, gas_amp=300, noise=1.0, seed=2)).label == "gas only"
    assert raman.classify(*raman.synthetic_spectrum(hydrate_amp=120, gas_amp=300, noise=1.0, seed=3)).label == "hydrate + gas"
    assert raman.classify(*raman.synthetic_spectrum(hydrate_amp=0, gas_amp=0, noise=1.0, seed=4)).label == "inconclusive"


def test_raman_flags_coarse_resolution_and_documents_the_2904_discriminator():
    c = raman.classify(*raman.synthetic_spectrum(hydrate_amp=120, gas_amp=0, noise=1.0, seed=5), resolution_cm1=4.0)
    assert not c.resolution_ok and "2904" in c.evidence and "1 cm-1 apart" in c.evidence


# ---------- synchronization ----------
def test_frame_interval_stats_detect_drops():
    t = np.arange(100) / 30.0
    t = np.delete(t, [40, 41])
    s = sync.frame_interval_stats(t)
    assert s["fps"] == pytest.approx(30.0, rel=0.01) and s["dropped"] == 1 and s["max_gap_s"] == pytest.approx(3 / 30.0)


def test_offset_estimation_and_merge():
    t = np.arange(0, 60, 0.1)
    a = np.where(t > 20.0, 1.0, 0.0)
    b = np.where(t > 20.37, 1.0, 0.0)                                   # same event seen 0.37 s late
    off = sync.estimate_offset(t, a, b, max_lag_s=2.0)
    assert off == pytest.approx(-0.37, abs=0.12)                        # add -0.37 s to b to align with a
    s = sync.Stream("P", t, 50.0 + 0 * t, "bar", offset_s=0.0)
    frame_t = np.array([-1.0, 10.0, 30.0, 70.0])
    m = sync.merge_on_frames(frame_t, [s])
    assert np.isnan(m["P"][0]) and np.isnan(m["P"][3]) and m["P"][1] == pytest.approx(50.0)


def test_clock_drift_and_metadata_template():
    t_ref = np.linspace(0, 3600, 10)
    assert sync.clock_drift_ppm(t_ref, t_ref * (1 + 50e-6)) == pytest.approx(50.0, abs=0.5)
    assert sync.METADATA_TEMPLATE["hardware"]["camera"] is None             # unknown until identified


# ---------- optional OpenCV layer ----------
def test_ring_buffer():
    rb = video_io.RingBuffer(3)
    for i in range(5):
        rb.push(i, FrameMeta(i, i / 30))
    assert [m.index for _, m in rb.dump()] == [2, 3, 4]


@pytest.mark.skipif(not video_io.have_cv2(), reason="OpenCV not installed (install was blocked by the session guard)")
def test_read_video_roundtrip(tmp_path):
    import cv2
    f = tmp_path / "t.avi"
    w = cv2.VideoWriter(str(f), cv2.VideoWriter_fourcc(*"MJPG"), 30.0, (64, 32), False)
    for i in range(10):
        w.write(np.full((32, 64), i * 20, np.uint8))
    w.release()
    frames, metas = video_io.read_video(f)
    assert len(frames) == 10 and metas[1].t_s == pytest.approx(1 / 30, abs=0.02)
