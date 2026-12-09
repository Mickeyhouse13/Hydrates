"""8.7 Hydrate equilibrium and subcooling: reusable interface + implementations.

PRIMARY MODEL: Klauda-Sandler (2000/2003) as implemented in P2F-HydrateCalc (p2f-HydrateCalcLib, pinned 0.1.0.9,
Kunneman & Sum, SoftwareX 2025, doi:10.1016/j.softx.2025.102422). Pure methane vapour + pure liquid water, no inhibitors.

UNITS: pressure ABSOLUTE [Pa], temperature [K]. Subcooling dT_sub = T_eq(P) - T_fluid is a temperature DIFFERENCE [K].

ISOLATION: every consumer uses the `EquilibriumModel` interface. The live P2F model needs Python <3.13 and pins
numpy==1.26.4 / matplotlib==3.7.5 / thermo==0.5.0 (see requirements-equilibrium.txt), so a provenance-tagged
`CachedCurve` generated from it (config/equilibrium_p2f_klauda_sandler_ch4_water.csv/.json) lets other
interpreters use identical numbers. Experimental tables are `TableEquilibrium` objects used ONLY for validation.

STATUS: predictions are NOT 'verified' until validation against published experimental data is complete;
see validation/equilibrium_validation.py and docs/equilibrium_model.md. `VALIDATION_STATUS` carries this state.
"""
from __future__ import annotations

import abc
import json
import math
import pathlib
import sys

import numpy as np

_CFG = pathlib.Path(__file__).resolve().parents[3] / "config"
WATER_FREEZE_K = 273.15
PINNED_P2F_VERSION = "0.1.0.9"
METHANE_ID = 1  # row ID of CH4 in p2f componentData.csv (ID 0 = H2O)
CO2_ID = 7      # row ID of CO2 in the same table
CACHE_CSV = _CFG / "equilibrium_p2f_klauda_sandler_ch4_water.csv"
CACHE_JSON = _CFG / "equilibrium_p2f_klauda_sandler_ch4_water.json"
CO2_CACHE_CSV = _CFG / "equilibrium_p2f_klauda_sandler_co2_water.csv"
CO2_CACHE_JSON = _CFG / "equilibrium_p2f_klauda_sandler_co2_water.json"
# CO2 + water L-H-V is bounded by the ice point at the low end and by the upper quadruple point Q2 (L-H-V meets
# L-H-L(CO2), where CO2 liquefies) at about 283 K / 45 bar; above it the vapour-phase model no longer applies.
CO2_P_RANGE_BAR = (15.0, 44.5)   # below ~15 bar the solver returned an off-branch root at 14.0 bar (274.48 K > 274.35 K at 14.5)
CO2_VALIDATION_STATUS = ("MODEL ONLY: Klauda-Sandler via P2F for pure CO2 vapour + pure water; not yet checked against "
                         "CO2 hydrate experimental data in this repository")

# Updated by validation; consumers must propagate it into any table they publish.
VALIDATION_STATUS = ("CHECKED vs experiment: Boettger 2016 (13 pts) + Chen 2017 (6 pts), errors quantified in "
                     "outputs/calculations/equilibrium_validation.json; CSMGem benchmark NOT available (licensed)")


class EquilibriumError(RuntimeError):
    pass


class EquilibriumModel(abc.ABC):
    """T_eq(P) for methane + pure water (L-H-V). P absolute [Pa] -> T [K]."""

    name: str = "abstract"
    source: str = ""
    p_min: float = 0.0
    p_max: float = math.inf

    @abc.abstractmethod
    def _t_eq(self, P: float) -> float: ...

    def t_eq(self, P: float) -> float:
        if not (math.isfinite(P) and P > 0):
            raise ValueError("P must be a finite absolute pressure in Pa (> 0)")
        if not (self.p_min <= P <= self.p_max):
            raise ValueError(f"P={P:.4g} Pa outside supported range [{self.p_min:.4g}, {self.p_max:.4g}] of {self.name}")
        return self._t_eq(P)

    def subcooling(self, P: float, t_fluid: float) -> float:
        return subcooling(self.t_eq(P), t_fluid)

    def t_fluid_for_subcooling(self, P: float, dT: float) -> float:
        return self.t_eq(P) - dT

    def metadata(self) -> dict:
        return {"name": self.name, "source": self.source, "p_range_Pa": [self.p_min, self.p_max],
                "validation_status": VALIDATION_STATUS}


