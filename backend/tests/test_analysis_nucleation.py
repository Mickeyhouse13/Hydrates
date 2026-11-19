"""Backend API tests for the nucleation driving-force and induction-planning endpoints.

As with solubility/mass-transfer, the concern is the API boundary and the honesty flags, not the
physics itself (covered by tests/test_nucleation_hazard.py and tests/test_induction_statistics.py).
The nucleation endpoint exposes a CNT rate whose absolute value is UNVALIDATED by many orders of
magnitude, so the σ_sl / J0 caveats must reach the client; an endpoint that dropped them would
present a fabricated-looking certainty.
"""
import pytest


@pytest.mark.asyncio
async def test_nucleation_endpoint_has_driving_force_and_unvalidated_caveats(client):
    r = await client.get("/api/analysis/nucleation", params={"p_bar": 50, "subcooling_k": 2.0})
    assert r.status_code == 200
    d = r.json()
    assert d["available"] is True
    assert d["supersaturation"] > 0
    assert d["critical_radius_nm"] > 0
    assert "UNVALIDATED" in d["basis"]
    # the two assumed-parameter caveats must survive to the client
    joined = " ".join(d["caveats"])
    assert "σ_sl" in joined or "sigma" in joined.lower()
    assert "J0" in joined


@pytest.mark.asyncio
async def test_nucleation_zero_subcooling_reports_no_driving_force(client):
    r = await client.get("/api/analysis/nucleation", params={"p_bar": 50, "subcooling_k": 0})
    assert r.status_code == 200
    d = r.json()
    assert d["available"] is True
    assert d["supersaturation"] == 0.0
    assert d["nucleation_rate_m3_s"] == 0.0
    assert "no driving force" in d["note"]


@pytest.mark.asyncio
async def test_induction_planning_sizes_a_campaign(client):
    r = await client.get(
        "/api/analysis/induction_planning",
        params={"mean_induction_s": 600, "t_c_multiple": 1.0, "eps": 0.2},
    )
    assert r.status_code == 200
    d = r.json()
    assert d["available"] is True
    assert d["runs_needed"] > 0
    assert d["events_needed"] > 0
    assert 0 < d["p_event_per_run"] <= 1.0
    # must be labelled a design statistic, not a physics prediction
    assert "design statistic" in d["basis"]


@pytest.mark.asyncio
async def test_induction_planning_rejects_bad_inputs(client):
    r = await client.get("/api/analysis/induction_planning", params={"mean_induction_s": 0, "eps": 0.2})
    assert r.status_code == 200
    assert r.json()["available"] is False
