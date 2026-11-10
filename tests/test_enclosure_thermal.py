import pytest
from mh100.calculations import enclosure_thermal as et
from mh100.cad.parameters import Params

P = Params()
A = et.EnclosureAssumptions()
T5, T_5 = 278.15, 268.15


def test_decisions_are_defaults():
    assert et.K_ARMAFLEX == 0.036
    assert P.insulation_thickness == 6.0 and P.insulation_outer == (100.0, 42.0)
    assert A.insulation_t is None            # follows the CAD parameter (6 mm)


def test_natural_and_forced_convection_are_separate_and_physical():
    hn = et.h_natural_vertical(0.0016, 12.0, 285.0)
    assert 5 < hn < 60                        # conduction-limited at a 1.6 mm edge
    assert et.h_forced_plate(0.0, 0.06, 285.0) == 0.0
    hf = et.h_forced_plate(1.7e-3, 0.06, 285.0)
    assert 0.1 < hf < 2.0 and hf < hn / 10    # 0.2 sL/min purge-driven h is far below natural h
    assert et.h_mixed(hn, 0.0) == pytest.approx(hn)
    assert et.h_mixed(hn, hf) >= max(hn, hf)


def test_purge_does_not_materially_change_stage_load_but_adds_sensible_load():
    sealed = et.cold_load(T5, 0.0, P, A)
    purged = et.cold_load(T5, 0.2, P, A)
    assert purged["Q_total_W"] == pytest.approx(sealed["Q_total_W"], rel=0.01)
    assert purged["h_forced"] > 0 and sealed["h_forced"] == 0
    assert 1e-3 < purged["Q_purge_into_node_W"] < 2e-2
    assert T5 < purged["T_gas_K"] < A.t_amb


def test_load_rises_as_rail_gets_colder():
    assert et.cold_load(T_5, 0.2, P, A)["Q_total_W"] > et.cold_load(T5, 0.2, P, A)["Q_total_W"]


def test_insulation_thickness_reduces_stack_leak_monotonically():
    q = [et.cold_load(T5, 0.2, P, et.EnclosureAssumptions(insulation_t=t))["Q_insulated_stack_W"] for t in (0.0, 1.5e-3, 6e-3, 20e-3)]
    assert q == sorted(q, reverse=True) and q[0] > 2 * q[2]


def test_thermally_isolated_frame_cuts_load():
    full = et.cold_load(T5, 0.2, P, A)["Q_total_W"]
    iso = et.cold_load(T5, 0.2, P, et.EnclosureAssumptions(frame_cold_fraction=0.25))["Q_total_W"]
    assert iso < 0.6 * full


def test_frame_top_gap_is_dominant_path():
    r = et.cold_load(T5, 0.2, P, A)
    assert r["Q_frame_top_W"] > r["Q_insulated_stack_W"] and r["Q_frame_top_W"] > r["Q_cover_W"]


def test_wall_conductivity_raises_gas_temperature_and_load():
    lo = et.cold_load(T5, 0.2, P, et.EnclosureAssumptions(k_wall=0.05))
    hi = et.cold_load(T5, 0.2, P, et.EnclosureAssumptions(k_wall=1.0))
    assert hi["T_gas_K"] >= lo["T_gas_K"] and hi["Q_total_W"] > lo["Q_total_W"]


def test_dew_point_physics():
    amb = et.dew_point(295.15, et.w_ambient(A)) - 273.15
    assert amb == pytest.approx(11.1, abs=0.3)                                  # 22 C, 50 % RH
    sealed = et.dew_point_enclosure(0.0, A)[1] - 273.15
    assert sealed == pytest.approx(amb, abs=0.2)                                # no purge: room dew point
    d = [et.dew_point_enclosure(q, A)[1] for q in (0.01, 0.05, 0.2)]
    assert d == sorted(d, reverse=True)                                         # more purge -> drier
    assert et.dew_point_enclosure(0.2, A)[1] - 273.15 < -30
    leaky = et.dew_point_enclosure(0.2, et.EnclosureAssumptions(leak_slpm=0.05))[1]
    assert leaky > et.dew_point_enclosure(0.2, et.EnclosureAssumptions(leak_slpm=0.002))[1]


def test_condensation_when_purge_off_and_rail_below_room_dew_point():
    td = et.dew_point_enclosure(0.0, A)[1]
    assert T_5 < td                                                              # -5 C rail is below the 11 C room dew point


def test_capillary_gain_is_smaller_than_the_old_assumed_h_estimate():
    q = et.capillary_gain_per_length(277.7, P, A)
    assert 0.01 < q < 0.146                                                      # earlier assumed h=10 gave 0.146 W/m


def test_purge_mass_flow():
    assert et.slpm_to_kgs(0.2) == pytest.approx(4.17e-6, rel=0.01)
