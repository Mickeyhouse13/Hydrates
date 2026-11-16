"""Growth-kinetics engine: Chen et al. (2017) Eq. 10 (combined heat-transfer / mixed
mass-transfer-crystallization resistance), evaluated only at the 6 published pressures
where Table 2's fitted constants (h', k', kC, Cm) are tabulated -- never interpolated,
since the paper does not publish a continuous P-dependence of these apparatus-specific
fitted parameters.

Everything returned here is explicitly labeled PUBLISHED-APPARATUS BENCHMARK (silicon-
Pyrex chip, Chen's fitted constants) -- never presented as a MH-100 prediction. The
separate MH-100-specific model (fit only to MH-100 measurements) lives in mh100_fit.py.

"Alternative heat-transfer model" (Fig. 8b in the design brief): the repository does not
have Freer et al.'s fitted coefficients (that paper and its supporting information are not
available here), so this module does NOT claim to reproduce it. Instead it computes the
heat-transfer-ONLY limit of Chen's own Eq. 10 (i.e. r_heat alone, as if mass-transfer and
crystallization offered no resistance) as an honestly-labeled illustrative upper bound,
and says so explicitly in every result that uses it.
"""
from __future__ import annotations

from mh100.calculations import chen_model as cm

BENCHMARK_LABEL = "Chen 2017 published-apparatus benchmark (silicon-Pyrex chip, Table 2 fitted constants)"
ALT_LABEL = ("Illustrative heat-transfer-only limit of Chen's own Eq. 10 (r_heat alone). "
             "NOT Freer et al.'s published model -- its fitted coefficients are not available in this repository.")


class KineticsError(ValueError):
    pass


TABLE2_PRESSURES_BAR = tuple(r[1] for r in cm.TABLE2)


def _row(p_bar: float) -> dict:
    try:
        return cm.params_at(p_bar)
    except KeyError:
        raise KineticsError(
            f"Chen 2017 Table 2 has fitted constants only at {TABLE2_PRESSURES_BAR} bar; "
            f"{p_bar} bar is not one of them, and the paper does not publish a continuous P-dependence to interpolate."
        )


def published_point(p_bar: float, subcooling_k: float) -> dict:
    """Eq. 10 total growth velocity at a published Table-2 pressure and chosen subcooling,
    plus its two component limits (r_heat, r_cryst) and the Cm this pressure implies."""
    row = _row(p_bar)
    Cm = cm.cm_at(p_bar)
    r_heat = cm.r_heat(row["h_prime"], subcooling_k)
    r_cryst = cm.r_cryst(row["k_prime"], row["kC"], Cm)
    v_total = cm.r_total(row["h_prime"], row["k_prime"], row["kC"], subcooling_k, Cm)
    return {
        "p_bar": p_bar, "subcooling_k": subcooling_k,
        "v_um_s": v_total * 1e6, "r_heat_um_s": r_heat * 1e6, "r_cryst_um_s": r_cryst * 1e6,
        "cm_mol_m3": Cm, "teq_k": row["Teq_K"], "source": BENCHMARK_LABEL,
    }


def heat_transfer_only_point(p_bar: float, subcooling_k: float) -> dict:
    row = _row(p_bar)
    v = cm.r_heat(row["h_prime"], subcooling_k)
    return {"p_bar": p_bar, "subcooling_k": subcooling_k, "v_um_s": v * 1e6, "source": ALT_LABEL}


def _subcooling_grid(lo: float = 0.5, hi: float = 4.0, n: int = 15) -> list[float]:
    if n < 2:
        return [lo]
    step = (hi - lo) / (n - 1)
    return [round(lo + i * step, 4) for i in range(n)]


