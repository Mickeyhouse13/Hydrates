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
    ChannelDef(id="purge_slpm", label="N₂ purge", unit="sL/min", kind=Kind.MEASURED),
    ChannelDef(id="enclosure_dewpoint_c", label="Enclosure dew point", unit="°C", kind=Kind.MEASURED),
    ChannelDef(id="hydrate_status", label="Hydrate status (INFERRED)", unit="-", kind=Kind.INFERRED,
               description="0 none, 1 optical change detected, 2 Raman-confirmed; classification is inference"),
]}

PRESSURE_CHANNELS = ("p_up_bar", "p_down_bar")
