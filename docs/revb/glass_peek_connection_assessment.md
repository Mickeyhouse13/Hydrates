# MH-100 Rev B — existing IDEX P-712 to KIMBLE glass connection

**Status (2026-11-18):** manufacturer-dimensioned INTERFACE SCREEN only. There is NO selected or verified glass-sealing fitting. All connection drawings remain nonpressurized design concepts; do not fabricate or operate an unqualified pressure boundary.

## Fixed owner decisions

- The mixing tee is the **existing laboratory IDEX/Upchurch P-712** (not a new purchase and not a custom 3D-printed tee). Owner supplied its product photograph and catalog details.
- The selected Rev B glass is **KIMBLE 34500-99**, manufacturer K1 basis: 100 mm length, 1.5–1.8 mm **ID**, nominal 0.20 mm wall, calculated 1.9–2.2 mm **OD**. Catalog/distributor descriptions differ: refer to `revb_capillary.py` for the preserved K2 scenario; do not silently treat a different catalog basis as actual measured glass.
- Manufacturer/catalog interface for P-712: 1/4-28 flat-bottom ports, 1/16 inch = **1.5875 mm OD** tubing, **0.50 mm through-hole**, swept volume 2.9 µL. The maximum 69 bar / 1000 psi is a **tee component** catalog claim, NOT the assembled glass system's allowed operating pressure.
- The photo and product listing do **not** supply certified external tee-body dimensions. The 3D tee uses the official nominal ports but a clearly marked **ASSUMED exterior envelope**.

Manufacturer source for glass: https://www.dwk.com/kimble-melting-point-capillary-tube-open-at-both-ends-020-mm-wall-34500-99

Owner-provided P-712 catalog: https://chromtech.com/p-712-tee-assembly-14-28-116in-peek-020-thru-h

## Manufacturer-dimensioned compatibility screen

| Quantity | Nominal / range |
|---|---|
| P-712 compatible tubing OD | 1.5875 mm |
| KIMBLE K1 outside diameter | 1.9–2.2 mm |
| Difference: glass OD − tee tubing OD | **+0.3125 to +0.6125 mm** |
| KIMBLE bore ID | 1.5–1.8 mm |
| Direct insertion of glass in P-712 1/16-in port | **NOT COMPATIBLE** |
| Type and rating of an intermediate glass connector | **UNKNOWN / NOT SELECTED** |
| Volume of complete tee-to-glass transition | **UNKNOWN** |
| Catalog tee volume alone | **2.9 µL** |

A sleeve intended for the 1/16-inch tee port cannot enlarge that port to fit a 1.9–2.2 mm glass tube. The connection needs a short 1/16-inch OD PEEK/stainless compatible tube *plus a separate independently specified glass-receiving fitting*, or another professionally engineered solution; no alternative tee is selected here.

## Identified commercial research candidate — NOT SELECTED

**VICI Jour JR-0680, low-pressure PEEK reducing union, 1/16-inch to nominal 2 mm OD tubing, 0.75 mm bore**. This is a commercially listed imperial-to-metric connection that could simplify the *geometric* problem while retaining the lab P-712. Manufacturer page: https://www.vicijour.com/products/low-pressure-peek-reducing-union ; catalog/retailer item evidence: https://uvison.com/chromatography-supplies/vici-jour/vici-jour-low-pressure-fittings/vici-jour-low-pressure-unions-reducing-unions/vici-jour-peek-reducing-union-imperial-to-metric-1-16-to-2-mm-0-75-mm-bore-jr-0680 .

**Do not install or order it as the glass seal on current evidence.** VICI describes this family for **polymeric tubing**, uses ETFE ferrules, and quotes a nominal 2 mm mating OD (not a verified acceptance of **1.9–2.2 mm OD fragile borosilicate**). Its ≤48 bar catalog limit depends on tubing and does not rate the assembled KIMBLE glass or make it methane-safe. Manufacturer must explicitly approve the *actual glass material*, OD range, end handling, sealing method and required leak/retention acceptance; otherwise reject the candidate and keep the connection unresolved. The current stage's open-gap CAD intentionally remains unchanged.

## Digital CAD implementation

`src/mh100/cad/revb_stage.py` models the lab tee as a catalog-port surrogate. The component currently named `cots_connection_transition` represents ONLY a short, hollow **1/16-inch OD outlet reference tubing stub**, deliberately ending **1.0 mm before** the KIMBLE glass inlet. The gap is **open and not sealed**. Its illustrative 0.50 mm ID follows the tee bore only as drawing convention; it is NOT an approved tubing ID, ordered part, seal or operating connection.

`tests/test_revb_stage_clearance.py` checks the 1.0 mm gap and no volumetric overlap at both manufacturer-range glass OD endpoints and midpoint. Passing a CAD check means geometry is internally consistent, not leak-tight. STEP/STL/GLB preview artifacts are generated from source by `scripts/regenerate_revb_stage.py`.

## Commercial fitting verification required for V1 nonpressurized functional assembly

A future COTS selection must provide **manufacturer, exact model, dimensioned drawing, compatible glass OD range, insertion/retention details, corresponding 1/16-inch tube connection, joining method, material compatibility, disassembly instructions and recorded nonpressurized bench fit**. Do not assume arbitrary ferrule compression on thin melting-point glass is safe. OD measured in the actual received lot becomes a final acceptance check rather than a blocker to preliminary parametric design.

For methane service the KIMBLE melting-point tube itself is not assigned a working-pressure rating and the full capillary/fitting/tee/valve/relief path remains **BLOCKED** pending a separately rated design and written NYU authorization. Never infer service pressure from the P-712 69 bar catalog maximum.

## Frozen choice

**Keep P-712.** Do not substitute a P-713, drill/modify the lab tee, print a pressure-bearing adapter, or portray the temporary 1.0 mm CAD gap as a seal. An alternate tee would require an explicit new owner engineering change request.
