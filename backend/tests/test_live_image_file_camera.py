"""Read-only image-export adapter tests; simulated files, no attached instrument."""
import os
import time
import pytest
import numpy as np
from PIL import Image
from mh100_app.adapters.live import LiveImageDirectoryCamera

@pytest.mark.asyncio
async def test_reads_fresh_image_without_inventing_calibration(tmp_path):
    path=tmp_path/"microscope.png"
    Image.fromarray(np.arange(64,dtype=np.uint8).reshape(8,8)).save(path)
    ts=time.time()-1.0
    os.utime(path,(ts,ts))
    cam=LiveImageDirectoryCamera(tmp_path)
    await cam.connect()
    assert cam.connected
    frame=await cam.frame(1.3)
    assert frame is not None
    gray,meta=frame
    assert gray.shape==(8,8)
    assert meta["source"]=="live-labspec-images"
    assert meta["um_per_px"] is None
    assert meta["timestamp_source"]!="lab_hardware_exposure"
    assert cam.um_per_px is None

@pytest.mark.asyncio
async def test_stale_image_cannot_be_presented_as_live(tmp_path):
    path=tmp_path/"old.png"
    Image.fromarray(np.zeros((8,8),dtype=np.uint8)).save(path)
    ts=time.time()-120
    os.utime(path,(ts,ts))
    cam=LiveImageDirectoryCamera(tmp_path)
    await cam.connect()
    assert await cam.frame(2) is None

@pytest.mark.asyncio
async def test_calibration_requires_both_measured_values(tmp_path):
    with pytest.raises(ValueError):
        LiveImageDirectoryCamera(tmp_path,um_per_px=0.6)
    cam=LiveImageDirectoryCamera(tmp_path,um_per_px=0.6,sigma_um_per_px=0.03)
    assert cam.um_per_px_sigma==0.03
