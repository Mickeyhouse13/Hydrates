"""Render committed, *actual* STL geometry into standalone 3D component PNGs.

No invented fixtures or scene geometry. Images are precise visualizations
of the triangles in the source STL, not photorealistic physical print predictions.
For each source file output a perspective rendered ISO view + a geometric
top view. Fit-only artifacts remain prominently labeled.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import trimesh
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"outputs/kimble_stack_v3/actual_cad_renders"

ITEMS=[
 ("01_v3_main_body", "outputs/kimble_stack_v3/stl/platform_v3_xrr1_FIT_ONLY_d79p5.stl", "V3 MAIN BODY | 79.5 mm underside fit trial", "#57c784","FIT-ONLY | XRR1 mounting unverified"),
 ("02_v3_humidity_lower", "outputs/kimble_stack_v3/humidity_case/stl/humidity_v3_B_lower_frame_FIT_ONLY.stl","HUMIDITY V3-B | lower frame","#55c78b","FIT-ONLY | not purged or sealed"),
 ("03_v3_humidity_upper", "outputs/kimble_stack_v3/humidity_case/stl/humidity_v3_B_removable_upper_FIT_ONLY.stl","HUMIDITY V3-B | removable upper","#60be83","FIT-ONLY | fasteners and sealing unverified"),
 ("04_v3_humidity_gasket", "outputs/kimble_stack_v3/humidity_case/stl/humidity_v3_B_trial_gasket_FIT_ONLY.stl","HUMIDITY V3-B | trial gasket","#4f7e96","FIT-ONLY | no seal validation"),
 ("05_v3_humidity_A", "outputs/kimble_stack_v3/humidity_case/stl/humidity_v3_A_single_lid_FIT_ONLY.stl","HUMIDITY V3-A | one-piece trial","#65be92","FIT-ONLY"),
 ("06_v3_humidity_C", "outputs/kimble_stack_v3/humidity_case/stl/humidity_v3_C_recessed_well_FIT_ONLY.stl","HUMIDITY V3-C | recessed well trial","#65be92","FIT-ONLY"),
 ("07_v2_cold_block", "outputs/kimble_stack_v2/stl/cold_block_v2.stl","V2 | machined aluminium cold block","#c2ccd3","METAL PART | separate from printable body"),
 ("08_v2_keeper", "outputs/kimble_stack_v2/stl/keeper_v2.stl","V2 | split keeper","#d0d7de","METAL PART | no glass preload"),
 ("09_inlet_sleeve", "outputs/kimble_stack_revb/stl/inlet_sleeve_REF.stl","Rev B | inlet sleeve REFERENCE","#62b9b0","REFERENCE geometry | sleeve locations preserved"),
 ("10_outlet_sleeve", "outputs/kimble_stack_revb/stl/outlet_sleeve_REF.stl","Rev B | outlet sleeve REFERENCE","#62b9b0","REFERENCE geometry | sleeve locations preserved"),
 ("11_window_carrier", "outputs/kimble_stack_v3/humidity_case/stl/humidity_v3_V2_window_carrier_REFERENCE.stl","V2 | optical window carrier","#b5cad8","REFERENCE | actual glass and heater are separate"),
]

def set_equal(ax,mesh):
    lo,hi=mesh.bounds
    centre=(lo+hi)/2
    extent=max(hi-lo)*.60
    ax.set_xlim(centre[0]-extent,centre[0]+extent)
    ax.set_ylim(centre[1]-extent,centre[1]+extent)
    ax.set_zlim(centre[2]-extent,centre[2]+extent)
    ax.set_box_aspect((1,1,.7))

def plot_mesh(ax, mesh, colour, elev=23, azim=-65):
    # All actual STL triangles; no constructed geometry.
    triangles=mesh.triangles
    if len(triangles)>32000:
        idx=np.linspace(0,len(triangles)-1,32000,dtype=int)
        triangles=triangles[idx]
    # Light-based polygon shading.
    d1=triangles[:,1]-triangles[:,0]
    d2=triangles[:,2]-triangles[:,0]
    normals=np.cross(d1,d2)
    length=np.linalg.norm(normals,axis=1)
    normals/=np.maximum(length,1e-12)[:,None]
    light=np.array([.42,-.24,.87]); light/=np.linalg.norm(light)
    intensity=np.clip(.55+.34*(normals@light),.27,1.0)
    from matplotlib.colors import to_rgb
    base=np.array(to_rgb(colour))
    rgb=np.clip(intensity[:,None]*base[None,:]+.10,0,1)
    pc=Poly3DCollection(triangles,facecolors=rgb,edgecolors="none",zsort="average")
    ax.add_collection3d(pc)
    set_equal(ax,mesh)
    ax.view_init(elev=elev,azim=azim)
    ax.set_axis_off()
    ax.set_proj_type('ortho')

def render(path,name,colour,note):
    loaded=trimesh.load(path,force="mesh",process=False)
    if not isinstance(loaded,trimesh.Trimesh): raise TypeError(f"not triangle geometry: {path}")
    bounds=loaded.bounds
    size=np.ptp(bounds,axis=0)
    fig=plt.figure(figsize=(12,7.5),dpi=145,facecolor="#f6f8fb")
    fig.text(.045,.952,name,fontsize=19,fontweight="bold",color="#1c2937",ha="left",va="top")
    fig.text(.045,.911,"Geometry rendered directly from committed STL — no invented assembly components",fontsize=9.5,color="#566777",ha="left",va="top")
    ax=fig.add_axes([.035,.17,.61,.66],projection="3d",facecolor="#f6f8fb")
    plot_mesh(ax,loaded,colour)
    a2=fig.add_axes([.65,.27,.32,.45],projection="3d",facecolor="#f6f8fb")
    plot_mesh(a2,loaded,colour,elev=90,azim=-90)
    fig.text(.68,.75,"PLAN VIEW",size=11,color="#35485a",weight="bold")
    fig.text(.045,.102,f"STL bounding-box (X × Y × Z): {size[0]:.2f} × {size[1]:.2f} × {size[2]:.2f} mm",size=12,color="#17384c",weight="medium")
    fig.text(.045,.058,note+"  •  DRY FIT / NONPRESSURIZED",size=10,color="#a04c2b")
    target=OUT/(name.split("|")[0].strip().replace(" ","_")+".png")
    fig.savefig(target,facecolor=fig.get_facecolor(),bbox_inches="tight",pad_inches=.18)
    plt.close(fig)
    return {"file":target.name,"source":str(path.relative_to(ROOT)),"size_mm":[round(float(x),3) for x in size],"triangles":len(loaded.faces)}

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    result={}
    for key,rel,title,colour,note in ITEMS:
        img=render(ROOT/rel,key+" | "+title,colour,note)
        target=OUT/img["file"]
        desired=OUT/(key+".png")
        if target!=desired: target.replace(desired)
        img["file"]=desired.name
        result[key]=img
    (OUT/"CAD_RENDER_MANIFEST.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result,indent=2))

if __name__=="__main__":
    main()
