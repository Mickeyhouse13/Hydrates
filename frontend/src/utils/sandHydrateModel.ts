/**
 * Indicative methane-hydrate formation models for a sand-packed reactor, after
 * Yin, Moridis, Tan & Linga, Applied Energy 220 (2018) 681-704.
 *
 * IMPORTANT: this is NOT the TOUGH+Hydrate simulator used in that paper. It is a small
 * lumped (0-D) model and a coarse 2-D axisymmetric conduction + kinetics model written for
 * qualitative exploration. Everything it outputs is SIMULATED, never measured, and it is
 * not a validated predictor for the MH-100 capillary reactor.
 *
 * Rate law (paper Eq. 2, Kim-Bishnoi form):
 *   n_H = F_A * K0 * A * exp(-dE / RT) * |f_g - f_eq|
 * with fugacity approximated by pressure (f ~ P) and
 *   A = 0.879 * (1 - phi) / r_p * S_H^(2/3),  r_p = sqrt(45 k (1-phi)^2 / phi^3)
 */

export const R_GAS = 8.314462618; // J/mol/K
export const DARCY = 9.869233e-13; // m^2

/** Reactor and sand data from the paper (Tables 1, 4 and 6). */
export const REACTOR = {
  radius_m: 0.051, // internal radius (102 mm ID)
  height_m: 0.12, // internal height
  volume_m3: 0.98e-3, // quoted internal volume (0.98 L)
  sand_mass_kg: 1.4805,
};

export interface KineticParams {
  /** Reaction-area adjustment factor F_A (paper Table 6: 0.23 for step F1) */
  fa: number;
  /** Kinetic constant K0, mol/m^2/Pa/s (Table 4: 3.6e4) */
  k0: number;
  /** Activation energy, J/mol (Table 4: 81.0 kJ/mol) */
  de_j_mol: number;
  /** Porosity (Table 6: 0.448) */
  phi: number;
  /** Intrinsic permeability, Darcy (Table 4: 3.83) */
  perm_darcy: number;
  /** Hydration number N_H (Table 6: 6.1 in step F1) */
  nh: number;
}

export const PAPER_STEP_F1: KineticParams = {
  fa: 0.23,
  k0: 3.6e4,
  de_j_mol: 81000,
  phi: 0.448,
  perm_darcy: 3.83,
  nh: 6.1,
};

/** Hydrate dissociation/formation enthalpy, J per mol CH4 (paper Eq. 1: 54.44 kJ/mol). */
export const Q_H = 54440;
const M_CH4 = 0.01604; // kg/mol
const M_H2O = 0.018015; // kg/mol
const RHO_H = 920; // kg/m^3, methane hydrate

/** Molar volume of hydrate (CH4.nH H2O), m^3/mol. */
export function hydrateMolarVolume(nh: number): number {
  return (M_CH4 + nh * M_H2O) / RHO_H;
}

const V_WATER = M_H2O / 1000; // m^3/mol

/** Methane three-phase equilibrium pressure in Pa (Kamath 1984 fit, valid ~273-286 K). */
export function equilibriumPressurePa(tK: number): number {
  return Math.exp(38.98 - 8533.8 / tK) * 1000;
}

/** Methane compressibility factor, Peng-Robinson EOS (vapour root). */
export function zFactorCH4(pPa: number, tK: number): number {
  const Tc = 190.56, Pc = 4.599e6, w = 0.0115;
  const kappa = 0.37464 + 1.54226 * w - 0.26992 * w * w;
  const alpha = (1 + kappa * (1 - Math.sqrt(tK / Tc))) ** 2;
  const a = (0.45724 * R_GAS * R_GAS * Tc * Tc) / Pc * alpha;
  const b = (0.0778 * R_GAS * Tc) / Pc;
  const A = (a * pPa) / (R_GAS * tK) ** 2;
  const B = (b * pPa) / (R_GAS * tK);
  // Z^3 - (1-B) Z^2 + (A - 3B^2 - 2B) Z - (AB - B^2 - B^3) = 0 ; take the largest real root
  const c2 = -(1 - B), c1 = A - 3 * B * B - 2 * B, c0 = -(A * B - B * B - B * B * B);
  let z = 1;
  for (let i = 0; i < 60; i++) {
    const f = z * z * z + c2 * z * z + c1 * z + c0;
    const df = 3 * z * z + 2 * c2 * z + c1;
    if (Math.abs(df) < 1e-12) break;
    const zn = z - f / df;
    if (Math.abs(zn - z) < 1e-10) { z = zn; break; }
    z = zn;
  }
  return Math.min(Math.max(z, 0.2), 1.2);
}

