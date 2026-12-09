# LabSpec 6 integration: findings and plan

Status: **live Raman and camera images through LabSpec's Auto save folder** (route 1 below), read in LabSpec's
own LS6 format (decoded by this app, see *Reading LS6* below) or as TXT. Any control of LabSpec is not built. Spectra can also still be imported by hand
(Raman & Microscope › Raman spectra › Import LabSpec export). Nothing in LabSpec is changed and no LabSpec
function is called: the app only reads files LabSpec writes.

## Setting up live Raman

1. In LabSpec 6: Acquisition › **Tags & Auto Save**. Tick *Auto save* **Data** and **Video**, and keep **Data format**
   at **LS6** (recommended) or choose TXT. Pick the main data folder with the **folder button** beside the box (the
   box itself does not take typing). LS6 records the position unit, the scan's start time and duration (so each point
   of a depth scan gets its own time) and the camera image with its field of view in µm; TXT records none of these.
   The card says which format LabSpec is actually saving in once the first file arrives (*Format confirmed: LS6*):
   LabSpec writes its settings file only when it closes, so the files are the only reliable sign.
2. In the app, **Raman & Microscope › LabSpec 6 integration**: enter your own Auto save folder (the same one
   set in LabSpec), confirm cm⁻¹, Save. The card also shows LabSpec's last saved Auto save folder, read from
   `C:\Horiba\LabSpec_6_*\Parameters\COMMON\OLLabSpec.bin`, with a **Use this** button. It is only a
   suggestion: LabSpec is shared by several users and that file holds whoever saved last (and is only rewritten
   when LabSpec closes), so the app never starts watching it on its own.
   The badge turns green: *Connected: watching the auto-save folder*.
3. Start a run. Every acquisition LabSpec saves from then on is shown as the *Latest LabSpec spectrum* (and the
   *Latest camera image*) and saved to that run. With no run recording, they are shown but not saved.
   **Import files already in this folder** saves what was there before watching started into the selected run
   (or the recording one); nothing already saved to that run is saved twice.

How it behaves (`backend/mh100_app/labspec_watch.py`):
- Reads `.l6s`, `.l6m`, `.txt` (spectra) and `.l6v`, `.jpg`, `.png`, `.tif` (camera images) under the folder,
  up to five levels deep (Project \ Sample \ Site), every 2 s.
- Only files written after watching starts are read, so old data never floods a run.
- A file is read once its size and time have stopped changing, so a half-written export is never parsed.
- A single spectrum becomes one record; a scan becomes one record per point, with its position, axis (X/Y/Z) and,
  from LS6, its unit (µm); the original file is kept once, unchanged.
- Acquisition time, LS6, single spectrum: the middle of the exposure, "Acquired" (which LabSpec stamps as the exposure
  ends) minus half its "Full time" (`labspec_end_minus_half_full_time`). For a scan, "Acquired" is the scan's start, and
  point *i* of *N* gets
  start + (i + ½) × duration / N, where the duration is start-to-file-written when that agrees with LabSpec's
  "Full time", else "Full time" (`labspec_start_to_file_written` / `labspec_start_plus_full_time`). TXT: the time
  LabSpec wrote the file, for every point (`labspec_file_written`). None of these is a hardware trigger time.
- A camera image is saved beside the run's spectra, linked to the spectrum from the same-named LabSpec file (else the
  one taken within 60 s). `.l6v` and TIFF are kept as they are and shown as PNG.
- Map colour profiles and other exports under 100 points are skipped, with the reason in *Activity*.
- The same file content is never saved to a run twice.

Checked on the lab PC against a real export (`water co2 at 300 psi_01.txt`, 11 spectra x 10 912 points):
all 11 saved to a recording run, each with its position; the live view showed the spectrum.

The sections below record what was found on the lab PC, read-only, before this was built.

Sources: the installed software (`C:\Horiba\LabSpec_6_8_2`), the LabSpec 6.8 Reference Manual
(HORIBA, 12/16/2024, 151 pages), and existing LabSpec files on the lab PC (Desktop `Data_Erfan`, 267 `.l6s`/`.l6m`
files and 17 `.txt` exports).

## What is installed

| Item | Found |
|---|---|
| Version in use | LabSpec 6.8.2 (`C:\Horiba\LabSpec_6_8_2`, process `LabSpec64`); 6.4.2 and 6.8.1 are also present |
| Executables | `LabSpec64.exe`, `LabSpec.exe`, `OLServer32.exe`, `OLLabServer.exe`, `OLExtern32.exe`, `OLInit.exe` |
| Automation | ActiveX control `NFActiveX.ocx` / `NFActiveX.dll` (`REG64\COMMON`, `Register\Common`); VBS scripts (`SCRIPTS`, `SERVICE\*.vbs`, `macros`) |
| Registry | `HKLM\SOFTWARE\Jobin Yvon`, `HKLM\SOFTWARE\WOW6432Node\HORIBA Scientific` |
| Drivers | `C:\Program Files\HORIBA Scientific\Drivers` |

The spectrometer, camera and stage are driven by LabSpec itself, not over a serial protocol the app could
open. The app must go through LabSpec (files or its automation interface), never around it.

## Ways LabSpec 6 can hand data to the app (manual)

1. **Auto save** (Acquisition › Tags & Auto Save, manual p. 51 and p. 57). Every new acquisition is written
   as soon as it is created, to `Data folder \ Project \ Sample \ Site`, in the file format chosen there.
   Videos can be auto-saved too. This is the least intrusive route: the app watches that folder and reads
   new files. Nothing is sent to LabSpec.
