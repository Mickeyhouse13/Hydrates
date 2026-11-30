"""Regression gate: V3 cannot pass physical release with CAD files alone."""
from pathlib import Path

from mh100.cad.v3_release import (
    HUMIDITY_BASELINE, OPTICAL_BASELINE, PRESSURE_OPERATION_APPROVED,
    PRINTED_PARTS, METAL_PARTS, REQUIRED_GATE_NAMES, ReleaseEvidence,
    default_evidence, verify_generated_files,
)

def test_separate_printed_and_metal_parts():
    assert set(PRINTED_PARTS).isdisjoint(METAL_PARTS)
    assert all(path.endswith(".stl") for path in PRINTED_PARTS.values())
    assert all(path.endswith(".step") for path in METAL_PARTS.values())
    assert OPTICAL_BASELINE=="V2_SPLIT_KEEPER_OPEN_OBSERVATION_ZONE"
    assert HUMIDITY_BASELINE=="V3_B_TWO_PIECE_FIT_TRIAL"

def test_no_unsubstantiated_bench_or_pressure_release():
    assert default_evidence().pending()==REQUIRED_GATE_NAMES
    assert not default_evidence().qualified_for_nonpressurized_bench_use()
    assert not default_evidence().qualified_for_methane_pressure()
    assert PRESSURE_OPERATION_APPROVED is False

def test_boolean_without_evidence_not_accepted():
    checks={k:True for k in REQUIRED_GATE_NAMES}
    e=ReleaseEvidence(checks=checks,source_links={})
    assert e.pending()==REQUIRED_GATE_NAMES
    assert not e.qualified_for_nonpressurized_bench_use()

def test_each_measured_gate_needs_traceable_source():
    checks={k:True for k in REQUIRED_GATE_NAMES}
    links={k:"physical inspection report ABC" for k in REQUIRED_GATE_NAMES}
    e=ReleaseEvidence(checks=checks,source_links=links)
    assert e.pending()==()
    assert e.qualified_for_nonpressurized_bench_use()
    assert not e.qualified_for_methane_pressure()
    links.pop(REQUIRED_GATE_NAMES[-1])
    assert len(ReleaseEvidence(checks=checks,source_links=links).pending())==1

def test_generated_assets_are_committed():
    assert verify_generated_files()==()
