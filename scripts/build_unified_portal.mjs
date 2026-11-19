/** Build single-domain MH-100 review web app (engineering + SIMULATION monitor).
 * This uses only committed, checked-in assets. No instrument credentials or LIVE
 * telemetry, no independent control paths. Output is a static Vercel deploy.
 */
import { cpSync, copyFileSync, existsSync, mkdirSync, rmSync, statSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { createHash } from 'node:crypto';
const root = resolve(import.meta.dirname ?? dirname(new URL(import.meta.url).pathname), '..');
const output = join(root, 'dist-web');
const required = new Map([
  ['engineering-portal/index.html', 'index.html'],
  ['engineering-portal/revb_viewer.html', 'revb_viewer.html'],
  ['engineering-portal/monitoring.css', 'monitoring.css'],
  ['engineering-portal/monitoring.js', 'monitoring.js'],
  ['outputs/revb/stage/revb_stage.glb', 'revb_stage.glb'],
  ['outputs/revb/revb_stage_assembled.png', 'revb_stage_assembled.png'],
  ['outputs/revb/revb_stage_exploded.png', 'revb_stage_exploded.png'],
  ['outputs/revb/revb_inlet_p712.png', 'revb_inlet_p712.png'],
]);
const sourceVendor = join(root, 'src/mh100/viz/vendor/three');
if (!existsSync(sourceVendor)) throw new Error('Missing vendored Three.js assets');
rmSync(output, {recursive:true, force:true});
mkdirSync(output, {recursive:true});
const manifest = {revision:'MH-100 unified browser preview', mode:'SIMULATION_ONLY', generated:new Date().toISOString(), assets:{}};
for (const [src, dest] of required) {
  const from = join(root, src);
  if (!existsSync(from) || !statSync(from).isFile() || statSync(from).size===0) throw new Error('Missing or empty build asset: '+src);
  const to = join(output, dest);
  mkdirSync(dirname(to), {recursive:true});
  copyFileSync(from,to);
  manifest.assets[dest] = {sha256:createHash('sha256').update(readFileSync(from)).digest('hex'),bytes:statSync(from).size};
}
cpSync(sourceVendor, join(output,'vendor/three'), {recursive:true});
for (const f of ['three.module.js','addons/loaders/GLTFLoader.js','addons/controls/OrbitControls.js','addons/utils/BufferGeometryUtils.js']) {
  const p = join(output,'vendor/three', f);
  if (!existsSync(p) || statSync(p).size < (f === 'three.module.js' ? 100000 : 1000)) {
    throw new Error('Missing/incomplete vendored Three.js dependency: ' + p);
  }
}
const html = readFileSync(join(output,'index.html'),'utf8');
if (!html.includes('data-tab="monitor"') || !html.includes('id="monitor-demo"')
    || !html.includes('monitoring.js') || !html.includes('NOT CONNECTED TO LABORATORY')) {
  throw new Error('Unified monitor UI contract not met');
}
if (html.includes('/api/control') || html.includes('wss://')) throw new Error('No cloud control or live socket endpoints allowed');
writeFileSync(join(output,'BUILD_MANIFEST.json'),JSON.stringify(manifest,null,2)+'\n');
console.log('Unified MH-100 static portal assembled with ' + Object.keys(manifest.assets).length + ' required assets, plus vendored Three.js.');