2. **Batch export** (File menu, p. 44). Saves all open data to a folder as LS6, LS5, SPC or **TXT**.
   "Order x axis" makes text files always low-to-high in Raman shift (p. 45).
3. **Trigger script** (Processing › Scripts, p. 103). A VBS program LabSpec runs before or after each
   acquisition. It could save a TXT export and a small "done" marker for the app to pick up, giving a
   definite end-of-acquisition signal.
4. **ActiveX** (p. 28, p. 100). "Allows LabSpec6's functionality to be called remotely from third party
   software." Needs the LabStore application *Script ActiveX* enabled. The command reference is the LabSpec
   Automation on-line help (Scripts › Help), not in this manual. This is the only route that can *start*
   acquisitions, so it needs the most care (laser, shutter, stage).

Recommended order: 1 (watch the auto-save folder, read-only), then 3 if a reliable end-of-acquisition signal
is needed, then 4 only for controlled acquisitions with explicit operator confirmation.

## File formats seen on this PC

### `.txt`, single spectrum (accepted today)
Two columns, Raman shift then intensity, tab-separated. The current importer reads it.

### `.txt`, array export: depth or line scan (14 of 17 real files; read by the watch folder, explained by the manual import)

```
<empty>  10.28   10.81   ...  4199.77      row 1: Raman shift axis (cm-1), first cell empty
-200     166     167.99  ...               each next row: one spectrum; first cell = scan position
-180     150     150.00  ...
...
```

Examples: `water co2 at 300 psi_01.txt` (11 spectra x 10 912 points, positions -200 to 0 in steps of 20),
`1200 micron away from the first spot_01.txt` (6 spectra, positions -1480 to -1430), `D_01.txt`
(11 spectra x 896 points, first cells 400, 500, 600 ...). The unit of the first column is not in the file;
LabSpec shows it in the data's axis information (`.l6s`), so the importer must ask the operator.

### `.txt` that is not a spectrum
`Blue map.txt`, `Green map.txt`, `Red map.txt`: two columns from -1000 to about 1500, 50 rows: map colour
profiles. The watch folder skips them (under 100 points). The manual importer still accepts them as spectra
once the operator ticks "column one is Raman shift".

### `.l6s` / `.l6m` / `.l6v` (LabSpec native, binary): read by `backend/mh100_app/ls6.py`

HORIBA does not document the layout. Worked out from the files on this PC:
- Magic `LabSpec6`, then records: an 8-byte key whose bytes 4-7 are `?? 7f 00 00` (the first four are a tag such as
  `typm`, `uni|`, `temx`, `namm`), an 8-byte value, then 8 bytes (type code, id) before the next key.
- Arrays (little-endian float32) sit inline between a record and the next record's type/id.
- An axis is labelled by the `typm` (name: `Spectr`, `X`, `Y`, `Z`) and `uni|` (unit: `1/cm`, `µm`, `Cnt`) records
  just before it.
- Spectra: one strictly increasing spectral axis of M values and one intensity block of N × M values, row by row.
- Scans: an N-value position array named X, Y or Z, unit µm.
- Text: `Acquired\0dd.mm.yyyy hh:mm:ss` (local time) and "Full time", whose label names its format: `Full time(mm:ss)`
  and, for scans over an hour, `Full time(hh:mm)` follow text such as `1:19`; `Full time(s)` follows a float64 of seconds
  in the record just before it. On this PC a single spectrum's file is written ~1 s after "Acquired" (so it marks the
  end), a scan's about one "Full time" after it (so it marks the start).
- Older files put a scan's positions straight after its `uni|` record, with no record of their own.
- Camera image `.l6v`: X and Y axes (µm, W and H values) and W × H pixels of 4 bytes (blue, green, red, unused);
  784 × 688 px on this camera.

Checked: all 356 `.l6s`/`.l6m`/`.l6v` files under `Data_Erfan` read in 2.8 s. Every scan that also has a TXT export
(`water co2 at 300 psi_01`, `1200 micron away…`, `AAO 10 nm…`, `100X_01`, `AAO_10 nm_03`) gives the same axis,
positions and intensities as that export, to its rounding. The decoded camera image shows the 532 nm spot on the
capillary. All 34 line/depth scans give positions in µm and a time per point, and all 221 spectra files their
"Full time". Two 2-D XY maps (`A20_CsMAFA…_02/_03`) are refused with a reason: only 1-D (line or depth) scans are read.
Anything that does not fit is refused with the reason in *Activity*, never imported half-read.

## Depth-scan view

Raman & Microscope › Raman spectra › **Depth scan** shows a scan as one heatmap: position (rows, with axis and
unit) against Raman shift (columns), counts as colour (one hue, light to dark). Band windows (O–H, CO₂, CH₄), a log
scale and per-spectrum scaling are available; the colour range is the 0.5–99.5 % of values so a cosmic-ray spike
cannot wash the scan out. A spectrum with more than 1 500 points in view is shown as 1 500 columns, each the mean of
its points (so a narrow band is never skipped), and the panel says so; a band window shows every point. Hovering gives position, shift, counts and time; clicking a row opens that spectrum. The
camera image LabSpec saved with the scan is shown beside it. Data: `GET /api/raman-peaks/runs/{run}/scans?lo=&hi=`.

## Next steps

1. Take one single-spectrum acquisition and one depth scan during a run with LabSpec auto-saving LS6 and Video to your
   folder. This confirms LabSpec's own auto-saved files, which may differ slightly from the saved files checked so far.
2. 2-D XY maps (two position axes).
3. ActiveX, only for controlled acquisitions with explicit operator confirmation.
