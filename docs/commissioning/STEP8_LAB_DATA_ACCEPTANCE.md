# Step 8 — lab-data acceptance checklist (Raman import, image calibration, known-speed recovery)

Status of every real-data check: **PENDING** until the files below exist. Nothing in this document is a result. The software side (importer, Run Analysis, comparison, run package) is merged and tested on synthetic data only; these checks decide whether it also works on the instrument's real files.

Scope: read-only analysis of saved files. Nothing here sends a command to a pump, pressure controller, TEC, laser, camera or spectrometer. Part of the broader commissioning list in issue #8.

| # | Check | Needs from the lab | Status | Result recorded |
|---|---|---|---|---|
| 1 | Raman import: plotted values equal the source; the package keeps the original file | one untouched LabSpec text export | **PENDING** | — |
| 2 | Image calibration: µm/px from a target of known spacing, saved with scale, uncertainty and reference | calibration image from the planned objective, target pitch and its uncertainty | **PENDING** | — |
| 3 | Known-speed recovery: fitted rate vs an independent displacement reference; reopen; points and frames trace back | timestamped image sequence, independent reference speed, the calibration from check 2 | **PENDING** | — |

Subcooling defaults to the **rail** temperature (measured at the rail, not in the fluid). The fluid-temperature estimate (rail + 0.34 ± 0.08 K) stays selectable and is provisional until validated. Neither is part of these three checks; they only fix which basis the first comparison uses.

## One microscope session — what to collect

Do all three in one sitting with **one fixed optical configuration** (objective, camera, adapter, zoom, binning, ROI). Changing any of them between the calibration image and the sequence invalidates the scale.

### File 1 — untouched LabSpec text export

Export the spectrum as plain text (two columns: Raman shift in cm⁻¹, then intensity; decimal point, not comma) with the header lines LabSpec writes. Do not open it in Excel or a text editor and re-save; copy the file as-is. A known-peak reference (for example silicon near 520 cm⁻¹) is a good first spectrum because the peak position can be checked by eye; use whatever reference you can state.

Capture, in the session notes next to the file:
- exact file name, and its SHA-256 computed on the instrument PC **before** transfer (Windows: `certutil -hashfile <file> SHA256`);
- LabSpec version, spectrometer, laser wavelength, grating, objective, acquisition time, accumulations, spectral range (these should also appear in the file header; note any that do not);
- sample / target description, capillary or slide ID, spot location if known;
- acquisition date and time as the instrument PC shows it, the PC's UTC offset, and how far that clock is from a reference clock (phone or network time) at the start of the session;
- the export dialog settings (delimiter, header included yes/no) and the file's size.

### File 2 — calibration image from the planned objective

Image a stage micrometer or graticule of **known pitch** at the same focus plane you will use for the capillary. Save the original PNG or JPEG straight from the camera software. TIFF is not accepted by the Step 5 import; if the camera saves TIFF, also save a PNG export and record that you did. No screenshot, crop, resize or digital zoom.

Capture:
- target name, serial number, certificate, the **pitch** (µm between consecutive ticks) and its **stated uncertainty** (µm); if there is no certificate, say so and give your reading uncertainty;
- objective (maker, magnification, NA, working distance), camera model, any adapter or tube lens, binning, ROI, and image size in pixels; exposure and gain;
- date, room temperature, who marked the ticks, and which ticks (first to last) will be marked;
- the **calibration reference** text you will type into the app, in one line: target, certificate or serial, objective, date (for example "stage micrometer SN…, 10 µm pitch, x20, 2026-03-03").

Risk to note, not to assume away: a target in air can give a different scale than the same field seen through a water-filled capillary wall. If you can, add one image of a feature of known size inside or through the capillary (its outer diameter, for instance) as a cross-check, and record its known size.

### File 3 — timestamped image sequence with an independent displacement reference

Move a feature a **known distance at a known, independent rate** with the same optical configuration: for example a stage micrometer translated by a motorised or micrometer-driven stage. The reference must not come from the images (a stage encoder, micrometer readings with a clock, or a measured start and end position over a measured time).

