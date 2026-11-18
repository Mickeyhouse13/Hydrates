#!/usr/bin/env python3
"""Evidence integrity gate; never substitutes for physical or NYU pressure approval."""
import argparse
import hashlib
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V0 = ["V0-BAMBU-GUI", "V0-COUPON-MEASURED", "V0-HORIBA-FIT"]
V1 = ["V1-GLASS-RETENTION", "V1-TEC-PRELOAD", "V1-THERMAL", "V1-OPTICAL-RAMAN"]
PB = [f"PB-{i:02d}" for i in range(1,9)]
GATES = {"v0_fit_check":V0, "v1_nonpressurized":V1, "methane_pressure":PB}
STATES = {"OPEN","EVIDENCE_SUBMITTED","REVIEWED_PASS","REVIEWED_FAIL"}

def check_evidence(items,root):
    errors=[]
    if not isinstance(items,list):
        return ["Evidence must be a list"]
    for item in items:
        if not isinstance(item,dict):
            errors.append("Evidence item must be a JSON object")
            continue
        name=item.get("path")
        digest=item.get("sha256")
        if not isinstance(name,str) or not name.startswith("docs/qualification/evidence/"):
            errors.append("Evidence path must be within docs/qualification/evidence/")
            continue
        path=(root/name).resolve()
        if not path.is_relative_to((root/"docs/qualification/evidence").resolve()) or not path.is_file():
            errors.append("Evidence not found: "+name)
            continue
        if not isinstance(digest,str) or len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest):
            errors.append("Invalid evidence sha256: "+name)
        elif hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            errors.append("Evidence hash mismatch: "+name)
    return errors

def evaluate(doc,root=ROOT):
    errors=[]
    expected={gid for ids in GATES.values() for gid in ids}
    records=doc.get("gates",{})
    if not isinstance(records,dict):
        return {},["Register gates must be a dict"]
    if set(records)!=expected:
        errors.append("Gate coverage mismatch")
    for gid in sorted(expected & set(records)):
        entry=records[gid]
        if not isinstance(entry,dict) or entry.get("status") not in STATES:
            errors.append(gid+": invalid status")
            continue
        ev=entry.get("evidence",[])
        errors.extend(gid+": "+e for e in check_evidence(ev,root))
        if entry["status"] in {"EVIDENCE_SUBMITTED","REVIEWED_PASS"} and not ev:
            errors.append(gid+": evidence required to claim advancement")
        if entry["status"]=="REVIEWED_PASS":
            if not entry.get("reviewer") or not entry.get("review_date"):
                errors.append(gid+": human reviewer and date required")
            else:
                try:
                    date.fromisoformat(entry["review_date"])
                except (ValueError,TypeError):
                    errors.append(gid+": invalid review date")
    auth=doc.get("external_authorizations",{})
    names=("v0_fit_check_printing","methane_pressurized_operation")
    if not isinstance(auth,dict) or set(auth)!=set(names):
        errors.append("Missing or extra external authorization scope")
        auth={}
    for name in names:
        a=auth.get(name,{})
        if a.get("status") not in {"NOT_GRANTED","EXTERNAL_AUTHORIZATION_RECORDED"}:
            errors.append(name+": invalid authorization status")
            continue
        if a["status"]=="EXTERNAL_AUTHORIZATION_RECORDED":
            errors.extend(name+": "+e for e in check_evidence(a.get("evidence",[]),root))
            if not a.get("evidence") or not a.get("signed_by") or not a.get("signed_date"):
                errors.append(name+": actual signed external authorization required")
            else:
                try:
                    date.fromisoformat(a["signed_date"])
                except (TypeError,ValueError):
                    errors.append(name+": invalid authorization date")
            needed=V0 if name=="v0_fit_check_printing" else V0+V1+PB
            if any(records.get(g,{}).get("status")!="REVIEWED_PASS" for g in needed):
                errors.append(name+": claimed authorization before prerequisites pass")
            if name=="methane_pressurized_operation" and a.get("authority_kind")!="NYU_TANDON_SAFETY_EHS":
                errors.append(name+": institutional EHS authorization missing")
    report={category:{"reviewed":sum(records.get(g,{}).get("status")=="REVIEWED_PASS" for g in ids),
                       "required":len(ids),
                       "open_gates":[g for g in ids if records.get(g,{}).get("status")!="REVIEWED_PASS"]}
            for category,ids in GATES.items()}
    report["external_authorizations"]={name:auth.get(name,{}).get("status","INVALID") for name in names}
    report["evidence_integrity_pass"]=not errors
    report["software_certifies_pressure_safety"]=False
    report["warning"]="CI success checks documentary integrity ONLY; no physical fabrication, methane operation or pressure test is authorized by software."
    return report,errors

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path)
    p.add_argument("--register",type=Path,default=ROOT/"docs/qualification/EVIDENCE_REGISTER.json")
    args=p.parse_args()
    report,errors=evaluate(json.loads(args.register.read_text()))
    result={"report":report,"errors":errors}
    print(json.dumps(result,indent=2))
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(result,indent=2)+"\n")
    raise SystemExit(1 if errors else 0)
