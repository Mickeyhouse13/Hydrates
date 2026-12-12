"""Channel definitions (ids, units, provenance). Pressure channels state absolute vs gauge explicitly (rev_a.yaml: absolute)."""
from __future__ import annotations

from .models import ChannelDef, Kind

CHANNELS: dict[str, ChannelDef] = {c.id: c for c in [
    ChannelDef(id="p_up_bar", label="Upstream pressure", unit="bar abs", kind=Kind.MEASURED, pressure_reference="absolute",
               description="WIKA A-10 at the upstream tee (owner-confirmed); ±0.5% of span",
               uncertainty_note="±1.25 bar for 250 bar range variant; exact installed range unverified"),
    ChannelDef(id="p_down_bar", label="Downstream pressure (BPR inlet)", unit="bar abs", kind=Kind.MEASURED, pressure_reference="absolute",
               description="WIKA A-10 downstream of capillary / BPR inlet (owner-confirmed); ±0.5% of span"),
    ChannelDef(id="dp_mbar", label="Differential pressure (COMPUTED)", unit="mbar", kind=Kind.ESTIMATED, pressure_reference="differential",
               description="Computed as p_up − p_down from two WIKA A-10 absolute transducers. "
                           "Resolution ±1770 mbar — NOT suitable for plugging onset detection (signal ~5-40 mbar). "
                           "Gross blockage alarm only. See docs/wika_a10_dp_assessment.md.",
               uncertainty_note="±1.77 bar (RSS of two ±0.5% span sensors). A dedicated DP transducer is recommended for quantitative plugging measurements."),
    ChannelDef(id="t_rail_c", label="Cooling rail temperature", unit="°C", kind=Kind.MEASURED, description="PT100 in the copper rail (IEC 60751 class A)"),
    ChannelDef(id="t_rail_setpoint_c", label="Rail setpoint", unit="°C", kind=Kind.MEASURED, description="controller setpoint (read-back, not actuated here)"),
    ChannelDef(id="t_fluid_est_c", label="Fluid temperature (ESTIMATE)", unit="°C", kind=Kind.ESTIMATED,
               description="t_rail + modelled contact offset (Phase 7 wedge model 0.34 ± 0.08 K); not a measurement",
               uncertainty_note="offset model unvalidated; k=2 budget ±0.5–0.6 K on subcooling"),
    ChannelDef(id="t_eq_c", label="Hydrate equilibrium temperature at p_up (MODEL)", unit="°C", kind=Kind.ESTIMATED,
               description="Klauda–Sandler model at the measured upstream pressure"),
    ChannelDef(id="subcooling_est_k", label="Subcooling (ESTIMATE)", unit="K", kind=Kind.ESTIMATED, description="t_eq − t_fluid_est"),
    ChannelDef(id="t_hot_c", label="TEC hot side", unit="°C", kind=Kind.MEASURED, description="hot-plate sensor, if instrumented"),
    ChannelDef(id="t_coolant_in_c", label="Coolant inlet", unit="°C", kind=Kind.MEASURED),
    ChannelDef(id="te_control_temp_c", label="Copper cold-block temperature (TE MP-2444)", unit="°C", kind=Kind.MEASURED,
               description="TE Technology TC-36-25 control sensor: the MP-2444 thermistor in the copper cold block, read by the "
                           "Lab Controller feed or the TE software's timestamped log. It is NOT rail temperature: t_rail_c stays "
                           "reserved for a verified rail measurement.",
               uncertainty_note="log column mapping, units and clock must be verified against a real log (docs/commissioning/TE_LOG_CONTRACT.md)"),
    ChannelDef(id="te_setpoint_c", label="Temperature setpoint", unit="°C", kind=Kind.MEASURED,
               description="TE Technology controller setpoint, from the same log (read-back; MH-100 never sets it)"),
    ChannelDef(id="te_output_on", label="TEC output state", unit="-", kind=Kind.MEASURED, description="1 on, 0 off (controller read-back)"),
    ChannelDef(id="te_output_power_pct", label="TEC output power", unit="%", kind=Kind.MEASURED, description="controller read-back"),
    ChannelDef(id="te_alarm_count", label="TE active alarms", unit="-", kind=Kind.MEASURED, description="number of alarms the controller reports"),
    ChannelDef(id="pump_infuse_rate_set_ul_min", label="Pump configured infuse rate", unit="µL/min", kind=Kind.MEASURED,
               description="setting read back from the pump; not the current rate and not a flow measurement"),
    ChannelDef(id="capillary_wall_c", label="Capillary wall temperature (probe at the viewing spot)", unit="°C", kind=Kind.MEASURED,
               description="Thermistor on the capillary's outer wall at the observation zone, read by the TE controller's input 2. "
                           "Used for heat-release onset: hydrate formation warms it by about 0.1-1 K (design model). Missing "
                           "when no probe is fitted (the controller reports sensor 2 open).",
               uncertainty_note="Probe placement and contact are recorded per run; absolute accuracy uncalibrated, only changes are used."),
    ChannelDef(id="tec_current_a", label="TEC current", unit="A", kind=Kind.MEASURED, description="controller read-back"),
    ChannelDef(id="q_ch4_sccm", label="Methane flow", unit="sccm (0 °C, 1 atm)", kind=Kind.MEASURED,
               description="Methane flow (sccm at STP). SOURCE UNCONFIRMED: no verified instrument feeds this channel yet; the earlier assumption that an ISCO 65DM syringe pump supplies it is NOT supported (the lab's ISCO is a CO₂ feed pump)."),
    ChannelDef(id="q_h2o_ul_min", label="Water flow", unit="µL/min", kind=Kind.MEASURED,
               description="Water flow through the reactor. SOURCE UNCONFIRMED: no verified instrument feeds this channel yet; the earlier assumption that an ISCO 65DM syringe pump supplies it is NOT supported. Distinct from pump_rate_h2o_ul_min "
               "(the Harvard PHD ULTRA's own report)."),
    ChannelDef(id="pump_rate_h2o_ul_min", label="Pump-reported water rate", unit="µL/min", kind=Kind.MEASURED,
               description="Harvard PHD ULTRA 4400 `status` read-back (fL/s converted); signed: + infuse, − withdraw. "
                           "The pump's own reported rate, NOT an independent measurement of flow through the capillary.",
               uncertainty_note="reply layout unverified against the real pump until the bench check is recorded"),
    ChannelDef(id="pump_volume_ul", label="Pump-reported volume", unit="µL", kind=Kind.MEASURED,
               description="Harvard PHD ULTRA 4400 `status` volume (fL converted), sign preserved"),
    ChannelDef(id="pump_state_code", label="Pump state", unit="-", kind=Kind.MEASURED,
               description="0 idle, 1 infusing, 2 withdrawing, 3 stalled (derived from the pump status flags and rate sign)"),
    ChannelDef(id="pump_elapsed_s", label="Pump elapsed pumping time", unit="s", kind=Kind.MEASURED,
               description="Harvard PHD ULTRA 4400 `status` elapsed time"),
    ChannelDef(id="pump_received_unix_s", label="Pump last update (host receipt)", unit="s (unix)", kind=Kind.MEASURED,
               description="Host wall-clock time at which the last `status` reply was received"),
    ChannelDef(id="isco_co2_pressure_bar", label="CO₂ pump pressure", unit="bar", kind=Kind.MEASURED,
               description="Teledyne ISCO CO₂ feed pump (D-Series controller): the PUMP's own pressure read-back, NOT reactor pressure "
                           "(p_up_bar/p_down_bar). Gauge/absolute basis unconfirmed. No driver yet: reports missing until the controller's "
                           "PC interface is confirmed.",
               uncertainty_note="pump-head model and controller connection unconfirmed"),
    ChannelDef(id="isco_co2_rate_ul_min", label="CO₂ pump rate", unit="µL/min", kind=Kind.MEASURED,
               description="Teledyne ISCO CO₂ feed pump flow read-back (pump-reported), not an independent flow measurement. No driver yet."),
    ChannelDef(id="isco_co2_volume_ul", label="CO₂ pump volume", unit="µL", kind=Kind.MEASURED,
               description="Teledyne ISCO CO₂ feed pump remaining/dispensed volume read-back (pump-reported; which of the two is "
                           "unconfirmed). No driver yet."),
    ChannelDef(id="bronkhorst_water_mass_flow", label="Bronkhorst water mass flow", unit="g/h", kind=Kind.MEASURED,
               description="INDEPENDENT measurement from the Bronkhorst ML120 meter on the water line (read-only RS232 ProPar). Published "
                           "in g/h only after the instrument's own capacity unit is read and recognised. Distinct from the Harvard "
                           "pump-reported rate (pump_rate_h2o_ul_min). Missing unless MH100_LIVE_BRONKHORST_PORT is set.",
               uncertainty_note="real-instrument reading and fluid/installation unverified"),
    ChannelDef(id="bronkhorst_temperature_c", label="Bronkhorst sensor temperature", unit="°C", kind=Kind.MEASURED,
               description="Meter-body temperature reported by the Bronkhorst ML120; not the reactor or fluid temperature."),
    # Stage humidity: the stage purge controller (Controller/stage_purge.py, firmware/stage_purge). Its own USB board;
    # it switches only the dry-air valve. Values are blank while a probe is not reading fresh, never carried forward.
    ChannelDef(id="stage_block_surface_c", label="Block surface temperature", unit="°C", kind=Kind.MEASURED,
               description="PT100 on the block surface beside the capillary (purge controller probe s1). Not the TE "
                           "controller's own sensor, and not the sample temperature.",
               uncertainty_note="class A PT100 after a one-point offset check; offset not yet recorded"),
    ChannelDef(id="stage_surface_2_c", label="Surface 2 temperature", unit="°C", kind=Kind.MEASURED,
               description="Optional second surface probe (purge controller s2); its location is recorded with the run."),
    ChannelDef(id="stage_surface_3_c", label="Surface 3 temperature", unit="°C", kind=Kind.MEASURED,
               description="Optional third surface probe (purge controller s3)."),
    ChannelDef(id="enclosure_air_c", label="Cover air temperature", unit="°C", kind=Kind.MEASURED,
               description="SHT45 inside the humidity cover, near the outlet."),
    ChannelDef(id="enclosure_rh_pct", label="Cover relative humidity", unit="%", kind=Kind.MEASURED,
               description="SHT45 inside the humidity cover; RH over liquid water, also below 0 °C."),
    ChannelDef(id="enclosure_dewpoint_c", label="Cover dew point", unit="°C", kind=Kind.MEASURED,
               description="Computed on the purge controller from the cover T/RH (Magnus, Sonntag 1990 / WMO): over water."),
    ChannelDef(id="enclosure_frostpoint_c", label="Cover frost point", unit="°C", kind=Kind.MEASURED,
               description="Computed on the purge controller from the cover T/RH: over ice. Compared with surfaces below 0 °C."),
    ChannelDef(id="room_air_c", label="Room air temperature", unit="°C", kind=Kind.MEASURED,
               description="Optional room T/RH probe of the purge controller."),
    ChannelDef(id="room_rh_pct", label="Room relative humidity", unit="%", kind=Kind.MEASURED,
               description="Optional room T/RH probe of the purge controller."),
    ChannelDef(id="room_dewpoint_c", label="Room dew point", unit="°C", kind=Kind.MEASURED,
               description="From the room probe; Auto ends the warm-up purge when every surface clears it by the agreed margin."),
    ChannelDef(id="stage_min_margin_k", label="Smallest dew/frost margin", unit="K", kind=Kind.MEASURED,
               description="Smallest (surface temperature − frost point below 0 °C, or − dew point at/above 0 °C) over "
                           "the surface probes reading fresh; stage_margin_probe names the probe."),
    ChannelDef(id="stage_margin_unc_k", label="Margin uncertainty", unit="K", kind=Kind.MEASURED,
               description="Standard uncertainty of the smallest margin from the configured probe accuracies."),
    ChannelDef(id="stage_margin_probe", label="Probe setting the margin", unit="-", kind=Kind.MEASURED,
               description="1 block surface, 2 surface 2, 3 surface 3"),
    ChannelDef(id="purge_slpm", label="Dry-air purge flow (measured)", unit="sL/min", kind=Kind.MEASURED,
               description="Omron flow sensor in the purge line: measured airflow, separate from the valve command."),
    ChannelDef(id="purge_valve_cmd", label="Purge valve command", unit="-", kind=Kind.MEASURED,
               description="1 commanded open, 0 closed (the board's output, not a measurement of flow)."),
    ChannelDef(id="purge_flow_confirmed", label="Purge flow confirmed", unit="-", kind=Kind.MEASURED,
               description="1 once measured flow reached the confirm threshold since the valve opened."),
    ChannelDef(id="purge_mode_code", label="Purge mode", unit="-", kind=Kind.MEASURED, description="0 Off, 1 Manual, 2 Auto"),
    ChannelDef(id="purge_phase_code", label="Purge Auto phase", unit="-", kind=Kind.MEASURED,
               description="0 idle, 1 manual, 2 pre-purge, 3 ready to cool, 4 cold, 5 clearing, 6 done"),
    ChannelDef(id="purge_fault_mask", label="Purge faults (bits)", unit="-", kind=Kind.MEASURED,
               description="Bits in Controller/purge_logic.py FAULTS order"),
    ChannelDef(id="purge_fault_count", label="Purge fault count", unit="-", kind=Kind.MEASURED),
    ChannelDef(id="purge_dry", label="Stage dry", unit="-", kind=Kind.MEASURED,
               description="1 only when every probe reads fresh, no fault stands and the margin is above its threshold."),
    ChannelDef(id="purge_host_lost", label="Purge controller host link lost", unit="-", kind=Kind.MEASURED,
               description="1 while the board has had no command from the Lab Controller; it keeps its mode."),
    ChannelDef(id="hydrate_status", label="Hydrate status (INFERRED)", unit="-", kind=Kind.INFERRED,
               description="0 none, 1 optical change detected, 2 Raman-confirmed; classification is inference"),
]}

PRESSURE_CHANNELS = ("p_up_bar", "p_down_bar")
