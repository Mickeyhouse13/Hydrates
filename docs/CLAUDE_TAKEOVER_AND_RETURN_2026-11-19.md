# MH-100 Gas Hydrates — Claude → ChatGPT takeover → Claude return handoff
**Prepared:** 2026-11-19 (America/New_York)  
**Repository:** `niwamanyanoah13/Hydrates` (private) — **single integration branch: `main`**  

> **Status update, 2026-12-11:** the Vercel deployment described here has been retired. The Vercel project `mh100-reactor-viewer` was deleted, so `https://mh100-reactor-viewer.vercel.app/` no longer exists. The cloud preview is now the Cloudflare Worker `hydrates` (`https://hydrates.niwamanyanoah13.workers.dev/`, behind Cloudflare Access), built and deployed by Cloudflare from `main`; see `docs/webapp_auth_and_deployment.md`. The rest of this record is kept as written on its date.

**For Claude Code:** This is not a new project or a request to rewrite the reactor/application. The user told ChatGPT that Claude had hit usage limits and expressly asked us to **continue where Claude stopped, finish unfinished engineering, fix real issues, and preserve everything previously built**. This document records **what was inherited, what ChatGPT did during the gap, why the approach changed, what was verified, and what Claude must do next**.

## 1. Exact inherited baseline — when Claude's limits ended

Claude had worked on the Rev A/V0.1–V0.2 printed mechanical demonstrators, independent print-readiness audits, and the transition to a **Rev B custom methane-hydrate stage**. At the takeover, the owner wanted unfinished work completed instead of another generic roadmap.

The relevant Claude-authored Rev B delivery was the **`rev-b-kimble-idex-integration`** branch / **PR #11**, since merged into `main` on **2026-11-19 03:42 UTC**:
https://github.com/niwamanyanoah13/Hydrates/pull/11

**What Claude had established:** CAP500 was removed from the active design; Rev B uses a custom stage and open-ended **KIMBLE 34500-99** borosilicate capillary. Manufacturer/distributor ambiguity was explicitly modeled as **K1 (1.5–1.8 mm ID, nominal wall 0.20 mm → derived 1.9–2.2 mm OD)** versus **K2 (1.5–1.8 mm OD → derived 1.1–1.4 mm ID)**. A PEEK **IDEX P-712** tee was provisionally modeled with the published **1/16-in tube port / 1/4-28 / 0.50 mm bore / 2.9 µL** interface. Claude added scenario-dependent fluidics, docs and tests. PR #11's original description explicitly **deferred full thermal/cartridge/optical CAD rework and web portal integration** and forbade fabricated connector/pressure signoff. The owner subsequently requested full heating/cooling stage, integration drawings, BOM, web portal and continuing mathematical validation.

The earlier V0.2 independent-audit and nonpressurized print package also remained incomplete on real Bambu Studio GUI slicing, measured coupons, microscope fit, physical retention, TEC functionality and pressure qualification. Some digital test claims had passed; none constitutes physical acceptance.

**Original software already present before ChatGPT takeover:** The full **React/FastAPI MH-100 Experimental Portal** and guided Protocol Explorer were in `frontend/` + `backend/` (including experiment capture/export, protocol run control, Raman, imaging, thermal/pressure, hydrodynamics, hydrate growth, simulation/replay, scientific visualizations). **Do not confuse this with the later small static monitoring demo or delete it.**

## 2. User goals and binding decisions during ChatGPT's takeover

The owner repeatedly directed us to:
- **Actually execute and commit** changes on GitHub; avoid an endless queue of prompts/plans; reduce branch sprawl and use `main`.
- Use **published manufacturer dimensions for preliminary CAD**; physical measured acceptance comes later. Do **not** declare incomplete work complete by falsely promoting tests or evidence gates.
- **Retain the tee already in the laboratory.** Initially the owner said to remove our presumed tee; subsequently supplied photos and a Chrom Tech product page identifying that actual installed lab tee as **IDEX P-712**. That later identification supersedes the temporary `EXISTING_LAB_TEE` unknown-model placeholder. **Do not re-replace the P-712** or add a duplicate purchase.
- Preserve the **full experimental portal and its protocol/run controls**, not just a small engineering review website. **One web address** for the actual application and reactor CAD.
- Continue the custom Rev B reactor, fittings, heating/cooling, optics, 3D exports, tests and readiness — without inventing a pressure-rated methane glass assembly or claiming institutional authorization.

