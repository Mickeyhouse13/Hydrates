Vendored three.js, fetched 2026-11-17 to make `viewer.py`'s interactive assembly viewer self-contained
(audit finding: the viewer previously loaded three.js from `unpkg.com` at view time, so it broke with no
network access and depended on a third party continuing to serve that exact version indefinitely).

Source: `npm pack three@0.160.0` (the same version this viewer was already pinned to in its importmap).
MIT licensed -- see LICENSE in this directory (three.js's own license, carried over unmodified).

Files, and why each one is here (GLTFLoader.js imports BufferGeometryUtils.js; nothing else is used):
    three.module.js                      -- core library
    addons/controls/OrbitControls.js      -- mouse/touch camera control used by the viewer
    addons/loaders/GLTFLoader.js          -- loads MH100_RevA_assembly.glb
    addons/utils/BufferGeometryUtils.js   -- GLTFLoader's own dependency, not used directly by viewer.py

Not minified, deliberately: these are small enough (~1.5 MB total) that load time is a non-issue for a
one-off engineering review page, and keeping them readable preserves the upstream license header and
makes it obvious on inspection that nothing has been modified from the stock release.

To update the version: re-run `npm pack three@<version>` elsewhere, copy the same four files from the
extracted package (`build/three.module.js`, `examples/jsm/controls/OrbitControls.js`,
`examples/jsm/loaders/GLTFLoader.js`, `examples/jsm/utils/BufferGeometryUtils.js`) over these, update
VERSION, and bump the version string in viewer.py's importmap to match -- then re-run
`python -m mh100.viz.viewer` and diff-check the output still loads.
