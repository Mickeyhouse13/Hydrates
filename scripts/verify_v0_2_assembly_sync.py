#!/usr/bin/env python3
"""Fail unless every V0.2 dry-fit form/manual agrees with the live generator and SHA package.

The generation-commit identity header is intentionally excluded from body comparison:
it necessarily changes when an already-generated artifact is committed. We still
verify that all COPIES have identical full text and correct on-disk hashes.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import zipfile

ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from mh100.cad.v0_1_release import CONFIG
from mh100.cad.v0_assembly import assembly_manual_markdown, fit_check_form_markdown

PROTOTYPE=ROOT/"outputs"/"prototype_v0_2"
EXPECTED={
    "assembly_manual.md": assembly_manual_markdown(**CONFIG),
    "fit_check_form.md": fit_check_form_markdown(**CONFIG),
}
LOCATIONS=[
    ROOT/"outputs"/"prototype_v0_1"/"assembly",
    PROTOTYPE/"ASSEMBLY_INSTRUCTIONS",
    PROTOTYPE/"BAMBU_HANDOFF"/"ASSEMBLY_INSTRUCTIONS",
]

def compare_without_generation_header(generated: str, actual: str):
    return generated.split("\n",1)[1] == actual.split("\n",1)[1]

def check()->dict:
    for basename,generated in EXPECTED.items():
        texts=[]
        for directory in LOCATIONS:
            path=directory/basename
            actual=path.read_text(encoding="utf-8")
            if not compare_without_generation_header(generated,actual):
                raise AssertionError(f"{path.relative_to(ROOT)} is not generated from current CONFIG/source")
            texts.append(actual)
        if len(set(texts))!=1:
            raise AssertionError("Copies of "+basename+" have different full text or generation metadata")
    manifest=json.loads((PROTOTYPE/"MANIFEST_V0.2.json").read_text())
    for key,value in CONFIG.items():
        if manifest["config"].get(key)!=value:
            raise AssertionError("V0.2 manifest differs from CONFIG: "+key)
    bambu=json.loads((PROTOTYPE/"BAMBU_HANDOFF"/"HANDOFF_MANIFEST.json").read_text())
    for basename,generated in EXPECTED.items():
        rel="ASSEMBLY_INSTRUCTIONS/"+basename
        content=(PROTOTYPE/rel).read_bytes()
        if bambu["sha256_by_relative_path"].get(rel)!=hashlib.sha256(content).hexdigest():
            raise AssertionError("Bambu manifest SHA mismatch: "+basename)
    bundle=PROTOTYPE/"MH100_V02_Bambu_Studio_Handoff.zip"
    with zipfile.ZipFile(bundle) as archive:
        if archive.testzip() is not None:
            raise AssertionError("Bambu bundle CRC mismatch")
        for basename in EXPECTED:
            content=(PROTOTYPE/"ASSEMBLY_INSTRUCTIONS"/basename).read_bytes()
            if archive.read("ASSEMBLY_INSTRUCTIONS/"+basename)!=content:
                raise AssertionError("Bambu ZIP contains stale instructions: "+basename)
    form=(PROTOTYPE/"ASSEMBLY_INSTRUCTIONS"/"fit_check_form.md").read_text()
    manual=(PROTOTYPE/"ASSEMBLY_INSTRUCTIONS"/"assembly_manual.md").read_text()
    if ("ONE single-TEC footprint dummy" not in form or
        "drop-fit each of 3 dummies" in form or
        "Kinematic adjuster ball diameter" in form or
        ("ONE "+chr(96)+"tec_envelope_HP127_single"+chr(96)) not in manual):
        raise AssertionError("Single-TEC dry-fit documentation still contains misconfigured instructions")
    if bambu["real_bambu_slicer_checked"] or bambu["real_bambu_printer_profile_checked"]:
        raise AssertionError("Rebuild must not convert physical printer gates to PASS")
    return {"verified_documents":len(LOCATIONS)*len(EXPECTED),
            "config":CONFIG,"physical_printer_approved":False,
            "pressurization_approved":False}

if __name__=="__main__":
    print(json.dumps(check(),indent=2))
