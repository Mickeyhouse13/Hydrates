// C++ port of Controller/purge_logic.py. Read that file first: it carries the explanations.
#include "purge_logic.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

const char *const MODE_NAMES[] = {"OFF", "MANUAL", "AUTO"};
const char *const PHASE_NAMES[] = {"IDLE", "MANUAL", "PREPURGE", "READY", "COLD", "CLEARING", "DONE"};
const char *const FAULT_NAMES[] = {"RESTARTED", "BLOCK_PROBE", "SURFACE_PROBE", "AIR_PROBE", "ROOM_PROBE",
                                   "FLOW_SENSOR", "NO_FLOW", "FLOW_WHEN_CLOSED", "CONFIG_DEFAULTS"};
const char *const STATUS_NAMES[] = {"ok", "stale", "fail", "absent"};

// Defaults are placeholders, NOT validated (see purge_logic.py CONFIG).
const CfgSpec CFG_SPECS[C_COUNT] = {
    {"margin_warn_k", 3.0f, 0.5f, 20.0f, false},   {"margin_hyst_k", 0.5f, 0.0f, 5.0f, false},
    {"clear_margin_k", 2.0f, 0.0f, 20.0f, false},  {"cold_c", 10.0f, -30.0f, 40.0f, false},
    {"t_prepurge_s", 600, 0, 7200, true},          {"t_clear_s", 120, 0, 3600, true},
    {"flow_confirm_slpm", 0.2f, 0.01f, 10.0f, false}, {"flow_leak_slpm", 0.1f, 0.01f, 10.0f, false},
    {"t_confirm_s", 10, 1, 300, true},             {"host_timeout_s", 30, 2, 3600, true},
    {"sensor_stale_s", 5, 2, 60, true},            {"surfaces_fitted", 1, 1, 3, true},
    {"room_fitted", 0, 0, 1, true},                {"u_surface_k", 0.3f, 0.0f, 5.0f, false},
    {"u_air_k", 0.2f, 0.0f, 5.0f, false},          {"u_rh_pct", 1.8f, 0.0f, 10.0f, false},
    {"flow_zero_v", 1.0f, 0.0f, 5.0f, false},      {"flow_span_v", 4.0f, 0.1f, 5.0f, false},
    {"flow_fs_slpm", 10.0f, 0.1f, 100.0f, false},
};

// Magnus coefficients (Sonntag 1990 / WMO 2008), hPa and degC
static const float EW[3] = {6.112f, 17.62f, 243.12f};
static const float EI[3] = {6.112f, 22.46f, 272.62f};

float saturation_hpa(float t_c, bool over_ice) {
  const float *k = over_ice ? EI : EW;
  return k[0] * expf(k[1] * t_c / (k[2] + t_c));
}

static float vapour_pressure_hpa(float t_air_c, float rh_pct) {
  return (rh_pct > 0.01f ? rh_pct : 0.01f) / 100.0f * saturation_hpa(t_air_c, false);  // RH is over water
}

static float condensation_point(float e_hpa, bool over_ice) {
  const float *k = over_ice ? EI : EW;
  float x = logf(e_hpa / k[0]);
  return k[2] * x / (k[1] - x);
}

// Fixed-point text: the board's printf may not handle floats.
static const char *fixed(char *buf, size_t n, float v, int decimals) {
  long scale = decimals == 3 ? 1000 : decimals == 2 ? 100 : decimals == 1 ? 10 : 1;
  long x = lroundf(fabsf(v) * scale);
  if (decimals) snprintf(buf, n, "%s%ld.%0*ld", v < 0 && x ? "-" : "", x / scale, decimals, x % scale);
  else snprintf(buf, n, "%s%ld", v < 0 && x ? "-" : "", x);
  return buf;
}

float dew_point(float t_air_c, float rh_pct) { return condensation_point(vapour_pressure_hpa(t_air_c, rh_pct), false); }
float frost_point(float t_air_c, float rh_pct) { return condensation_point(vapour_pressure_hpa(t_air_c, rh_pct), true); }
float surface_margin(float t_surface, float dew, float frost) { return t_surface - (t_surface < 0.0f ? frost : dew); }

PurgeLogic::PurgeLogic() {
  for (int i = 0; i < C_COUNT; i++) cfg[i] = CFG_SPECS[i].def;
}

void PurgeLogic::boot(uint32_t now_ms, bool config_defaults) {
  if (config_defaults) set_fault(F_CONFIG_DEFAULTS, true, now_ms, true);
  last_host_ms = now_ms;
  event(now_ms, "restart", "valve closed, mode OFF");
}

void PurgeLogic::event(uint32_t now_ms, const char *kind, const char *detail) {
  event_seq++;
  Event &e = ring[event_seq % EVENT_RING];
  e.seq = event_seq;
  e.t_ms = now_ms;
  snprintf(e.kind, sizeof e.kind, "%s", kind);
  snprintf(e.detail, sizeof e.detail, "%s", detail ? detail : "");
}

