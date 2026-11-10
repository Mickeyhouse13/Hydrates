# MH-100 Rev A — Candidate components with supplier-backed data (comparative, NOT a purchase list)

Only items whose manufacturer data was actually retrieved are listed. **No purchase or substitution is proposed or approved.** Items not yet researched are named at the end with no part numbers.

| Item | Part (manufacturer) | Key published data | Source | Status / caveat |
|---|---|---|---|---|
| TEC (candidate) | CP50141 (Same Sky, formerly CUI) | 15×15×4.0 mm, sealed; Imax 5 A, Vmax 2.1 V, Qmax 5.5 W (27 °C) / 6.1 W (50 °C), ΔTmax 68 / 75 K, R 0.31 Ω; −40…100 °C | https://www.sameskydevices.com/product/thermal-management/peltier-devices/single-stage-peltier-modules/cp50141 ; datasheet https://www.sameskydevices.com/product/resource/cp50.pdf ; 3D https://www.sameskydevices.com/product/resource/3dmodel/cp50141 | ratings verified on the page; curves not read |
| TEC (candidate) | CP35147 (Same Sky) | 15×15×4.7 mm, sealed; 3.5 A, 2.1 V, 3.9 W / 4.3 W, 68 / 75 K, R 0.44 Ω | .../cp35147 ; https://www.sameskydevices.com/product/resource/cp35.pdf | as above |
| TEC (candidate) | CP20151 (Same Sky) | 15×15×5.02 mm, sealed; 2 A, 3.8 V, 3.7 W / 4.0 W, 66 / 72 K, R 1.6 Ω | .../cp20151 ; https://www.sameskydevices.com/product/resource/cp20.pdf | as above |
| TEC (reference, oversized) | CP14-127-06-L1-W4.5, MFG 56760-505 (Tark Thermal Solutions) | 40×40×3.81 mm, unsealed; 49.3 W, 70.5 K, 6.0 A, 13.9 V, 2.17 Ω at Th 27 °C (50.8 W/73.5 K at 35 °C, 53.5 W/78.8 K at 50 °C); max 80 °C; 21 g; AWG 18 leads 114 mm | datasheet rev 00 (06-01-2022) supplied by the owner | curves are graphs; 34–74× over capacity for the load |
| TEC (earlier shortlist) | CP040-3032, CP049-3042-A (Same Sky) | 30×30 mm; 40.3 W / 28.6 W | Same Sky product pages | oversized (Phase 6) |
| Liquid cold plate | PLT-UN40F (Koolance) | 40×40 mm cooling area; Ni-plated Cu body, brass top, EPDM; G 1/4 BSPP; 0.044 K/W and 1 psi at 5 L/min; 8 kgf/cm² max, 100 °C | https://koolance.com/cold-plate-40mm-plt-un40f | resistance at 25–100 mL/min unknown; thickness not stated; oversized |
| Capillary | TSU100375 (Molex / Polymicro) | ID 100 ± 4 µm, OD 363 ± 10 µm (finished OD provisional), 100 kpsi proof test (not a pressure rating) | Molex product page (earlier phases) | finished OD, bend radius, sealing unconfirmed |
| Raman objectives (existing/historical) | Olympus LCPLN50XIR (owned); MPlanN 10×/0.25 (published, Chen 2017) | see `config/equipment.yaml` | manufacturer listings / paper | MPlanN envelope placeholder |
| Fluid hardware (historical, not verified installed) | 2× Teledyne ISCO 65DM, Equilibar ZF1SNN8 BPR (200 bar), 2× WIKA A-10 (up to 207 bar, ±0.5 %) | Chen et al. 2017 | paper | installed range/accuracy unknown |

**Not yet researched (no part numbers invented):** PT100 sensors and cabling, PEEK stock/standoffs, sapphire window/insert and optical covers, illumination (reflected/transmitted) hardware, qualified capillary fittings, video camera and optical adapters, coolant pump/chiller, purge-flow restrictor/vent hardware, small (<40 mm) liquid cold plates.
