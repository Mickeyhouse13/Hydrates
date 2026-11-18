# MH-100 — WIKA A-10 Differential-Pressure Resolution Assessment

Status: **DRAFT** (2026-11-16). Task 7 of the design-basis correction.

## 1. Question

The design basis (design_basis.md §5) identifies differential pressure (ΔP) as the primary indicator of hydrate plugging in the 100 µm capillary. The existing apparatus has two WIKA A-10 **absolute** pressure transducers — one upstream and one downstream. Can ΔP computed from two absolute readings resolve the onset of plugging?

## 2. Existing Hardware

| Parameter | Value | Source |
|---|---|---|
| Model | WIKA A-10 | OWNER_CONFIRMED_REUSE |
| Count | 2 (upstream, downstream) | Chen 2017 / owner |
| Reported range | 207 bar | Chen 2017 (likely 250 bar variant) |
| Accuracy | ±0.5% of span | MANUFACTURER_DOCUMENT |

## 3. Resolution Analysis

### Absolute accuracy per transducer

For a 250 bar range variant at ±0.5% span:

- **Accuracy per transducer:** ±1.25 bar = ±1250 mbar

### Differential pressure from two absolute readings

When ΔP = P_upstream − P_downstream, the uncertainty adds in quadrature (independent sensors):

- **ΔP uncertainty:** √(1250² + 1250²) = ±1768 mbar ≈ ±1.77 bar

### What we need to detect

From design_basis.md §5:
- Clean capillary ΔP at design flow (1 µL/min water, 50 mm, 100 µm ID): **~5 mbar**
- Chen 2017 plugging evidence: ΔP rose from 0.02 to 0.09 bar (2 to 9 mbar) at onset
- A 10 µm wall film multiplies ΔP by 2.4× → ~12 mbar
- A 20 µm wall film multiplies ΔP by 7.7× → ~39 mbar
- channels.py defines dp_mbar with "requirement ≤ 1 mbar resolution"

### The gap

| Quantity | Value |
|---|---|
| ΔP uncertainty from two WIKA A-10 | ±1770 mbar |
| ΔP signal at plugging onset | 5–40 mbar |
| **Signal-to-noise ratio** | **0.003 to 0.023** |

The plugging signal is **40–600× smaller** than the measurement uncertainty. The two WIKA A-10 absolute transducers **cannot resolve differential pressure for plugging detection**.

## 4. Why This Matters

The WIKA A-10 transducers are excellent for their intended purpose: monitoring absolute system pressure (30–80 bar operating range, 207+ bar rated). They confirm the system is at the correct operating pressure and detect gross pressure loss (line rupture, seal failure).

They are **not** differential-pressure instruments. Computing ΔP from two absolute readings at high line pressure is a classic instrumentation problem: the signal of interest (mbar) is buried in the common-mode (bar).

## 5. Options

### 5A. Dedicated Differential Pressure Transducer

A DP transducer measures the difference directly, with accuracy referenced to the DP span, not the line pressure.

- Example: a 0–100 mbar DP transducer at ±0.5% → ±0.5 mbar resolution
- Wetted parts must be compatible with methane/water at 80+ bar line pressure
- Must withstand full line pressure on both ports (not just the DP range)
- **Cost and procurement are unknowns**

### 5B. Use ΔP as a Qualitative Indicator Only

Accept that the WIKA A-10 pair cannot resolve early plugging. Use visual observation (Raman/camera) as the primary plugging indicator. ΔP from the absolute transducers serves only as a gross blockage alarm (ΔP > several bar = severe plug or burst).

### 5C. Higher-Resolution Absolute Transducers

Replace the WIKA A-10s with transducers of higher accuracy class (e.g., 0.05% or 0.025% of span). At 0.05%: uncertainty drops to ±177 mbar — still 4–35× the signal. **Does not solve the problem.**

## 6. Recommendation

**Retain the existing WIKA A-10 transducers for absolute pressure monitoring.** They are the right instruments for system pressure. Do not replace them.

**For plugging detection:** rely on visual observation (camera/Raman) as the primary method, consistent with Chen 2017's approach. If quantitative ΔP is needed for future experiments, **add** a dedicated high-line-pressure DP transducer across the capillary. This is new instrumentation, not a replacement.

**Update the dashboard:** `dp_mbar` channel should be labelled as computed from two absolute sensors with a clear warning about resolution. The "≤ 1 mbar resolution" requirement in channels.py is **not achievable** with the existing hardware and should be documented as a known limitation.

## 7. Backend Channel Update

The `dp_mbar` channel in `backend/mh100_app/channels.py` currently references a generic "dPT-1" differential pressure transducer. This should be updated to:

- Source: computed as `p_up_bar - p_down_bar` from two WIKA A-10 absolute transducers
- Resolution: ±1.77 bar (not ±1 mbar) — unsuitable for plugging onset detection
- Purpose: gross blockage alarm only
- Note: a dedicated DP transducer is recommended if quantitative plugging ΔP is required
