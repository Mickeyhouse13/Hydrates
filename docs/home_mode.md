# Home mode: take a run home

Export a run at the lab as one `.zip`, open it in the Lab Controller on another computer, and carry on reviewing and plotting there. Home mode connects to no instrument, needs no network, and keeps its own data folder, `home_data/`. It refuses to open the lab record (`lab_data/`).

## Lab-to-home checklist

**Once, on the home computer (needs the internet)**
1. Install Python 3.12 or newer (tick *Add python.exe to PATH*), Node.js and Git. Microsoft Edge comes with Windows.
2. Get the repository, then in its folder run each line:
   ```powershell
   python -m pip install -e . -r backend/requirements.txt
   ```
   ```powershell
   npm --prefix frontend ci
   ```
   ```powershell
   npm --prefix frontend run build
   ```
3. Double-click `Controller\Lab Controller at Home.cmd`. The window says **Home workspace · no instruments connected**. From here on the network can be off.

**At the lab, for each run**
1. Finish the run, and do what you want to take along: Run Review, marks, fits, figures.
2. **Experimental Portal** > the run > **Download run package**.
3. If a figure also uses another run, download that run's package too. The package names the runs it needs.
4. Copy the `.zip` files to a USB stick or your own drive. They hold the operator's notes and names, so treat them like the lab record.

**At home**
1. Press **Open Run Package…** (top right) and choose the `.zip`.
2. Read the message: it says whether the run was added, and which other runs its figures still need.
3. Press **Check against the package** once. It should say that all original files match and that the eligibility is the same.
4. Work in any page. New reviews, marks, fits and figures are saved beside the run.

![The home window after opening a package (simulated run)](screenshots/home_desktop_package.png)

## What the message means

| Message | What happened |
|---|---|
| Added to your home workspace | Every file matched the package, and the run is in the workspace under the IDs it has at the lab. |
| Already in your home workspace | The same run with the same content. Nothing was changed. Your own work on it is still there. |
| Not added: … a different record | That run ID is taken by a record with different content, for example the same run exported again after more review at the lab. The run in the workspace is unchanged. The new package opens read-only below. |
| Exported before runs could be added | A package from an older version. It opens read-only. Export the run again to analyse it at home. |
| The package is damaged / does not match its manifest | Refused before anything was added. Copy or export it again. |
| Made by a newer version of the app | Update the repository on the home computer. |
| Runs that are not here | A saved figure or fit also uses another run. Open that run's package to draw it again. The data exported with the figure still shows. |

## What is in the package (version 3)

- **Originals:** spectra, images, recorded samples, their calibration and provenance files, the review history. Each has a SHA-256 checksum.
- **Run files (`run/`):** the run record, protocol and stage snapshots, timeline, notes, telemetry as CSV, onset result, eligibility, fits, figure recipes and the plotted data. Each has a SHA-256 checksum too.
- **`run/record.json`:** the run's stored records with their numbers, the source revision it was bound to, and the capillary and study it names. This is what lets it join a workspace.
- **Manifests:** the package version, the app and library versions, the rule and recipe versions, the other runs its figures need, and what was missing when it was exported.

Older packages still open read-only.

## How the originals are kept safe

- The opened package stays as it came, in `home_data/reopened_packages/`. The run is a copy of it.
- A run is added completely or not at all, and never over an existing record.
- Marks, fits and figures made at home are numbered from 100001 up, so they cannot take a number used at the lab.
- A review made at home is added after the exported ones. The check reports it as a review made here, not as a changed original.

## Limits

- Work goes from the lab to home, not back. A lab computer opens packages read-only and never adds one to its record.
- A run already at home is not updated by a newer export of it; the newer one opens read-only beside it.
- Home mode cannot record a run.

## Check on a second Windows computer (still to be done)

The automatic tests do this on one computer, with the home app as a separate program, an empty folder, and every request to another address refused. They cannot show that a fresh Windows computer has everything it needs. To check that:

1. Set the second computer up with the checklist above. Then turn its network off and start `Lab Controller at Home.cmd`. *Expected: the window opens on Open Run Package with "None yet", no instrument pages on the left, and no connection messages.*
2. At the lab, take a CO₂ baseline run with a reviewed onset, a saved front fit, one figure, and a note you will recognise. Write down the run ID, the fitted rate with its uncertainty, and one temperature value with its time. Download its package.
3. Open the package. *Expected: "Added to your home workspace".*
4. Press **Check against the package**. *Expected: all original files match, eligibility is the same.*
5. Open the run, Hydrate Growth, and the figure. *Expected: the same run ID, note, verdict, temperature, rate and uncertainty as you wrote down; the figure says "data matches what was saved".*
6. Save a second figure, close the window, and start it again. *Expected: both figures reopen.*
7. Open the same package again. *Expected: "already in your home workspace".*
8. Cut a copy of the `.zip` short or change a byte, and open it. *Expected: refused, and the run is still there.*