/** Pore-surface-area density A (m^2 of hydrate surface per m^3 bulk) at hydrate saturation sH. */
export function reactionAreaDensity(sH: number, p: KineticParams): number {
  const k = p.perm_darcy * DARCY;
  const rp = Math.sqrt((45 * k * (1 - p.phi) ** 2) / p.phi ** 3);
  return (0.879 * (1 - p.phi) / rp) * Math.pow(Math.max(sH, 0), 2 / 3);
}

/**
 * Cooling-fluid temperature, Step F1 first interval (paper Fig. 5b): about 288 K down to
 * 274.5 K in 0.66 h, then held. Values are READ FROM THE PLOT, approximate (+/- 0.3 K).
 */
const BATH_TABLE_H_K: [number, number][] = [
  [0, 287.7], [0.1, 285.0], [0.2, 282.7], [0.3, 280.5], [0.4, 278.6],
  [0.5, 277.0], [0.6, 275.5], [0.66, 274.6],
];
export const T_BATH_FINAL_K = 274.5;

export function bathTemperatureK(tHours: number): number {
  const tb = BATH_TABLE_H_K;
  if (tHours <= 0) return tb[0][1];
  if (tHours >= tb[tb.length - 1][0]) return T_BATH_FINAL_K;
  for (let i = 1; i < tb.length; i++) {
    if (tHours <= tb[i][0]) {
      const [t0, v0] = tb[i - 1], [t1, v1] = tb[i];
      return v0 + ((v1 - v0) * (tHours - t0)) / (t1 - t0);
    }
  }
  return T_BATH_FINAL_K;
}

/**
 * Experimental pressure during Step F1, READ FROM paper Fig. 11a (approximate, digitized by eye).
 * Literature data for comparison only.
 */
export const PAPER_F1_PRESSURE_MPA: [number, number][] = [
  [0, 9.5], [0.5, 9.2], [1.0, 8.3], [1.5, 7.0], [2.0, 5.6], [2.5, 4.9],
  [3.0, 4.0], [3.5, 3.3], [4.0, 3.2], [4.5, 3.1], [5.0, 3.1], [6.0, 3.05],
];

/* ---------------------------------------------------------------------------------------- */
/* Lumped (0-D) reactor                                                                      */
/* ---------------------------------------------------------------------------------------- */

export type ReactionMode = 'kinetic' | 'equilibrium';

export interface LumpedInput {
  mode: ReactionMode;
  kin: KineticParams;
  /** Initial pressure, Pa (paper: ~9.5 MPa at start of F1) */
  p0_pa: number;
  /** Initial temperature, K (paper: 288.2 K) */
  t0_k: number;
  /** Initial aqueous saturation (paper end of S1: ~0.42 from 183 mL in 0.44 L pores) */
  sA0: number;
  /** Seed hydrate saturation so the S_H^(2/3) area term is non-zero */
  sH0: number;
  /** Overall heat-transfer conductance reactor <-> cooling fluid, W/K (tuning knob) */
  ua_w_k: number;
  duration_h: number;
  dt_s?: number;
}

export interface LumpedResult {
  t_h: number[];
  p_mpa: number[];
  t_k: number[];
  t_eq_k: number[];
  m_hydrate_g: number[];
  m_water_g: number[];
  m_ch4_g: number[];
  s_h: number[];
  /** Largest relative mass imbalance of (CH4 gas + CH4 in hydrate): should be ~0 */
  ch4_balance_error: number;
}

