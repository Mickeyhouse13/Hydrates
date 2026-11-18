# Official Bambu Studio AppImage CLI import pilot — NOT print certification

A controlled GitHub Actions pilot downloads the official BambuStudio Ubuntu 24.04
AppImage version 2.9.1 (release 2026-11-03) from Bambu Lab's official GitHub
release and checks the published asset SHA-256:

- Version: v02.09.01.70
- SHA256: 668dabb1be53c758189ed6bc89935285dea5e0af46216546b1bafd6882e9aff0
- Official asset: https://github.com/bambulab/BambuStudio/releases/tag/v02.09.01.70
- Vendor CLI documentation: https://github.com/bambulab/BambuStudio/wiki/Command-Line-Usage

The pilot runs genuine Bambu Studio CLI --help / --info on a calibration coupon
and base STL under a virtual Linux display. It intentionally does not substitute
a guessed machine preset or produce G-code. A real Bambu GUI slice and physical
measurement are still needed on the selected NYU machine. CLI import does not
test the 7 unsliced plate arrangements, supports, layer integrity, print quality,
materials or feature preservation.

Use the workflow's GitHub logs to establish what ACTUALLY executed; this file
is not a PASS claim and does not assert the pilot will work before CI executes.
Workflow: .github/workflows/bambu-official-cli-pilot.yml

**All physical printing and methane safety approvals remain ungranted.**


## Expanded independent run

The pilot was extended to all 16 universal V0.2 part STLs and the calibration
coupon. The new script independently checks each STL hash against the committed
handoff manifest and checks for an actual Bambu Studio exported sliced 3MF
with nonempty embedded G-code and XY extrusion moves. Each output is discarded
after inspection; the artifact contains only reproducible CSV/JSON diagnostics
and the sample vendor profile hashes.

This is REAL Bambu Studio CLI slicing, but the machine/process/filament JSON
files are example configs linked from Bambu Lab's official CLI wiki, not
selected or verified NYU printer parameters. Even 17/17 CLI PASS would NOT
establish every small feature, support requirement or dimensional tolerance.
Actual Bambu Studio GUI layer preview on the NYU printer and physical coupon
measurements must still be performed. An attempted CLI launch with missing
dependencies was a software-host failure and is not an STL finding.

Script: scripts/validate_bambu_vendor_cli.py

Final verdict is read from the workflow artifacts, not inferred from this
documentation; this text never substitutes for measured evidence.


## Observed native CLI coupon result (2026-11-18)

GitHub Actions run https://github.com/niwamanyanoah13/Hydrates/actions/runs/44374103074 (source commit 5d871beb3438fe7404b45fb94a8a49d43cdab42f) **completed successfully** using the SHA-256-verified official BambuStudio 2.9.1 Linux AppImage. The original calibration-coupon STL was imported; the vendor wiki example full machine/process/filament JSONs were loaded; the real --slice 0 CLI command returned exit 0 and produced a temporary, valid 124747-byte 3MF containing Metadata/plate_1.gcode and its MD5 entry. The temporary sliced 3MF was **discarded**, not published as printer-ready G-code.

The CLI log also reports a nonfatal "Invalid T command (T65535)" and Wayland/GLFW headless graphics warnings. These must not be interpreted as a clean machine toolpath-validation result. Manufacturer sample configuration is NOT the unknown NYU Bambu printer model. Thus this is **coupon software slicing demonstrated**, with exact physical printer profile, full part/plate toolpath fidelity and hardware acceptance still NOT TESTED.

Follow-up 17-file audit source revision: bd59d59f3c40adc2ef1312f6cc43c26da920cd04; its independent workflow outcome must be checked separately. No claim of 17/17 native Bambu slicing is made before that run reports.
