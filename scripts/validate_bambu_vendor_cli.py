#!/usr/bin/env python3
"""Real vendor Bambu Studio CLI toolpath smoke audit, NOT actual printer approval."""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
BUNDLE=ROOT/"outputs/prototype_v0_2/BAMBU_HANDOFF"
MOVE=re.compile(r"^\s*G1(?:\s|$)")
XY=re.compile(r"(?:^|\s)[XY][+-]?(?:\d+(?:\.\d*)?|\.\d+)")
E=re.compile(r"(?:^|\s)E[+-]?(?:\d+(?:\.\d*)?|\.\d+)")

def count_xy_extrusions(gcode:str)->int:
    return sum(bool(MOVE.match(line) and XY.search(line) and E.search(line))
        for raw in gcode.splitlines() if (line:=raw.split(";",1)[0]))

def verify_sliced_archive(path:Path)->tuple[int,list[str]]:
    if not path.is_file() or not zipfile.is_zipfile(path):
        return 0,[]
    with zipfile.ZipFile(path) as z:
        gcodes=[name for name in z.namelist() if name.lower().endswith(".gcode")]
        moves=sum(count_xy_extrusions(z.read(name).decode("utf-8",errors="replace"))
                  for name in gcodes)
    return moves,gcodes

def run(binary:Path,output:Path,machine:Path,process:Path,filament:Path)->bool:
    output.mkdir(parents=True,exist_ok=True)
    for config in (machine,process,filament):
        assert config.is_file(),f"Missing vendor configuration {config}"
        assert isinstance(json.loads(config.read_text()),dict)
    manifest=json.loads((BUNDLE/"HANDOFF_MANIFEST.json").read_text())
    assert manifest["universal_stl_count"]==16
    files=[BUNDLE/"CALIBRATION_COUPON/MH100_FDM_Fit_Coupon.stl"]
    files+=sorted((BUNDLE/"UNIVERSAL_STL").glob("*.stl"))
    assert len(files)==17
    rows=[]
    with tempfile.TemporaryDirectory(prefix="mh100-bambu-native-") as scratch:
        for n,source in enumerate(files,1):
            rel=source.relative_to(BUNDLE).as_posix()
            actualsha=hashlib.sha256(source.read_bytes()).hexdigest()
            assert actualsha==manifest["sha256_by_relative_path"][rel],rel
            tmp=Path(scratch)/f"{n:02d}.3mf"
            cmd=["xvfb-run","-a",str(binary),"--arrange","1","--orient","0",
                "--load-settings",str(machine)+";"+str(process),
                "--load-filaments",str(filament),"--slice","0","--debug","2",
                "--export-3mf",str(tmp),str(source)]
            try:
                result=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                    text=True,timeout=120,check=False)
                moves,gcodes=verify_sliced_archive(tmp)
                status="CLI_SLICED_GCODE_PRESENT" if result.returncode==0 and moves>0 else "FAILED"
                log=(result.stdout or "")[-2500:]
                exitcode=result.returncode
            except subprocess.TimeoutExpired:
                moves,gcodes,status,log,exitcode=0,[],"FAILED","CLI timed out after 120 seconds",124
            row={"input":rel,"source_sha256":actualsha,"bambu_cli_toolpath_status":status,
                 "gcode_xy_extrusion_moves":moves,"gcode_entries":len(gcodes),"exit_code":exitcode,
                 "warning_messages":log.replace("\n"," ")[:2500],
                 "config_type":"VENDOR_WIKI_EXAMPLE_NOT_NYU_PRINTER",
                 "actual_Bambu_Studio_GUI_review":"NOT TESTED",
                 "physical_print":"NOT TESTED"}
            rows.append(row)
            print(f"{n}/17 {source.name}: {status}; toolpath moves={moves}; exit={exitcode}",flush=True)
    with (output/"bambu_native_cli_smoke_results.csv").open("w",encoding="utf-8",newline="") as file:
        writer=csv.DictWriter(file,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    errors=[v["input"] for v in rows if v["bambu_cli_toolpath_status"]!="CLI_SLICED_GCODE_PRESENT"]
    report={"purpose":"Official BambuStudio CLI smoke slicing, NOT physical printer release",
            "tested":len(rows),"bambu_cli_gcode_generated":len(rows)-len(errors),
            "failures":errors,"config_provenance":"Bambu Lab official CLI wiki example JSON",
            "config_sha256":{name:hashlib.sha256(path.read_bytes()).hexdigest()
                             for name,path in {"machine":machine,"process":process,"filament":filament}.items()},
            "original_stl_hashes_checked":True,"actual_NYU_printer_profile":"UNKNOWN",
            "per_layer_feature_fidelity":"NOT TESTED","Bambu_GUI_preview":"NOT TESTED",
            "actual_printer_fabrication":"NOT TESTED",
            "v0_physical_print_released":False,"v1_functional_released":False,
            "methane_pressurized_operation_authorized":False,
            "generated_gcode_published":False,
            "note":"Temporary toolpaths are discarded. A passing CLI smoke test does not prove Bambu GUI slice fidelity, exact machine settings, support structure, fit or high-pressure safety."}
    (output/"bambu_native_cli_smoke_summary.json").write_text(json.dumps(report,indent=2)+"\n")
    return not errors

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    for key in ("binary","output","machine","process","filament"):
        parser.add_argument("--"+key,required=True,type=Path)
    args=parser.parse_args()
    raise SystemExit(0 if run(args.binary,args.output,args.machine,args.process,args.filament) else 1)
