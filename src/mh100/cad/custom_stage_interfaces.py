"""Fail-closed interface registry for the customized MH-100 microscope stage.

The registry separates existing digital dimensions, manufacturer values,
calculations, assumptions, user reports, and traceable physical measurements.
It intentionally refuses a FINAL_INTERFACE state while any required microscope,
optical, capillary, connector, or thermal interface is absent or supported only
by an inadmissible evidence class.

This module validates documentation state. It does not approve fabrication,
pressure service, methane operation, or hardware performance.
"""
from __future__ import annotations

import copy
import pathlib
from typing import Any

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
DEFAULT_REGISTRY = ROOT / "config" / "custom_stage_interfaces.yaml"

EVIDENCE_CLASSES = {"MP", "VP", "ED", "EM", "CALC", "ASM", "UR"}
RELEASE_STATES = {"PLANNING_ONLY", "FIT_COUPON_ONLY", "FINAL_INTERFACE"}


def load_registry(path: str | pathlib.Path = DEFAULT_REGISTRY) -> dict[str, Any]:
    """Load and validate a custom-stage interface registry."""
    registry_path = pathlib.Path(path)
    data = yaml.safe_load(registry_path.read_text(encoding="utf-8"))
    validate_registry(data)
    return data


def _required_interface_issues(data: dict[str, Any]) -> tuple[list[str], list[str]]:
    missing: list[str] = []
    inadmissible: list[str] = []
    required = data.get("required_final_interfaces", {})
    if not isinstance(required, dict) or not required:
        raise ValueError("required_final_interfaces must be a non-empty mapping")

    for interface_id, record in required.items():
        if not isinstance(record, dict):
            raise ValueError(f"{interface_id}: interface record must be a mapping")
        value = record.get("value")
        evidence = record.get("evidence_class")
        allowed = record.get("allowed_final_evidence")
        if not isinstance(allowed, list) or not allowed:
            raise ValueError(f"{interface_id}: allowed_final_evidence must be a non-empty list")
        unknown_allowed = set(allowed) - EVIDENCE_CLASSES
        if unknown_allowed:
            raise ValueError(f"{interface_id}: unknown allowed evidence classes {sorted(unknown_allowed)}")
        if value is None:
            missing.append(interface_id)
        elif evidence not in allowed:
            inadmissible.append(interface_id)
    return missing, inadmissible


def validate_registry(data: dict[str, Any]) -> None:
    """Validate schema invariants and enforce the fail-closed release rule."""
    if not isinstance(data, dict):
        raise ValueError("interface registry must be a mapping")
    if data.get("schema_version") != 1:
        raise ValueError("unsupported custom-stage interface schema_version")

    state = data.get("release_state")
    if state not in RELEASE_STATES:
        raise ValueError(f"release_state must be one of {sorted(RELEASE_STATES)}")

    declared_classes = set(data.get("evidence_classes", {}))
    if declared_classes != EVIDENCE_CLASSES:
        raise ValueError("registry evidence_classes do not match the validator")

    artifacts = data.get("source_artifacts", {})
    for artifact_id, artifact in artifacts.items():
        digest = artifact.get("sha256") if isinstance(artifact, dict) else None
        if not isinstance(digest, str) or len(digest) != 64:
            raise ValueError(f"{artifact_id}: source artifact requires a 64-character SHA-256")
        if any(character not in "0123456789abcdefABCDEF" for character in digest):
            raise ValueError(f"{artifact_id}: invalid SHA-256")
        if artifact.get("evidence_class") not in EVIDENCE_CLASSES:
            raise ValueError(f"{artifact_id}: invalid evidence class")

    missing, inadmissible = _required_interface_issues(data)
    if state == "FINAL_INTERFACE" and (missing or inadmissible):
        detail = []
        if missing:
            detail.append(f"missing={missing}")
        if inadmissible:
            detail.append(f"inadmissible_evidence={inadmissible}")
        raise ValueError("FINAL_INTERFACE is blocked: " + "; ".join(detail))


def readiness_report(data: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return a machine-readable status without promoting any open interface."""
    data = load_registry() if data is None else copy.deepcopy(data)
    validate_registry(data)
    missing, inadmissible = _required_interface_issues(data)
    return {
        "release_state": data["release_state"],
        "required_interface_count": len(data["required_final_interfaces"]),
        "missing_required_interfaces": missing,
        "inadmissible_evidence_interfaces": inadmissible,
        "final_interface_ready": not missing and not inadmissible,
        "fabrication_ready": False,
        "pressure_or_methane_authorized": False,
        "warning": (
            "Interface completeness is not fabrication readiness, hardware validation, "
            "pressure qualification, or institutional authorization."
        ),
    }
