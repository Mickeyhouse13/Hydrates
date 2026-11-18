"""Offline archive roundtrip, checksum and file-system safety. No lab data/hardware used."""
from __future__ import annotations
import io
import json
import pathlib
import subprocess
import sys
import tarfile
import pytest
from mh100_app.models import ExperimentCreate, Mode
from mh100_app.storage import Storage

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / "scripts" / "backup_mh100_data.py"

def command(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)],
                          capture_output=True, text=True, timeout=25)

def create_data(tmp_path):
    folder=tmp_path/"data"
    storage=Storage(folder)
    experiment=storage.create_experiment(ExperimentCreate(title="Simulated backup run"),Mode.SIMULATION)
    storage.append_telemetry(experiment.id,{
        "t_s": 0.1, "mode":"SIMULATION", "recording":True,
        "values":{"p_up_bar":{"value":50,"kind":"simulated","quality":"ok","source":"synthetic"}}})
    storage.db.close()  # enforce offline policy
    return folder,experiment.id

def test_backup_verify_restore_preserves_provenance_and_refuses_overwrite(tmp_path):
    original,eid=create_data(tmp_path)
    archive=tmp_path/"archive.tar.gz"
    dest=tmp_path/"recovered"
    assert command("--backup",original,"--output",archive).returncode==0
    assert command("--verify",archive).returncode==0
    assert command("--restore",archive,"--destination",dest).returncode==0
    assert (dest/"experiments"/eid/"telemetry_samples.jsonl").read_bytes()==(
        original/"experiments"/eid/"telemetry_samples.jsonl").read_bytes()
    assert (dest/"experiments.db").read_bytes()==(original/"experiments.db").read_bytes()
    assert command("--restore",archive,"--destination",dest).returncode==1
    assert command("--backup",original,"--output",archive).returncode==1

def test_detects_modified_bytes_during_verification(tmp_path):
    original,_=create_data(tmp_path)
    archive=tmp_path/"archive.tar.gz"
    assert command("--backup",original,"--output",archive).returncode==0
    with tarfile.open(archive,"r:gz") as tar:
        parts=[(m.name,tar.extractfile(m).read()) for m in tar.getmembers()]
    with tarfile.open(archive,"w:gz") as tar:
        for name,raw in parts:
            if name.endswith("experiments.db"):
                raw=b"corruption"+raw[10:]
            obj=tarfile.TarInfo(name)
            obj.size=len(raw)
            tar.addfile(obj,io.BytesIO(raw))
    assert command("--verify",archive).returncode==1

def test_rejects_tar_path_traversal(tmp_path):
    archive=tmp_path/"traversal.tar.gz"
    manifest={"format_version":1,"system":"MH-100","files":{}}
    with tarfile.open(archive,"w:gz") as t:
        m=tarfile.TarInfo("../oops.txt")
        m.size=5
        t.addfile(m,io.BytesIO(b"hello"))
        b=json.dumps(manifest).encode()
        info=tarfile.TarInfo("MH100_BACKUP_MANIFEST.json")
        info.size=len(b)
        t.addfile(info,io.BytesIO(b))
    assert command("--verify",archive).returncode==1
    assert not (tmp_path/"oops.txt").exists()
