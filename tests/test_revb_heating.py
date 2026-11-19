"""Pure-physics heating screen tests; no heating hardware operation."""
import pytest

from mh100.calculations.revb_heating import HeatingAssumptions, heating_screen


def baseline():
    return HeatingAssumptions(
        initial_c=5., target_c=25., ambient_c=22.,
        cold_mass_g=15., heat_capacity_j_gk=.9,
        exposed_area_m2=.0006, ambient_h_w_m2k=8.,
        conduction_ua_w_k=.01, requested_ramp_s=120.,
    )


def test_energy_and_nonnegative_losses():
    result = heating_screen(baseline())
    assert result["energy_j"] == pytest.approx(270.)
    assert result["average_ramp_power_w"] == pytest.approx(2.25)
    assert result["minimum_nominal_heater_w"] > result["average_ramp_power_w"]
    assert result["status"].startswith("MODEL_ONLY")


@pytest.mark.parametrize("bad", [
    {"target_c": 5.}, {"cold_mass_g": 0.}, {"requested_ramp_s": 0.},
    {"conduction_ua_w_k": -1.}, {"target_c": float("nan")},
])
def test_invalid_assumptions_rejected(bad):
    params = {**vars(baseline()), **bad}
    with pytest.raises(ValueError):
        heating_screen(HeatingAssumptions(**params))
