"""Reject unsubstantiated safety-release claims; passing these tests never grants approval."""
import json
from copy import deepcopy
from pathlib import Path
from scripts.qualification_evidence_gate import evaluate, GATES

def template():
    return json.loads(Path("docs/qualification/EVIDENCE_REGISTER.json").read_text(encoding="utf-8"))

def test_unmeasured_project_is_fail_closed():
    result,errors=evaluate(template())
    assert not errors and result["evidence_integrity_pass"]
    assert all(result[k]["reviewed"]==0 for k in GATES)
    assert result["external_authorizations"]["methane_pressurized_operation"]=="NOT_GRANTED"
    assert result["software_certifies_pressure_safety"] is False

def test_cannot_falsely_pass_pressure_requirement():
    r=template()
    r["gates"]["PB-01"].update(status="REVIEWED_PASS",reviewer="unknown",review_date="2026-11-18")
    _,errors=evaluate(r)
    assert any("PB-01" in error for error in errors)

def test_cannot_approve_methane_without_all_gates():
    r=template()
    r["external_authorizations"]["methane_pressurized_operation"]["status"]="EXTERNAL_AUTHORIZATION_RECORDED"
    _,errors=evaluate(r)
    assert any("methane_pressurized_operation" in error for error in errors)

def test_unsupported_evidence_path_is_rejected():
    r=template()
    r["gates"]["V0-BAMBU-GUI"].update(status="EVIDENCE_SUBMITTED",
        evidence=[{"path":"../../random_file","sha256":"0"*64}])
    _,errors=evaluate(r)
    assert errors
