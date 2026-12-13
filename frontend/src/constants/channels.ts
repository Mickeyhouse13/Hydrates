/** Human-readable units keyed by exact backend/mh100_app/channels.py IDs.
 * CI contract tests check every key against the Python source of truth. */
export const CHANNEL_UNITS: Record<string, string> = {
  p_up_bar: 'bar abs',
  p_down_bar: 'bar abs',
  dp_mbar: 'mbar (estimated)',
  t_rail_c: '°C',
  t_rail_setpoint_c: '°C',
  t_fluid_est_c: '°C (estimated)',
  t_eq_c: '°C (modeled)',
  subcooling_est_k: 'K (estimated)',
  t_hot_c: '°C',
  t_coolant_in_c: '°C',
  te_control_temp_c: '°C',
  te_setpoint_c: '°C',
  te_output_on: '-',
  te_output_power_pct: '%',
  te_alarm_count: '-',
  capillary_wall_c: '°C',
  pump_infuse_rate_set_ul_min: 'µL/min',
  tec_current_a: 'A',
  q_ch4_sccm: 'sccm (0 °C, 1 atm)',
  q_h2o_ul_min: 'µL/min',
  pump_rate_h2o_ul_min: 'µL/min',
  pump_volume_ul: 'µL',
  pump_state_code: '-',
  pump_elapsed_s: 's',
  pump_received_unix_s: 's (unix)',
  isco_co2_pressure_bar: 'bar',
  isco_co2_rate_ul_min: 'µL/min',
  isco_co2_volume_ul: 'µL',
  bronkhorst_water_mass_flow: 'g/h',
  bronkhorst_temperature_c: '°C',
  purge_slpm: 'sL/min',
  enclosure_dewpoint_c: '°C',
  stage_block_surface_c: '°C',
  stage_surface_2_c: '°C',
  stage_surface_3_c: '°C',
  enclosure_air_c: '°C',
  enclosure_rh_pct: '%',
  enclosure_frostpoint_c: '°C',
  room_air_c: '°C',
  room_rh_pct: '%',
  room_dewpoint_c: '°C',
  stage_min_margin_k: 'K',
  stage_margin_unc_k: 'K',
  stage_margin_probe: '-',
  purge_valve_cmd: '-',
  purge_flow_confirmed: '-',
  purge_mode_code: '-',
  purge_phase_code: '-',
  purge_fault_mask: '-',
  purge_fault_count: '-',
  interlock_armed: '-',
  interlock_tripped: '-',
  interlock_alarm_count: '-',
  purge_dry: '-',
  purge_host_lost: '-',
  hydrate_status: 'inferred',
};

/** te_control_temp_c: the TC-36-25's MP-2444 thermistor in the copper cold block. Never shown as rail temperature
 * (t_rail_c is reserved for a verified rail measurement). Matches the label in backend/mh100_app/channels.py. */
/** Short display names of the channels shown as tiles (the full labels are in backend/mh100_app/channels.py). */
export const CHANNEL_SHORT_LABELS: Record<string, string> = {
  t_rail_c: 'Rail temperature', p_up_bar: 'Upstream pressure', p_down_bar: 'Downstream pressure', dp_mbar: 'Differential pressure',
  q_ch4_sccm: 'Methane flow', q_h2o_ul_min: 'Water flow', te_control_temp_c: 'Cold-block temperature', t_eq_c: 'Equilibrium temperature (model)',
};
export const channelLabel = (id: string) => CHANNEL_SHORT_LABELS[id] ?? id.replace(/_/g, ' ');

export const COLD_BLOCK_LABEL = 'Copper cold-block temperature (TE MP-2444)';
export const COLD_BLOCK_SHORT = 'Cold block (MP-2444)';
export const COLD_BLOCK_NOTE = 'The MP-2444 thermistor sits in the copper cold block; it is not the rail temperature.';