export function simulateLumped(inp: LumpedInput): LumpedResult {
  const dt = inp.dt_s ?? 5;
  const phi = inp.kin.phi;
  const vPore = phi * REACTOR.volume_m3;
  const vh = hydrateMolarVolume(inp.kin.nh);
  const sandHeat = REACTOR.sand_mass_kg * 1309; // J/K (Table 6 fitted C_R)

  let T = inp.t0_k;
  let sA = inp.sA0;
  let nH = (inp.sH0 * vPore) / vh; // mol hydrate
  let nWater = (sA * vPore) / V_WATER;
  let sH = inp.sH0;
  let sG = 1 - sA - sH;
  let P = inp.p0_pa;
  let nGas = (P * sG * vPore) / (zFactorCH4(P, T) * R_GAS * T);
  const nTotalCH4 = nGas + nH;

  const out: LumpedResult = {
    t_h: [], p_mpa: [], t_k: [], t_eq_k: [], m_hydrate_g: [], m_water_g: [], m_ch4_g: [], s_h: [],
    ch4_balance_error: 0,
  };
  const everySteps = Math.max(1, Math.round(60 / dt));
  const steps = Math.round((inp.duration_h * 3600) / dt);
  const record = (i: number) => {
    out.t_h.push((i * dt) / 3600);
    out.p_mpa.push(P / 1e6);
    out.t_k.push(T);
    out.t_eq_k.push(equilibriumTemperatureK(P));
    out.m_hydrate_g.push(nH * (M_CH4 + inp.kin.nh * M_H2O) * 1000);
    out.m_water_g.push(nWater * M_H2O * 1000);
    out.m_ch4_g.push(nGas * M_CH4 * 1000);
    out.s_h.push(sH);
  };
  record(0);

  for (let i = 1; i <= steps; i++) {
    const tH = ((i - 1) * dt) / 3600;
    const Tb = bathTemperatureK(tH);
    const peq = equilibriumPressurePa(T);
    let dn = 0; // mol hydrate formed this step (negative = dissociated)
    const vGas = sG * vPore;
    const Z = zFactorCH4(P, T);

    if (P > peq) {
      // maximum that brings P exactly to P_eq (avoids overshoot; this is the equilibrium limit)
      const nEq = (peq * vGas) / (Z * R_GAS * T);
      const dnMax = Math.max(0, nGas - nEq);
      if (inp.mode === 'equilibrium') {
        dn = dnMax;
      } else {
        const A = reactionAreaDensity(sH, inp.kin) * (REACTOR.volume_m3); // m^2 total
        const rate = inp.kin.fa * inp.kin.k0 * A * Math.exp(-inp.kin.de_j_mol / (R_GAS * T)) * (P - peq);
        dn = Math.min(rate * dt, dnMax);
      }
      // availability limits
      dn = Math.min(dn, nGas * 0.999, nWater / inp.kin.nh * 0.999);
      // cannot fill the pores with hydrate beyond saturation 1 - sIrr(0.0)
    }

    nH += dn;
    nGas -= dn;
    nWater -= dn * inp.kin.nh;
    sA = (nWater * V_WATER) / vPore;
    sH = (nH * vh) / vPore;
    sG = Math.max(1 - sA - sH, 0.02);

    // lumped energy balance: bath conduction + exothermic hydrate heat
    const cTotal = sandHeat + nWater * M_H2O * 4180 + nH * (M_CH4 + inp.kin.nh * M_H2O) * 2100;
    T += ((inp.ua_w_k * (Tb - T)) * dt + Q_H * dn) / cTotal;

    // pressure from gas inventory (fixed-point on Z)
    for (let it = 0; it < 4; it++) {
      P = (nGas * zFactorCH4(P, T) * R_GAS * T) / (sG * vPore);
    }

    if (i % everySteps === 0) record(i);
  }

  const lastNH = out.m_hydrate_g[out.m_hydrate_g.length - 1] / ((M_CH4 + inp.kin.nh * M_H2O) * 1000);
  const lastGas = out.m_ch4_g[out.m_ch4_g.length - 1] / (M_CH4 * 1000);
  out.ch4_balance_error = Math.abs(lastNH + lastGas - nTotalCH4) / nTotalCH4;
  return out;
}

