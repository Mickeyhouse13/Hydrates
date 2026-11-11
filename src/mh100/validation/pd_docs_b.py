"""Documents 03 (geometry optimisation and sensitivity) and 04 (multiphysics interaction and uncertainty)."""
from __future__ import annotations

import collections

import numpy as np

from mh100.cad.parameters import Params
from mh100.calculations import subcooling_budget as sb
from mh100.design import axial_thermal as at, study as S
from .pd_common import PLOTS, chain, f, header, table, write_csv

BASE = S.Candidate(100.0, 50.0, "A", "10x")          # Rev A baseline as drawn (50 mm cooled, 27 mm observed)
APPROVED_ID = 100.0                                    # TSU100375 is the approved first-design tube (README 3.2)


def _plot(ctx):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ok = ctx["ok"]
    fig, ax = plt.subplots(1, 3, figsize=(13.5, 4.0))
    cols = {50.0: "#9ecae1", 75.0: "#6baed6", 100.0: "#d62728", 150.0: "#2ca02c", 200.0: "#ff7f0e", 300.0: "#7f7f7f"}
    par = set(ctx["pareto_idx"])
    for i, r in enumerate(ok):
        m = "o" if i in par else "."
        ax[0].scatter(r["power_W"], r["sigma_T_K"], c=cols[r["id_um"]], s=26 if i in par else 8, marker=m, alpha=0.8)
        ax[1].scatter(r["stress_MPa_100bar"], r["window_decades"], c=cols[r["id_um"]], s=26 if i in par else 8, marker=m, alpha=0.8)
    ax[0].set_xlabel("electrical power [W] (MODELLED, cold-side budget / COP)"); ax[0].set_ylabel("sigma_T fluid [K] (1 sigma)"); ax[0].set_title("feasible candidates (big = Pareto)", fontsize=9)
    ax[1].set_xlabel("hoop stress at 100 bar [MPa] (indicator only)"); ax[1].set_ylabel("flow-window breadth [decades]"); ax[1].set_xscale("log")
    for d, c in cols.items():
        ax[1].scatter([], [], c=c, label=f"ID {d:.0f} um")
    ax[1].legend(fontsize=7)
    rb = sorted(ctx["robust"].items(), key=lambda kv: -kv[1][1])[:10]
    ax[2].barh([k for k, _ in rb][::-1], [v[1] for _, v in rb][::-1], color="#6baed6")
    ax[2].set_xlabel("fraction of weight x assumption draws in the best 5"); ax[2].tick_params(axis="y", labelsize=6); ax[2].set_title("robustness of the ranking", fontsize=9)
    fig.tight_layout()
    PLOTS.mkdir(parents=True, exist_ok=True)
    fig.savefig(PLOTS / "pd_geometry_study.png", dpi=150)
    plt.close(fig)


