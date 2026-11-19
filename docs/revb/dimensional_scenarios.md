# MH-100 Rev B — KIMBLE 34500-99 dimensional scenarios

Status: **K1 SELECTED FOR DESIGN; PUBLISHED-UNVERIFIED PHYSICAL DIMENSIONS.** K1 is the manufacturer's nominal specification basis, not a measurement. Contradictory distributor interpretations remain preserved as K2 sensitivity. Actual received-tube dimensions and fitting compatibility require receiving inspection (`kimble_receiving_inspection.md`).

## The contradiction (web-verified 2026-11-18)

The KIMBLE / KIMAX 34500-99 melting-point capillary (borosilicate 3.3 / KIMAX-51, 100 mm, both ends
open, 0.20 mm wall) is quoted two incompatible ways:

- The **manufacturer (DWK/KIMBLE)** lists **1.5–1.8 mm as the ID**, 0.20 mm wall.
- **Many distributors** (Capitol Scientific, Fisher, Zoro, Franklin Young, yiqi, …) list the same
  **1.5–1.8 mm as the OD**.
- At least one distributor record (MG Scientific: "100 × 1.8 × 1.5 mm", L × OD × ID) implies a
  **0.15 mm** wall — inconsistent with the stated 0.20 mm — which is itself evidence the published
  data cannot be trusted to resolve this.

The user's earlier **1.0 mm ID / 1.4 mm OD** estimate is **superseded** as unverified for this
specific commercial product (ECR §2).

## The two scenarios (parametric, in `cad/revb_capillary.py`)

| Scenario | Basis | ID (mm) | Wall (mm) | OD (mm) | Length (mm) |
|---|---|---|---|---|---|
| **K1** | DWK manufacturer (ID basis) | 1.5–1.8 | 0.20 | 1.9–2.2 (= ID + 2·wall) | 100 |
| **K2** | distributor catalogs (OD basis) | 1.1–1.4 (= OD − 2·wall) | 0.20 | 1.5–1.8 | 100 |

Wall is treated as **nominal**; no tolerances are invented (ECR §2). **K1 is selected for the Rev B CAD**, with reference midpoint OD 2.05 mm and sensitivity span 1.9–2.2 mm. K2 is retained as a conflicting distributor interpretation for sensitivity only, not the active CAD baseline. Receiving inspection remains required before physical connector selection or build release.

## Fluidic consequence (ECR §7A, computed in `calculations/revb_fluidics.py`)

Internal volume V = π D_i² L / 4 at L = 100 mm:

- **K1** (ID 1.5–1.8 mm): **176.7 – 254.5 µL**
- **K2** (ID 1.1–1.4 mm): **95.0 – 153.9 µL**

These match the ECR §7A hand calculation and span a ~2.7× volume range across the two scenarios —
which is exactly why the ambiguity must be resolved by measurement before any residence-time or
fabrication decision, not assumed.

## What is confirmed vs assumed

- **Confirmed (published catalog):** material (borosilicate 3.3 / KIMAX-51), length 100 mm, both ends
  open, 0.20 mm nominal wall, USP Type I / ASTM E438.
- **Selected engineering interpretation:** K1 manufacturer ID basis (1.5–1.8 mm), 0.20 mm nominal wall, computed OD 1.9–2.2 mm, 2.05 mm CAD midpoint. The actual batch remains unmeasured; the competing distributor OD interpretation is documented as K2.
- **Never claimed:** any methane-pressure rating. This is a laboratory melting-point tube (ECR §13).
