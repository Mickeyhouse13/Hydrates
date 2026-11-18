"""Read-only LabVIEW file bridge tests; synthetic fixtures, no real hardware."""
from __future__ import annotations
import os
import time
import pytest
from mh100_app.adapters.live import LiveLabviewCsvBridge
from mh100_app.models import Kind, Quality

@pytest.mark.asyncio
async def test_real_file_format_adapter_reads_canonical_columns(tmp_path):
    path=tmp_path/"labview.csv"
    path.write_text("t_s,p_up_bar,t_rail_c,q_h2o_ul_min\n0.0,50.0,5.2,1.25\n")
    bridge=LiveLabviewCsvBridge(path)
    await bridge.connect()
    assert bridge.connected
    row=await bridge.read(0.5)
    assert row["p_up_bar"].value==50.0
    assert row["t_rail_c"].value==5.2
    assert row["q_h2o_ul_min"].value==1.25
    assert row["p_up_bar"].kind==Kind.MEASURED
    assert row["q_ch4_sccm"].value is None
    assert row["p_up_bar"].quality==Quality.OK

@pytest.mark.asyncio
async def test_invalid_partial_and_nonfinite_values_are_missing(tmp_path):
    path=tmp_path/"labview.csv"
    path.write_text("t_s,p_up_bar,t_rail_c\n0.0,40.1,4.5\n0.1,nan,4.6\n0.2,3")
    bridge=LiveLabviewCsvBridge(path)
    await bridge.connect()
    vals=await bridge.read(2.0)
    assert vals["p_up_bar"].value is None
    assert vals["t_rail_c"].value==4.6

@pytest.mark.asyncio
async def test_old_file_explicitly_stale(tmp_path):
    path=tmp_path/"labview.csv"
    path.write_text("t_s,p_up_bar\n0,60.0\n")
    old=time.time()-60.0
    os.utime(path,(old,old))
    bridge=LiveLabviewCsvBridge(path)
    await bridge.connect()
    vals=await bridge.read(10)
    assert vals["p_up_bar"].quality==Quality.STALE
    assert vals["p_up_bar"].value==60.0

@pytest.mark.asyncio
async def test_not_wired_and_bad_header_do_not_claim_connected(tmp_path):
    path=tmp_path/"missing.csv"
    bridge=LiveLabviewCsvBridge(path)
    await bridge.connect()
    assert not bridge.connected
    assert (await bridge.read(0))["p_up_bar"].value is None
    path.write_text("foo,bar\n1,2\n")
    await bridge.connect()
    assert not bridge.connected
