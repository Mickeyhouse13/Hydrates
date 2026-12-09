# LabSpec 6 integration: findings and plan

Status: **not connected.** Spectra reach the app as LabSpec text exports imported into a run
(Raman & Microscope › Raman spectra › Import LabSpec export). This note records what was found on the
lab PC, read-only, so the direct connection can be built on facts. Nothing in LabSpec was changed and no
LabSpec function was called.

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

### `.txt`, array export: depth or line scan (**rejected today**, 14 of 17 real files)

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
profiles. The importer currently accepts them as spectra once the operator ticks "column one is Raman shift".
It should warn when the x range runs below 0 cm-1 or the point count is this small.

### `.l6s` / `.l6m` (LabSpec native, binary)
Starts with the ASCII magic `LabSpec6` then tagged blocks. Visible tags in a spectrum file include `typm`,
`itl`, `film`, `axi`, `uni` and the strings `Spectrum`, `Intens`, `Cnt`, and the title in UTF-16
(e.g. "after 5min CO2 next to water layer before cooling"). The layout is not documented; reading it
directly is possible but fragile. Prefer TXT from Auto save or Batch export, or `.spc` (a published format).

## Next steps

1. Export one spectrum from LabSpec 6 as TXT (File › Save As › Text, or Batch export › TXT) and import it into
   a run on Raman & Microscope. This confirms the single-spectrum path end to end.
2. Teach the importer the array layout above: preview every row, ask for the position unit, save each row as
   its own spectrum with its position (or one array record), and keep the original file unchanged.
3. Add the map-profile warning.
4. Agree the Auto save folder and format with the operators, then add a read-only folder watcher that offers
   new files for import into the active run (still previewed before saving). Only then show "Connected".
