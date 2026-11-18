"""Fluidic schematic (P&ID level) that settles unresolved #39 (gas-feed architecture), #40 (release safety), #41 (stopped-flow at
constant pressure). Writes docs/fluidic_schematic.svg and docs/fluidic_schematic.md with the sizing numbers behind each choice.

Run: PYTHONPATH=src python -m mh100.validation.fluidic_schematic
No component is purchased or final; ratings quoted are vendor catalogue values for the class of device and are flagged in the register.
"""
from __future__ import annotations

import math
import pathlib

import CoolProp.CoolProp as CP

from mh100.calculations import fluids as f, safety_release as sr, startup as su, stopped_flow as sf, subcooling_budget as sb

ROOT = pathlib.Path(__file__).resolve().parents[3]
DOCS = ROOT / "docs"
P, T = 50e5, 278.15
P_MAX = 80e5
Q_STD, Q_W = 0.1e-6 / 60, 1e-9 / 60
LINE_ID, LINE_L = 0.25e-3, 0.30            # MFC -> tee gas line (1/16 in OD, 0.25 mm ID, 0.3 m): the only gas volume at pressure
V_ENC, Q_PURGE = 0.12e-3, 0.2e-3 / 60
MFC_FS_SCCM = 0.7                           # Bronkhorst FG-210CV lowest range 0.014-0.7 mln/min, PN 100 bar (catalogue)
R_I, L_COOL = 50e-6, 0.05


def sizing():
    z = CP.PropsSI("Z", "T", T, "P", P, "Methane")
    c_g = f.density(P, T, "Methane") / CP.PropsSI("M", "Methane")
    q_g = f.gas_flow_actual(Q_STD, P, T)
    v_line = su.tube_volume_m3(LINE_ID, LINE_L)
    n_line = sr.inventory_mol(v_line, P_MAX, T, CP.PropsSI("Z", "T", T, "P", P_MAX, "Methane"))
    std_line = n_line * sr.STD_MOLAR_VOL
    v_lfl = V_ENC * sr.LFL
    lfl_leak_sccm = sr.max_leak_for_lfl(Q_PURGE) * 6e7
    tau = su.gas_time_constant_s(v_line, q_g)
    v_cool = math.pi * R_I**2 * L_COOL
    beta = q_g / (q_g + Q_W)
    ch = sf.charge(v_cool, beta, c_g)
    cov = sf.cover_one_bubble(R_I, 0.71e-3, 124e-6, 10e-6)
    liquid_make_up = cov["n_ch4_mol"] / c_g
    return dict(z=z, c_g=c_g, q_g=q_g, v_line=v_line, std_line=std_line, v_lfl=v_lfl, lfl_leak_sccm=lfl_leak_sccm, tau=tau,
                dpdt=su.dp_dt_pa_s(P, q_g, v_line), beta=beta, n_g=ch["n_g_mol"], make_up_nl=liquid_make_up * 1e12,
                make_up_frac=liquid_make_up / v_cool, dtdp=sb.dteq_dp_k_per_bar(50.0), choked_sccm=sr.choked_mass_flow(P, T, R_I) / 0.016043 * sr.STD_MOLAR_VOL * 6e7)


