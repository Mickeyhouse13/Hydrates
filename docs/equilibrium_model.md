# Hydrate Equilibrium Model (primary): Klauda–Sandler via P2F-HydrateCalc

**Validation status: checked against two independent experimental sources; errors quantified (§3). CSMGem benchmark not available (licensed).** The model is "validated within the quantified error" for CH₄ + pure water, 29–89 bar; it is not "verified" beyond that, and the CSMGem cross-check is still open.

## 1. Library inspection (before integration)
| Item | Finding |
|---|---|
| Package | `p2f-HydrateCalcLib`, Kunneman & Sum, *SoftwareX* 2025, doi:10.1016/j.softx.2025.102422; models: Klauda & Sandler (doi:10.1021/ie000322b), Hu–Sa–Lee–Sum inhibitors |
| Version pinned | **0.1.0.9** (12 Dec 2025); wheel sha256 `35b6b01a…3a46` (in `requirements-equilibrium.txt`) |
| Python | **>=3.9, <3.13**. Not installable on this machine's default 3.14 (pip offers only 0.1.0.2). Python 3.12.10 installed per-user; project env `.venv312/` |
| Dependencies | hard pins `numpy==1.26.4`, `matplotlib==3.7.5`, `thermo==0.5.0`; it also imports `pandas` and `scipy` without declaring them |
| Licence | **CC-BY-SA-4.0** (ShareAlike). Not vendored or modified. The cached table is tagged as derived output; cite the paper. Confirm with your institution whether ShareAlike affects redistribution of derived tables |
| Contents inspected | `core.py` (PRSV EOS), `model.py` (`KlaudaSandler2003`), CSV parameter tables. No network or file-write code seen |
| API | `model.KlaudaSandler2003([1], [1.0], "P", temperature=guess, pressure=P_Pa)`; read `.temperature`, `.eqStructure`, `.eqPhase`. Component ID 1 = CH₄, 0 = H₂O. Units: Pa, K |
| README claim | "tested and verified … extensive comparison with literature" (author claim; not independently checked here) |

### Hazards found, and guarded in the wrapper
1. Bare `except:` returns `T = 0` or `inf` on solver failure → wrapper rejects non-physical T.
2. **An initial guess < 273.15 K selects the ice branch and silently returns garbage** (T ≈ 299.5 K at 50 bar). Wrapper rejects it (tested). Production guesses are 276–284 K.
3. Liquid/ice choice depends on the *guess*, not the result → wrapper rejects any T_eq ≤ 273.15 K (L–H–V invalid below the quadruple point, ≈25.6 bar for CH₄).
4. Root is checked from 3 independent guesses (agree within 2 mK; observed spread ~1×10⁻⁷ K).
5. First call is slow (~15 s import/JIT); later calls ~20 ms.

### Library vs web app (scope note)
`amadeusum/P2F-HydrateCalc` (Streamlit app, v1.4.2, CC-BY-SA-4.0) is the **natural-gas, multi-component** front end (mixtures, salts, alcohols/glycols, inhibitor dosing, β_gas). MH-100 uses the **library** (`p2f-HydrateCalcLib` 0.1.0.9) for **pure CH₄ + pure water** only, so mixture, inhibitor and gas-composition features are unused and unvalidated here. The app's code and `Data.xlsx`/`Natural Gas.csv` were not inspected, and it was not confirmed that the app and library share identical model code. Real "pure" methane (Chen: >99.99 %) carries trace impurities that this model ignores.

## 2. Integration (`src/mh100/calculations/equilibrium.py`)
- `EquilibriumModel` interface: `t_eq(P_abs_Pa)`, `subcooling`, `t_fluid_for_subcooling`, `metadata()` (always carries `VALIDATION_STATUS`). No extrapolation; non-finite/≤0 P rejected.
- `P2FKlaudaSandler`: live model, version-pinned, supported 10–120 bar.
- `CachedCurve`: 28–95 bar at 0.5 bar from the live model, with provenance JSON (`config/equilibrium_p2f_klauda_sandler_ch4_water.*`); matches live within 4×10⁻⁵ K off-grid. Lets Python 3.13+/3.14 use identical numbers.
- `primary_model()`: live if importable, else cache. Experimental tables (`chen2017_measured`, `nist156`) are validation-only `TableEquilibrium` objects.

