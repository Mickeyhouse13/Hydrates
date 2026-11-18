"""MH-100 V0.2 universal-STL + printer-specific package (owner instruction, 2026-11-17, "Independent
STL Verification and Universal Printer Compatibility").

Builds on the already-independently-verified outputs/prototype_v0_1/ package (see
docs/V0.2_independent_audit_report.md for the Phase 1 re-verification this restructuring follows) --
it does NOT regenerate or re-export STL/STEP geometry from CAD; it re-packages the exact same,
already-verified bytes into the structure the owner's instruction asks for, plus the artifacts that
structure requires (hashed manifest, per-part mesh-integrity/dimensional report, cross-slicer matrix,
two separate V0/V1 PASS-FAIL reports). Re-packaging (not re-exporting) means there is no chance this
step silently introduces a new geometry discrepancy between what was audited and what ships.

Explicit honesty rules this module follows (owner instruction, verbatim):
  - "Never claim compatibility with an untested slicer."
  - "If a slicer is unavailable, mark it NOT TESTED rather than PASS."
  - "Do not mark UNIVERSAL STL compatibility as fully verified unless the actual files pass the
    applicable geometric checks and their claimed slicer tests."
No slicer (Bambu Studio, OrcaSlicer, PrusaSlicer, Cura, or any resin slicer) is installed or
installable in this sandboxed build environment (network egress is allowlisted to package
registries and GitHub only; no slicer-vendor host is reachable, and no display beyond a bare Xvfb is
present). Every slicer row in the compatibility matrix is therefore NOT TESTED, with that reason
stated plainly -- never PASS, never silently omitted.
"""
from __future__ import annotations

import csv
import datetime
import hashlib
import json
import pathlib
import shutil

from . import v0_1_mesh_checks as M
from . import v0_classification as C
from . import v0_print as V
from .clean import git_commit
from .v0_1_release import CONFIG, OUT as V0_1_OUT

V0_2_OUT = pathlib.Path("outputs/prototype_v0_2")

SLICERS = [
    ("Bambu Studio", "BAMBU_STUDIO"),
    ("OrcaSlicer", "OTHER_SLICERS"),
    ("PrusaSlicer", "OTHER_SLICERS"),
    ("Ultimaker Cura", "OTHER_SLICERS"),
    ("Generic resin slicer (e.g. Chitubox/Lychee)", "OTHER_SLICERS"),
]


def _sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _independent_mesh_dimension_report(print_only_parts, out: pathlib.Path):
    """Promotes the Phase 1 independent audit's own numbers (trimesh-based, methodologically
    distinct from v0_1_mesh_checks' CadQuery/OCC checker -- see docs/V0.2_independent_audit_report.md
    Parts 1-2) into a delivered per-part report, instead of leaving them in /tmp scratch files."""
    import numpy as np
    import trimesh

    p, parts = V.v0_parts(**CONFIG)
    by_name = {part.name: part for part in parts}
    rows = []
    for stl_part in sorted(print_only_parts, key=lambda x: x.name):
        name = stl_part.name
        stl_path = V0_1_OUT / C.PRINT_ONLY / "stl" / f"{name}.stl"
        mesh_raw = trimesh.load_mesh(str(stl_path), process=False)
        v = mesh_raw.vertices
        rounded = (v / 1e-6).round().astype(np.int64)
        view = rounded.view([("a", rounded.dtype), ("b", rounded.dtype), ("c", rounded.dtype)])
        _, index, inverse = np.unique(view, return_index=True, return_inverse=True)
        merged = trimesh.Trimesh(vertices=v[index], faces=inverse.reshape(-1)[mesh_raw.faces], process=False)
        cad_part = by_name[name]
        cx0, cx1, cy0, cy1, cz0, cz1 = cad_part.bbox()
        cad_extent = np.array([cx1 - cx0, cy1 - cy0, cz1 - cz0])
        stl_extent = mesh_raw.bounds[1] - mesh_raw.bounds[0]
        rows.append({
            "part_name": name,
            "n_triangles": int(mesh_raw.faces.shape[0]),
            "watertight": bool(merged.is_watertight),
            "n_connected_components": int(len(merged.split(only_watertight=False))),
            "max_dimension_discrepancy_vs_cad_mm": float(np.max(np.abs(np.sort(stl_extent) - np.sort(cad_extent)))),
            "sha256": _sha256(stl_path),
        })
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "method": "trimesh (process=False, then geometric-only 1e-6mm coincident-vertex merge for "
                  "topology checks) -- independent of and methodologically distinct from "
                  "v0_1_mesh_checks.py's CadQuery/OCC-based checker. Full methodology and additional "
                  "checks (self-intersection, degenerate/duplicate faces, plate-separation, "
                  "classification safety) are in docs/V0.2_independent_audit_report.md.",
            "parts": rows,
        }, indent=2), encoding="utf-8")
    return rows