Capture:
- 6 to 12 frames, original files with their original names, at a steady interval; keep the camera and the field of view fixed, and move only the target;
- **acquisition time of every frame** (from the camera software's own log or the file metadata; say which) with its UTC offset, and the clock offset check from File 1; the app takes these as operator-entered times, so write them down before you leave the session;
- direction of motion relative to the image axes (left to right, or the angle), start and end positions, and total displacement in µm;
- the **reference speed in µm/s and its uncertainty**, and exactly how it was obtained (device, setting, readout, timing method);
- whether the same objective and camera settings as File 2 were used, which is required for the scale to apply.

## Metadata summary (what the app stores vs what you must keep)

| App stores with the evidence | You keep in the session notes |
|---|---|
| original bytes and SHA-256 of each file, original file name | the SHA-256 computed on the instrument PC before transfer |
| acquisition time per frame (entered by the operator, with UTC offset) | where each time came from and the clock offset |
| µm/px, its uncertainty and calibration reference, if you enter all three | the target certificate, pitch uncertainty, who marked which ticks |
| front marks (pixel position), onset, axis, shared-reference declaration | the displacement and speed reference and how it was measured |
| the LabSpec header lines, verbatim | the export dialog settings and the PC clock check |

## Procedure once the files exist

Run the app against a data folder you can keep (a saved run, so it can be reopened and packaged), or use an existing finished run. Use the normal Run Analysis workflow; the tools below only check the results independently.

1. **Raman.** Import the file on the Raman page. The plot is drawn from the saved CSV that the tool below compares to the source, so also confirm by eye that the plotted axis range and the position of one known peak match the source file (the plot has no point read-out). Download the run package, then:
   ```bash
   PYTHONPATH=backend python -m mh100_app.lab_acceptance raman --export <original.txt> --package <run_package.zip> --markdown
   ```
   Passes when the package holds the original file byte-for-byte, the saved wavenumber and intensity equal the source exactly, and the header lines are kept as stated.
2. **Calibration.** Write the marked tick pixel positions to a JSON file (`points_px`, `pitch_um`, `pitch_sigma_um`, `reference`), then:
   ```bash
   PYTHONPATH=backend python -m mh100_app.lab_acceptance calibrate --marks marks.json --expected-um-per-px <nominal> --markdown
   ```
   Reports µm/px with its uncertainty split into marking scatter and the target's own uncertainty. Passes when a calibration reference is stated and the scale agrees with the objective's nominal value within 2σ (omit `--expected-um-per-px` if there is no nominal value). Then enter the three values as the frame calibration when importing the sequence.
3. **Known speed.** Import the sequence with the acquisition times and that calibration, mark the front (or the feature edge) on every frame in Live Imaging, declare the shared reference in Run Analysis, choose the interval, save the analysis, **reopen it from the finished run** (the link on the saved analysis), save the reopened JSON, download the package, then:
   ```bash
   curl -s <app>/api/portal/runs/<run>/front-analyses > reopened.json
   PYTHONPATH=backend python -m mh100_app.lab_acceptance speed --package <run_package.zip> --reference ref.json --frames-dir <folder of original frames> --expected-um-per-px <from check 2> --reopened reopened.json --markdown
   ```
   `ref.json` is `{"speed_um_s": …, "speed_sigma_um_s": …, "method": "…"}`. Passes when the fitted rate is within 2 combined standard uncertainties of the reference (the difference, its percentage and both uncertainties are reported either way), the scale, uncertainty and reference are recorded in the analysis, the exported points equal the analysis, every fit frame in the package is byte-identical to the file you provided, and the reopened analysis equals the exported one.

A FAIL is a finding, not a retry: record it as it is, with the numbers, and decide whether the cause is the software, the marking, the reference, or the optical set-up before repeating anything.

## Recording results

Each run of the tools prints a markdown block. Post the three blocks, with the session notes (file names, hashes, instrument and optics metadata, reference), as a comment on the commissioning issue (#8), and update the status column above from PENDING to PASS or FAIL in a follow-up commit. Do not edit a status without the posted evidence.

## Limits

- The calibration is a scale along the marked line only. Perpendicular scale and lens distortion are not tested; the sequence check recovers speed along one axis.
- "Shared spatial reference" is still your declaration: the camera, stage and capillary must not have moved between frames except for the moving target.
- The 2σ acceptance rule is a stated criterion for this check, not a validation of the instrument for hydrate kinetics.
