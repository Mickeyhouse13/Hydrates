# MH-100 Rev B — custom thermal-stage report (ECR §2, §8)

Status: **proposed custom stage (CAP500 removed).** Model from sourced TEC data + ASSUMED stage/contact/ambient. Not a measurement; glass sealing/pressure/methane BLOCKED; nonhazardous fluids for initial testing.

## Target and glass wall
- Fluid target: 5.0 °C -> required rail: **4.882 °C** (offset 0.118 K through the 0.20 mm borosilicate wall + contact).
- Glass-wall resistance R_wall = 0.0918 K·m/W, R_contact = 0.0314 K·m/W (the glass wall is the dominant NEW resistance vs the thin coated silica).

## Cold side
- Cooling load: **0.2916 W** (convection 0.0822 + insulation 0.2054 + hydrate 0.004).
- TEC (Tark CP14-127-06, datasheet-sourced): feasible, I/Imax = **0.1337**, V = 2.391 V, P_elec = 1.9185 W, COP = 0.152.

## HOT-SIDE HEAT REJECTION (explicit, ECR priority)
- **Qh = 2.21 W** (= Qc 0.2916 W + P_elec 1.918 W).
- Required heat-sink resistance to reject Qh at ambient: **R_sink ≤ 1.357 K/W** -> **forced-air heatsink (fan) required**.
- Basis: Qh = Qc + P_elec from tec_model.operating_point; R_sink = (t_coolant - t_amb)/Qh.

## Uniformity / sensitivity / transient
- Axial temperature uniformity along the rail: 0.016 K.
- Contact-resistance sensitivity (offset): low 0.103 / nominal 0.118 / high 0.133 K.
- Transient cooldown (lumped): 792.5 s.

## Stage geometry (revb_stage.py, OD 2.05 mm ref)
Replaceable PEEK cartridge (grooved to the glass OD) · copper cold rail · cold spreader (12→40 mm) · Tark TEC envelope · **hot-side copper spreader + finned heat sink** · insulation shell · base plate + 4 frame posts · cover + observation window · 3 PT100 envelopes · IDEX P-712 inlet + illustrative COTS connection. STL/STEP/GLB in outputs/revb/stage/.

## Verified vs assumed
- **Verified:** TEC datasheet ratings (Tark CP14-127-06); borosilicate k ≈ 1.14 W/m·K (literature).
- **Assumed:** contact resistance (wrap/gap/fill), ambient 22 °C, coolant 25 °C, stage areas, interface resistances. Resolve by measurement.

## Remaining blockers
- Glass pressure integrity, fitting seal, methane operation, institutional authorization: **BLOCKED**.
- Measured glass OD/ID (receiving inspection); TEC preload/clamp-bridge design; a real forced-air heat-sink part; condensation-purge detail; physical microscope-fit verification (calculated clearance is not a physical fit).