def fig6a_growth_vs_flow(p_bar: float, subcooling_k: float) -> dict:
    """Fig. 6(a): Chen's Eq. 10 has no CH4-flow-rate term, and Chen et al. report propagation
    rate as independent of CH4 flow in the original apparatus -- so the published-benchmark
    curve is flat across the apparatus's reported flow range; this is reported, not modelled."""
    pt = published_point(p_bar, subcooling_k)
    lo, hi = cm.FLOW_RANGE_ULMIN
    xs = [lo, hi]
    ys = [pt["v_um_s"], pt["v_um_s"]]
    return {
        "fig_id": "6a", "title": "Growth rate vs. CH4 flow rate",
        "x_label": "CH4 flow rate [uL/min]", "y_label": "Propagation rate [um/s]",
        "series": [{"name": f"{p_bar:.1f} bar, {subcooling_k:g} K subcooling", "x": xs, "y": ys,
                    "provenance": BENCHMARK_LABEL}],
        "notes": ["Eq. 10 has no flow-rate term; Chen et al. report the propagation rate is "
                  "not primarily driven by CH4 flow rate in the original apparatus -- the flat "
                  "line is that reported independence, not a model fit to flow-rate data."],
    }


def fig6b_growth_vs_subcooling(pressures_bar: tuple[float, ...] | None = None,
                                subcool_lo: float = 0.5, subcool_hi: float = 4.0, n: int = 15) -> dict:
    """Fig. 6(b): Eq. 10 growth velocity vs subcooling, one curve per published pressure."""
    pressures_bar = pressures_bar or TABLE2_PRESSURES_BAR
    xs = _subcooling_grid(subcool_lo, subcool_hi, n)
    series = []
    for p in pressures_bar:
        ys = [published_point(p, dt)["v_um_s"] for dt in xs]
        series.append({"name": f"{p:.1f} bar", "x": xs, "y": ys, "provenance": BENCHMARK_LABEL})
    return {
        "fig_id": "6b", "title": "Growth rate vs. subcooling",
        "x_label": "Subcooling delta-T [K]", "y_label": "Propagation rate [um/s]",
        "series": series, "notes": [f"Eq. 10 evaluated at the {len(pressures_bar)} published Table 2 pressures."],
    }


def fig6c_growth_vs_pressure(subcooling_k: float = 3.0, pressures_bar: tuple[float, ...] | None = None) -> dict:
    """Fig. 6(c): Eq. 10 growth velocity vs pressure at fixed subcooling."""
    pressures_bar = pressures_bar or TABLE2_PRESSURES_BAR
    xs = list(pressures_bar)
    ys = [published_point(p, subcooling_k)["v_um_s"] for p in xs]
    return {
        "fig_id": "6c", "title": "Growth rate vs. pressure",
        "x_label": "Pressure [bar abs]", "y_label": "Propagation rate [um/s]",
        "series": [{"name": f"{subcooling_k:g} K subcooling", "x": xs, "y": ys, "provenance": BENCHMARK_LABEL}],
        "notes": ["Eq. 10 evaluated only at the 6 published Table 2 pressures (no interpolation of the fitted constants)."],
    }


def fig8a_combined_model(p_bar: float, subcool_lo: float = 0.5, subcool_hi: float = 4.0, n: int = 25) -> dict:
    """Fig. 8(a): the combined Eq. 10 model -- heat-transfer limit, mixed MT/crystallization
    limit, and the series-resistance total -- overlaid vs subcooling at one pressure."""
    xs = _subcooling_grid(subcool_lo, subcool_hi, n)
    pts = [published_point(p_bar, dt) for dt in xs]
    return {
        "fig_id": "8a", "title": f"Combined kinetics model at {p_bar:.1f} bar",
        "x_label": "Subcooling delta-T [K]", "y_label": "Rate [um/s]",
        "series": [
            {"name": "Heat-transfer limit (r_heat)", "x": xs, "y": [p["r_heat_um_s"] for p in pts], "provenance": BENCHMARK_LABEL},
            {"name": "Mixed MT/crystallization limit (r_cryst)", "x": xs, "y": [p["r_cryst_um_s"] for p in pts], "provenance": BENCHMARK_LABEL},
            {"name": "Total (Eq. 10 series resistance)", "x": xs, "y": [p["v_um_s"] for p in pts], "provenance": BENCHMARK_LABEL},
        ],
        "notes": [f"Cm at {p_bar:.1f} bar = {cm.cm_at(p_bar):.4g} mol/m^3 (inverted from Table 2 beta_B, "
                  "per Chen's ESI eq. S9; Cm itself is not tabulated directly)."],
    }