/** Equilibrium temperature at pressure P (inverse of the Kamath fit). */
export function equilibriumTemperatureK(pPa: number): number {
  return 8533.8 / (38.98 - Math.log(pPa / 1000));
}

/* ---------------------------------------------------------------------------------------- */
/* 2-D axisymmetric map                                                                      */
/* ---------------------------------------------------------------------------------------- */

export interface MapInput {
  kin: KineticParams;
  p0_pa: number;
  t0_k: number;
  /** Aqueous saturation at the top and bottom after Step S1 (paper Fig. 10: ~0.30 / ~0.60) */
  sA_top: number;
  sA_bottom: number;
  sH0: number;
  /** Effective thermal conductivity, W/m/K (paper fitted k_theta_w = 2.5) */
  k_eff: number;
  duration_h: number;
  nr?: number;
  nz?: number;
  snapshots?: number;
}

export interface MapSnapshot {
  t_h: number;
  p_mpa: number;
  T: Float32Array;
  sH: Float32Array;
  sA: Float32Array;
  sG: Float32Array;
}

export interface MapResult {
  nr: number;
  nz: number;
  r_m: number;
  z_m: number;
  snaps: MapSnapshot[];
  /** Hydrate saturation range (min,max) at the final snapshot */
  sH_final_min: number;
  sH_final_max: number;
}

