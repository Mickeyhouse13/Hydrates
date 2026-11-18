# Source Register

| Source | Access | Used for |
|---|---|---|
| Chen, Pinho, Hartman, *Lab Chip* 2017, 17, 3051, doi:10.1039/C7LC00645D | **main text read**; **ESI read** (S1–S4 figures, S5–S11 derivations) | apparatus, protocol, Tables 1–2, eqs 2–11, IR uniformity 0.1033 K, constriction onset, C_m inversion; `chen_model.py` |
| Böttger, Kamps, Maurer, *Fluid Phase Equilib.* 407 (2016) 209–216, doi:10.1016/j.fluid.2015.03.041 | **read** (PDF supplied) | Table 3 L–H–V data (13 pts) for model validation; eq. (1) |
| NIST ThermoML record for Böttger (PDF + JSON supplied) | read | confirms it holds only the 14 solubility points (not used) |
| Molex written reply to the owner, 2026-11-15 (TSU100375), relayed by the owner | **read** (text supplied) | OD 363 ± 10 µm includes coating; glass target OD 333 µm; min. bend radius 42.1 mm (40 kpsi) for lifetime; 100 kpsi proof test = industry flaw screen |
| Molex/Polymicro "UV Transparent Fused Silica Capillary Tubing" datasheet 987651-3471 (2016.03) | **read** (official PDF supplied) | TSU100375 dimensions, temperature range, transmission; OD ambiguity |
| Olympus/Evident LCPLN50XIR (user-supplied summary of Evident-China and Edmund Optics listings) | secondary summary; original drawing not seen | NA, OFN, WD 4.35–5.09 mm, cover range, barrel Ø31/L40.5 mm; WD conflict with Edmund 3.76–4.50 mm |
| Kunneman & Sum, *SoftwareX* 2025, doi:10.1016/j.softx.2025.102422; p2f-HydrateCalcLib 0.1.0.9 (wheel inspected); web app amadeusum/P2F-HydrateCalc v1.4.2 (page only, natural-gas scope) | read | primary equilibrium model |
| Molex product page, part 1068150140 (TSU100375), generated 2026-11-09 (PDF supplied) | read | title says "OD 375 um"; table: OD 363 +/- 10 um, coating 15 um/side nominal, ID 100 +/- 4 um, proof test min 100 kpsi (100 %, strength), -65 to +125 C, 25 m min length, net weight 0.198 (unit basis not stated); no bend radius or pressure rating |
| Linkam CAP500 page | read | ≤50 mm controlled length, ≤0.6 mm OD, WD 7.8 mm, 0.1 °C readout; no pressure rating |
| NIST SRD #156, Sloan & Koh (ΔH 436.5 kJ/kg) | via Chen only | ΔH; NIST T_eq as printed by Chen |
| Polymicro TSU technical drawing (UNI_TSU_3_08.pdf, unifibre-optoelettronica.com) cited by the owner | **not read by me** (image-based PDF; read guard) | owner's reading: the listed OD 363 ± 10 µm includes the coating |
| Teflon AF product information (DuPont/Chemours; copy at imt.kit.edu) | **read** (property table) | AF1600/AF2400 n, contact angle, H₂O/O₂/N₂/CO₂ permeability, tensile; no k, no CH₄ (`tubing.py`) |
| US 6896717 (AF2400 pure-gas permeation, H₂/CH₄ selectivity ≈ 4.4) and US 7811362 (AF2400 H₂ 2400 Barrer, citing Alentiev et al., J. Membr. Sci. 126 (1997) 123) | **read** (relevant passages) | derived AF2400 CH₄ ≈ 545 Barrer; Alentiev itself not read |
| PFA film O₂ permeation test report (MIT labnetwork attachment, 2015-07-31) | **read** (summary) | PFA O₂ 5.4 Barrer = upper bound for CH₄ |
| Fluorotherm PFA properties page | **read** | PFA n 1.344, k 0.209 W/m·K, tensile 28–31 MPa, N₂/O₂ permeability ratio |
| arXiv:1202.6582 (SI), glass capillary contact angle | **read** (SI passage) | 41° after basic clean, 5° after O₂ plasma (glass, not fused silica) |
| Airgas research-grade methane; Matheson methane grades PDF | **read** | supply H₂O ≤ 2 ppmv (Airgas research), ≤ 1 / ≤ 3 ppmv (Matheson 5N / 4N) |
| Murphy & Koop, Q. J. R. Meteorol. Soc. 131 (2005) 1539 | equation quoted, **not re-read** | ice vapour pressure in `humidity.py` (checked against 611.7 Pa at 273.16 K) |
| Li et al., AIChE J. 59 (2013) 2145, doi:10.1002/aic.13987 | **abstract read** | initial CH₄ hydrate film thickness tens of µm → ≈10 µm as subcooling 0.5 → 3 K |
| Kitamura & Mori, Cryst. Res. Technol. 2013, doi:10.1002/crat.201300095 | **abstract read**; data not accessed | film growth rate measured at ≈2.5–10 K (values not extracted; unresolved #34) |
| Wu et al., Energy Fuels 27 (2013) 2548 (CH₄–C₃H₈ films) | **summary read** | 0.009–0.034 mm/s/K on water (mixed gas, not pure CH₄) |
| NOAA review, Timescales and Processes of Methane Hydrate Formation (repository.library.noaa.gov/view/noaa/27382) | **read** (passage) | initial interfacial growth "hundreds of µm/s" citing Freer 2001, Liu 2018, Peng 2007 (those not read) |
| Yasuda, Mori & Ohmura, Fluid Phase Equilib. 413 (2016) 170, doi:10.1016/j.fluid.2015.10.006 (NIST ThermoML JSON) | **data read** (57 points via NIST TRC; 278/283 K rows cross-checked twice) | σ(P,T) fit, `interfacial_tension.py`, `config/validation/yasuda2016_ift.csv` |
| Bretherton, J. Fluid Mech. 10 (1961) 166 | **abstract read** | bubble pressure drop 3.58 (3Ca)^(2/3) σ/r, slip W = 1.29 (3Ca)^(2/3) |
| Warnier et al., Microfluid. Nanofluid. 8 (2010) 33, doi:10.1007/s10404-009-0448-z | **passage read** | Bretherton cap term written as 7.16 (3Ca)^(2/3) σ/D_c (confirms the 2× correction) |
| Böttger, Kamps & Maurer 2016 — solubility part (NIST ThermoML JSON, 14 molality points at 283.14/298.15 K) | **data read** | `solubility.py`, `config/validation/boettger2016_solubility.csv`; hydrate Table 3 was already in the repo |
| Epstein 1960 (exact χ² interval for exponential life tests) | textbook result, **not re-read** | `induction_statistics.py` |
| Duan & Mao 2006 (CH₄ solubility model, 273–523 K) | **abstract read**; model not implemented | 5 % accuracy claim 273–283 K; alternative to the 1/T extrapolation |
| Bronkhorst EL-FLOW Prestige FG-210CV catalogue page | **read** | 0.014–0.7 mln/min lowest range, up to 100 bar; MFC-1 class |
| Equilibar ZF zero-flow BPR product page and press material | **read** | 1/16 in ports, 200 bar, Cv 0.015, holds pressure at true zero flow; BPR-1 class |
| Chen & Hartman 2018; Pinho 2017; Coley 2019; Mines 2024 poster; ISCRE25 Chen paper; CSMGem | not read / unavailable | none |

Rule: nothing is attributed to a source marked not read.
