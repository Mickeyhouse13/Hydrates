#!/usr/bin/env python3
"""Independent PrusaSlicer CLI smoke test; never a print or pressure approval."""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "outputs/prototype_v0_2/BAMBU_HANDOFF"
MOVE = re.compile(r"^\s*G1(?:\s|$)")
XY = re.compile(r"(?:^|\s)[XY][+-]?(?:\d+(?:\.\d*)?|\.\d+)")
E = re.compile(r"(?:^|\s)E[+-]?(?:\d+(?:\.\d*)?|\.\d+)")


def count_xy_extrusion_moves(gcode: str) -> int:
    """A positive count proves some toolpath was generated; not feature fidelity."""
    return sum(bool(MOVE.match(line) and XY.search(line) and E.search(line))
               for raw in gcode.splitlines() if (line := raw.split(";", 1)[0]))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(output: Path, slicer: str) -> bool:
    output.mkdir(parents=True, exist_ok=True)
    if not shutil.which(slicer):
        raise RuntimeError("Missing independent slicer: " + slicer)
    version_run = subprocess.run([slicer, "--help"], text=True, capture_output=True,
                                 timeout=30, check=False)
    version = (version_run.stdout + version_run.stderr).strip().splitlines()[0][:500]
    assert "PrusaSlicer" in version, f"Unexpected slicer response: {version}"
    manifest = json.loads((PKG / "HANDOFF_MANIFEST.json").read_text())
    assert manifest["universal_stl_count"] == 16
    assert manifest["real_bambu_slicer_checked"] is False
    parts = sorted((PKG / "UNIVERSAL_STL").glob("*.stl"))
    coupon = PKG / "CALIBRATION_COUPON/MH100_FDM_Fit_Coupon.stl"
    assert len(parts) == 16 and coupon.is_file()
    rows = []
    with tempfile.TemporaryDirectory(prefix="mh100-v02-cli-") as directory:
        for number, part in enumerate([coupon, *parts], 1):
            relative = part.relative_to(PKG).as_posix()
            expected_sha = manifest["sha256_by_relative_path"][relative]
            assert expected_sha == sha(part), "Manifest/file mismatch: " + relative
            gcode_path = Path(directory) / f"{number:02d}.gcode"
            cmd = [slicer, "--export-gcode", "--nozzle-diameter", "0.4",
                   "--layer-height", "0.2", "--first-layer-height", "0.2",
                   "--perimeters", "2", "--fill-density", "15%", "--skirts", "0",
                   "--output", str(gcode_path), str(part)]
            try:
                result = subprocess.run(cmd, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, text=True,
                                        timeout=180, check=False)
                exists = gcode_path.is_file() and gcode_path.stat().st_size > 200
                gcode = gcode_path.read_text(errors="replace") if exists else ""
                moves = count_xy_extrusion_moves(gcode)
                ok = result.returncode == 0 and exists and moves > 0
                diagnostic = f"exit={result.returncode}; XY-extrusion-moves={moves}; "
                diagnostic += (result.stdout or "")[-1200:]
            except subprocess.TimeoutExpired:
                moves, ok, diagnostic = 0, False, "Timeout after 180 seconds"
            status = "CLI_TOOLPATH_ONLY" if ok else "ERROR"
            rows.append({
                "stl": relative, "sha256": expected_sha, "slicer": "PrusaSlicer CLI",
                "slicer_version": version, "generic_nozzle_mm": 0.4,
                "generic_layer_mm": 0.2, "profile": "GENERIC_NOT_PRINTER_SPECIFIC",
                "extruding_xy_moves": moves, "cli_result": status,
                "bambu_gui_preview": "NOT TESTED",
                "physical_printer_fit": "NOT TESTED",
                "diagnostics": diagnostic.replace("\n", " ")[:1500],
            })
            print(f"{number}/17 {part.name}: {status}", flush=True)
    with (output / "per_part_report.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    failures = [x["stl"] for x in rows if x["cli_result"] != "CLI_TOOLPATH_ONLY"]
    summary = {
        "project": "MH-100 V0.2",
        "time_utc": datetime.now(timezone.utc).isoformat(),
        "slicer_version": version,
        "attempted": 17, "cli_toolpaths_generated": 17 - len(failures),
        "failed_files": failures, "bambu_studio_gui_review": "NOT TESTED",
        "nozzle_feature_fidelity": "NOT TESTED", "real_printer": "NOT TESTED",
        "v0_physical_print_released": False, "v1_functional_released": False,
        "methane_pressure_qualified": False,
        "interpretation": "CLI toolpath generation does not establish per-feature fidelity, supports, Bambu profile compatibility or physical printing. Temporary G-code was deleted.",
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return not failures


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--slicer", default="prusa-slicer")
    args = parser.parse_args()
    return 0 if run(args.output, args.slicer) else 1


if __name__ == "__main__":
    raise SystemExit(main())
