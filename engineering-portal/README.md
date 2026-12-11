# MH-100 engineering portal deployment

This is the **unified browser entry point** for engineering review and a browser-generated **SIMULATION-only** monitoring preview. The full read-only React/FastAPI laboratory monitoring backend is retained separately and does not run in the cloud preview; no methane/pressure approval or live instrument access is implied.

## Static deployment contract

Deploy these files **together** at the deployment root (same origin):

| Web path | Repository source |
|---|---|
| `/index.html` | `engineering-portal/index.html` |
| `/revb_viewer.html` | `engineering-portal/revb_viewer.html` |
| `/monitoring.js` | `engineering-portal/monitoring.js` (synthetic browser signals only) |
| `/monitoring.css` | `engineering-portal/monitoring.css` |
| `/revb_stage.glb` | `outputs/revb/stage/revb_stage.glb` |
| `/revb_stage_assembled.png` | `outputs/revb/revb_stage_assembled.png` |
| `/revb_stage_exploded.png` | `outputs/revb/revb_stage_exploded.png` |
| `/revb_inlet_p712.png` | `outputs/revb/revb_inlet_p712.png` |
| `/vendor/three/*` | `src/mh100/viz/vendor/three/*`, including MIT LICENSE |

Vendored Three.js files must include the **full** `three.module.js` (~1.27 MB text), `OrbitControls.js`, `GLTFLoader.js`, and `BufferGeometryUtils.js`. A zero-byte core asset produces a blank or broken 3D viewer.

Prefer a full-page link to `/revb_viewer.html`; **do not iframe another protected deployment**. Such a frame can show a browser blocked-page icon even when the model itself is valid. Keep access protection configured on the hosting side (Cloudflare Access, see `docs/webapp_auth_and_deployment.md`); do not expose control APIs to the public review site.

The 3D page shows a static CAD preview until WebGL and the GLB both load successfully. If the browser blocks graphics, the static preview remains visible.

Do not change the KIMBLE geometry or physical validation gates to fix a browser presentation bug. Current design baseline is K1, computed OD 1.9–2.2 mm, 2.05 mm reference midpoint; commercial connecting hardware remains illustrative only.

## A single address, two carefully separated data paths

The main web site contains **Overview / Monitoring / 3D Assembly / Components / Calculations / Validation / Documentation** tabs within the same domain and navigation. Monitoring has simulated telemetry, synthetic Raman illustration, offline camera/instrument status, temporary rolling samples and a SIMULATED-labelled CSV export. It deliberately cannot request LAN instrument data, receive real video or trigger lab equipment. The actual fully featured React/FastAPI application remains in `frontend/` and `backend/` and must be launched locally on an authorized lab workstation for SIMULATION/REPLAY or for separately validated read-only LIVE adapters.

`node scripts/build_unified_portal.mjs` copies source-controlled engineering assets, 3D viewer and monitor scripts to `dist-web/`. The GitHub workflow `.github/workflows/unified-webapp.yml` runs build and contract checks. The cloud preview is deployed as the Cloudflare Worker `hydrates` from `main` with `scripts/build_pages.sh` (the full portal build, which includes this engineering portal at `/engineering/`); see `docs/webapp_auth_and_deployment.md`.

## Verification before release

1. Check deployment has every asset above and none is empty; verify main navigation `Monitoring` opens on the same domain.
2. Test Overview, Assembly, BOM, Calculations, Validation and Documentation navigation.
3. Test `/revb_viewer.html` directly in the project owner's signed-in browser.
4. Confirm a visible fallback when WebGL/GLB is unavailable; confirm no cross-origin iframe.
5. Confirm liquid-only residence time math stays labeled as a reference, not a two-phase result.
6. Confirm no methane/pressure authorization or hardware control APIs are exposed; check that simulated signals and the CSV are labeled SIMULATION and that LIVE never appears connected in the static preview.

The **cloud monitoring preview is not** the same as the authenticated local React/FastAPI laboratory-monitoring system. Physical fitting, glass integrity, thermal clamp/heating, Raman and microscope fit, printed coupons, and institutional authorization require independent laboratory tests.