The **north-star goal** is a coherent, research-grade **MH-100 reactor + experimental platform**: (a) engineering/CAD and scientific calculations; (b) full experimental workflows with reproducible timestamped results and provenance; (c) authenticated, institutionally approved **read-only live monitoring** of existing LabVIEW/DAQ, HORIBA LabSpec 6, TE Technology controller and pumps; (d) separate physical hardware and facility safety boundaries; and (e) **one application URL**. The word **control** in current source means guided protocol progression, start/stop recording, run confirmation and UI state, **not a commissioned remote methane-pressure, pump, heater or laser actuator**. If older work had other controls, audit Git history before concluding they were lost.

## 3. What ChatGPT implemented after Claude stopped (chronological)

### A. Engineering/BOM correction and manufacturer-based tee decision
- Created then corrected `docs/revb/ECR_LAB_TEE_2026-11-18.md`. Once the owner supplied the photos and vendor SKU, switched the active decision back to the **existing laboratory IDEX P-712**, not new procurement.
- Updated `docs/revb/rev_b_decision_report.md`, `src/mh100/cad/{capillary,revb_capillary,revb_stage}.py` labels/source pointers, `docs/revb/rev_b_bom.csv`, `docs/revb/glass_peek_connection_assessment.md`, and fluidic diagram so manufacturer dimensions and provisional envelopes are explicitly differentiated.
- P-712 tee nominal **1/16 in (1.5875 mm) tubing OD** is **incompatible with direct insertion** of K1 glass OD **1.9–2.2 mm** (difference +0.3125 to +0.6125 mm). Updated 3D geometry to a hollow **reference stub ending with a 1.00 mm OPEN axial gap** before glass; it is **not** a connector. Added tests at min/nominal/max glass OD. Keep connector as `UNSELECTED`, not faked or 3D-printed to hold pressure.
- Researched **VICI Jour JR-0680** 1/16-inch-to-2 mm PEEK reducing union, recorded as **candidate only**. Vendor describes polymer tubing; **NOT certified for fragile thin-wall KIMBLE glass with range OD**, so **do not order/approve** absent manufacturer confirmation.
- P-712 69 bar catalog rating pertains to the tee, **not the assembled methane pressure boundary**. The tee's exterior CAD is assumed, not vendor-certified.

### B. Completed an actual source-controlled **digital** Rev B stage export
- Source: `src/mh100/cad/revb_stage.py`, generator `scripts/regenerate_revb_stage.py`. Regenerated **22 OCC-valid parts** and committed STEP/STL/GLB/manifest to `outputs/revb/stage/`; generated commit **`d511e74f17d02dd057a17e46b0bd42bc992f0145`**.
- Targeted geometry and hash checks passed in **GitHub Actions run 44458293941**:
  https://github.com/niwamanyanoah13/Hydrates/actions/runs/44458293941
- Installed `.github/workflows/revb-controlled-export.yml` to rerun controlled CAD export. Documented results/gaps in `docs/revb/BUILD_STATUS_2026-11-18.md`.
- Important: a **different legacy/global CAD stale-geometry hash gate** later failed in the main `Tests` workflow. This is **not cleared** by the targeted Rev B export pass; identify which source/manifest generator is stale and repair deterministically without disabling checks.

