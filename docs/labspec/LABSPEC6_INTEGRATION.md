# LabSpec 6 integration: findings and plan

Status: **live Raman through LabSpec's Auto save folder** (route 1 below). The microscope (route for images)
and any control of LabSpec are not built yet. Spectra can also still be imported by hand
(Raman & Microscope › Raman spectra › Import LabSpec export). Nothing in LabSpec is changed and no LabSpec
function is called: the app only reads files LabSpec writes.

## Setting up live Raman

1. In LabSpec 6: Acquisition › **Tags & Auto Save**. Tick *Auto save data* and set **Data format** to **TXT**.
   LS6 (`.l6s`) is HORIBA's own binary format, which the app cannot read: while LabSpec saves LS6 the card shows
   an orange notice saying which setting to change.
2. In the app, **Raman & Microscope › LabSpec 6 integration**: enter your own Auto save folder (the same one
   set in LabSpec), confirm cm⁻¹, Save. The card also shows LabSpec's last saved Auto save folder, read from
   `C:\Horiba\LabSpec_6_*\Parameters\COMMON\OLLabSpec.bin`, with a **Use this** button. It is only a
   suggestion: LabSpec is shared by several users and that file holds whoever saved last (and is only rewritten
   when LabSpec closes), so the app never starts watching it on its own.
   The badge turns green: *Connected: watching the auto-save folder*.
3. Start a run. Every acquisition LabSpec saves from then on is shown as the *Latest LabSpec spectrum* and
   saved to that run. With no run recording, spectra are shown but not saved.

How it behaves (`backend/mh100_app/labspec_watch.py`):
- Reads `.txt` files under the folder, up to five levels deep (Project \ Sample \ Site), every 2 s.
- Only files written after watching starts are read, so old data never floods a run.
- A file is read once its size and time have stopped changing, so a half-written export is never parsed.
- A single spectrum becomes one record; a scan (one spectrum per row) becomes one record per row, with its
  position in the record (unit not stated by LabSpec), and the original file is kept once, unchanged.
- Acquisition time is the time LabSpec wrote the file, labelled `labspec_file_written`; it is not a hardware
  trigger time.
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

### `.l6s` / `.l6m` (LabSpec native, binary)
Starts with the ASCII magic `LabSpec6` then tagged blocks. Visible tags in a spectrum file include `typm`,
`itl`, `film`, `axi`, `uni` and the strings `Spectrum`, `Intens`, `Cnt`, and the title in UTF-16
(e.g. "after 5min CO2 next to water layer before cooling"). The layout is not documented; reading it
directly is possible but fragile. Prefer TXT from Auto save or Batch export, or `.spc` (a published format).

## Next steps

1. Set LabSpec's Auto save to TXT and point the app at its folder (above), then take one single-spectrum
   acquisition and one scan during a run. This confirms LabSpec's own auto-saved files, which may differ
   slightly from the File › Save As exports checked so far.
2. Microscope images: LabSpec's video auto-save (same Tags & Auto Save page) saves an image with each
   acquisition; read those the same way and attach each to its spectrum.
3. Ask for the position unit of a scan once per file (µm for depth and line scans is likely, but not stated).
4. ActiveX, only for controlled acquisitions with explicit operator confirmation.
