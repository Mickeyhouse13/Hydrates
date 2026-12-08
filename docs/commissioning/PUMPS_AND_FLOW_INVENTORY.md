# Pumps, flow and pressure sources: inventory and what is still unverified

MH-100 is the single monitoring and recording app. There is no LabVIEW. The backend on the lab PC owns the pump
serial connections; the TE software owns COM9 and hands temperature over through its log. Pump operation (refill,
run, hold, stop, setpoints) stays on the physical controllers; MH-100 has no pump controls.

| Source | Path | State |
|---|---|---|
| Harvard PHD ULTRA 4400 (water) | lab PC serial → `status` query → backend → Hydrodynamics card, run record | Adapter merged (#32). `status` reply layout **unverified**; bench check Pending (`PHD_ULTRA_BENCH_CHECK.md`) |
| Teledyne ISCO D-Series (CO₂) | direct read-only serial adapter (documented `G` / `G&` queries) | **Not built.** Channels exist (#33), card shows Unavailable. Needs the items below |
| Bronkhorst (water mass flow, independent) | unknown | Channel `bronkhorst_water_mass_flow` exists; card shows Unavailable. Installation/model/interface unconfirmed |
| TE controller temperature | TE software log → backend | Reader merged (#34/#35); real log mapping **Pending** (`TE_LOG_CONTRACT.md`) |
| Reactor pressure (WIKA A-10 ×2) | DAQ read directly by MH-100 | **Unavailable.** Installed DAQ and how MH-100 reads it are unidentified (no LabVIEW) |
| Raman (LabSpec 6) | exported `.txt` files | Paused; see `STEP8_PAUSED_OPEN_ITEMS.md` |

## ISCO D-Series: what blocks the adapter
Teledyne's D-Series manual could not be fetched from the build environment (host blocked), so no `G`/`G&` reply field,
unit, status code, terminator or serial setting has been seen. Nothing is guessed. Needed from the lab:
1. Pump-head model (nameplate), controller firmware, which controller channel is the CO₂ pump (a shared controller can run several pumps).
2. How the controller connects to a PC (RS-232 port/adapter, COM port, baud/parity/unit ID from its Remote/Serial settings screen) and whether any program already uses that port (only one program may hold it).
3. The manual's remote-operation section for `G` and `G&` (PDF or photo), and **one real capture** of each reply with the pump idle, plus the controller display at the same moment (pressure, flow, volume, state, units).
Then the adapter follows the Harvard pattern: fixed documented read-only queries only, one in flight, stale/unavailable with backoff, verified units, original text kept, and readings enabled only after the bench comparison. Refill/run/hold/stop appear only if the verified reply exposes them.
Safety: stopping or switching off the pump can leave the CO₂ line pressurised; the lab operator shows the power-on/shutdown sequence and how depressurisation is verified. MH-100 never sends run/stop/setpoint commands.

## Reactor pressure
Until the installed DAQ (module/chassis, how it reaches the PC, driver/vendor software, channel assignment for the two WIKA transmitters, scaling and absolute/gauge basis) is identified and a real reading is compared with a reference, `p_up_bar`/`p_down_bar` stay Unavailable and ISCO pump pressure is shown only under its own label.

## Keeping readings distinct
`pump_rate_h2o_ul_min` (Harvard-reported) ≠ `q_h2o_ul_min` (unconfirmed source) ≠ `bronkhorst_water_mass_flow` (independent). `isco_co2_pressure_bar` (pump read-back) ≠ `p_up_bar`/`p_down_bar` (reactor).