**Assumptions:** pure CH₄ vapour (y = 1), pure liquid water, no inhibitors/salts, structure I, L–H–V only, absolute pressure. Water-phase CH₄ solubility and non-ideality are internal to the model. No arbitrary correlation is used.

## 3. Validation results (`outputs/calculations/equilibrium_validation*.{csv,json}`, plot `outputs/plots/equilibrium_pt_curve.png`)
Acceptance criterion fixed in the tests: max |ΔT| ≤ 0.5 K and |bias| ≤ 0.25 K, i.e. no worse than the disagreement between experimental datasets themselves.

| Dataset | n | bias (T_model − T_exp) | RMSE | max abs | equivalent pressure bias |
|---|---|---|---|---|---|
| **Böttger, Kamps & Maurer 2016**, Table 3, 29.45–88.95 bar (σ_T 0.05 K, σ_p ~0.1 %) | 13 | +0.17 K | 0.17 K | 0.21 K | −1.7 % (max 2.3 %) |
| Chen, Pinho & Hartman 2017, Table 1 measured, 30.0–80.9 bar | 6 | −0.02 K | 0.18 K | 0.29 K | +0.1 % (max 2.9 %) |
| NIST SRD #156 values as printed in Chen Table 1 | 6 | +0.37 K | 0.38 K | 0.44 K | −3.7 % (max 4.7 %) |

- Against Böttger's own fit, eq. (1), the model's pressure is lower by 0.10 MPa on average (max 0.17 MPa) over 274.5–285 K; Böttger's fit deviates from his own data by 0.034 (max 0.076) MPa, so the offset is systematic and about three times his experimental scatter, though still within the literature scatter shown in his Fig. 3b (read by eye, about ±0.2 MPa).
- Dataset-to-dataset reference scale: Chen vs NIST 0.38 K mean (0.63 max); Böttger vs Chen 0.19 K mean (0.43 max). The model error is inside that scale.
- Böttger's constant offset (+0.17 K on 12 of 13 points) means the model predicts hydrate stability at slightly lower pressure than he measured, so subcooling computed from the model is **about 0.2 K larger than subcooling referenced to Böttger's data**. State which reference is used. Chen's own subcooling used his measured T_eq.
- Chen's table steps are 0.05–0.5 K, so ±0.01 K is repeatability, not absolute accuracy.
- ThermoML for Böttger contains only the 14 solubility points (confirmed from the PDF you supplied). The hydrate Table 3 was transcribed by hand from the paper into `config/validation/boettger2016_vlh.csv`; a test checks the transcription against his eq. (1).
- **CSMGem:** licensed; unavailable. No substitute is presented as CSMGem. This remains open.

Implication: at 1 K subcooling the equilibrium-model uncertainty (≈0.2–0.4 K) is 20–40 % of the driving force.

## 4. Subcooling operating points (`outputs/calculations/subcooling_operating_points.csv`, plot `subcooling_operating_points.png`; status flag carried in every row)
30–80 bar (5 bar steps) × 1–5 K. Examples (P2F): 30 bar T_eq = 1.34 °C; 50 bar 6.57 °C; 80 bar 11.07 °C. **At 50 bar, 5 °C is only 1.6 K subcooling; 5 K needs 1.57 °C.** At 30 bar any ΔT ≥ 2 K is below 0 °C; 35 bar ≥ 3 K. Total 8 of 55 points are below 273.15 K (ice/supercooling risk; Chen operated to 270.65 K).

## 5. Reproduce
```
py -3.12 -m venv .venv312 && .venv312\Scripts\python -m pip install -r requirements-equilibrium.txt
set PYTHONPATH=src
.venv312\Scripts\python -m mh100.validation.generate_p2f_curve      # regenerate cache + provenance
.venv312\Scripts\python -m mh100.validation.equilibrium_validation
.venv312\Scripts\python -m mh100.validation.subcooling_points
.venv312\Scripts\python -m pytest                                   # pinned env: 80 pass, 1 skip (CadQuery); default py3.14 uses the cached curve and skips live-library tests
```
