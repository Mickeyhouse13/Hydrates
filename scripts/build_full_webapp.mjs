/**
 * Assemble the COMPLETE original MH-100 React laboratory portal (primary URL),
 * with the engineering CAD portal at /engineering/ on the SAME hostname.
 *
 * Run AFTER `npm --prefix frontend run build`. No instrument backend is bundled
 * into this static copy: cloud must show offline until a separate secure,
 * authorized, read-only laboratory telemetry bridge is validated.
 */
import { fileURLToPath } from 'node:url';
import { cpSync, copyFileSync, existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { createHash } from 'node:crypto';
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const dist = join(root, 'frontend/dist');
const dest = join(dist, 'engineering');
if (!existsSync(join(dist,'index.html'))) throw new Error('Full React app has not been built. Run npm --prefix frontend run build first.');
mkdirSync(dest, {recursive:true});
const manifest={kind:'MH100_FULL_PORTAL_RESTORED',cloud_mode:'OFFLINE_UNTIL_SECURE_LAB_BACKEND',files:[]};
const assets=[
 ['engineering-portal/index.html','index.html'],
 ['engineering-portal/revb_viewer.html','revb_viewer.html'],
 ['engineering-portal/monitoring.js','monitoring.js'],
 ['engineering-portal/monitoring.css','monitoring.css'],
 ['outputs/revb/stage/revb_stage.glb','revb_stage.glb'],
 ['outputs/revb/revb_stage_assembled.png','revb_stage_assembled.png'],
 ['outputs/revb/revb_stage_exploded.png','revb_stage_exploded.png'],
 ['outputs/revb/revb_inlet_p712.png','revb_inlet_p712.png'],
];
for(const [src,relative] of assets){
 const from=join(root,src),to=join(dest,relative);
 if(!existsSync(from)||!statSync(from).isFile()||statSync(from).size<1) throw new Error('Missing '+src);
 mkdirSync(dirname(to),{recursive:true});
 copyFileSync(from,to);
 manifest.files.push({file:'engineering/'+relative,sha256:createHash('sha256').update(readFileSync(from)).digest('hex')});
}
cpSync(join(root,'src/mh100/viz/vendor/three'),join(dest,'vendor/three'),{recursive:true});
const full=readFileSync(join(root,'frontend/src/App.tsx'),'utf-8');
for(const page of ["'/experiments'","'/protocols'","'/imaging'","'/raman'","'/thermal'","'/kinetics'","'/setup'"]){
 // Route path uses path="/experiments" so check the actual route string.
 if(!full.includes(page.replace(/'/g,'"'))) throw new Error('Missing original portal route: '+page);
}
const layout=readFileSync(join(root,'frontend/src/components/Layout.tsx'),'utf-8');
if(!layout.includes('href="/engineering/"')) throw new Error('Same-domain engineering navigation missing.');
const html=readFileSync(join(dest,'index.html'),'utf-8');
if(!html.includes('data-tab="monitor"')) throw new Error('Engineering page missing monitoring section.');
writeFileSync(join(dest,'RESTORE_MANIFEST.json'),JSON.stringify(manifest,null,2)+'\n');
console.log('Restored full React experimental portal on / with 3D engineering portal on /engineering/; no instrument controls bundled.');