export function simulateMap(inp: MapInput): MapResult {
  const nr = inp.nr ?? 18;
  const nz = inp.nz ?? 32;
  const dr = REACTOR.radius_m / nr;
  const dz = REACTOR.height_m / nz;
  const phi = inp.kin.phi;
  const vh = hydrateMolarVolume(inp.kin.nh);
  const idx = (i: number, j: number) => j * nr + i; // i radial (0=axis), j axial (0=top)

  const T = new Float32Array(nr * nz).fill(inp.t0_k);
  const sH = new Float32Array(nr * nz).fill(inp.sH0);
  const sA = new Float32Array(nr * nz);
  for (let j = 0; j < nz; j++) {
    const s = inp.sA_top + ((inp.sA_bottom - inp.sA_top) * j) / (nz - 1);
    for (let i = 0; i < nr; i++) sA[idx(i, j)] = s;
  }
  const sG = new Float32Array(nr * nz);
  const cellVol = new Float64Array(nr * nz); // m^3 per cell (annulus)
  for (let i = 0; i < nr; i++) {
    const v = Math.PI * ((i + 1) ** 2 - i ** 2) * dr * dr * dz;
    for (let j = 0; j < nz; j++) cellVol[idx(i, j)] = v;
  }
  for (let k = 0; k < nr * nz; k++) sG[k] = Math.max(1 - sA[k] - sH[k], 0.02);

  // volumetric heat capacity, J/m^3/K (sand 2650 kg/m3 x 1309 J/kg/K plus fluids)
  const rhoCsand = (1 - phi) * 2650 * 1309;
  const heatCap = (k: number) => rhoCsand + phi * (sA[k] * 1000 * 4180 + sH[k] * RHO_H * 2100 + sG[k] * 80 * 2200);

  // global gas inventory -> uniform pressure (paper: P practically uniform)
  let P = inp.p0_pa;
  let nGasTot = 0;
  for (let k = 0; k < nr * nz; k++) {
    nGasTot += (P * sG[k] * phi * cellVol[k]) / (zFactorCH4(P, inp.t0_k) * R_GAS * inp.t0_k);
  }

  const alphaMax = inp.k_eff / (rhoCsand + phi * 0.5 * 4.18e6);
  // axis cell has a 4/dr^2 radial coefficient, so bound with that (not the usual 2/dr^2)
  const dtStable = 0.8 / (alphaMax * (4 / (dr * dr) + 2 / (dz * dz)));
  const dt = Math.min(dtStable, 2);
  const steps = Math.round((inp.duration_h * 3600) / dt);
  const nSnap = inp.snapshots ?? 48;
  const snapEvery = Math.max(1, Math.floor(steps / nSnap));
  const pEvery = Math.max(1, Math.round(30 / dt));

  const snaps: MapSnapshot[] = [];
  const take = (step: number) =>
    snaps.push({
      t_h: (step * dt) / 3600, p_mpa: P / 1e6,
      T: T.slice(), sH: sH.slice(), sA: sA.slice(), sG: sG.slice(),
    });
  take(0);

  const Tnew = new Float32Array(nr * nz);
  for (let step = 1; step <= steps; step++) {
    const Tb = bathTemperatureK(((step - 1) * dt) / 3600);
    const peq = (t: number) => equilibriumPressurePa(t);
    // conduction (explicit), Dirichlet bath temperature on the outer r wall, top and bottom
    for (let j = 0; j < nz; j++) {
      for (let i = 0; i < nr; i++) {
        const k = idx(i, j);
        const Tc = T[k];
        const Te = i === nr - 1 ? Tb : T[idx(i + 1, j)];
        const Tw = i === 0 ? Tc : T[idx(i - 1, j)]; // symmetry on the axis
        const Tn = j === 0 ? Tb : T[idx(i, j - 1)];
        const Ts = j === nz - 1 ? Tb : T[idx(i, j + 1)];
        const rc = (i + 0.5) * dr;
        const radial = i === 0
          ? (4 * (Te - Tc)) / (dr * dr)
          : (Te - 2 * Tc + Tw) / (dr * dr) + (Te - Tw) / (2 * rc * dr);
        const axial = (Tn - 2 * Tc + Ts) / (dz * dz);
        Tnew[k] = Tc + (dt * inp.k_eff * (radial + axial)) / heatCap(k);
      }
    }
    // hydrate kinetics per cell + heat release
    let dnTot = 0;
    for (let k = 0; k < nr * nz; k++) {
      let Tk = Tnew[k];
      const pe = peq(Tk);
      if (P > pe && sA[k] > 0.03 && sG[k] > 0.03) {
        const A = reactionAreaDensity(sH[k], inp.kin);
        const rate = inp.kin.fa * inp.kin.k0 * A * Math.exp(-inp.kin.de_j_mol / (R_GAS * Tk)) * (P - pe); // mol/m^3/s
        let dn = rate * dt; // mol per m^3 bulk
        const dnWaterLimit = ((sA[k] - 0.03) * phi) / V_WATER / inp.kin.nh;
        dn = Math.min(dn, dnWaterLimit);
        sH[k] += (dn * vh) / phi;
        sA[k] -= (dn * inp.kin.nh * V_WATER) / phi;
        sG[k] = Math.max(1 - sA[k] - sH[k], 0.02);
        Tk += (Q_H * dn) / heatCap(k);
        dnTot += dn * cellVol[k];
      }
      T[k] = Tk;
    }
    nGasTot = Math.max(nGasTot - dnTot, 1e-6);
    if (step % pEvery === 0) {
      let Tmean = 0, vGas = 0;
      for (let k = 0; k < nr * nz; k++) { Tmean += T[k] * cellVol[k]; vGas += cellVol[k]; }
      Tmean /= vGas;
      let vg = 0;
      for (let k = 0; k < nr * nz; k++) vg += sG[k] * phi * cellVol[k];
      for (let it = 0; it < 4; it++) P = (nGasTot * zFactorCH4(P, Tmean) * R_GAS * Tmean) / vg;
    }
    if (step % snapEvery === 0) take(step);
  }

  let mn = Infinity, mx = -Infinity;
  const last = snaps[snaps.length - 1];
  for (let k = 0; k < nr * nz; k++) { mn = Math.min(mn, last.sH[k]); mx = Math.max(mx, last.sH[k]); }
  return { nr, nz, r_m: REACTOR.radius_m, z_m: REACTOR.height_m, snaps, sH_final_min: mn, sH_final_max: mx };
}