### C. First attempt at one portal — **insufficient and superseded**
- Initial Vercel engineering viewer was a standalone static site (the user could no longer find the **much richer experimental portal**).
- ChatGPT initially added `engineering-portal/monitoring.js` + `.css` with browser-generated synthetic telemetry, Raman preview and exports as a **simulation-only demo**, then put it in an Engineering Monitoring tab. Vercel deployed that as one website. **The user objected: most of our experimental portal and controls were missing.**
- **This initial approach was wrong for the actual owner goal. Do not use the temporary static monitor as the replacement for the experimental system.** It is retained only inside `/engineering/` as a limited preview.

### D. Corrective recovery of the **full original React Experimental Portal**
- Inspected `frontend/src/App.tsx`, `frontend/src/components/Layout.tsx`, all original experimental pages and FastAPI endpoints; verified original source **was not deleted**.
- Updated navigation: **Experimental Portal** and **Protocols & Run Control** stay in the original React shell, and `Engineering & 3D CAD` links **within the same origin** to `/engineering/`.
- Added `VITE_MH100_STATIC_PREVIEW=true` safeguard to `frontend/src/components/AuthGate.tsx` so **the entire original user interface can render if the cloud preview cannot reach the lab API**, instead of locking up behind a missing backend. Do not weaken authentication in real local deployment. Added clear **OFFLINE** badge when WebSocket is disconnected.
- Built the full 12-page React app at `/`, with same-domain CAD and engineering at `/engineering/`, via `scripts/build_full_webapp.mjs`; added `vercel.json`, `.github/workflows/full-experimental-webapp.yml`. CI **run 44462873360 succeeded**, tests/lint/build passed, browser distribution version committed at **`f15ef7b0ab54856c65de560ae594be6f05a59946`** under `outputs/full_webapp_public_preview/`.
  https://github.com/niwamanyanoah13/Hydrates/actions/runs/44462873360
- Latest independently confirmed **production Vercel deployment `dpl_67JhQSBRLJBNPUZ4SgYYugSamAdt`, READY**, alias **https://mh100-reactor-viewer.vercel.app/**, on Vercel project `prj_zdwE3rdkS3G8wiLVGvzoD19H4DDF`. SSO protection remains enabled.
- **Critical truth:** deployment restored **frontend pages and static engineering assets**, **not** FastAPI persistence, Raman/DAQ/video bridges, live WebSocket telemetry or remotely operable instrument controls. Experiment create/start/stop/export and protocol advances currently require the separate **local** backend. Vercel's private-repo Git integration returned `repo_not_found`; the current release was manually deployed from tested GitHub outputs. **A push to main does not automatically imply the Vercel site updated.**
- Written recovery record: `docs/FULL_EXPERIMENTAL_WEBAPP_RECOVERY.md`.

## 4. What remains genuinely unfinished — do this next, don't repeat completed work

### Priority P0: independent restoration/regression audit, immediately followed by fixes
1. Check HEAD of `main`, exact deployment contents, React 12-route navigation, protected SSO, browser deep-links/refreshed routes and `/engineering/` viewer. Check **desktop and mobile**. Make a recovered-vs-not-yet-connected feature matrix with route, API endpoint, storage state and evidence.
2. Fix any route rewrite issues, UI bugs, misleading controls and silent backend errors **without deleting/rewriting the original pages**. The offline cloud preview (Vercel then, the Cloudflare Worker now) must say offline and disable actions that cannot persist; local backend must retain authenticated behavior.
3. Confirm the **experimental portal** handles create/start/stop/export and Raman/image evidence, and guided **protocol run-control** (start/pause/advance/confirm/notes/export) end-to-end **in local SIMULATION and REPLAY against the actual FastAPI backend**; provide tests/evidence. Do not claim the cloud release performs those calls without a deployed API.
4. Check for regressions from the cloud-preview AuthGate and ModeBanner edits, particularly access control if the API becomes reachable and SIMULATION vs LIVE label fidelity.
5. Investigate GitHub full-project `Tests` failure on **stale CAD hash** and solve from source/regeneration, keeping evidence gates honest.
6. Set up reproducible production build/deploy from verified `main`, reconnect Vercel to private GitHub repo **only with appropriate permissions**; otherwise document and automate a safe artifact route. *(Done 2026-12-11: Cloudflare builds and deploys from `main`; Vercel retired.)* Keep one URL and prevent frontend/engineering asset drift.

