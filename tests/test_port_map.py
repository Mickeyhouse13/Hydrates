"""Tests for the interface-control port map and TEC electrical-topology generator
(src/mh100/validation/port_map.py). These guard the two things that must stay true:
the document matches the real CAD geometry, and the power/sensor EMI separation holds."""
import pathlib

import pytest

from mh100.cad.parameters import Params
from mh100.validation import port_map as pm

ROOT = pathlib.Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def parts():
    pytest.importorskip("cadquery")
    return pm._centroids(Params.for_objective("10x"))


def test_every_port_exit_direction_matches_the_cad_centroid(parts):
    # the whole point of generating the map from geometry: it cannot silently drift
    assert pm.verify(parts) == []


def test_power_and_sensor_leave_on_opposite_walls(parts):
    power_y, sensor_y, sep, ok = pm.emi_separation(parts)
    assert ok, (power_y, sensor_y)
    assert min(power_y) > 0 and max(sensor_y) < 0          # +Y power, -Y sensing
    assert sep > 40.0                                       # comfortably separated (≈54 mm as built)


def test_tec_leads_are_tagged_power_not_sensor(parts):
    # the role correction that makes the role-based EMI check meaningful
    for n in ("tec_lead_1", "tec_lead_2", "tec_terminal_block"):
        assert parts[n].role == "power", f"{n} must be role='power' for the separation check"
    for n in ("pt100_cable_inlet", "pt100_terminal_block"):
        assert parts[n].role == "sensor"


def test_series_lead_count_is_two_regardless_of_module_count():
    # series = single current loop: 2 external leads, N-1 internal jumpers
    assert pm.series_leads(3) == {"external_leads": 2, "internal_jumpers": 2}
    assert pm.series_leads(1) == {"external_leads": 2, "internal_jumpers": 0}
    assert pm.series_leads(4)["external_leads"] == 2
    assert pm.series_leads(4)["internal_jumpers"] == 3


def test_joule_heating_uses_the_verified_resistance():
    # I^2 * R_ac with the datasheet-extracted 0.31 ohm; small at the sub-ampere operating point
    assert pm.joule_per_module(pm.OP_I) == pytest.approx(pm.OP_I ** 2 * pm.CP["r_ac_ohm"], rel=1e-12)
    assert pm.joule_per_module(pm.OP_I) < 0.2                      # < 0.2 W/module at operating current
    assert pm.joule_per_module(pm.FULL_RATED_I) > pm.joule_per_module(pm.OP_I)


def test_all_wetted_process_ports_are_flagged_not_qualified():
    # no invented pressure-qualified fitting may slip in: every wetted port must say so
    for port in pm.REGISTRY:
        if port.wetted:
            assert ("NOT qualified" in port.status or "not selected" in port.status.lower()
                    or "NOT selected" in port.status), port


def test_docs_exist_and_match_the_generator(parts):
    # regenerate in-memory and compare to the committed files (same doc-match discipline as the rest of the repo)
    assert (pm._port_map_md(parts)) == (ROOT / "docs" / "interface_control_port_map.md").read_text(encoding="utf-8")
    assert (pm._electrical_md(parts)) == (ROOT / "docs" / "tec_electrical_topology.md").read_text(encoding="utf-8")


def test_electrical_doc_identifies_the_controller_and_keeps_the_measured_caveat():
    # controller identified from the source paper (TC-720); but the end-to-end stability stays unmeasured,
    # the PT100-vs-thermistor mismatch is surfaced, and no fabrication claim is made
    txt = (ROOT / "docs" / "tec_electrical_topology.md").read_text(encoding="utf-8")
    assert "TC-720" in txt and "Chen et al" in txt and "MP-2444" in txt
    assert "thermistor" in txt.lower() and "PT100" in txt           # the sensor reconciliation is present
    assert "not claim" in txt.lower() or "until measured" in txt.lower()
    assert "Not a fabrication release" in txt


def test_control_sensor_decision_separates_control_from_monitoring(parts):
    # PROVISIONAL 2026-11-16: thermistor is the TC-720 control input; PT100 x3 is independent monitoring.
    # Both ports co-locate on the same -Y wall (same part), so the EMI-separation invariant is unaffected.
    ids = {p.pid: p for p in pm.REGISTRY}
    assert "IN-03" in ids and "IN-03b" in ids
    assert "MONITORING" in ids["IN-03"].function and "CONTROL" in ids["IN-03b"].function
    assert ids["IN-03b"].parts == ("pt100_cable_mid",)          # co-located, no separately drawn envelope
    assert pm.verify(parts) == []                                # still verifies cleanly against real geometry


def test_control_thermistor_envelope_is_not_invented():
    # the MP-2444 dimensions found are ambiguous drawing callouts shared across three thermistor styles;
    # the decision must say so rather than asserting a precise size
    port = next(p for p in pm.REGISTRY if p.pid == "IN-03b")
    assert "NOT drawn" in port.status and ("ambiguous" in port.status.lower() or "no unambiguous" in port.status.lower())
    txt = (ROOT / "docs" / "tec_integration_decision.md").read_text(encoding="utf-8")
    assert "MP-2444" in txt and "not invented here" in txt.lower()


def test_sensor_decision_is_marked_provisional_and_reversible():
    txt = (ROOT / "docs" / "tec_integration_decision.md").read_text(encoding="utf-8")
    assert "PROVISIONAL" in txt and "reversible" in txt.lower()
    assert "replaces the TC-720" in txt or "controller replaces the TC-720" in txt or "loses the reuse advantage" in txt.lower() or "losing that reuse" in txt.lower()


def test_controller_capacity_actually_exceeds_the_path_b_operating_point():
    # the identification is only useful if the numbers check out: 20 A >> operating/full current, 36 V >= ceiling
    assert pm.CONTROLLER["max_output_a"] > pm.FULL_RATED_I > pm.OP_I
    assert pm.CONTROLLER["supply_v_max"] >= pm.FULL_RATED_V
    assert "thermistor" in pm.CONTROLLER["control_sensor"].lower()
    assert "PT100" in pm.CONTROLLER["control_sensor"] or "RTD" in pm.CONTROLLER["control_sensor"]
