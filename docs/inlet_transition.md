# MH-100 — Inlet Transition Design: Separate CH₄/H₂O Streams to Capillary

Status: **DRAFT** (2026-11-16). Design concept only — no hardware selected.

## 1. Problem

The original Chen 2017 silicon-Pyrex chip had **integrated on-chip mixing**: the two fluid streams (methane and water) entered through separate ports on the chip and combined in a 4.5 µL mixing zone before entering the 27.7 µL crystallization zone.

The MH-100 capillary reactor has **no mixing zone**. It is a straight 100 µm ID fused-silica tube. The two high-pressure streams from the existing Teledyne ISCO 65DM pumps must be combined before the capillary entrance.

From the Chen 2017 P&ID (Figure 2): both pump lines pass through the control panel (with on/off valves, check valves, and a pressure transducer) and enter the microsystem box as separate lines. The original chip combined them internally. MH-100 must provide an external junction.

## 2. Constraints

| Constraint | Source |
|---|---|
| Operating pressure: 30–80 bar (design case 50 bar) | Chen 2017 / design_basis.md §3 |
| Methane flow: 0.1 sccm (design case) | design_basis.md §3 |
| Water flow: 1 µL/min (design case) | design_basis.md §3 |
| Capillary ID: 100 µm | TSU100375 datasheet |
| Capillary OD: 363 ± 10 µm (coated) | Molex confirmation |
| Dead volume: minimize (affects residence time and step changes) | General microfluidics practice |
| Pressure rating: ≥ 100 bar (2× design max with margin) | Safety |
| Material compatibility: methane, deionized water, high pressure | Required |
| Wetted surfaces: no catalytic or nucleation-promoting materials in the heated zone | Hydrate science |
| Must connect to existing 1/16" HPLC-style tubing from the control panel | Existing apparatus |

## 3. Existing Fluid Architecture (from P&ID)

```
Water pump → PRV → check valve → on/off valve ──┐
                                                  ├── [PT upstream] → Microsystem → [PT downstream] → BPR → Waste
Methane pump → PRV → check valve → on/off valve ─┘
```

The two lines converge somewhere between the control panel and the microsystem. In the original chip, this was at the chip's two inlet ports. For MH-100, an external junction is needed.

## 4. Options

### 4A. High-Pressure Micro Tee

A PEEK or stainless steel micro tee (e.g., IDEX/Upchurch P-727 or similar) with 1/16" OD fittings on two inlets and the capillary outlet. Standard HPLC tee fitting.

- **Pros:** Off-the-shelf, proven to 400+ bar in HPLC, zero dead volume versions available, easy to plumb
- **Cons:** Bore is typically 0.5–1.0 mm (5–10× the capillary ID) — creates a mixing volume; flow pattern at the junction is uncontrolled; the 363 µm capillary OD requires a sleeve or adapter to fit 1/16" ports
- **Dead volume:** ~0.1–0.5 µL depending on tee bore and connections
- **Mixing:** Occurs in the tee bore; flow pattern depends on relative flow rates and tee geometry

### 4B. Custom Manifold in the PEEK Cartridge

Machine a Y-junction or T-junction directly into the PEEK cartridge body, with two high-pressure inlet ports converging into the capillary groove.

- **Pros:** Integrated into the cartridge — no separate fitting; can optimize junction geometry for the specific flow regime; minimizes connections
- **Cons:** Custom machining; must seal the capillary into the junction at high pressure; adds complexity to the cartridge design; harder to service or modify
- **Dead volume:** Can be minimized to < 0.1 µL with careful design
- **Mixing:** Controlled by the channel geometry

### 4C. Coaxial / Concentric Arrangement

Insert the capillary into a larger bore tube. One fluid flows through the capillary, the other in the annulus. This was effectively Chen's flow pattern (annular flow with CH₄ core and water wall film).

- **Pros:** Naturally produces annular flow; no discrete mixing point
- **Cons:** Requires a second tube concentric with the capillary; sealing at the junction; the outer tube must be transparent or the arrangement must be outside the observation zone
- **Dead volume:** Annular volume depends on outer tube ID

## 5. Recommendation

**Start with Option 4A (micro tee).** It is the simplest to implement and test, uses standard HPLC fittings compatible with the existing apparatus, and can be replaced later if the mixing behavior is unsuitable. The dead volume (~0.1–0.5 µL) is comparable to the capillary volume (0.39 µL for 50 mm), so step changes will have ~1–2× the capillary residence time — acceptable for initial experiments.

A PEEK sleeve (363 µm ID, 1/16" OD) adapts the capillary to standard fittings. This is a standard capillary-to-fitting adapter in chromatography.

**The tee is placed upstream of the cooled zone**, at the cartridge inlet, in the room-temperature section. No hydrate can form there (above equilibrium temperature). The cooled observation zone begins downstream.

## 6. Items to Resolve

- Select specific tee fitting (PEEK vs stainless, bore size, pressure rating)
- Capillary sleeve/ferrule design for 363 µm OD in 1/16" ports
- Verify that the existing check valves prevent backflow between the two pump lines through the tee
- Characterize mixing quality: does the tee produce stable annular flow in the capillary, or slugs?
- Determine if the flow pattern (annular vs slug vs stratified) depends on the tee orientation relative to gravity
- Pressure drop across the tee at operating flows (expected to be negligible vs capillary ΔP)
