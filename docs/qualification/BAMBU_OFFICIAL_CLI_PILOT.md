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
