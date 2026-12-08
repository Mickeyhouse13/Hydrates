# Step 8 — paused: what is finished, what is open, how to resume

Paused on 2026-12-08 at the user's request. Nothing below is a lab result; every real-data check is still **PENDING** (see `STEP8_LAB_DATA_ACCEPTANCE.md`).

## Finished and merged to `main`
- Steps 1–7, including run-linked evidence (Step 5), front propagation (Step 6), conditions and rate-versus-subcooling comparison (Step 7; rail-based subcooling is the default, the fluid estimate is selectable and labelled provisional; every comparison row carries its source mode).
- Step 8 preparation (PR #29): acceptance checklist and one-session capture sheet, pixel-scale calculator (`mh100_app/scale_calibration.py`), and the independent verifier (`python -m mh100_app.lab_acceptance raman|calibrate|speed`), tested on synthetic stand-ins including cases that must fail.

## Open — needs the lab (the user)
1. One **untouched LabSpec `.txt` export** of one real spectrum (two columns: Raman shift in cm⁻¹, intensity), plus the **native LabSpec file** of the same spectrum (text export can omit acquisition metadata). Note the file names, the SHA-256 taken on the instrument PC before transfer, the LabSpec version, laser, grating, objective, acquisition time, accumulations, range, the PC clock offset, and the export dialog settings.
2. **Calibration image** from the planned objective, the target's pitch and its uncertainty, and the one-line calibration reference.
3. **Timestamped image sequence** (6–12 frames) with per-frame acquisition times (with UTC offset), the motion direction, and an **independent** reference speed with its uncertainty and method.
4. Ask the instrument owner which **LabSpec Methods / scripting / ActiveX** features are enabled, and whether a Method can export each finished spectrum as `.txt` to one fixed folder (HORIBA documents these features; whether this workstation has them is unknown).

## Open — needs Claude (when the files exist, or sooner if asked)
- Run the three checks and post the markdown result blocks, with the session notes, as a comment on issue #8; flip each status in `STEP8_LAB_DATA_ACCEPTANCE.md` only after the evidence is posted.
- **Watched-folder check (not yet in the checklist):** point `MH100_LIVE_RAMAN_WATCH_DIR` at the export folder, save a fresh spectrum there, and confirm it appears. Known limits of `LiveRaman` (`backend/mh100_app/adapters/live.py`): it shows only the newest `*.txt`; only if written within 120 s (`max_file_age_s`); it reads with the system default encoding, so a UTF-16 or Windows-1252 export may show nothing with no message (the Step 5 importer accepts UTF-8, UTF-16 and Windows-1252); its only time is the file's modification time; and it displays the spectrum without saving it to a run. Never validated against a real LabSpec export. Record the real acquisition time separately when importing.
- **Proposed hardening (not started):** make the watcher read the same encodings as the importer and report why a file was skipped (too old, unreadable, too few rows). Best done against the real export.
- Add the watched-folder check and a "native file kept" line to the checklist as their own Pending items.

## How to resume
Say "resume Step 8" and attach the files and session notes. Start with check 1 (one real export) and the watched-folder test; the calibration image and motion sequence are separate imaging checks and can follow.

Scope reminder: read-only analysis of saved files; nothing here commands a pump, pressure controller, TEC, laser, camera or spectrometer.