const Event *PurgeLogic::event_after(uint32_t seq) const {
  uint32_t oldest = oldest_seq();
  uint32_t next = seq + 1 > oldest ? seq + 1 : oldest;
  if (next > event_seq) return nullptr;
  return &ring[next % EVENT_RING];
}

void PurgeLogic::set_fault(Fault f, bool on, uint32_t now_ms, bool quiet) {
  uint16_t bit = 1u << f;
  if (on && !(faults & bit)) {
    faults |= bit;
    if (!quiet) event(now_ms, "fault", FAULT_NAMES[f]);
  } else if (!on && (faults & bit)) {
    faults &= ~bit;
    event(now_ms, "fault_cleared", FAULT_NAMES[f]);
  }
}

void PurgeLogic::set_valve(int value, uint32_t now_ms, const char *why) {
  if (value != valve) {
    valve = value;
    valve_since_ = now_ms;
    low_set_ = leak_set_ = false;
    flow_confirmed = 0;
    char detail[64];
    snprintf(detail, sizeof detail, "%s: %s", value ? "open" : "closed", why);
    event(now_ms, "valve", detail);
  }
}

void PurgeLogic::set_phase(Phase p, uint32_t now_ms) {
  if (p != phase) {
    phase = p;
    event(now_ms, "phase", PHASE_NAMES[p]);
  }
}

void PurgeLogic::host_contact(uint32_t now_ms) {
  if (host_lost) {
    host_lost = 0;
    event(now_ms, "host_back", "");
  }
  last_host_ms = now_ms;
}

static bool reply_with(char *reply, size_t size, bool ok, const char *text) {
  snprintf(reply, size, "%s %s", ok ? "OK" : "ERR", text);
  return ok;
}

bool PurgeLogic::set_config(const char *name, float value, char *reply, size_t size) {
  for (int i = 0; i < C_COUNT; i++) {
    const CfgSpec &s = CFG_SPECS[i];
    if (strcmp(name, s.name) != 0) continue;
    if (!isfinite(value) || value < s.lo || value > s.hi) return reply_with(reply, size, false, "value outside limits");
    cfg[i] = s.integer ? roundf(value) : value;
    return true;
  }
  return reply_with(reply, size, false, "unknown setting");
}

bool PurgeLogic::command(uint32_t now_ms, const char *line, char *reply, size_t size) {
  host_contact(now_ms);
  char name[24] = {0};
  const char *space = strchr(line, ' ');
  size_t n = space ? (size_t)(space - line) : strlen(line);
  if (n >= sizeof name) return reply_with(reply, size, false, "unknown command");
  memcpy(name, line, n);
  const char *arg = space ? space + 1 : "";
  char detail[64];

  if (strcmp(name, "MODE") == 0) {
    int m = -1;
    for (int i = 0; i < 3; i++)
      if (strcmp(arg, MODE_NAMES[i]) == 0) m = i;
    if (m < 0) return reply_with(reply, size, false, "unknown mode");
    if (m == MODE_AUTO) {
      if (!commissioned) return reply_with(reply, size, false, "Auto is not commissioned");
      if (has(F_RESTARTED)) return reply_with(reply, size, false, "acknowledge the restart first");
    }
    snprintf(detail, sizeof detail, "MODE %s", arg);
    event(now_ms, "command", detail);
    if (m != mode || m == MODE_AUTO) {
      mode = (Mode)m;
      event(now_ms, "mode", arg);
      if (m == MODE_AUTO) {
        prepurge_ms_ = 0;
        clear_set_ = false;
        set_phase(PH_PREPURGE, now_ms);
      }
    }
    return reply_with(reply, size, true, detail);
  }
  if (strcmp(name, "ACK") == 0) {
    set_fault(F_RESTARTED, false, now_ms);
    set_fault(F_CONFIG_DEFAULTS, false, now_ms);
    return reply_with(reply, size, true, "ACK");
  }
  if (strcmp(name, "END_WARMUP") == 0) {
    if (mode != MODE_AUTO || (phase != PH_COLD && phase != PH_CLEARING) || room_ok_)
      return reply_with(reply, size, false, "only in Auto warm-up without a room dew point");
    if (cold_) return reply_with(reply, size, false, "a surface is still below cold_c or its probe has failed");
    event(now_ms, "warmup_end_confirmed", "operator");
    set_phase(PH_DONE, now_ms);
    return reply_with(reply, size, true, "END_WARMUP");
  }
  if (strcmp(name, "COMMISSION") == 0) {
    commissioned = true;
    event(now_ms, "commissioned", "");
    return reply_with(reply, size, true, "COMMISSION");
  }
  if (strcmp(name, "DECOMMISSION") == 0) {
    commissioned = false;
    event(now_ms, "decommissioned", "");
    if (mode == MODE_AUTO) {  // keep purging: closing the valve could frost a cold stage
      mode = MODE_MANUAL;
      event(now_ms, "mode", "MANUAL");
    }
    return reply_with(reply, size, true, "DECOMMISSION");
  }
  if (strcmp(name, "CFG") == 0) {
    char key[24] = {0};
    const char *eq = strchr(arg, '=');
    if (!eq || (size_t)(eq - arg) >= sizeof key) return reply_with(reply, size, false, "use CFG name=value");
    memcpy(key, arg, eq - arg);
    char *end = nullptr;
    float value = strtof(eq + 1, &end);
    if (end == eq + 1 || *end) return reply_with(reply, size, false, "not a number");
    if (!set_config(key, value, reply, size)) return false;
    for (int i = 0; i < C_COUNT; i++)
      if (strcmp(key, CFG_SPECS[i].name) == 0) {
        char num[16];
        snprintf(detail, sizeof detail, "%s=%s", key, fixed(num, sizeof num, cfg[i], CFG_SPECS[i].integer ? 0 : 3));
      }
    event(now_ms, "config", detail);
    return reply_with(reply, size, true, detail);
  }
  return reply_with(reply, size, false, "unknown command");
}

