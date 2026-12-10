"""Reference purge logic: psychrometrics against published values, and the shared test vectors.

Runs anywhere (no Windows, no hardware): python -m pytest firmware/stage_purge/test -q
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2] / "Controller"))
import make_vectors  # noqa: E402
import purge_logic as pl  # noqa: E402


@pytest.mark.parametrize("t_air, rh, dew", [
    (20.0, 50.0, 9.26),    # Sonntag/WMO Magnus: 20 degC 50 % -> 9.3 degC
    (25.0, 60.0, 16.69),
    (0.0, 100.0, 0.0),     # saturated at 0 degC
    (10.0, 10.0, -20.31),    # by hand: e = 0.1 x 12.261 hPa
])
def test_dew_point_matches_magnus(t_air, rh, dew):
    assert pl.dew_point(t_air, rh) == pytest.approx(dew, abs=0.02)


def test_saturation_vapour_pressure_matches_tables():
    assert pl.saturation_hpa(20.0) == pytest.approx(23.37, abs=0.05)          # over water, 23.39 in WMO tables
    assert pl.saturation_hpa(-10.0, over_ice=True) == pytest.approx(2.60, abs=0.02)  # over ice, 2.60 hPa
    assert pl.saturation_hpa(-10.0) == pytest.approx(2.86, abs=0.02)          # supercooled water, 2.86 hPa


def test_frost_point_is_above_dew_point_below_zero_and_used_for_cold_surfaces():
    dew, frost = pl.dew_point(-5.0, 80.0), pl.frost_point(-5.0, 80.0)
    assert frost > dew  # ice forms before liquid would
    assert frost == pytest.approx(-7.0, abs=0.1)
    assert pl.surface_margin(-10.0, dew, frost) == pytest.approx(-10.0 - frost)   # ice basis below 0 degC
    assert pl.surface_margin(5.0, 2.0, 1.0) == pytest.approx(3.0)                 # water basis above


def test_frost_point_at_saturation_over_ice():
    e = pl.saturation_hpa(-15.0, over_ice=True)
    assert pl.condensation_point(e, over_ice=True) == pytest.approx(-15.0, abs=1e-6)


def test_config_limits():
    assert pl.check_config("t_prepurge_s", 59.6) == 60
    with pytest.raises(ValueError):
        pl.check_config("margin_warn_k", 0.1)
    with pytest.raises(ValueError):
        pl.check_config("margin_warn_k", math.nan)
    with pytest.raises(ValueError):
        pl.check_config("unknown", 1.0)


def test_vectors_file_is_current():
    result = subprocess.run([sys.executable, str(HERE / "make_vectors.py"), "--check"], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


def test_reference_logic_replays_the_vectors():
    data = json.loads((HERE / "test_vectors.json").read_text(encoding="utf-8"))
    for vec in data["vectors"]:
        replay = make_vectors.run({"name": vec["name"], "commissioned": vec["commissioned"], "config": vec["config"],
                                   "steps": [(s["t_ms"], s["cmd"], s["in"]) for s in vec["steps"]]})
        assert replay["steps"] == vec["steps"], vec["name"]


def _vector(name):
    data = json.loads((HERE / "test_vectors.json").read_text(encoding="utf-8"))
    return {s["t_ms"] // 1000: s for s in next(v for v in data["vectors"] if v["name"] == name)["steps"]}


def test_restart_closes_valve_and_auto_needs_commissioning_and_acknowledgement():
    steps = _vector("auto_refused_until_commissioned_and_acknowledged")
    assert steps[0]["expect"]["valve"] == 0 and steps[0]["expect"]["faults"] & 1
    assert steps[0]["cmd_ok"] is False                    # not commissioned
    assert steps[2]["cmd_ok"] is False                    # commissioned, restart not acknowledged
    assert steps[4]["cmd_ok"] is True and steps[4]["expect"]["phase"] == "PREPURGE"


def test_auto_prepurges_holds_through_cold_and_ends_after_surfaces_clear_room_dew_point():
    steps = _vector("auto_cycle_with_room_dew_point")
    assert [steps[t]["expect"]["phase"] for t in (2, 7, 9, 12, 14, 17)] == \
        ["PREPURGE", "READY", "COLD", "COLD", "CLEARING", "DONE"]
    assert all(steps[t]["expect"]["valve"] == 1 for t in range(1, 17))
    assert steps[17]["expect"]["valve"] == 0


def test_end_of_warmup_purge_has_hysteresis():
    steps = _vector("warmup_end_has_hysteresis")
    assert steps[15]["expect"]["phase"] == "DONE" and steps[15]["expect"]["valve"] == 0
    # 11.3 C is below the 11.55 C that ended the purge but inside the 0.5 K band: the valve stays closed
    assert all(steps[t]["expect"]["valve"] == 0 and steps[t]["expect"]["phase"] == "DONE" for t in (16, 17, 18))
    assert steps[19]["expect"]["valve"] == 1 and steps[19]["expect"]["phase"] == "COLD"


def test_without_room_dew_point_the_operator_ends_the_warmup_purge():
    steps = _vector("auto_without_room_needs_operator_end")
    assert steps[10]["cmd_ok"] is False                   # still cold: refused
    assert steps[13]["expect"]["valve"] == 1 and steps[13]["expect"]["end_warmup_needed"] == 1
    assert steps[14]["cmd_ok"] is True and steps[14]["expect"]["valve"] == 0


def test_probe_failure_reopens_auto_purge_and_suppresses_dry():
    steps = _vector("probe_failure_holds_auto_purge_and_hides_dry")
    assert steps[17]["expect"]["valve"] == 0 and steps[17]["expect"]["dry"] == 1
    assert steps[18]["expect"]["valve"] == 1 and steps[18]["expect"]["dry"] == 0
    assert steps[18]["expect"]["margin"] is None


def test_commanded_flow_without_airflow_is_a_fault_and_so_is_flow_with_valve_closed():
    steps = _vector("no_flow_and_flow_when_closed")
    no_flow, when_closed = 1 << pl.FAULTS.index("NO_FLOW"), 1 << pl.FAULTS.index("FLOW_WHEN_CLOSED")
    assert steps[3]["expect"]["faults"] == 0 and steps[4]["expect"]["faults"] == no_flow
    assert steps[4]["expect"]["dry"] == 0
    assert steps[7]["expect"]["faults"] == 0 and steps[7]["expect"]["flow_confirmed"] == 1
    assert steps[12]["expect"]["faults"] == when_closed


def test_smallest_margin_names_its_probe_and_a_dead_extra_probe_is_a_fault():
    steps = _vector("frost_basis_and_extra_probe")
    assert steps[2]["expect"]["margin_probe"] == 2
    assert steps[4]["expect"]["faults"] == 1 << pl.FAULTS.index("SURFACE_PROBE") and steps[4]["expect"]["dry"] == 0


def test_dry_indication_has_hysteresis():
    steps = _vector("dry_hysteresis")
    assert [steps[t]["expect"]["dry"] for t in (1, 2, 4, 6, 8)] == [0, 1, 1, 0, 0]


def test_lost_host_does_not_change_the_mode():
    steps = _vector("host_lost_keeps_mode")
    assert steps[5]["expect"]["host_lost"] == 1 and steps[5]["expect"]["valve"] == 1
    assert steps[8]["expect"]["host_lost"] == 0