def doc03(ctx):
    rows, ok = ctx["rows"], ctx["ok"]
    h60 = {d: S.hydro(S.Candidate(d, 27.0, "A", "10x"), 60.0) for d in S.GRID_ID}
    L = header("MH-100 - geometry optimisation and sensitivity study", "The CAD dimensions (ID 100 um, 50 mm cooled, 60 mm rail, 30 mm opening, 200 mm capillary) are treated as Rev A baseline parameters, not as optima.")
    L += ["## 1. Scaling laws that drive the result (derived, then checked numerically)", "",
          "* Cooled-zone volume V = pi d^2 L / 4. At a chosen residence time tau the mean velocity is u = L / tau, **independent of d**: Ca, We and the film ratio delta/d depend on tau and L only.",
          "* d enters through Re ~ d, dP ~ 1/d^2 (single phase) and ~ 1/d (bubble caps), interfacial area per volume ~ 1/d, diffusion time ~ d^2, wall resistance, hoop stress and the flow window (Q = V/tau).",
          "* The hydrate volume produced per second per unit bore volume depends on the methane arrival rate per length, i.e. on the gas superficial velocity, **not on d**: at fixed tau the 'all-methane-converts' plug-time bound is ~ 6 tau regardless of d. "
          "Plugging risk therefore cannot be reduced by geometry through volume; it depends on morphology (closure by a wall layer ~ s/r) and conversion, which are UNKNOWN: a measurement-based selection (document 06).",
          "* Thermal entrance L_th = rho cp Q R' ~ 0.06 mm at 0.4 uL/min and ~ 70 mm at 80 uL/min for a 17 K inlet excess (document 07): high-flow (Chen-range) runs need pre-cooling.", "",
          "## 2. Diameter sweep (L = 27 mm, tau = 60 s, 50 bar, 5 C, beta = 0.5; sigma 0.0675 N/m ASSUMED; silica OD fixed at 333 um)", "",
          table(["ID [um]", "Q_tot [uL/min]", "u [mm/s]", "Re_l", "Ca", "film [um]", "film/d", "dP total [mbar]", "bubble freq [Hz]", "a [1/m]", "t_D [s]", "plug bound [s]", "stress @100 bar [MPa]"],
                [[f(d, 0), f(h["Q_tot_ul_min"], 3), f(h["u_mm_s"], 3), f(h["Re_l"], 3), f(h["Ca"], 2), f(h["film_um"], 3), f(h["film_over_d"], 5), f(h["dP_total_mbar"], 1), f(h["bubble_freq_Hz"], 2),
                  f(h["interfacial_area_per_volume_1_m"], 0), f(h["diffusion_time_s"], 1), f(h["plug_bound_s"], 0), f(S.hoop_stress_mpa(S.Candidate(d)), 1)] for d, h in h60.items()]), "",
          "All entries are MODELLED. The hoop stress is an indicator only (fixed 333 um silica OD, so a larger bore thins the wall): it is **not** a pressure rating and ID > 100 um would need new Molex data.", ""]
    # length sweep
    L += ["## 3. Cooled-length sweep (ID 100 um, support A, 10x, standard 27 mm window)", "",
          table(["L_cool [mm]", "observed [mm]", "unobserved [mm]", "modules", "rail [mm]", "V [uL]", "flow window [decades]", "Q_lo-Q_hi [uL/min]", "power [W]", "sigma_T [K]"],
                [[f(r["L_mm"], 0), f(r["L_obs_mm"], 0), f(r["unobserved_mm"], 0), r["n_tec"], f(r["rail_mm"], 1), f(r["V_uL"], 3), f(r["window_decades"], 2), f"{r['Q_lo']:.3f}-{r['Q_hi']:.2f}", f(r["power_W"], 2), f(r["sigma_T_K"], 3)]
                 for r in rows if r["id_um"] == 100.0 and r["support"] == "A" and r["objective"] == "10x" and r["window_mm"] == 27.0]), "",
          "Observed length = longest centred length <= min(cooled length, opening) over which the rail axial variation stays <= 0.05 K (TEC-study criterion). Modules: 15 x 15 mm, 15.6 mm pitch, extraction zone >= 6 mm beyond each end.", ""]
    # constraints
    cnt = collections.Counter()
    for r in rows:
        for fl_ in S.hard_constraints(r):
            cnt[fl_] += 1
    base = S.evaluate(BASE)
    base_fail = S.hard_constraints(base)
    L += ["## 4. Hard constraints (not weighted)", "",
          "1. flow window >= 1 decade within tau = 24-966 s (Chen range), Q >= Q_min (pump minimum, ASSUMED 0.05 uL/min) and thermal entrance <= 25 % of the observed length; "
          "2. optical Abbe limit <= 10 % of the bore; 3. module row fits the rail within +20 mm; **4. cooled length observed to within 2.5 mm (induction-time bias, document 01 section 2.1)**; 5. >= 10 Taylor unit cells in view. "
          "The pressure-boundary requirement is UNDETERMINED for every candidate (capillary rating unknown) and is not used for ranking: it must be met by qualification (document 08).", "",
          table(["constraint failed", "candidates failing (of %d)" % len(rows)], [[k, v] for k, v in cnt.most_common()]), "",
          f"Feasible candidates: **{len(ok)}** of {len(rows)} (pump minimum 0.05 uL/min, bore-closure crystal 5 um). **Rev A baseline as drawn (ID 100, 50 mm cooled, 27 mm observed)** fails: {'; '.join(base_fail) if base_fail else 'none'}.", ""]
    # feasibility vs pump minimum
    L += ["### 4.1 Sensitivity of feasibility to the pump minimum flow (ASSUMED; installed pump capability UNVERIFIED)", "",
          table(["Q_min [uL/min]", "feasible candidates", "feasible IDs [um]", "ID 100 feasible?"],
                [[f(qm, 2), len([r for r in sc if not S.hard_constraints(r)]), ", ".join(f"{d:.0f}" for d in sorted({r['id_um'] for r in sc if not S.hard_constraints(r)})) or "none",
                  "yes" if any(r["id_um"] == 100.0 and not S.hard_constraints(r) for r in sc) else "NO"] for (qm, cr), sc in zip(ctx["labels"], ctx["scen"]) if cr == 5.0]), "",
          "The pump's minimum stable flow is the most consequential unverified number: at 1 uL/min no candidate in the grid meets the 1-decade window.", ""]
    # pareto
    par = [ctx["ok"][i] for i in ctx["pareto_idx"]]
    L += ["## 5. Pareto set and robustness", "",
          f"With the {len(S.OBJECTIVES)} objectives sigma_T, flow window, bore closure, diffusion time, power, stress, alignment error, serviceability, procurement risk, **{len(par)} of {len(ok)}** feasible candidates are non-dominated. "
          "Random weights (Dirichlet) x assumption scenarios (pump minimum 0.01-1 uL/min; wall crystal 2-10 um) rank them:", "",
          table(["candidate", "P(best)", "P(top 5)", "feasible in scenarios (of %d)" % len(ctx["scen"])], [[k, f(v[0], 3), f(v[1], 3), v[2]] for k, v in sorted(ctx["robust"].items(), key=lambda kv: -kv[1][1])[:12]]), "",
          "![study](../../outputs/plots/pd_geometry_study.png)", ""]
    # ID=100 restricted
    sc100 = [[r for r in sc if r["id_um"] == APPROVED_ID] for sc in ctx["scen"]]
    rb100 = S.robustness(sc100, n_weights=1500)
    top100 = sorted(rb100.items(), key=lambda kv: -kv[1][1])[:8]
    L += ["## 6. With the approved first-design tube (TSU100375, ID 100 um) retained", "",
          "The brief requires the first design to use TSU100375, so the ID is fixed; the study then selects length, window, support and objective:", "",
          table(["candidate", "P(best)", "P(top 5)", "feasible in scenarios"], [[k, f(v[0], 3), f(v[1], 3), v[2]] for k, v in top100]), ""]
    best = {}
    for k, v in rb100.items():
        best[k] = v
    sup = collections.Counter()
    for k, v in sorted(rb100.items(), key=lambda kv: -kv[1][1])[:10]:
        sup[k.split("_")[2]] += 1
    L += [f"Support strategy among the ten most robust ID-100 candidates: {dict(sup)}. Observed length equals the cooled length in every feasible candidate (hard constraint), so **the cooled length must be reduced to the observable length (about 25-27 mm) or the opening extended to the cooled length (extended-window variants W57)**.", ""]
    L += ["## 7. Justification of the Rev A parameters", "",
          chain([["ID 100 um", "V = pi d^2 L/4; Q = V/tau; flow window", "pump minimum 0.05 uL/min; tau 24-966 s", "window 1.0-1.6 decades; film 0.05 um; dP 19 mbar", "pump minimum UNVERIFIED", "ID 75-300 um also feasible (sweep); 300 um stress x8", "RETAIN: approved tube (README 3.2); other IDs via future cartridges", "capillary_id 0.100 mm (unchanged)", "pump minimum-flow test; bubble statistics"],
                 ["cooled length 50 mm", "cooled - observed <= 2.5 mm", "observed <= 27 mm (30 mm opening, NA 0.65 limit)", "23 mm unobserved: constraint FAILED", "slow-front bias minutes per mm", "L <= 27 mm std window feasible; L 30-50 mm needs the 57 mm opening", "CHANGE (proposed): cooled length = observed length ~ 27 mm, OR extend the opening to the cooled length", "cooled_length 50 -> 27 mm (proposed)", "induction-time bias test with a seeded front"],
                 ["rail 60 mm", "module row 3 x 15.6 + margin", "15 x 15 mm modules, 6 mm extraction margin", "46.2 mm span: rail 46-47 mm for L = 27 mm", "module pitch ASSUMED", "60 mm only needed for 50 mm cooled", "CHANGE follows the cooled length", "rail_margin / rail_length", "visible axial span <= 0.05 K"],
                 ["observed 27 mm, opening 30 mm", "vignetting-free length = opening - 2 z tan(asin NA)", "NA 0.25: 0.7 mm loss; NA 0.65: 2.4 mm", "27 mm feasible at 50x provisional", "frame thickness / cover gap", "57 mm needs lid + glass redesign", "RETAIN opening for L = 27 mm", "window_length 30 mm", "scan through the opening at both objectives"],
                 ["capillary 200 mm", "free length for fittings / strain relief", "min bend radius UNKNOWN (Molex)", "not derivable now", "n/a", "-", "RETAIN provisional; derive when Molex gives bend radius", "capillary_total_length", "routing mock-up"]]), ""]
    _plot(ctx)
    write_csv("pd_geometry_grid.csv", rows)
    return "\n".join(L)


