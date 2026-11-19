# MH-100 Rev B — decision report (ECR §7)

Status: **proposed design.** Nothing here is fabricated, procurement-final, or pressure-qualified.
Glass pressure integrity, methane operation, and every fitting seal remain **BLOCKED** until
independently verified. Initial nonpressurized testing uses **nonhazardous fluids**, not methane.

## 1. Recommended overall arrangement

```
   methane (+Y branch)
        │
   [ IDEX P-712 PEEK Tee ] ──(COTS tubing/fitting transition)──▶ [ KIMBLE glass capillary ] ──▶ custom thermal stage / observation
        │
   water (−X run)
```

- **IDEX P-712 location:** upstream of the capillary on the capillary axis; +Y branch = methane,
  −X run = water, +X run = mixed outlet toward the capillary.
- **Capillary location:** on the optical axis (z = 0), running +X through the custom thermal stage's
  cooled/observed region to the outlet.
- **Visual connection path:** P-712 outlet → a short **illustrative COTS tubing/fitting transition**
  → capillary. This is a placeholder for a purchased fitting, not designed hardware.
- **Stage layout:** custom MH-100 heating/cooling stage (CAP500 removed) built around the glass
  capillary, retaining the T2 architecture (replaceable cartridge, heating/cooling, thermal
  isolation, temperature sensing, microscope/Raman access, observation region, condensation
  management, structural supports). Tubing connections kept accessible outside the observation
  region where practical.
- **Thermal/optical access:** objective front-lens clearance stays **3.40–3.55 mm** across the full
  manufacturer OD range (≥ the 1.0 mm margin); the 8 mm observation window spans the 1.9–2.2 mm tube.

## 2. Real commercial components vs placeholders

| Element | Status |
|---|---|
| IDEX P-712 PEEK Tee | **Owner-identified existing laboratory hardware** (manufacturer/catalog ports verified; CAD exterior is an assumed, labeled envelope; **no duplicate tee purchase**) |
| KIMBLE 34500-99 glass capillary | **Real commercial component** (manufacturer spec; exact OD within range until measured) |
| PT100s, transducers, TEC, pumps, MFC | **Real commercial components** (purchased; dummies are envelopes only) |
| `cots_connection_transition` | **Illustrative placeholder** — a purchased fitting will replace it; not designed, not procurement-ready |
| P-712 exterior body/nuts in CAD | **Illustrative envelope** — verified ports, approximate exterior (not a certified CAD) |
| Glass cartridge / thermal-stage geometry | Initial custom-stage OCC model now exists in `src/mh100/cad/revb_stage.py`; **not yet verified for solid interferences, preload, heating operation, or physical fabrication** |

## 3. Confirmed vs assumed dimensions

**Confirmed (manufacturer/catalog):**
- **Existing laboratory IDEX P-712**, owner identified by product photo/link (2026-11-18): PEEK, three 1/4-28 flat-bottom ports for 1/16″ (1.5875 mm) OD tubing, 0.50 mm through-hole, 2.9 µL swept volume, three XP-235 nuts, 69 bar / 1000 psi catalog component rating. Source: https://chromtech.com/p-712-tee-assembly-14-28-116in-peek-020-thru-h . This is **not** a rated glass-to-tee connection or approved methane pressure.
- KIMBLE 34500-99 (DWK): ID 1.5–1.8 mm, wall 0.20 mm nominal → **OD 1.9–2.2 mm**, CAD reference
  midpoint **2.05 mm**, length 100 mm, borosilicate 3.3, both ends open. (Supersedes the 1.4 mm
  estimate and conflicting distributor OD listings.)

**Assumed / unresolved (kept parametric; range used for tolerance sensitivity):**
- The exact glass OD/ID within 1.9–2.2 mm / 1.5–1.8 mm — resolved only by receiving inspection.
- The P-712 exterior body/nut/mounting dimensions (ASSUMED envelope; linked listing provides no certified exterior dimension drawing).
- Any fitting/sleeve that seals the glass tube to the P-712 (the 1/16″ fitting does **not** directly
  fit a ~2 mm glass tube).

## 4. Remaining procurement / compatibility questions

1. A real, dimensioned **commercial tubing/fitting transition** from the existing lab P-712 **1/16-inch OD tubing interface** to the KIMBLE 1.9–2.2 mm OD glass — part number, end preparation, seal method and drawings required before functional assembly; **do not redesign the owner's tee or assume direct fit**.
2. Use manufacturer K1 OD/ID range for provisional parametric CAD; actual received glass OD/ID/wall inspection is a later assembly acceptance check.
3. Pressure-boundary engineering + institutional authorization for any future methane-rated build
   (BLOCKED; nonhazardous nonpressurized testing first).
4. Custom thermal-stage physical design: initial TEC/cooling calculation and stage geometry exist, but a real heat sink/fan selection, TEC clamp/preload, active heating-mode design, condensation control, and measured glass-wall contact remain unverified.

## 5. Done in software this increment vs next

- **Done:** manufacturer geometry selected (K1, 2.05 mm), parametric platform + fluidics +
  custom-stage sizing with OD tolerance sweep, P-712 catalog-interface surrogate with ASSUMED exterior and 3-port wiring,
  illustrative COTS connection, updated renders + GLB, this report. Tests green.
- **Subsequently implemented on this branch:** initial custom-stage / glass-cartridge OCC geometry in `src/mh100/cad/revb_stage.py`, cold-side and hot-side models in `src/mh100/calculations/revb_thermal.py`, and `docs/revb/thermal_stage_report.md`. These are proposed engineering models, **not a tested or approved mechanical assembly**.
- **Next:** independent CAD interference and gap tests (especially overlap of PEEK cartridge and copper cold rail), actual TEC clamp/preload and heatsink/airflow selection, heating-mode behavior, optical/condensation/retention integration, regeneration of the fluidic schematic + BOM, and deployment of the unified engineering portal. Distinguish tests executed from tests reported previously.
