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
  tec_current_a: 'A',
  q_ch4_sccm: 'sccm (0 °C, 1 atm)',
  q_h2o_ul_min: 'µL/min',
  purge_slpm: 'sL/min',
  enclosure_dewpoint_c: '°C',
  hydrate_status: 'inferred',
};