class P2FKlaudaSandler(EquilibriumModel):
    """Live Klauda-Sandler L-H-V equilibrium for pure CH4 via p2f_HydrateCalcLib (Python 3.9-3.12 only).

    Guards against the library's silent failure modes (bare `except` returning T=0 / inf), wrong hydrate structure,
    and guess-dependent roots. Supported range defaults to the project design envelope (10-120 bar), not the
    library's unstated validity range.
    """

    name = "P2F-HydrateCalc Klauda-Sandler (CH4 + pure water)"
    source = "Kunneman & Sum, SoftwareX 2025, doi:10.1016/j.softx.2025.102422; Klauda & Sandler, doi:10.1021/ie000322b"
    p_min, p_max = 10e5, 120e5

    def __init__(self, guesses=(280.0, 276.0, 284.0, 272.0, 288.0), tol_K=2e-3, require_pinned=True, component_id=METHANE_ID):
        try:
            from p2f_HydrateCalcLib import model as _m  # noqa: PLC0415
        except Exception as e:  # ImportError or dependency/ABI errors
            raise EquilibriumError(f"p2f_HydrateCalcLib unavailable on Python {sys.version.split()[0]}: {e}") from e
        self._model = _m
        self.version = self._installed_version()
        if require_pinned and self.version != PINNED_P2F_VERSION:
            raise EquilibriumError(f"p2f-HydrateCalcLib {self.version} != pinned {PINNED_P2F_VERSION}")
        self.guesses, self.tol_K = tuple(guesses), tol_K
        self.component_id = component_id
        self._cache: dict[float, float] = {}

    @staticmethod
    def _installed_version():
        from importlib.metadata import version
        return version("p2f-HydrateCalcLib")

    def _solve(self, P, guess):
        m = self._model.KlaudaSandler2003([self.component_id], [1.0], "P", temperature=guess, pressure=P)
        T = float(m.temperature)
        if not (150.0 < T < 400.0) or not math.isfinite(T):
            raise EquilibriumError(f"solver failure (T={T}) at P={P:.4g} Pa, guess={guess}")
        if T <= WATER_FREEZE_K:
            # library selects liquid/ice from the INITIAL GUESS; below ~273.15 K (quadruple point ~25.6 bar) L-H-V is metastable
            raise EquilibriumError(f"T_eq={T:.3f} K <= 273.15 K at P={P:.4g} Pa: L-H-V invalid, ice branch not supported")
        if m.eqStructure != "I" or m.eqPhase != "L-H-V":
            raise EquilibriumError(f"unexpected equilibrium {m.eqStructure}/{m.eqPhase} at P={P:.4g} Pa, T={T:.2f} K")
        return T

    def _t_eq(self, P):
        key = round(P, 3)
        if key in self._cache:
            return self._cache[key]
        roots = []
        for g in self.guesses[:3]:
            try:
                roots.append(self._solve(P, g))
            except EquilibriumError:
                continue
        if len(roots) < 2:
            raise EquilibriumError(f"fewer than 2 converged roots at P={P:.4g} Pa")
        if max(roots) - min(roots) > self.tol_K:
            raise EquilibriumError(f"guess-dependent roots at P={P:.4g} Pa: {roots}")
        T = float(np.mean(roots))
        self._cache[key] = T
        return T


class TableEquilibrium(EquilibriumModel):
    """Piecewise-linear ln(P) vs 1/T interpolation of a tabulated dataset; extrapolation rejected.
    Used for EXPERIMENTAL validation datasets and for CachedCurve."""

    def __init__(self, T_K, P_Pa, source, name=None):
        T, P = np.asarray(T_K, float), np.asarray(P_Pa, float)
        if len(T) < 3 or len(T) != len(P):
            raise ValueError("need >= 3 matched (T, P) points")
        order = np.argsort(T, kind="stable")
        self.T, self.P = T[order], P[order]
        if not np.all(np.diff(np.log(self.P)) > 0):
            raise ValueError("ln(P) must increase strictly with T (duplicate-T points must have increasing P)")
        self._x, self._y = 1.0 / self.T, np.log(self.P)
        self.source, self.name = source, name or source
        self.p_min, self.p_max = float(self.P.min()), float(self.P.max())

    @classmethod
    def from_csv(cls, path, source, name=None):
        d = np.genfromtxt(path, delimiter=",", names=True)
        return cls(d["T_K"], d["P_Pa"], source, name)

    def _t_eq(self, P):
        return float(1.0 / np.interp(np.log(P), self._y, self._x))