def doc04(ctx):
    base = S.Candidate(100.0, 27.0, "A", "10x")
    p = S.params_for(base)
    offs = S.offset_samples(base)
    sg = float(np.std(offs))
    pt = (0.15 + 0.002 * 5.0) / np.sqrt(3)
    span = S.span_over(base, S.l_obs_mm(base))
    gm = at.gain_models(p)
    L = header("MH-100 - multiphysics interaction and uncertainty analysis", "It states which interactions are coupled in the model and which are only bounded by sensitivity estimates. **Complete coupling is not claimed.**")
    L += ["## 1. Interaction matrix", "",
          table(["from \\ to", "hydrodynamics", "thermodynamics", "heat transfer", "crystallization", "mechanics", "optics"],
                [["hydrodynamics", "-", "P(x) via dP (0.04 % of P: negligible)", "Q sets L_th and the bore convection (Nu = 4.36 constant; slug-flow enhancement NOT modelled)", "gas arrival rate n_dot sets the hydrate-volume bound", "dP loads the tube (indicator only)", "bubble motion sets frame rate"],
                 ["thermodynamics", "T_eq(P) sets the subcooling window", "-", "dT_sub sets driving force", "growth rate vs subcooling (benchmark range only)", "-", "-"],
                 ["heat transfer", "T_fluid sets viscosity, film (MODELLED, weak)", "T_fluid(x) sets dT_sub(x): COUPLED via the offset model", "-", "latent heat q'_hyd (upper bound 0.078 W/m) feeds the offset (COUPLED as a bound)", "differential expansion of rail / carriers (sensitivity only)", "focus drift from thermal growth (sensitivity only)"],
                 ["crystallization", "constriction raises dP; plug (NOT modelled dynamically)", "-", "latent heat; hydrate layer adds wall resistance (NOT modelled)", "-", "plug stress (NOT modelled)", "crystals scatter / block the view (NOT modelled)"],
                 ["mechanics", "groove / seat set the contact gap delta0", "-", "contact conductance G'(delta0): COUPLED (capillary_support)", "-", "-", "axis height / lateral play set focus and field (COUPLED through the tolerance stack)"],
                 ["optics", "-", "-", "laser heating of the sample (NOT quantified)", "Raman needs the crystal in the spot", "-", "-"]]), "",
          "Coupled in the numerical model: heat transfer <-> mechanics (contact), thermodynamics <-> heat transfer (subcooling from T_fluid), hydrodynamics -> heat transfer (L_th), mechanics -> optics (axis height). "
          "Bounded or sensitivity-only: crystallization <-> hydrodynamics (plugging), crystallization <-> heat transfer (hydrate layer resistance), laser heating, PEEK creep, convection enhancement in slug flow.", "",
          "## 2. External heat-gain boundary conditions: which exist in the assembled geometry", "",
          table(["model", "q' [W/m]", "describes", "exists in the cooled section?", "why"],
                [[k, f(v["q"], 4), v["describes"], "yes" if v["exists_in_cooled_section"] else "no", v["why"]] for k, v in gm.items()]), "",
          f"Only the stack models apply to the cooled section: q'_ext = {gm['c_stack_cover_gap']['q']:.3f}-{gm['c_stack_cover_touching']['q']:.3f} W/m (gap / touching), 2.5x below the 10 W/m2K half-cylinder value ({gm['a_exposed_halfcylinder_h10']['q']:.3f} W/m) behind the 2.19 K and 0.36 K figures. "
          "Offsets with the stack value are given in document 07. The free-cylinder Churchill-Chu value is irrelevant for the covered section and relevant only for uncovered tubing outside the enclosure. (ASSUMED: outside coefficient, shell / window conductivities, 0.5 mm frame-to-lid gap.)", "",
          "## 3. Fluid-temperature uncertainty budget (baseline ID 100, L = 27 mm, support A, MC 300 draws)", "",
          table(["term", "1 sigma [K]", "class"],
                [["offset (delta0 lognormal 0.8, k_AF U(0.10, 0.25), q'_ext U(0.05, 0.15) W/m)", f(sg, 3), "MODELLED, inputs ASSUMED"], ["rail PT100 class A (uniform)", f(pt, 3), "SOURCED tolerance class (IEC 60751)"], ["controller regulation", "0.100", "ASSUMED"],
                 ["axial non-uniformity over the observed length (uniform)", f(span / np.sqrt(12), 3), "MODELLED"], ["RSS", f(float(np.sqrt(sg**2 + pt**2 + 0.1**2 + span**2 / 12)), 3), ""]]), "",
          f"The mean offset ({float(np.mean(offs)):.2f} K) is a correctable bias only after measurement; the 1 sigma above is what remains if the mean is corrected from a perfect model, i.e. it is **not** the uncertainty before calibration (before calibration the offset is uncertain by its whole range, ~0.15-0.45 K).", "",
          "## 4. Subcooling uncertainty versus pressure", "",
          table(["P [bar]", "dT_eq/dP [K/bar]", "offset", "PT100", "controller", "axial", "pressure", "equilibrium model", "RSS [K]"],
                [[f(pb, 0), f(sb.dteq_dp_k_per_bar(pb), 4)] + [f(v, 3) for k, v in sb.uncertainty_budget(pb, sg, axial_span_k=span).items()] for pb in (30.0, 50.0, 80.0)]), "",
          "The equilibrium-model term (RMS 0.18 K against measurements) and the installed absolute transducer (+/-1 bar of 207 bar) dominate once the offset is calibrated: a 1 K subcooling cannot be known better than ~0.3 K without a measured local equilibrium point (dissociation) at the same pressure. "
          "The subcooling requirement of document 01 (10 % of 1 K) is therefore met only by **measuring T_eq in situ** rather than by calculation.", ""]
    return "\n".join(L)
