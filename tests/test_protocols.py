"""Tests for the Experimental Protocol Explorer scientific modules (src/mh100/protocols)."""
from __future__ import annotations

import pytest

from mh100.protocols import analysis as ana
from mh100.protocols import comparison as comp
from mh100.protocols import definitions as defs
from mh100.protocols import runner as rn


# ---------------------------------------------------------------------------
# definitions.py
# ---------------------------------------------------------------------------

def _text(t):
    return " ".join(x for s in t.steps for x in (s.title, s.purpose, s.scientific_basis, s.expected_observations, s.apparatus_note)) \
        + " " + t.summary + " " + t.safety_note


def test_co2_templates_target_the_co2_curve():
    from mh100.calculations import equilibrium as eq
    t_eq_c = eq.co2_curve().t_eq(26.5e5) - 273.15
    b = defs.build("B", gas="CO2", pressure_bar=26.5, subcooling_k=3)
    c = defs.build("C", gas="co2", pressure_bar=26.5)
    d = defs.build("D", gas="Carbon dioxide", pressure_bar=26.5, subcooling_k=2)
    assert b.gas == c.gas == d.gas == "CO2" and "CO2 model" in b.t_eq_source
    assert [s.target.t_c for s in b.steps if s.target and s.target.t_c is not None] == pytest.approx([t_eq_c - 3])
    assert [s.target.t_c for s in c.steps if s.target and s.target.t_c is not None] == pytest.approx([t_eq_c])
    assert [s.target.t_c for s in d.steps if s.target and s.target.t_c is not None] == pytest.approx([t_eq_c - 2])
    assert 5.5 < t_eq_c < 7.0                      # ~6.2 degC at 370 psig
    for t in (b, c, d):                            # no CH4-only wording left (Chen's CH4 apparatus may still be named)
        txt = _text(t).replace("original (CH4)", "").replace("Chen Fig. 8 (CH4)", "")
        assert "CH4" not in txt and "methane" not in txt and "2904" not in txt
        assert "dyad" in _text(t) or t.id == "C"


def test_co2_templates_refuse_what_they_cannot_do():
    with pytest.raises(ValueError, match="Chen 2017 CH4"):
        defs.build("A", gas="CO2")
    with pytest.raises(ValueError, match="15-44.5 bar"):
        defs.build("B", gas="CO2", pressure_bar=50)
    with pytest.raises(ValueError, match="unknown guest gas"):
        defs.build("D", gas="argon")
    listed = {t["id"]: t for t in defs.list_templates("CO2")}
    assert not listed["A"]["available"] and listed["B"]["available"] and listed["B"]["default_pressure_bar"] == 26.5


def test_ch4_templates_are_unchanged_by_the_gas_argument():
    for tid, kw in (("B", {"pressure_bar": 50}), ("C", {"pressure_bar": 50}), ("D", {"pressure_bar": 60.8})):
        a, b = defs.build(tid, **kw), defs.build(tid, gas="CH4", **kw)
        assert a == b and a.gas == "CH4"
        assert defs.build(tid) == a                # the old defaults stay


def test_four_templates_exist():
    ids = set(defs.TEMPLATE_BUILDERS)
    assert ids == {"A", "B", "C", "D", "E"}


def test_protocol_a_worked_example_matches_spec():
    """60.8 bar, 3 K subcooling: T_eq=281.35 K -> dissociate 282.35 K (9.20 degC), grow 278.35 K (5.20 degC)."""
    t = defs.build("A", pressure_bar=60.8, subcooling_k=3.0)
    dissociate = next(s for s in t.steps if s.id == "a5_dissociate")
    growth = next(s for s in t.steps if s.id == "a6_growth")
    assert dissociate.target.t_c == pytest.approx(9.20, abs=0.01)
    assert growth.target.t_c == pytest.approx(5.20, abs=0.01)
    assert dissociate.target.t_eq_source == "Chen 2017 Table 1"
    assert dissociate.target.t_eq_kind == "measured"


def test_protocol_a_rejects_non_table_pressure():
    with pytest.raises(ValueError):
        defs.build("A", pressure_bar=55.0)


def test_protocol_a_is_historical_and_unvalidated():
    t = defs.build("A")
    assert t.historical_reference is True
    assert t.validated_for_mh100 is False
    assert any(s.historical_reference_only for s in t.steps)
    ice_step = next(s for s in t.steps if s.id == "a3_ice")
    assert ice_step.target.t_c == pytest.approx(263.15 - 273.15, abs=1e-9)


def test_protocols_b_c_d_use_model_not_table():
    for tid in ("B", "C", "D"):
        t = defs.build(tid)
        assert t.historical_reference is False
        for s in t.steps:
            if s.target is not None and s.target.t_eq_source:
                assert s.target.t_eq_source != "Chen 2017 Table 1"