### Priority P1: actual monitored research platform (separate from web preview)
1. Architect **secure lab-local API/telemetry worker + authenticated read-only gateway** (subject to NYU policy) with stable WebSocket/API schemas, device health, freshness, reconnect/offline buffering, provenance `measured/simulated/replay`, auditability and persistence/backups.
2. Validate local integration incrementally: HORIBA LabSpec 6 file-export Raman watcher; microscope camera file/stream bridge and pixel calibration; NI LabVIEW CSV bridge; TE Technology controller protocol family (TC-720 vs TC-24-25/RS-485 still to be physically identified); ISCO pump status **read-only**. Only state LIVE connected with actual validated hardware.
3. Preserve guided experiment workflow in the original React app. **Do not put physical actuator endpoints on a public site**, do not bypass existing instrument controllers/interlocks, and do not invent hardware readings.

### Priority P2: Rev B engineering release *after* software/geometry review
1. Complete manufacturer-qualified commercial glass-to-tee fitting design. Existing lab P-712 stays. Preserve clear K1/K2 provenance; receiving measurement may choose final glass acceptance later.
2. Finish/verify TEC mounting and preload, heat sink/fan, separate heating, condensation purge, optics/50×/Raman fit, connector clearances and actual microscope mount compatibility. Update BOM/CAD/tests with exact manufacturer technical drawings where available.
3. Maintain separate real physical gates: Bambu GUI slicer, printed/measured calibration coupon, mounted HORIBA fit, real thermal/optical glass retention, facility-authorized leak/proof tests and methane safety review. **Do not mark fabrication, methane pressure or institutional authorization approved without actual evidence and written NYU approval.**

## 5. What not to do

- No fresh project/repo, no generic redesign, no second simulated mini-monitor replacing `frontend/`, no sweeping reimplementation of features already built.
- No claiming that 22 digital CAD parts = physical reactor finished, or that Vercel READY = instrument backend online.
- No pressure-retaining 3D printed adapter, magical 1/16-inch port-to-2-mm glass seal, invented methane rating, unauthorized pressure control, or concealed failed tests.
- Don't switch back to CAP500; the active Rev B uses a custom stage.
- Avoid proliferating branches; work on `main` with disciplined source checks/reviews and commits, per owner decision.

## 6. Claude execution instruction and deliverable

**Start with your own repo/deployment inspection, then immediately implement fixes in priority order; do not stop at another plan.** Produce:

- **Feature audit** (original vs currently displayed vs actually functional with backend).
- **Test evidence** with exact commands/job URLs and failure fixes (including stale-CAD gate).
- **Source commits and deployment ID/status** showing full experimental portal on one URL, deep-links and CAD.
- **Secure monitoring integration** (architectural work plus actual validated local software where feasible; instrument-dependent items identified precisely).
- **Physical qualification tracker** with unclosed gates clearly marked.

The owner's explicit aim is to **finish the great original experimental portal and robust reactor engineering together**, making measured data usable for research, while keeping the laboratory safe and not restarting prior work.

## References for immediate opening

- Claude Rev B PR: https://github.com/niwamanyanoah13/Hydrates/pull/11 (merged)
- Original ChatGPT-to-Claude issue: https://github.com/niwamanyanoah13/Hydrates/issues/13
- `docs/FULL_EXPERIMENTAL_WEBAPP_RECOVERY.md`
- `docs/revb/BUILD_STATUS_2026-11-18.md`
- `docs/revb/glass_peek_connection_assessment.md`
- `docs/revb/ECR_LAB_TEE_2026-11-18.md`
- `docs/qualification/QUALIFICATION_ROADMAP.md`
- `docs/qualification/EVIDENCE_REGISTER.json`
- `docs/integration_architecture.md`
- `docs/webapp_auth_and_deployment.md`
