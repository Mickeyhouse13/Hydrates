"""Do not infer plugging onset or severity from coarse absolute pressure sensors."""
import pytest

@pytest.mark.asyncio
async def test_restriction_endpoint_is_disabled_until_precision_dp_instrument_is_qualified(client):
    result=await client.get("/api/analysis/restriction")
    assert result.status_code==200
    body=result.json()
    assert body["available"] is False
    assert body["restriction"] is None
    assert "WIKA" in body["reason"]
    assert "calibrated dedicated differential-pressure" in body["reason"]
    assert "level" not in body
    assert body["mode"]=="SIMULATION"