HydrateEquilibrium = TableEquilibrium  # backwards-compatible name


class CachedCurve(TableEquilibrium):
    """P2F Klauda-Sandler curve precomputed in the pinned environment; carries its provenance."""

    def __init__(self, csv=CACHE_CSV, meta=CACHE_JSON, name="P2F Klauda-Sandler (cached)"):
        d = np.genfromtxt(csv, delimiter=",", names=True)
        self.provenance = json.loads(pathlib.Path(meta).read_text(encoding="utf-8"))
        super().__init__(d["T_K"], d["P_Pa"], source=self.provenance["source"], name=name)

    def metadata(self):
        return super().metadata() | {"provenance": self.provenance,
                                     "validation_status": self.provenance.get("validation_status", VALIDATION_STATUS)}


def co2_curve() -> CachedCurve:
    """CO2 + water L-H-V (structure I), Klauda-Sandler via P2F, cached with its provenance; 13-44.5 bar."""
    return CachedCurve(CO2_CACHE_CSV, CO2_CACHE_JSON, name="P2F Klauda-Sandler CO2 + water (cached)")


GASES = {"CH4": "methane", "CO2": "carbon dioxide"}


def gas_key(gas: str | None) -> str | None:
    """'CH4' or 'CO2' from what a run records ('CO2', 'co2', 'Carbon dioxide', 'CH4', 'methane'), else None."""
    g = (gas or "").strip().lower().replace(" ", "").replace("₂", "2").replace("₄", "4")
    if g in ("co2", "carbondioxide"):
        return "CO2"
    if g in ("ch4", "methane"):
        return "CH4"
    return None


def model_for_gas(gas: str | None, prefer_live=True) -> EquilibriumModel:
    """The equilibrium curve for a run's guest gas. Unknown gases raise: never fall back to another gas's curve."""
    key = gas_key(gas)
    if key == "CO2":
        return co2_curve()
    if key == "CH4":
        return primary_model(prefer_live)
    raise EquilibriumError(f"no hydrate equilibrium curve for gas {gas!r} (available: CH4, CO2)")


def primary_model(prefer_live=True) -> EquilibriumModel:
    """Primary thermodynamic model: live P2F if the pinned library is importable, else its cached curve."""
    if prefer_live:
        try:
            return P2FKlaudaSandler()
        except EquilibriumError:
            pass
    return CachedCurve()


# ---- Experimental datasets (validation ONLY; never the primary model) ----
def boettger2016():
    """Boettger, Kamps, Maurer 2016 Table 3: 13 L-H-V points, 274.19-285.14 K (sigma_T 0.05 K, sigma_p ~0.1 %)."""
    return TableEquilibrium.from_csv(_CFG / "validation" / "boettger2016_vlh.csv", "Boettger 2016 Table 3")


def boettger2016_eq1(T):
    """Boettger's own correlation of his data, eq. (1): ln(p/MPa) = 30.35 - 8031.3/T  -> p [Pa]."""
    return math.exp(30.35 - 8031.3 / T) * 1e6


def chen2017_measured():
    """Microscopy-measured phase boundary, Chen et al. 2017 Table 1 (+/-0.01 K repeatability), 30.0-80.9 bar."""
    return TableEquilibrium.from_csv(_CFG / "equilibrium_chen2017_measured.csv", "Chen 2017 Table 1 (measured)")


def nist156():
    """NIST SRD #156 values as tabulated in Chen et al. 2017 Table 1."""
    return TableEquilibrium.from_csv(_CFG / "equilibrium_nist156_via_chen2017.csv", "NIST #156 via Chen 2017 Table 1")


def below_freezing(t_fluid):
    """True if fluid T is below 273.15 K (pure-water freezing point): ice/supercooling risk."""
    return t_fluid < WATER_FREEZE_K


def subcooling(t_eq, t_fluid):
    """dT_sub = T_eq - T_fluid [K]. A temperature DIFFERENCE, not an absolute temperature."""
    return t_eq - t_fluid


def t_fluid_for_subcooling(t_eq, dT):
    return t_eq - dT
