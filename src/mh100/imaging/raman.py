"""Raman spectra of the CH4 nu1 region: peak fitting and a rule-based classification. THIS IS INFERENCE, not observation.

Reference positions are those reported in Chen, Pinho & Hartman 2017 (Fig. 4, main text): methane hydrate small cavity (5^12) 2915 cm-1,
large cavity (5^12 6^2) 2904 cm-1, methane gas 2916 cm-1; FWHM 3.6, 2.7 and 0.9 cm-1 with an 1800 grooves/mm grating, 532 nm excitation.
The 2915 hydrate band and the 2916 gas band are only 1 cm-1 apart, so the 2904 cm-1 large-cavity band is the discriminating feature.
A dissolved-methane band is NOT taken from Chen and is therefore not used unless the caller supplies a verified position.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from mh100._lazy import lazy_attr

curve_fit = lazy_attr("scipy.optimize", "curve_fit")

GAS_CM1 = 2916.0
HYDRATE_LARGE_CM1 = 2904.0
HYDRATE_SMALL_CM1 = 2915.0
WINDOW = (2890.0, 2930.0)


def gaussian(x, a, c, w):
    return a * np.exp(-0.5 * ((x - c) / (w / 2.3548)) ** 2)


def peak_model(x, *p):
    n = (len(p) - 1) // 3
    y = np.full_like(x, p[-1], dtype=float)
    for i in range(n):
        y += gaussian(x, p[3 * i], p[3 * i + 1], p[3 * i + 2])
    return y


def fit_peaks(x, y, centres, widths, bounds_cm1=1.2):
    """Gaussian fit with centres constrained to +/- bounds_cm1 around the starting centres. Returns list of dicts (amp, centre, fwhm) + baseline."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    p0, lo, hi = [], [], []
    for c, w in zip(centres, widths):
        a0 = max(float(np.interp(c, x, y) - np.percentile(y, 10)), 1.0)
        p0 += [a0, c, w]
        lo += [0.0, c - bounds_cm1, 0.3]
        hi += [np.inf, c + bounds_cm1, 8.0]
    p0.append(float(np.percentile(y, 10)))
    lo.append(-np.inf)
    hi.append(np.inf)
    popt, pcov = curve_fit(peak_model, x, y, p0=p0, bounds=(lo, hi), maxfev=20000)
    err = np.sqrt(np.diag(pcov))
    peaks = [{"amp": popt[3 * i], "centre": popt[3 * i + 1], "fwhm": popt[3 * i + 2], "centre_sigma": err[3 * i + 1]} for i in range(len(centres))]
    resid = y - peak_model(x, *popt)
    return peaks, float(popt[-1]), float(np.std(resid))


@dataclass(frozen=True)
class Classification:
    label: str                 # "hydrate" | "gas only" | "hydrate + gas" | "inconclusive"
    kind: str = "inferred"
    evidence: str = ""
    large_cavity_snr: float = 0.0
    resolution_ok: bool = True


def classify(x, y, snr_min=5.0, resolution_cm1=None):
    """Classify a CH4 nu1 spectrum from the fitted 2904 (hydrate), 2915 (hydrate) and 2916 (gas) bands.
    hydrate requires the 2904 large-cavity band with SNR >= snr_min. resolution_cm1 (if given) must be <= ~1.5 to separate 2915/2916."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    m = (x >= WINDOW[0]) & (x <= WINDOW[1])
    peaks, base, noise = fit_peaks(x[m], y[m], (HYDRATE_LARGE_CM1, HYDRATE_SMALL_CM1, GAS_CM1), (2.7, 3.6, 0.9))
    large, small, gas = peaks
    noise = max(noise, 1e-9)
    snr_l, snr_g = large["amp"] / noise, gas["amp"] / noise
    res_ok = resolution_cm1 is None or resolution_cm1 <= 1.5
    has_h = snr_l >= snr_min and large["fwhm"] > 1.2
    has_g = snr_g >= snr_min and gas["fwhm"] < 2.0
    if has_h and has_g:
        lab = "hydrate + gas"
    elif has_h:
        lab = "hydrate"
    elif has_g:
        lab = "gas only"
    else:
        lab = "inconclusive"
    ev = (f"2904 band: amp/noise {snr_l:.1f}, FWHM {large['fwhm']:.1f} cm-1; 2916 band: amp/noise {snr_g:.1f}, FWHM {gas['fwhm']:.1f} cm-1; "
          f"2915/2916 are 1 cm-1 apart so only the 2904 band discriminates" + ("" if res_ok else "; spectral resolution too coarse to separate 2915/2916"))
    return Classification(lab, "inferred", ev, float(snr_l), res_ok)


def synthetic_spectrum(hydrate_amp=0.0, gas_amp=0.0, noise=1.0, seed=0, x=None):
    rng = np.random.default_rng(seed)
    x = np.linspace(2880, 2940, 1200) if x is None else x
    y = 20 + gaussian(x, hydrate_amp, 2904.0, 2.7) + gaussian(x, hydrate_amp * 0.5, 2915.0, 3.6) + gaussian(x, gas_amp, 2916.0, 0.9)
    return x, y + rng.normal(0, noise, x.shape)