def fig8b_alternative_heat_transfer(p_bar: float, subcool_lo: float = 0.5, subcool_hi: float = 4.0, n: int = 25) -> dict:
    """Fig. 8(b): Eq. 10 total vs the heat-transfer-only limit, so the gap between them is
    visible (that gap is where mass-transfer/crystallization resistance matters)."""
    xs = _subcooling_grid(subcool_lo, subcool_hi, n)
    total = [published_point(p_bar, dt)["v_um_s"] for dt in xs]
    alt = [heat_transfer_only_point(p_bar, dt)["v_um_s"] for dt in xs]
    return {
        "fig_id": "8b", "title": f"Alternative heat-transfer-only bound at {p_bar:.1f} bar",
        "x_label": "Subcooling delta-T [K]", "y_label": "Rate [um/s]",
        "series": [
            {"name": "Eq. 10 total (benchmark)", "x": xs, "y": total, "provenance": BENCHMARK_LABEL},
            {"name": "Heat-transfer-only limit (alternative)", "x": xs, "y": alt, "provenance": ALT_LABEL},
        ],
        "notes": [ALT_LABEL],
    }


def fig8c_residuals(measurements: list[dict]) -> dict:
    """Fig. 8(c): residual diagnostics -- measured MH-100 growth velocity minus the Eq. 10
    benchmark prediction and minus the heat-transfer-only alternative, at each measurement's
    own (pressure, subcooling). Only pressures matching a published Table 2 point can be
    compared this way (Eq. 10's fitted constants are not interpolated); other measurements
    are reported with a note instead of a fabricated comparison.

    `measurements`: list of dicts with p_bar, subcooling_k, measured_v_um_s (e.g. from
    mh100.protocols.analysis.growth_from_run_state for completed Protocol D runs).
    """
    rows = []
    for m in measurements:
        p_bar, dt, v_meas = m["p_bar"], m["subcooling_k"], m["measured_v_um_s"]
        row = {"run_id": m.get("run_id"), "p_bar": p_bar, "subcooling_k": dt, "measured_v_um_s": v_meas}
        try:
            bench = published_point(p_bar, dt)
            alt = heat_transfer_only_point(p_bar, dt)
            row["benchmark_v_um_s"] = bench["v_um_s"]
            row["residual_vs_benchmark_um_s"] = v_meas - bench["v_um_s"]
            row["alt_v_um_s"] = alt["v_um_s"]
            row["residual_vs_alt_um_s"] = v_meas - alt["v_um_s"]
        except KineticsError as e:
            row["benchmark_v_um_s"] = None
            row["residual_vs_benchmark_um_s"] = None
            row["note"] = str(e)
        rows.append(row)
    comparable = [r for r in rows if r.get("residual_vs_benchmark_um_s") is not None]
    rms_benchmark = None
    if comparable:
        rms_benchmark = (sum(r["residual_vs_benchmark_um_s"] ** 2 for r in comparable) / len(comparable)) ** 0.5
    return {
        "fig_id": "8c", "title": "Residual diagnostics: measured vs. benchmark models",
        "x_label": "Measurement index", "y_label": "Residual [um/s]",
        "rows": rows, "n_comparable": len(comparable), "rms_residual_vs_benchmark_um_s": rms_benchmark,
        "notes": [
            "Residual = measured MH-100 velocity minus the model prediction at the SAME (P, subcooling).",
            "Comparable only at the 6 published Table 2 pressures; measurements at other pressures are listed with a note, not a fabricated comparison.",
        ] if rows else ["No MH-100 growth measurements supplied -- attach video_analysis evidence to completed Protocol D runs first."],
    }