def svg() -> str:
    W, H = 1400, 600
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Helvetica, Arial, sans-serif" font-size="12">',
         '<defs><marker id="ar" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#333"/></marker></defs>',
         f'<rect width="{W}" height="{H}" fill="#fff"/>',
         '<text x="20" y="28" font-size="17" font-weight="bold">MH-100 Rev A fluidic schematic (proposal, 2026-11-16) — settles unresolved #39, #40, #41</text>']

    def esc(t):
        return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")

    def box(x, y, w, h, title, sub="", fill="#f4f6f8"):
        title, sub = esc(title), esc(sub)
        o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" stroke="#333"/>')
        o.append(f'<text x="{x+w/2}" y="{y+h/2-(6 if sub else -4)}" text-anchor="middle" font-weight="bold">{title}</text>')
        if sub:
            o.append(f'<text x="{x+w/2}" y="{y+h/2+12}" text-anchor="middle" fill="#444">{sub}</text>')

    def line(pts, label="", dash="", color="#333"):
        d = " ".join(f"{'M' if i == 0 else 'L'}{x},{y}" for i, (x, y) in enumerate(pts))
        o.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2" marker-end="url(#ar)" {"stroke-dasharray=\"6,4\"" if dash else ""}/>')
        if label:
            (x0, y0), (x1, y1) = pts[0], pts[-1]
            o.append(f'<text x="{(x0+x1)/2}" y="{min(y0,y1)-6}" text-anchor="middle" fill="#555">{esc(label)}</text>')

    def tag(x, y, t, color="#555"):
        o.append(f'<text x="{x}" y="{y}" fill="{color}">{esc(t)}</text>')

    # gas train (top row, y = 70-120)
    box(20, 70, 110, 50, "CH4 cylinder", "research grade")
    box(160, 70, 130, 50, "PRV-1 regulator", "set 60 bar (<= P_max 80)")
    box(320, 70, 120, 50, "PSV-1 relief", "set 88 bar, to vent")
    box(470, 70, 140, 50, "MFC-1", "0.014-0.7 sccm, PN100")
    box(640, 70, 110, 50, "V-1 shut-off", "normally closed")
    box(780, 70, 100, 50, "CV-1 check", "")
    for a, b in ((130, 160), (290, 320), (440, 470), (610, 640), (750, 780)):
        line([(a, 95), (b, 95)])
    line([(880, 95), (960, 95), (960, 250)], "0.25 mm ID x 0.3 m")
    tag(470, 150, "gas at pressure downstream of MFC-1: 14.7 uL — the only CH4 that can vent", "#8a2b00")
    # water train (bottom row, y = 400-450)
    box(20, 400, 110, 50, "DI water", "degassed")
    box(160, 400, 130, 50, "P-1 ISCO 65DM", "water: const. flow / const. P")
    box(320, 400, 120, 50, "PSV-2 relief", "set 88 bar")
    box(470, 400, 110, 50, "F-1 filter", "0.5 um")
    box(610, 400, 100, 50, "CV-2 check", "")
    box(740, 400, 140, 50, "PT-2 (water)", "0-100 bar abs")
    for a, b in ((130, 290 - 130), ):
        pass
    for a, b in ((130, 160), (290, 320), (440, 470), (580, 610), (710, 740)):
        line([(a, 425), (b, 425)])
    line([(880, 425), (960, 425), (960, 300)])
    # enclosure with tee + capillary (x 900-1200, y 130-330)
    o.append('<rect x="900" y="130" width="310" height="205" rx="8" fill="none" stroke="#2a7" stroke-dasharray="8,5" stroke-width="2"/>')
    o.append('<text x="905" y="122" fill="#2a7">purged enclosure ~0.12 L, dry N2 0.2 sL/min, vented to extraction, CH4 sensor</text>')
    box(920, 250, 80, 50, "TEE-1", "micro-tee 84 nL")
    box(1030, 230, 160, 90, "CAPILLARY", "TSU100375, 100 um ID", fill="#e8f1ff")
    o.append('<text x="1110" y="300" text-anchor="middle" fill="#444">cooled 50 mm, visible 27 mm</text>')
    line([(1000, 275), (1030, 275)])
    box(920, 150, 120, 44, "PT-1 (gas, tee)", "0-100 bar abs")
    line([(980, 194), (980, 250)], dash="1")
    box(1060, 150, 130, 44, "dPT-1", "0-5 bar, <= 1 mbar")
    line([(1090, 194), (1090, 230)], dash="1"); line([(1160, 194), (1160, 230)], dash="1")
    o.append('<text x="1125" y="215" text-anchor="middle" fill="#555" font-size="11">taps at inlet / outlet fittings</text>')
    # outlet -> BPR -> vent (right column)
    line([(1190, 275), (1300, 275), (1300, 380)])
    box(1220, 380, 160, 50, "BPR-1 Equilibar ZF1", "pilot-set 30-80 bar, zero-flow")
    box(1220, 470, 160, 44, "N2 pilot", "e-regulator -> BPR-1 dome")
    line([(1300, 470), (1300, 430)], dash="1")
    line([(1220, 405), (1150, 405), (1150, 525), (1080, 525)])
    box(920, 500, 160, 50, "VENT", "extracted duct + CH4 sensor")
    # trip logic
    o.append('<rect x="20" y="180" width="580" height="190" rx="6" fill="#fff8e6" stroke="#b80"/>')
    tag(35, 205, "Control and trip logic (PLC / logger)", "#000")
    tag(35, 228, "Flowing run: MFC-1 sets CH4 flow; P-1 constant flow sets water; BPR-1 pilot sets P; PT-1, PT-2, dPT-1, T_rail logged.")
    tag(35, 248, "Stopped-flow run: V-1 closed, P-1 in constant-pressure mode at P; BPR-1 holds at zero flow; charge stays at P.")
    tag(35, 268, "Trip A (bore break): PT-1 falls > 2 bar in 1 s -> close V-1, stop P-1. Vented inventory <= 14.7 uL line (26 % of LFL).")
    tag(35, 288, "Trip B (plug): dPT-1 > 10 x run baseline -> stop P-1, close V-1, hold T; log event.")
    tag(35, 308, "Trip C (overpressure): PT-1 or PT-2 > 82 bar -> stop P-1, close V-1 (PSV-1/2 at 88 bar are the mechanical backstop).")
    tag(35, 328, "Trip D (enclosure CH4 sensor > 20 % LFL) -> close V-1, stop P-1, purge at max.")
    tag(35, 352, "Solid = process, dashed = sensing / pilot. Not a procurement drawing.", "#777")
    o.append("</svg>")
    return "\n".join(o)


def md(s) -> str:
    L = ["# Fluidic schematic (proposal) — MH-100 Rev A\n",
         "Generated by `mh100.validation.fluidic_schematic`; drawing `fluidic_schematic.svg`. Settles unresolved #39 (gas feed), #40 (release safety) "
         "and #41 (stopped-flow at constant pressure) at the schematic level. Component classes are catalogue-verified; models are examples, not selections.\n",
         "![schematic](fluidic_schematic.svg)\n",
         "## 1. Architecture\n",
         "- **Gas side is flow-controlled, not pumped.** Cylinder → forward regulator (PRV-1, 60 bar) → relief (PSV-1) → thermal mass-flow controller "
         "(MFC-1) → normally-closed shut-off (V-1) → check valve → tee. The ISCO pump is removed from the gas side.",
         "- **Water side keeps the ISCO 65DM** in constant-flow mode for flowing runs and constant-pressure mode for stopped-flow runs.",
         "- **Pressure is set downstream** by a zero-flow back-pressure regulator (BPR-1, Equilibar ZF1 class, pilot-loaded from an N₂ electronic regulator).",
         "- Sensing: absolute pressure at the tee (PT-1) and on the water feed (PT-2); differential pressure across the capillary (dPT-1) with taps at the inlet and outlet fittings.\n",
         "## 2. Sizing that justifies it\n",
         f"| quantity | value | consequence |", "|---|---|---|",
         f"| gas volume at pressure downstream of MFC-1 (0.25 mm ID × 0.3 m) | {s['v_line']*1e9:.1f} µL | capacitance τ_c = V/Q_g = {s['tau']/60:.0f} min; dP/dt at 0.1 sccm = {s['dpdt']*60/1e5:.1f} bar/min → MFC-1 and BPR-1 respond in minutes, not days (#39) |",
         f"| CH₄ in that volume at P_max 80 bar | {s['std_line']*1e6:.2f} mL (std) | enclosure needs {s['v_lfl']*1e6:.1f} mL (std) to reach the LFL (4.4 % of 0.12 L): **a full vent of the line stays at {s['std_line']/s['v_lfl']*100:.0f} % of the LFL** (#40) |",
         f"| continuous leak the 0.2 sL/min purge dilutes below the LFL | {s['lfl_leak_sccm']:.1f} sccm | MFC-1 full scale {MFC_FS_SCCM} sccm is {s['lfl_leak_sccm']/MFC_FS_SCCM:.0f}× lower: even a wide-open MFC cannot make the box flammable (confirm the valve's wide-open flow with the vendor) |",
         f"| choked discharge of a sheared bore with a large upstream volume (old architecture) | {s['choked_sccm']/1000:.1f} L/min | {s['choked_sccm']/s['lfl_leak_sccm']:.0f}× the dilutable leak: this is what the small line volume removes |",
         f"| stopped-flow make-up per covered bubble (P-1 in constant-pressure mode) | {s['make_up_nl']:.0f} nL of water advances ({s['make_up_frac']*100:.1f} % of the cooled volume) | replaces a {sf.isolated_pressure_drop(sf.cover_one_bubble(R_I, 0.71e-3, 124e-6, 10e-6)['n_ch4_mol'], s['n_g'], P)/1e5:.2f} bar / {sf.isolated_pressure_drop(sf.cover_one_bubble(R_I, 0.71e-3, 124e-6, 10e-6)['n_ch4_mol'], s['n_g'], P)/1e5*s['dtdp']:.2f} K loss in a rigid isolated charge (#41) |",
         "\n## 3. Component classes (catalogue-verified) and open points\n",
         "| tag | class | example / rating | open point |", "|---|---|---|---|",
         "| MFC-1 | thermal MFC, lowest range, PN 100 bar | Bronkhorst EL-FLOW Prestige FG-210CV: 0.014–0.7 mln/min, up to 100 bar | methane calibration; wide-open valve flow; shut-off option (S suffix) could replace V-1 |",
         "| BPR-1 | zero-flow dome-loaded BPR | Equilibar ZF1: 1/16 in ports, 200 bar, Cv 0.015, holds pressure at true zero flow | pilot regulator resolution (≤ 0.05 bar = 0.007 K); low-dead-volume HPLC ports |",
         "| P-1 | syringe pump, water | ISCO 65DM (historical) | constant-pressure mode stability at nL displacements |",
         "| PRV-1, PSV-1/2 | forward regulator; relief | 60 bar set; 88 bar set (10 % above P_max; capillary 53 MPa Lamé, fittings ≥ 35 MPa) | relief sizing is trivial at these flows; choose low-internal-volume bodies |",
         "| PT-1/2, dPT-1 | absolute 0–100 bar; differential 0–5 bar ≤ 1 mbar | physics 09 requirement | dPT-1 wetted volume and tap dead volume vs 0.39 µL reactor |",
         "| V-1, CV-1/2, F-1 | NC shut-off; check valves; 0.5 µm filter | HPLC-class, ≥ 100 bar | internal volumes (each adds to the 14.7 µL) |",
         "| vent | extracted duct with CH₄ sensor | — | lab safety review (unresolved #40 stays open until reviewed) |",
         "\n## 4. What this does not settle\n",
         "- Fitting/seal design and the assembly pressure qualification (unresolved #2, Inner-Lok query pending).",
         "- Memory-effect reset between runs (#42): with this schematic a stopped-flow charge is renewed by a short flowing interval; the hold time above T_eq is still uncharacterised.",
         "- The MFC's wide-open flow and the BPR pilot resolution are vendor questions, not calculations."]
    return "\n".join(L) + "\n"


def main():
    s = sizing()
    (DOCS / "fluidic_schematic.svg").write_text(svg(), encoding="utf-8")
    (DOCS / "fluidic_schematic.md").write_text(md(s), encoding="utf-8")
    print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in s.items()})


if __name__ == "__main__":
    main()
