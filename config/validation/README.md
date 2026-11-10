# Validation datasets (experimental CH4 + pure water, L-H-V)

| File | Source | Notes |
|---|---|---|
| `boettger2016_vlh.csv` | Böttger, Kamps, Maurer, *Fluid Phase Equilib.* 407 (2016) 209–216, Table 3 (PDF supplied by user) | 13 points, 274.19–285.14 K, 2.945–8.895 MPa. Stated uncertainties: T ±0.05 K, p ±0.028–0.054 MPa (about 0.1 %, listed per row). Transcribed by hand from the PDF; two points at 283.14 K. Their fit, eq. (1): ln(p/MPa) = 30.35 − 8031.3/(T/K), mean (max) abs deviation 0.034 (0.076) MPa. Methane 99.5 vol-% pure. |
| `../equilibrium_chen2017_measured.csv` | Chen, Pinho, Hartman, *Lab Chip* 2017, Table 1 | microscopy; ±0.01 K stated repeatability |
| `../equilibrium_nist156_via_chen2017.csv` | NIST SRD #156 values as printed in Chen Table 1 | compilation, not a new measurement |

The NIST ThermoML record for Böttger (doi 10.1016/j.fluid.2015.03.041) holds only the 14 solubility points, not these hydrate points.
