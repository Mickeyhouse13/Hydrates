# Automated nucleation cycling

**Status: simulation only. Not released for the real rig.** Code: `Controller/cycling.py` (the cycles),
`backend/mh100_app/nucleation.py` (the statistics).

## What it does

Nucleation is random, so one induction time says little. The cycler cools the block to a target below the equilibrium
temperature, holds until the capillary-wall probe warms, lets the hydrate grow briefly, melts it, and repeats.

| Outcome | Meaning | Used as |
|---|---|---|
| nucleated | the probe warmed after watching began | a waiting time |
| censored | nothing formed within the longest watch | "at least this long" |
| void | hydrate formed, or the signal was disturbed, before watching began | left out, counted separately |

Try it: start the controller with `--sim`, connect the temperature controller, arm the interlock, then Start on
Control > Nucleation Cycling. `python Controller/cycling.py 200` runs 200 cycles on a fast clock.

## Reading the numbers

- **Waiting starts after the settling, the baseline and a 15 s guard**, about 2 minutes after the block arrives. Anything
  faster is void. If more than half of the cycles are void, use a warmer target.
- **Leaving void cycles out is unbiased only if the nucleation rate is constant.** The Weibull shape tests that: it should
  include 1. Otherwise do not use the mean or the rate.
- **Cycles on one capillary may not be independent.** Melted hydrate can make the next nucleation easier (the memory
  effect). The page compares the first and second half of the cycles; a difference is flagged, but no difference is not
  proof of independence. Test the melt temperature and time before trusting a rate.
- **Subcooling uses the equilibrium temperature you type in** and the cold block, not the fluid. The reactor pressure is
  not measured by this program.

## Checked in simulation

Simulated formations with a known time (0.07 K warming, 0.004 K noise per reading, 1 reading per second):

| Simulated mean wait | Cycles | Result |
|---|---|---|
| 600 s | 3 × 150 | estimates 522, 535 and 651 s; no false and no missed formation |
| 3000 s | 60 | estimate 2845 s |
| 150 s | 150 | estimate 128 s; 107 void |
| 60 s | 150 | 144 void: too fast for this program |
| never | 30 × 2 h | no false formation in 60 h |

Detected onsets were within 10 s of the true time. The warming, its shape and the noise are assumptions: the real probe has
not been fitted, and a smaller or slower warming would be missed or void.

## Limits it runs under

It starts only with the safety interlock armed and the five temperature rules set to trip, and stays 2 K inside the
interlock's limits. It ends with the TE output off, checked by readback, when it finishes or is stopped, and when the
interlock trips or is disarmed, a reading or the probe is lost, a command is not read back, someone else changes the
setpoint or output, or a temperature is not reached in time. After a crash, the next start turns the output off once the
controller is connected.

## Needed before a real run

Each of these needs a person to check it and sign:

1. **A safe state when this PC or program stops.** The TE controller keeps its last setpoint, so a dead PC leaves the stage
   cold or warm with nobody watching. Needs a hardware timer or relay, or an operator present for the whole run.
2. **Gas released by each melt.** Work out the amount and confirm the pressure path and relief can take it on every cycle,
   with a real pressure reading feeding the interlock. See `docs/MH100_pressure_qualification_gate.md`.
3. **The probe fitted and checked** against a formation seen by Raman or the camera.
4. **The interlock limits set for the experiment and proof-tested** on the real instruments.
5. **The melt condition shown to erase memory** for the fluid in use.
6. **Thermal cycling tolerance** of the capillary, its seals and the TE module for the number of cycles planned.

Removing the simulation-only check is a code change that should be reviewed together with the signed list.