def _write_cross_slicer_matrix(out: pathlib.Path, universal_files: list):
    rows = []
    for slicer_name, _folder in SLICERS:
        for f in universal_files:
            rows.append({
                "slicer": slicer_name,
                "version_tested": "",
                "file": f.name,
                "import_without_errors": "NOT TESTED",
                "retains_original_dimensions": "NOT TESTED",
                "orientable_and_positionable": "NOT TESTED",
                "valid_layer_preview": "NOT TESTED",
                "no_unintended_missing_walls_or_fused_components": "NOT TESTED",
                "nozzle_or_resolution_feature_check": "NOT TESTED",
                "reason": "No slicer binary or GUI is installed or installable in this sandboxed "
                          "build environment (no slicer-vendor host is reachable on the network "
                          "allowlist, and no display beyond a bare Xvfb is present). Per the owner's "
                          "own release rule, this is recorded as NOT TESTED, not PASS, and "
                          "compatibility with this slicer is not claimed.",
            })
    out.mkdir(parents=True, exist_ok=True)
    csv_path = out / "cross_slicer_compatibility_matrix.csv"
    with open(csv_path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    md_lines = [
        "# Cross-slicer compatibility matrix",
        "",
        "**Every row below is NOT TESTED.** No slicer (Bambu Studio, OrcaSlicer, PrusaSlicer, "
        "Ultimaker Cura, or a resin slicer) is installed in this build environment, and none is "
        "reachable over its network egress allowlist (package registries and GitHub only). Per the "
        "owner's instruction (\"If a slicer is unavailable, mark it NOT TESTED rather than PASS\"), "
        "this matrix makes no compatibility claim for any slicer. The UNIVERSAL_STL files are "
        "standard binary STL (see UNIVERSAL_STL/README.md) and are expected to open in any "
        "mesh-capable slicer, but \"expected to\" is not a tested claim and must not be read as one.",
        "",
        "To close this out: open each file in `UNIVERSAL_STL/` in the actual target slicer, confirm "
        "import, dimensions (compare to `per_part_mesh_and_dimension_report.json`), orientation, and "
        "a valid layer preview, then record the exact application+version tested in this matrix.",
        "",
        "| Slicer | File | Status |",
        "|---|---|---|",
    ]
    for r in rows:
        md_lines.append(f"| {r['slicer']} | {r['file']} | NOT TESTED |")
    (out / "cross_slicer_compatibility_matrix.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return csv_path


def _write_pass_fail_reports(out: pathlib.Path):
    report = json.loads((V0_1_OUT / "print_readiness_report.json").read_text())
    commit = git_commit()

    v0 = {
        "report": "V0 mechanical-print PASS/FAIL (printability only -- no functional or scientific claim)",
        "git_commit": commit,
        "config": report["config"],
        "pass": report["v0_mechanical_print_pass"],
        "gates": {k: report["gates"][k] for k in report["v0_mechanical_gates"]},
        "release_rule_applied": "Do not mark the MH-100 mechanical prototype PRINT READY until the "
                                 "genuine printability and fit-related blockers are resolved. This "
                                 "report is PASS only if every gate above is PASS; it is not weakened "
                                 "to reach PASS.",
    }
    v1 = {
        "report": "V1 functional-fabrication PASS/FAIL (load-bearing/thermal/sealed-function claims)",
        "git_commit": commit,
        "config": report["config"],
        "pass": report["v1_interposer_fabrication_pass"],
        "gates": {k: report["gates"][k] for k in report["v1_functional_gates"]},
        "release_rule_applied": "This gate exists to make sure no automated run can silently start "
                                 "reporting PASS without a real engineering change (FEA, thermal-"
                                 "contact verification, fastener/clamp design) -- it is not satisfied "
                                 "by this release, by instruction, and pressure-system fabrication is "
                                 "not authorized by this package regardless of this gate's value.",
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "V0_mechanical_print_PASS_FAIL.json").write_text(json.dumps(v0, indent=2), encoding="utf-8")
    (out / "V1_functional_fabrication_PASS_FAIL.json").write_text(json.dumps(v1, indent=2), encoding="utf-8")
    return v0, v1


def build(out=V0_2_OUT):
    """Idempotent: safe to re-run. Reads the already-verified outputs/prototype_v0_1/ package and the
    live print_readiness_report; writes nothing back into prototype_v0_1/."""
    out = pathlib.Path(out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    p, parts = V.v0_parts(**CONFIG)
    readiness = json.loads((V0_1_OUT / "print_readiness_report.json").read_text())
    mesh_fail_parts = set(readiness["excluded_mesh_fail_parts"])
    all_print_only_parts = [x for x in parts if C.print_category(x.name) == C.PRINT_ONLY]
    approved_parts = [x for x in all_print_only_parts if x.name not in mesh_fail_parts]
    commit = git_commit()
    excluded_note = (", ".join(sorted(mesh_fail_parts)) if mesh_fail_parts else "NONE")

    # --- UNIVERSAL_STL/ + STEP_REFERENCE/: re-package the already-verified V0.1 files, not a re-export ---
    universal_dir = out / "UNIVERSAL_STL"
    step_dir = out / "STEP_REFERENCE"
    universal_dir.mkdir()
    step_dir.mkdir()
    universal_files, step_files = [], []
    for part in sorted(approved_parts, key=lambda x: x.name):
        src_stl = V0_1_OUT / C.PRINT_ONLY / "stl" / f"{part.name}.stl"
        src_step = V0_1_OUT / C.PRINT_ONLY / "step" / f"{part.name}.step"
        dst_stl = universal_dir / f"{part.name}_V0.2.stl"
        dst_step = step_dir / f"{part.name}_V0.2.step"
        shutil.copy2(src_stl, dst_stl)
        shutil.copy2(src_step, dst_step)
        universal_files.append(dst_stl)
        step_files.append(dst_step)

    (universal_dir / "README.md").write_text(
        "# UNIVERSAL_STL\n\n"
        "One standard binary STL per printable component, printer-independent mesh geometry only -- "
        "no machine-specific supports, G-code, or proprietary printer settings embedded. Units are "
        "millimeters (STL itself stores no unit; this is documented here and in the manifest because "
        "the format cannot carry it). Naming: `<part_name>_V0.2.stl`; the revision/commit each file "
        "was generated from is in `print_manifest_hashed.csv` and `MANIFEST_V0.2.json` in this "
        "package's root.\n\n"
        "These files are byte-identical to the independently re-verified files in "
        "`outputs/prototype_v0_1/PRINT_ONLY/stl/` (see `docs/V0.2_independent_audit_report.md`) -- "
        "this folder re-packages them under the owner-requested universal-deliverable layout; it does "
        "not re-export or alter the geometry.\n\n"
        f"Excluded from this regeneration because of actual mesh-check failures: {excluded_note}. "
        "If NONE, all PRINT_ONLY parts have valid meshes, but slicer verification remains open. "
        "See V0_mechanical_print_PASS_FAIL.json.\n",
        encoding="utf-8")
    (step_dir / "README.md").write_text(
        "# STEP_REFERENCE\n\nAuthoritative exact geometry (not tessellated) matching each file in "
        "UNIVERSAL_STL/ 1:1 by name, for dimensional reference and re-slicing at a different "
        "tolerance if ever needed. Source: live CadQuery/OCC parametric model, same generation run "
        "as UNIVERSAL_STL/ (see MANIFEST_V0.2.json for the shared commit and timestamp).\n",
        encoding="utf-8")

    # --- BAMBU_STUDIO/ + OTHER_SLICERS/: honest, untested preparation notes only -- no fabricated project files ---
    prep_note = (
        "No slicer project file is included here. {name} is not installed in this build environment "
        "and no compatibility claim is made for it (see cross_slicer_compatibility_matrix.md in this "
        "package's root -- every slicer is marked NOT TESTED). What this folder provides instead: the "
        "already-independently-verified UNIVERSAL_STL files are standard binary STL and should open "
        "directly via File > Import in {name}; the recommended print orientation and support guidance "
        "already computed per-part (overhang heuristic) is in "
        "outputs/prototype_v0_1/print_readiness_report.md. Open each file, confirm import, scale "
        "(compare to per_part_mesh_and_dimension_report.json), orientation, and a valid layer preview "
        "yourself, then record the result in cross_slicer_compatibility_matrix.{{csv,md}}.\n"
    )
    bambu_dir = out / "BAMBU_STUDIO"
    bambu_dir.mkdir()
    (bambu_dir / "README.md").write_text(prep_note.format(name="Bambu Studio"), encoding="utf-8")
    other_dir = out / "OTHER_SLICERS"
    other_dir.mkdir()
    other_slicer_files = [
        ("OrcaSlicer.md", "OrcaSlicer"),
        ("PrusaSlicer.md", "PrusaSlicer"),
        ("Ultimaker_Cura.md", "Ultimaker Cura"),
        ("resin_slicer.md", "a resin slicer (Chitubox/Lychee)"),
    ]
    for filename, slicer_name in other_slicer_files:
        (other_dir / filename).write_text(prep_note.format(name=slicer_name), encoding="utf-8")

    # Copies of separate fit-check dummies. These are NEVER silently promoted
    # to the universal PRINT_ONLY set: they retain MACHINE engineering class.
    from_dummy = V0_1_OUT / "FIT_CHECK_DUMMIES"
    to_dummy = out / "FIT_CHECK_DUMMIES"
    if from_dummy.exists():
        shutil.copytree(from_dummy, to_dummy)

    # --- manifest with file hashes + source commit ---
    files_sha256 = {}
    for f in universal_files + step_files:
        files_sha256[str(f.relative_to(out))] = _sha256(f)
    if to_dummy.exists():
        for f in sorted(to_dummy.rglob("*")):
            if f.is_file() and f.suffix.lower() in (".stl", ".step"):
                files_sha256[str(f.relative_to(out))] = _sha256(f)
    manifest = {
        "generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "git_commit_at_generation": commit,
        "source_v0_1_package": str(V0_1_OUT),
        "config": CONFIG,
        "n_universal_stl_files": len(universal_files),
        "n_step_reference_files": len(step_files),
        "n_fit_dummy_candidates": readiness.get("gates", {}).get("fit_dummy_mesh_checks", {}).get("n_candidate_machine_dummies", 0),
        "files_sha256": files_sha256,
        "excluded_from_universal_stl": sorted(mesh_fail_parts),
        "exclusion_reason": "mesh-check FAIL (thin wall below 0.8mm print threshold); not approved "
                             "for print -- see V0_mechanical_print_PASS_FAIL.json",
    }
    (out / "MANIFEST_V0.2.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    # --- per-part mesh-integrity + dimensional report: ALL 16 PRINT_ONLY parts, including the 2 FAILs,
    # since this report's purpose is verification/transparency, not "what ships" ---
    _independent_mesh_dimension_report(all_print_only_parts, out / "per_part_mesh_and_dimension_report.json")

    # --- cross-slicer compatibility matrix ---
    _write_cross_slicer_matrix(out, universal_files)

    # --- updated mechanical assembly instructions (copy forward the current, live-generated ones) ---
    assembly_dir = out / "ASSEMBLY_INSTRUCTIONS"
    assembly_dir.mkdir()
    shutil.copy2(V0_1_OUT / "assembly" / "assembly_manual.md", assembly_dir / "assembly_manual.md")
    shutil.copy2(V0_1_OUT / "assembly" / "fit_check_form.md", assembly_dir / "fit_check_form.md")

    # --- separate V0 / V1 PASS-FAIL reports ---
    _write_pass_fail_reports(out)

    # --- top-level README tying it together ---
    (out / "README.md").write_text(
        "# MH-100 V0.2 universal print package\n\n"
        f"Generated {manifest['generated_utc']} from commit `{commit}`, re-packaging the "
        "independently re-verified outputs/prototype_v0_1/ files (see "
        "`../../docs/V0.2_independent_audit_report.md` for the Phase 1 audit this follows).\n\n"
        "- `UNIVERSAL_STL/` -- printer-independent STL, one per approved part.\n"
        "- `STEP_REFERENCE/` -- matching authoritative (exact, non-tessellated) geometry.\n"
        "- `BAMBU_STUDIO/`, `OTHER_SLICERS/` -- preparation notes only; no slicer compatibility is "
        "claimed (see `cross_slicer_compatibility_matrix.md`: every slicer is NOT TESTED).\n"
        "- `MANIFEST_V0.2.json` -- file hashes, source commit, config, exclusions.\n"
        "- `per_part_mesh_and_dimension_report.json` -- independent (trimesh-based) mesh-integrity "
        "and dimensional re-check per part.\n"
        "- `cross_slicer_compatibility_matrix.{csv,md}` -- honest NOT TESTED matrix.\n"
        "- `FIT_CHECK_DUMMIES/` -- separate MACHINE-category nonfunctional print substitutes; never actual thermal, pressure, optical or preload hardware.\n"
        "- `ASSEMBLY_INSTRUCTIONS/` -- current assembly manual and fit-check form.\n"
        "- `V0_mechanical_print_PASS_FAIL.json`, `V1_functional_fabrication_PASS_FAIL.json` -- "
        "separate PASS/FAIL reports, as required.\n\n"
        f"Current mesh-check exclusions: {excluded_note}. See the current generated V0 mechanical gate "
        "report rather than the old Phase-1 audit for current revision status. "
        "**Pressure-system fabrication is not authorized by this package.**\n",
        encoding="utf-8")

    return out
