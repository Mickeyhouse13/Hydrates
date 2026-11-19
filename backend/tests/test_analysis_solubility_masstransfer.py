"""Backend API tests for the newly wired solubility + mass-transfer analysis endpoints.

These modules were already tested at the physics layer but had no dashboard surface. The point of
these tests is not to re-check the physics (that lives in tests/test_solubility.py and
tests/test_mass_transfer.py) but to confirm the endpoints expose the numbers AND carry the modules'
own honesty flags — an endpoint that dropped the EXTRAPOLATED / UNVALIDATED tags would be worse than
no endpoint, so those tags are asserted explicitly.
"""
import pytest


@pytest.mark.asyncio
async def test_solubility_endpoint_returns_c_star_with_extrapolation_flag(client):
    r = await client.get("/api/analysis/solubility", params={"p_bar": 50, "t_c": 4.4})
    assert r.status_code == 200
    d = r.json()
    assert d["available"] is True
    assert d["model"] is True
    # Krichevsky-Kasarnovsky fit at 50 bar / 4.4 °C: ~87 mol/m³ (order check, not a precise re-derivation)
    assert 50 < d["c_star_mol_m3"] < 150
    # 4.4 °C is below the Böttger data range → must be flagged extrapolated
    assert d["extrapolated"] is True
    assert "EXTRAPOLATED" in d["basis"]


@pytest.mark.asyncio
async def test_mass_transfer_endpoint_carries_unvalidated_flags(client):
    r = await client.get(
        "/api/analysis/mass_transfer",
        params={"d_um": 100, "p_bar": 50, "t_c": 4.4, "u_liq_mm_s": 2.0},
    )
    assert r.status_code == 200
    d = r.json()
    assert d["available"] is True
    # design-point kLa is documented ~63 1/s
    assert 10 < d["kLa_1_s"] < 200
    # the film-theory estimate must never be presented without its UNVALIDATED tag
    assert "UNVALIDATED" in d["basis"]
    assert "UNVALIDATED" in d["status_kL"]
    assert d["c_star_extrapolated"] is True
    # dissolution length is returned when u_liq is supplied
    assert d["dissolution_length_95pct_mm"] > 0


@pytest.mark.asyncio
async def test_endpoints_are_robust_to_odd_inputs(client):
    # should not 500 on an out-of-envelope point; either a number or an explicit unavailable
    r = await client.get("/api/analysis/solubility", params={"p_bar": 1, "t_c": 25})
    assert r.status_code == 200
    d = r.json()
    assert "available" in d