void PurgeLogic::step(uint32_t now_ms, const Reading surfaces[3], const Reading &air, const Reading &room,
                      const Reading &flow) {
  uint32_t dt = stepped_ ? now_ms - last_ms_ : 0;
  stepped_ = true;
  last_ms_ = now_ms;
  int fitted = (int)cfg[C_SURFACES_FITTED];
  room_ok_ = cfg[C_ROOM_FITTED] > 0.5f && room.ok();
  char detail[64];

  // Probe faults
  bool extra_bad = false;
  for (int i = 1; i < fitted; i++) extra_bad |= !surfaces[i].ok();
  set_fault(F_BLOCK_PROBE, !surfaces[0].ok(), now_ms);
  set_fault(F_SURFACE_PROBE, extra_bad, now_ms);
  set_fault(F_AIR_PROBE, !air.ok(), now_ms);
  set_fault(F_ROOM_PROBE, cfg[C_ROOM_FITTED] > 0.5f && !room.ok(), now_ms);
  set_fault(F_FLOW_SENSOR, !flow.ok(), now_ms);

  // Host link: carry on with the mode either way
  if (!host_lost && now_ms - last_host_ms > (uint32_t)(cfg[C_HOST_TIMEOUT] * 1000)) {
    host_lost = 1;
    snprintf(detail, sizeof detail, "no command for %d s; continuing %s", (int)cfg[C_HOST_TIMEOUT], MODE_NAMES[mode]);
    event(now_ms, "host_lost", detail);
  }

  // Dew and frost point, margins
  out.dew = out.frost = out.room_dew = NAN;
  for (int i = 0; i < 3; i++) out.margins[i] = NAN;
  if (air.ok()) {
    out.dew = dew_point(air.value, air.rh);
    out.frost = frost_point(air.value, air.rh);
    for (int i = 0; i < fitted; i++)
      if (surfaces[i].ok()) out.margins[i] = surface_margin(surfaces[i].value, out.dew, out.frost);
  }
  if (room_ok_) out.room_dew = dew_point(room.value, room.rh);
  out.margin = NAN;
  int probe = -1;
  for (int i = 0; i < 3; i++)
    if (!isnan(out.margins[i]) && (probe < 0 || out.margins[i] < out.margin)) {
      out.margin = out.margins[i];
      probe = i;
    }
  out.margin_probe = probe + 1;
  out.margin_unc = NAN;
  if (probe >= 0) {
    float rh_hi = air.rh + cfg[C_U_RH] < 100.0f ? air.rh + cfg[C_U_RH] : 100.0f;
    float e_unc = fabsf(dew_point(air.value, rh_hi) - out.dew);
    float t_unc = fabsf(dew_point(air.value + cfg[C_U_AIR], air.rh) - out.dew);
    out.margin_unc = sqrtf(cfg[C_U_SURFACE] * cfg[C_U_SURFACE] + e_unc * e_unc + t_unc * t_unc);
  }

  // Mode decides the valve
  bool probe_fault = has(F_BLOCK_PROBE) || has(F_SURFACE_PROBE);
  float clear_at = room_ok_ ? out.room_dew + cfg[C_CLEAR_MARGIN] : cfg[C_COLD];
  bool any_below = false;
  for (int i = 0; i < fitted; i++)
    if (surfaces[i].ok() && surfaces[i].value < clear_at) any_below = true;
  bool cold = probe_fault || any_below;
  cold_ = cold;
  if (mode == MODE_OFF) {
    set_phase(PH_IDLE, now_ms);
    set_valve(0, now_ms, "mode OFF");
  } else if (mode == MODE_MANUAL) {
    set_phase(PH_MANUAL, now_ms);
    set_valve(1, now_ms, "manual low purge");
  } else {
    if (phase == PH_PREPURGE) {
      set_valve(1, now_ms, "Auto pre-purge");
      if (flow_confirmed) prepurge_ms_ += dt;
      if (prepurge_ms_ >= (uint32_t)(cfg[C_T_PREPURGE] * 1000)) {
        snprintf(detail, sizeof detail, "pre-purged %lu s with flow", (unsigned long)(prepurge_ms_ / 1000));
        event(now_ms, "ready_to_cool", detail);
        set_phase(PH_READY, now_ms);
      }
    } else if (phase == PH_READY) {
      set_valve(1, now_ms, "Auto: waiting for cooldown");
      if (any_below) set_phase(PH_COLD, now_ms);
    } else if (phase == PH_COLD || phase == PH_CLEARING) {
      set_valve(1, now_ms, "Auto: cold stage");
      if (room_ok_ && !cold) {
        if (!clear_set_) {
          clear_set_ = true;
          clear_since_ = now_ms;
          set_phase(PH_CLEARING, now_ms);
        }
        if (now_ms - clear_since_ >= (uint32_t)(cfg[C_T_CLEAR] * 1000)) {
          char num[16];
          snprintf(detail, sizeof detail, "surfaces >= room dew point + %s K", fixed(num, sizeof num, cfg[C_CLEAR_MARGIN], 1));
          event(now_ms, "purge_complete", detail);
          set_phase(PH_DONE, now_ms);
        }
      } else {
        clear_set_ = false;
        set_phase(PH_COLD, now_ms);
      }
    }
    if (phase == PH_DONE) {
      // Hysteresis: reopen only when a surface falls margin_hyst_k below the threshold that closed the valve.
      bool recold = probe_fault;
      for (int i = 0; i < fitted; i++)
        if (surfaces[i].ok() && surfaces[i].value < clear_at - cfg[C_MARGIN_HYST]) recold = true;
      if (recold) {
        event(now_ms, "recooled", probe_fault ? "probe fault" : "a surface is cold again");
        clear_set_ = false;
        set_phase(PH_COLD, now_ms);
        set_valve(1, now_ms, "Auto: cold again");
      } else {
        set_valve(0, now_ms, "Auto: warm-up purge complete");
      }
    }
    if (probe_fault && valve == 0) set_valve(1, now_ms, "Auto: probe fault, holding purge");
  }

  // Flow checks: separate from the valve command
  uint32_t confirm_ms = (uint32_t)(cfg[C_T_CONFIRM] * 1000);
  if (flow.ok() && valve) {
    if (flow.value >= cfg[C_FLOW_CONFIRM]) {
      low_set_ = false;
      if (!flow_confirmed) {
        flow_confirmed = 1;
        char num[16];
        snprintf(detail, sizeof detail, "%s SLPM", fixed(num, sizeof num, flow.value, 2));
        event(now_ms, "flow_confirmed", detail);
      }
      set_fault(F_NO_FLOW, false, now_ms);
    } else {
      if (!low_set_) {
        low_set_ = true;
        low_since_ = now_ms;
      }
      uint32_t from = (int32_t)(low_since_ - valve_since_) > 0 ? low_since_ : valve_since_;
      if (now_ms - from >= confirm_ms) {
        set_fault(F_NO_FLOW, true, now_ms);
        flow_confirmed = 0;
      }
    }
  } else if (!valve) {
    set_fault(F_NO_FLOW, false, now_ms);
  }
  if (flow.ok() && !valve && flow.value >= cfg[C_FLOW_LEAK]) {
    if (!leak_set_) {
      leak_set_ = true;
      leak_since_ = now_ms;
    }
    uint32_t from = (int32_t)(leak_since_ - valve_since_) > 0 ? leak_since_ : valve_since_;
    if (now_ms - from >= confirm_ms) set_fault(F_FLOW_WHEN_CLOSED, true, now_ms);
  } else {
    leak_set_ = false;
    if (flow.ok()) set_fault(F_FLOW_WHEN_CLOSED, false, now_ms);
  }

  // "Dry" is never shown while anything is wrong
  if (faults || isnan(out.margin)) dry = 0;
  else if (dry) dry = out.margin >= cfg[C_MARGIN_WARN] - cfg[C_MARGIN_HYST];
  else dry = out.margin >= cfg[C_MARGIN_WARN];

  out.end_warmup_needed = mode == MODE_AUTO && (phase == PH_COLD || phase == PH_CLEARING) && !room_ok_;
}
