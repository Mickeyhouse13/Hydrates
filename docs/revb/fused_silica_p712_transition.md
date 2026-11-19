# MH-100 Rev B — fused-silica (≈363 µm OD) to P-712 transition (ECR request 1 §5)

Status: **investigation only — no direct seal assumed, nothing procurement-ready.** The ~363 µm OD
fused-silica capillary is far smaller than the P-712's native 1/16 in (1587 µm) tubing bore, so it
cannot seal directly in a 1/16 in ferrule. A sleeve/adapter is required. Pressure qualification of
any such joint stays **BLOCKED** (ECR §13); the P-712's 69 bar catalog rating does not transfer to
the assembled glass/silica system.

## 1. The size gap

| | OD |
|---|---|
| P-712 port native tubing | 1/16 in = **1.5875 mm** |
| Fused-silica capillary | ≈ **0.363 mm** (finished, coated; `Params.finished_od`) |

Ratio ≈ 4.4×. The silica must be carried inside a sleeve whose OD matches the 1/16 in ferrule and
whose ID matches the measured silica OD.

## 2. Candidate transition categories (each needs a real part + verification before procurement)

1. **Fused-silica sleeve into a 1/16 in flangeless ferrule.** Sleeves that adapt ~360 µm fused-silica
   into 1/16 in ports are a standard microfluidic item (e.g. IDEX "MicroTight"/sleeve families).
   *Candidate — select a sleeve with ID ≈ measured silica OD (0.363 mm) and OD = 1/16 in, confirm the
   part number and its dimensioned drawing, and record its own pressure rating separately.*
2. **Nanovolume / zero-dead-volume union** carrying the silica with a dedicated sleeve. *Candidate —
   lower dead volume; verify dimensional fit and rating.*
3. **Short PEEK transition tube** (1/16 in OD, small ID) between the P-712 and a silica-receiving
   fitting. *Candidate — simplest to source; adds a second seal and some dead volume.*

## 3. Comparison (to be completed once candidates are real parts) — ECR §5 criteria

| Candidate | Dim. compat. (ID≈0.363) | Availability | Dead vol. | Assembly | Cost | Optical | Thermal | Seal | Service |
|---|---|---|---|---|---|---|---|---|---|
| Silica sleeve → 1/16″ ferrule | pending | — | low | — | — | — | — | nonpressurized only | — |
| Nanovolume union + sleeve | pending | — | very low | — | — | — | — | nonpressurized only | — |
| PEEK transition tube | pending | — | tube + 2 seals | — | — | — | — | nonpressurized only | — |

## 4. Hard constraints (ECR §5, §13)

- Do not assume a direct silica-to-1/16″ seal is possible — it is not at this size.
- Do not re-drill or re-thread the P-712 ports.
- Any methane-pressure-rated transition is a separate pressure-boundary engineering effort with
  institutional approval. The qualification gate stays **BLOCKED** until verified.

## 5. Next action

Measure the actual finished silica OD, select one sleeve/union candidate, obtain its real part number
and dimensioned drawing, confirm ID ≈ measured silica OD and OD = 1/16 in, record its pressure rating
(as a component, not a system qualification), fill the comparison table, and only then mark it
procurement-ready for **nonpressurized** bench use.
