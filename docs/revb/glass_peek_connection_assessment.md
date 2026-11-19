# MH-100 Rev B — glass-to-PEEK connection assessment (ECR §5)

Status: **assessment only.** No connection below is marked procurement-ready: per ECR §5 that
requires a real manufacturer, part number, and documented dimensional compatibility, confirmed
against **measured** tube dimensions (`kimble_receiving_inspection.md`). This document frames the
problem and the candidate categories; specific-part selection + verification is the next procurement
action. For the first nonpressurized prototype, **unsupported permanent adhesive joints are avoided**
(ECR §5). No glass pressure seal is invented (ECR §5, §13).

## 1. The dimensional problem

The P-712 Tee mates **1/16 in (1.5875 mm) OD tubing** at each 1/4-28 flat-bottom port via a
flangeless ferrule (XP-235). The KIMBLE glass OD depends on the unresolved scenario:

| Scenario | Glass OD (mm) | vs P-712 1/16″ port (1.5875 mm) | Direct fit? |
|---|---|---|---|
| K2 low  | 1.5 | 0.09 mm under | marginal — a 1/16″ ferrule may grip with a gap; needs test |
| K2 high | 1.8 | 0.21 mm over | **no** — larger than the 1/16″ bore |
| K1 low  | 1.9 | 0.31 mm over | **no** |
| K1 high | 2.2 | 0.61 mm over | **no** |

So in every scenario except the very low end of K2, the glass OD **exceeds** the P-712's native
1/16″ tubing bore. The P-712 ports must not be re-drilled or re-threaded (ECR §5), so the glass
cannot be forced into the 1/16″ port — an adapter or a different Tee is required.

## 2. Candidate solution categories (each must be verified before procurement)

Prioritize keeping the P-712 (ECR §5), then fall back to an alternative Tee only if it cannot
accommodate the measured tube.

1. **1/8″ Tee path (for K1 / K2-high, ~1.8–2.2 mm glass).** IDEX P-713 is the same assembly family
   for **1/8 in (3.175 mm)** OD tubing. A 1/8″ flangeless ferrule plus a sleeve sized to the measured
   glass OD could seat a ~2 mm tube. Trade-off: the P-713 through-hole is 1.25 mm and swept volume
   17.5 µL (vs the P-712's 0.50 mm / 2.9 µL) — more dead volume. *Candidate — verify sleeve part and
   bore against measured OD.*
2. **Sleeve/adapter into the 1/16″ or 1/8″ ferrule.** A PEEK/FEP sleeve whose OD matches the fitting
   and whose ID matches the measured glass OD. *Candidate — needs a real part with a documented ID ≈
   measured glass OD and an OD matching the chosen ferrule.*
3. **Reduction union / low-dead-volume union** between a short 1/16″ transition tube and the glass.
   *Candidate — adds a joint and dead volume; quantify before adopting.*
4. **Short intermediate tubing transition:** a 1/16″ PEEK/PTFE tube from the P-712 to a separate
   glass-receiving fitting. *Candidate — simplest to source but adds dead volume and a second seal.*
5. **Alternative commercial Tee geometry** sized for the measured glass OD, only if the P-712/P-713
   family cannot seat it. *Candidate.*

## 3. Comparison criteria (ECR §5) — to be filled once candidates are real parts

| Candidate | Dim. compat. | Availability | Dead vol. | Assembly | Cost | Optical clr. | Thermal | Seal integ. | Serviceability |
|---|---|---|---|---|---|---|---|---|---|
| 1/8″ P-713 + sleeve | pending measured OD | — | 17.5 µL + sleeve | — | — | — | — | nonpressurized only | — |
| Sleeve into 1/16″ | pending | — | low | — | — | — | — | nonpressurized only | — |
| Reduction union | pending | — | union-dependent | — | — | — | — | nonpressurized only | — |
| Intermediate tube | pending | — | tube + 2 seals | — | — | — | — | nonpressurized only | — |
| Alt. Tee | pending | — | — | — | — | — | — | — | — |

## 4. Hard constraints

- Do **not** re-drill or re-thread the P-712 ports (ECR §5).
- Do **not** invent a pressure-capable glass seal (ECR §5, §13). Every seal here is for nonpressurized
  flow visualization only.
- Do **not** mark any adapter procurement-ready without a real manufacturer, part number, and
  dimensional compatibility documented against measured tube dimensions.
- For the first prototype, avoid unsupported permanent adhesive joints (ECR §5).

## 5. Next action

After receiving inspection resolves the OD, select one candidate, obtain the real part number and
its dimensioned drawing, confirm ID ≈ measured glass OD and OD ≈ ferrule bore, fill the comparison
table, and only then mark it procurement-ready. Any methane-rated version is a separate
pressure-boundary engineering effort with institutional approval (ECR §13).
