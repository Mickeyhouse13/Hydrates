"""Batch 7: bundled three.js HTML viewer for MH100_RevA_assembly.glb -- rotate/zoom, part selection, show/hide
by subsystem group (fluidic/thermal/electrical/optical/structural), a transparent-enclosure toggle and an
exploded-assembly toggle (using the same per-part Z offsets as Figure 2's exploded view, so the two agree).

Reads the GLB's own node.extras (written by glb.py: part, group, group_name, status, subsystem, provenance,
provenance_note) at load time -- the viewer does not re-derive any of that, it only reads what the GLB already
carries, so viewer and GLB cannot drift apart.

three.js is vendored locally (vendor/three/, fetched from npm -- see vendor/three/README.md), not loaded from
a CDN -- audit fix, 2026-11-17: the viewer used to import from unpkg.com at view time, so it silently broke
with no network access and depended on a third party serving that exact version forever. `build()` copies
vendor/three/ next to the generated HTML so the shipped viewer package (HTML + GLB + three.js) is fully
self-contained; nothing in it needs network access to open. The GLB itself is still referenced by relative
path and must stay alongside the HTML, same as before.
"""
from __future__ import annotations

import json
import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[3]
VENDOR_THREE = pathlib.Path(__file__).resolve().parent / "vendor" / "three"
OUT = ROOT / "outputs" / "renderings" / "MH100_RevA_viewer.html"

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>MH-100 Rev A -- interactive assembly viewer</title>
<style>
  html, body { margin: 0; height: 100%; background: #11161c; color: #dbe3ea; font: 13px/1.4 -apple-system,Segoe UI,Roboto,sans-serif; overflow: hidden; }
  #scene { position: absolute; inset: 0; }
  .panel { position: absolute; background: rgba(18,24,31,0.92); border: 1px solid #33404d; border-radius: 8px; padding: 12px 14px; backdrop-filter: blur(4px); }
  #controls { top: 14px; left: 14px; width: 270px; }
  #controls h1 { font-size: 14px; margin: 0 0 8px; color: #fff; }
  #controls .note { color: #93a1af; font-size: 11px; margin-bottom: 10px; }
  #controls label { display: flex; align-items: center; gap: 7px; margin: 5px 0; cursor: pointer; }
  #controls .swatch { width: 11px; height: 11px; border-radius: 50%; display: inline-block; border: 1px solid #000a; }
  #controls hr { border: none; border-top: 1px solid #33404d; margin: 10px 0; }
  #controls button { background: #233040; color: #dbe3ea; border: 1px solid #3d4e60; border-radius: 5px; padding: 5px 9px; cursor: pointer; font-size: 12px; margin-right: 6px; margin-top: 4px; }
  #controls button.active { background: #3a6ea5; border-color: #5a8fc5; }
  #info { top: 14px; right: 14px; width: 300px; display: none; }
  #info h2 { font-size: 13px; margin: 0 0 6px; color: #fff; }
  #info table { width: 100%; border-collapse: collapse; }
  #info td { padding: 2px 0; vertical-align: top; font-size: 12px; }
  #info td.k { color: #93a1af; width: 86px; padding-right: 6px; }
  #info .warn { color: #ff9b6a; font-size: 11px; margin-top: 8px; }
  #hint { position: absolute; bottom: 12px; left: 14px; color: #6d7a87; font-size: 11px; }
  #legend-status { margin-top: 6px; font-size: 11px; color: #b7c2cd; }
  #legend-status div { display: flex; align-items: center; gap: 6px; margin: 2px 0; }
  #legend-status .box { width: 10px; height: 10px; border: 1px solid #000a; display: inline-block; }
</style>
</head>
<body>
<div id="scene"></div>

<div class="panel" id="controls">
  <h1>MH-100 Rev A -- assembly viewer</h1>
  <div class="note">__CONFIG_NOTE__ &middot; no part is fully modeled -- every part is parametric (awaiting validation) or a placeholder envelope.</div>
  <div id="groups"></div>
  <hr/>
  <button id="btn-transparent">Transparent enclosure</button>
  <button id="btn-exploded">Exploded assembly</button>
  <button id="btn-reset">Reset view</button>
  <hr/>
  <div class="note" style="margin-bottom:4px;">colour by:</div>
  <select id="colour-mode" style="background:#233040;color:#dbe3ea;border:1px solid #3d4e60;border-radius:5px;padding:3px 6px;font-size:12px;">
    <option value="material">material (as-rendered)</option>
    <option value="status">design status</option>
    <option value="provenance">V0 provenance</option>
  </select>
  <div id="legend-status"></div>
</div>

<div class="panel" id="info">
  <h2 id="info-title">--</h2>
  <table>
    <tr><td class="k">group</td><td id="info-group"></td></tr>
    <tr><td class="k">subsystem</td><td id="info-subsystem"></td></tr>
    <tr><td class="k">status</td><td id="info-status"></td></tr>
    <tr><td class="k">V0 provenance</td><td id="info-prov"></td></tr>
  </table>
  <div class="warn" id="info-note"></div>
</div>

<div id="hint">drag = rotate &middot; scroll = zoom &middot; right-drag = pan &middot; click a part to select it</div>

<!-- three.js 0.160.0, vendored locally -- see vendor/three/README.md. Not a CDN import: this whole
     folder (HTML + GLB + vendor/three/) is self-contained and needs no network access to open. -->
<script type="importmap">
{ "imports": { "three": "./vendor/three/three.module.js",
               "three/addons/": "./vendor/three/addons/" } }
</script>
<script type="module">
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

const SUBSYSTEM_COLOR = __SUBSYSTEM_COLOR_JSON__;
const STATUS_COLOR = __STATUS_COLOR_JSON__;
const PROVENANCE_COLOR = __PROVENANCE_COLOR_JSON__;
const EXPLODE_MM = __EXPLODE_JSON__;        // {part_name: [dx, dy, dz] in mm, CAD frame (X along capillary, Z up)}
const GLB_PATH = "__GLB_FILENAME__";

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x11161c);
const camera = new THREE.PerspectiveCamera(32, innerWidth / innerHeight, 0.01, 50);
camera.position.set(0.22, -0.32, 0.22);
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setSize(innerWidth, innerHeight);
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
document.getElementById("scene").appendChild(renderer.domElement);

const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(0, 0, 0.005);
controls.enableDamping = true;

scene.add(new THREE.AmbientLight(0xffffff, 0.55));
const key = new THREE.DirectionalLight(0xffffff, 1.1); key.position.set(1, -1, 1.4); scene.add(key);
const fill = new THREE.DirectionalLight(0xffffff, 0.4); fill.position.set(-1, 1, 0.5); scene.add(fill);

let root = null;
const partNodes = [];       // {object, mesh, extras, baseColor, baseOpacity, baseTransparent, basePos}
const groupNodes = {};      // subsystem -> THREE.Object3D (the group_<name> node)
let transparentOn = false, explodedOn = false, colourMode = "material";
let selected = null;

const loader = new GLTFLoader();
loader.load(GLB_PATH, (gltf) => {
  root = gltf.scene;
  scene.add(root);
  root.traverse((obj) => {
    const ex = obj.userData && obj.userData.part ? obj.userData : null;
    if (ex) {
      obj.traverse((child) => {
        if (child.isMesh) {
          partNodes.push({
            object: obj, mesh: child, extras: ex,
            baseColor: child.material.color.clone(),
            baseOpacity: child.material.opacity !== undefined ? child.material.opacity : 1.0,
            baseTransparent: !!child.material.transparent,
            basePos: obj.position.clone(),
          });
          child.material = child.material.clone();
        }
      });
    } else if (obj.userData && obj.userData.kind === "subsystem_group") {
      groupNodes[obj.userData.subsystem] = obj;
    }
  });
  fitCameraToObject(root);
  buildGroupToggles();
}, undefined, (err) => {
  document.getElementById("hint").textContent = "Could not load " + GLB_PATH + " -- open this file from the same folder as the .glb (not via file:// in some browsers; a local static server avoids CORS issues).";
  console.error(err);
});

function fitCameraToObject(obj) {
  const box = new THREE.Box3().setFromObject(obj);
  const size = box.getSize(new THREE.Vector3()), center = box.getCenter(new THREE.Vector3());
  const maxDim = Math.max(size.x, size.y, size.z);
  const dist = maxDim * 2.1;
  camera.position.set(center.x + dist * 0.55, center.y - dist * 0.85, center.z + dist * 0.55);
  controls.target.copy(center);
  camera.near = maxDim / 500; camera.far = maxDim * 50; camera.updateProjectionMatrix();
  controls.update();
}

function buildGroupToggles() {
  const order = ["fluidic", "thermal", "electrical", "optical", "structural"];
  const box = document.getElementById("groups");
  for (const s of order) {
    if (!groupNodes[s]) continue;
    const id = "grp-" + s;
    const row = document.createElement("label");
    row.innerHTML = `<input type="checkbox" id="${id}" checked/><span class="swatch" style="background:${SUBSYSTEM_COLOR[s]}"></span>${s}`;
    box.appendChild(row);
    document.getElementById(id).addEventListener("change", (e) => { groupNodes[s].visible = e.target.checked; });
  }
}

document.getElementById("btn-transparent").addEventListener("click", (e) => {
  transparentOn = !transparentOn;
  e.target.classList.toggle("active", transparentOn);
  for (const p of partNodes) {
    const isEnclosure = ["enclosure_shell", "enclosure_lid", "enclosure_window", "lid_port_insert_10x"].includes(p.extras.part);
    if (isEnclosure) {
      p.mesh.material.transparent = true;
      p.mesh.material.opacity = transparentOn ? 0.12 : p.baseOpacity;
    }
  }
});

document.getElementById("btn-exploded").addEventListener("click", (e) => {
  explodedOn = !explodedOn;
  e.target.classList.toggle("active", explodedOn);
  for (const p of partNodes) {
    const off = EXPLODE_MM[p.extras.part];
    if (!off) continue;
    const target = explodedOn
      ? p.basePos.clone().add(new THREE.Vector3(off[0] / 1000, off[1] / 1000, off[2] / 1000))
      : p.basePos.clone();
    p.object.position.copy(target);
  }
});

document.getElementById("btn-reset").addEventListener("click", () => { if (root) fitCameraToObject(root); });

document.getElementById("colour-mode").addEventListener("change", (e) => {
  colourMode = e.target.value;
  const legend = document.getElementById("legend-status");
  legend.innerHTML = "";
  const table = colourMode === "status" ? STATUS_COLOR : colourMode === "provenance" ? PROVENANCE_COLOR : null;
  if (table) {
    for (const [label, hex] of Object.entries(table)) {
      const row = document.createElement("div");
      row.innerHTML = `<span class="box" style="background:${hex}"></span>${label}`;
      legend.appendChild(row);
    }
  }
  for (const p of partNodes) {
    if (colourMode === "material") {
      p.mesh.material.color.copy(p.baseColor);
    } else {
      const table2 = colourMode === "status" ? STATUS_COLOR : PROVENANCE_COLOR;
      const key = colourMode === "status" ? p.extras.status : p.extras.provenance;
      const hex = table2[key] || "#888888";
      p.mesh.material.color.set(hex);
    }
  }
});

const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();
renderer.domElement.addEventListener("click", (ev) => {
  const rect = renderer.domElement.getBoundingClientRect();
  pointer.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
  pointer.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
  raycaster.setFromCamera(pointer, camera);
  const hits = raycaster.intersectObjects(partNodes.map(p => p.mesh), false);
  if (selected) { selected.mesh.material.emissive && selected.mesh.material.emissive.set(0x000000); }
  if (hits.length === 0) { document.getElementById("info").style.display = "none"; selected = null; return; }
  const hitMesh = hits[0].object;
  const p = partNodes.find(x => x.mesh === hitMesh);
  if (!p) return;
  selected = p;
  if (p.mesh.material.emissive) p.mesh.material.emissive.set(0x3a6ea5);
  const ex = p.extras;
  document.getElementById("info").style.display = "block";
  document.getElementById("info-title").textContent = ex.part;
  document.getElementById("info-group").textContent = ex.group_name + " (" + ex.group + ")";
  document.getElementById("info-subsystem").textContent = ex.subsystem;
  document.getElementById("info-status").textContent = ex.status;
  document.getElementById("info-prov").textContent = ex.provenance;
  document.getElementById("info-note").textContent = ex.provenance_note;
});

window.addEventListener("resize", () => {
  camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
});

(function animate() { requestAnimationFrame(animate); controls.update(); renderer.render(scene, camera); })();
</script>
</body>
</html>
"""


def build(glb_path=None, out=OUT, config_note=None, explode_json=None):
    from .glb import export as glb_export
    from . import schedule as S
    from .figures import exploded_offsets

    glb_path = pathlib.Path(glb_path) if glb_path else glb_export()
    if explode_json is None:
        off = exploded_offsets()
        explode_json = {k: [float(v[0]), float(v[1]), float(v[2])] for k, v in off.items()}

    status_color = {S.FULL: "#2ca02c", S.PARAM: "#e6c200", S.PLACE: "#ff7f0e", S.NONE: "#d62728"}
    prov_color = {S.PRINTABLE: "#2ca02c", S.PURCHASED: "#1f77b4", S.MACHINED: "#8c564b", S.NOT_YET_QUALIFIED: "#d62728"}

    html = (TEMPLATE
            .replace("__CONFIG_NOTE__", config_note or "Rev A: 10x MPlanN, T2 cartridge, Scenario A capillary (provisional)")
            .replace("__SUBSYSTEM_COLOR_JSON__", json.dumps(S.SUBSYSTEM_COLOR))
            .replace("__STATUS_COLOR_JSON__", json.dumps(status_color))
            .replace("__PROVENANCE_COLOR_JSON__", json.dumps(prov_color))
            .replace("__EXPLODE_JSON__", json.dumps(explode_json))
            .replace("__GLB_FILENAME__", glb_path.name))
    out = pathlib.Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html)
    vendor_dest = out.parent / "vendor" / "three"
    if vendor_dest.exists():
        shutil.rmtree(vendor_dest)
    shutil.copytree(VENDOR_THREE, vendor_dest)
    return out


if __name__ == "__main__":
    print(build())