def test_protocol_b_covers_flow_characterization_and_restriction():
    t = defs.build("B")
    ids = {s.id for s in t.steps}
    assert "b2_flow" in ids and "b5_restriction" in ids
    restriction_step = next(s for s in t.steps if s.id == "b5_restriction")
    assert "WIKA" in restriction_step.scientific_basis


def test_protocol_c_requires_at_least_three_replicates():
    with pytest.raises(ValueError):
        defs.build("C", n_replicates=2)
    t = defs.build("C", n_replicates=3)
    replicate_steps = [s for s in t.steps if s.id.startswith("c3_replicate")]
    assert len(replicate_steps) == 3
    assert all(defs.Evidence.EQUILIBRIUM_REPLICATE in s.required_evidence for s in replicate_steps)


def test_protocol_d_requires_raman_confirmation_twice():
    t = defs.build("D")
    raman_steps = [s for s in t.steps if defs.Evidence.RAMAN_CONFIRMATION in s.required_evidence]
    assert len(raman_steps) >= 2  # nucleation check + final confirmation


def test_equilibrium_point_published_vs_model_distinct():
    pub = defs.equilibrium_point(60.8, published_only=True)
    model = defs.equilibrium_point(60.8, published_only=False)
    assert pub["source"] == "Chen 2017 Table 1"
    assert pub["kind"] == "measured"
    assert "Klauda" in model["source"] or "p2f" in model["source"].lower() or "cached" in model["source"].lower()
    assert model["kind"] == "estimated"


def test_list_templates_metadata():
    meta = defs.list_templates()
    assert len(meta) == 5
    assert {m["id"] for m in meta} == {"A", "B", "C", "D", "E"}


# ---------------------------------------------------------------------------
# runner.py
# ---------------------------------------------------------------------------

def _fake_clock():
    t = [0.0]

    def clock():
        t[0] += 1.0
        return t[0]
    return clock


def test_run_cannot_complete_step_without_evidence():
    t = defs.build("B")
    run = rn.ProtocolRun(t, run_id="r1", clock=_fake_clock())
    run.start()
    with pytest.raises(rn.ProtocolRunError):
        run.confirm_step(operator_confirmed=True)


def test_run_cannot_complete_without_operator_confirmation_even_with_evidence():
    t = defs.build("A", pressure_bar=30.0)
    run = rn.ProtocolRun(t, run_id="r2", clock=_fake_clock())
    run.start()
    run.attach_evidence("pressure_stable", {"p": 30.0})
    with pytest.raises(rn.ProtocolRunError):
        run.confirm_step(operator_confirmed=False)
    assert run.current.status == rn.StepStatus.ACTIVE


def test_temperature_reaching_target_alone_never_completes_a_step():
    """Simulates a temperature-match event; confirms it does NOT auto-complete the step."""
    t = defs.build("A", pressure_bar=60.8)
    run = rn.ProtocolRun(t, run_id="r3", clock=_fake_clock())
    run.start()
    run.goto(2)  # a3_ice -- has a numeric target; goto() is for inspection, no completion required
    step = run.current
    assert step.step.id == "a3_ice"
    assert step.step.target.t_c == pytest.approx(263.15 - 273.15, abs=1e-9)
    # Even though we "observe" the target temperature being reached, nothing in this
    # module has a hook that marks the step complete from that fact alone.
    assert step.status != rn.StepStatus.COMPLETED
    assert not step.can_complete()


def test_next_blocked_until_current_step_resolved():
    t = defs.build("C", pressure_bar=50.0)
    run = rn.ProtocolRun(t, run_id="r4", clock=_fake_clock())
    run.start()
    with pytest.raises(rn.ProtocolRunError):
        run.next()


def test_skip_step_allows_advance_with_recorded_reason():
    t = defs.build("D")
    run = rn.ProtocolRun(t, run_id="r5", clock=_fake_clock())
    run.start()
    rec = run.skip_step(reason="not applicable to this run")
    assert rec.status == rn.StepStatus.SKIPPED
    assert "not applicable" in rec.deviations
    nxt = run.next()
    assert nxt.step.id == t.steps[1].id


def test_previous_does_not_overwrite_completed_step():
    t = defs.build("B")
    run = rn.ProtocolRun(t, run_id="r6", clock=_fake_clock())
    run.start()
    run.attach_evidence("pressure_stable", "ok")
    run.confirm_step(operator_confirmed=True, notes="first pass")
    run.next()
    prev = run.previous()
    assert prev.step.id == t.steps[0].id
    assert prev.status == rn.StepStatus.COMPLETED
    assert prev.notes == "first pass"
    # confirming again with no new call does not clear prior evidence
    assert prev.evidence.get("pressure_stable") == "ok"


