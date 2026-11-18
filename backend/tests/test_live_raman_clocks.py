"""LabSpec host timestamps must not masquerade as an actual laser timestamp."""
import os
import time
import pytest
from mh100_app.adapters.live import LiveRaman

@pytest.mark.asyncio
async def test_raman_uses_relative_host_read_time_and_preserves_file_mtime(tmp_path):
    f=tmp_path/"sample.txt"
    f.write_text("Wavenumber\tIntensity\n2900\t2\n2901\t3\nNaN\t4\n2902\t5\n")
    mtime=time.time()-1.0
    os.utime(f,(mtime,mtime))
    adapter=LiveRaman(watch_dir=tmp_path)
    await adapter.connect()
    spec=await adapter.spectrum(7.5)
    assert spec is not None
    assert spec.t_s==7.5
    assert spec.source_file_mtime_unix_s==pytest.approx(mtime)
    assert spec.timestamp_source.startswith("host_poll_")
    assert spec.x_cm1==[2900.0,2901.0,2902.0]
    assert adapter.last_update_s==7.5
    await adapter.spectrum(8.0)
    assert adapter.last_update_s==7.5  # polling same file is NOT a new acquisition

@pytest.mark.asyncio
async def test_stale_raman_export_not_republished_as_live(tmp_path):
    f=tmp_path/"old.txt"
    f.write_text("2900\t2\n2901\t3\n")
    old=time.time()-500
    os.utime(f,(old,old))
    adapter=LiveRaman(watch_dir=tmp_path,max_file_age_s=10)
    await adapter.connect()
    assert await adapter.spectrum(10) is None