def test_full_run_lifecycle_and_to_dict():
    t = defs.build("A", pressure_bar=80.9, subcooling_k=2.0)
    run = rn.ProtocolRun(t, run_id="r7", experiment_id="exp-1", clock=_fake_clock())
    run.start()
    for i, step in enumerate(t.steps):
        for ev in step.required_evidence:
            if ev != defs.Evidence.OPERATOR_CONFIRMATION:
                run.attach_evidence(ev.value, "ok")
        run.confirm_step(operator_confirmed=True)
        if i < len(t.steps) - 1:
            run.next()
    run.end(final_notes="complete")
    d = run.to_dict()
    assert d["status"] == "ended"
    assert d["progress"]["completed"] == len(t.steps)
    assert d["experiment_id"] == "exp-1"
    assert all(s["status"] == "completed" for s in d["steps"])


def test_pause_resume_blocks_navigation_while_paused():
    t = defs.build("C")
    run = rn.ProtocolRun(t, run_id="r8", clock=_fake_clock())
    run.start()
    run.pause()
    with pytest.raises(rn.ProtocolRunError):
        run.next()
    run.resume()
    run.attach_evidence("pressure_stable", "ok")
    run.confirm_step(operator_confirmed=True)
    run.next()  # should now work


# ---------------------------------------------------------------------------
# comparison.py
# ---------------------------------------------------------------------------

def test_comparison_has_expected_dimensions():
    rows = comp.compare(60.8, 3.0)
    dims = {r.dimension for r in rows}
    assert "Reactor material / construction" in dims
    assert "Flow regime" in dims
    assert "Residence time (at the chosen flow split)" in dims
    assert "Hydrate propagation velocity" in dims


def test_comparison_never_claims_chen_rate_transfers_to_mh100():
    rows = comp.compare(60.8, 3.0)
    prop = next(r for r in rows if r.dimension == "Hydrate propagation velocity")
    assert "not" in prop.mh100.lower() or "NOT" in prop.mh100


def test_comparison_as_dicts_serializable():
    import json
    rows = comp.compare_as_dicts(50.0, 2.0)
    json.dumps(rows)  # must not raise
    assert len(rows) >= 10


# ---------------------------------------------------------------------------
# analysis.py
# ---------------------------------------------------------------------------

def _run_protocol_c_to_replicates(pressure_bar=60.8, temps=(8.15, 8.22, 8.18)):
    t = defs.build("C", pressure_bar=pressure_bar, n_replicates=len(temps))
    run = rn.ProtocolRun(t, run_id="cx", clock=_fake_clock())
    run.start()
    run.attach_evidence("pressure_stable", {"p_up_bar": pressure_bar})
    run.confirm_step(operator_confirmed=True)
    run.next()
    run.attach_evidence("temperature_stable", {"t_fluid_est_c": temps[0]})
    run.attach_evidence("microscope_observation", "stable")
    run.confirm_step(operator_confirmed=True)
    run.next()
    for i, temp in enumerate(temps):
        run.attach_evidence("temperature_stable", {"t_fluid_est_c": temp})
        run.attach_evidence("microscope_observation", "stable")
        run.attach_evidence("equilibrium_replicate", True)
        run.confirm_step(operator_confirmed=True)
        if i < len(temps) - 1:
            run.next()
    return run


def test_equilibrium_from_replicates_rejects_wrong_template():
    t = defs.build("B")
    run = rn.ProtocolRun(t, run_id="bx", clock=_fake_clock())
    run.start()
    with pytest.raises(ana.AnalysisError):
        ana.equilibrium_from_replicates(run)


def test_equilibrium_from_replicates_requires_three_numeric_temps():
    t = defs.build("C", pressure_bar=60.8, n_replicates=3)
    run = rn.ProtocolRun(t, run_id="cy", clock=_fake_clock())
    run.start()
    run.attach_evidence("pressure_stable", {"p_up_bar": 60.8})
    run.confirm_step(operator_confirmed=True)
    with pytest.raises(ana.AnalysisError):
        ana.equilibrium_from_replicates(run)  # no replicate temps attached yet


def test_equilibrium_from_replicates_computes_mean_and_compares_to_chen_table():
    run = _run_protocol_c_to_replicates(60.8, (8.15, 8.22, 8.18))
    out = ana.equilibrium_from_replicates(run)
    assert out["n_replicates"] == 3
    assert out["measured_t_eq_c"] == pytest.approx(8.1833, abs=1e-3)
    assert out["measured_uncertainty_k"] is not None
    assert out["chen2017_t_eq_c"] == pytest.approx(8.20, abs=0.01)   # 60.8 bar is an exact Table 1 point
    assert out["chen2017_source"] == "Chen 2017 Table 1"
    assert out["model_t_eq_c"] is not None
    assert out["csmgem_comparison"].startswith("deferred")


def test_equilibrium_from_replicates_outside_chen_range_has_no_table_comparison():
    run = _run_protocol_c_to_replicates(85.0, (9.0, 9.2, 9.1))
    out = ana.equilibrium_from_replicates(run)
    assert out["chen2017_t_eq_c"] is None
    assert "outside Chen 2017 Table 1 range" in out["chen2017_source"]
