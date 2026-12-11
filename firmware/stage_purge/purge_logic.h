// Stage purge decision logic: the C++ port of Controller/purge_logic.py (the reference model).
// No hardware calls and no clock of its own, so it builds and runs on a PC too (vector_runner.cpp).
// Keep the two files in step: any change here needs the same change there, then
// `python firmware/stage_purge/make_vectors.py` and both test runs.
#pragma once
#include <math.h>
#include <stdint.h>
#include <stddef.h>

enum Status : uint8_t { ST_OK, ST_STALE, ST_FAIL, ST_ABSENT };
struct Reading {
  float value;
  float rh;  // air and room probes only
  Status status;
  bool ok() const { return status == ST_OK; }
};

enum Mode : uint8_t { MODE_OFF, MODE_MANUAL, MODE_AUTO };
enum Phase : uint8_t { PH_IDLE, PH_MANUAL, PH_PREPURGE, PH_READY, PH_COLD, PH_CLEARING, PH_DONE };
enum Fault : uint8_t {
  F_RESTARTED, F_BLOCK_PROBE, F_SURFACE_PROBE, F_AIR_PROBE, F_ROOM_PROBE, F_FLOW_SENSOR,
  F_NO_FLOW, F_FLOW_WHEN_CLOSED, F_CONFIG_DEFAULTS, F_COUNT
};
extern const char *const MODE_NAMES[];
extern const char *const PHASE_NAMES[];
extern const char *const FAULT_NAMES[];
extern const char *const STATUS_NAMES[];

// Settings, in the order of CONFIG in purge_logic.py.
enum Cfg : uint8_t {
  C_MARGIN_WARN, C_MARGIN_HYST, C_CLEAR_MARGIN, C_COLD, C_T_PREPURGE, C_T_CLEAR, C_FLOW_CONFIRM, C_FLOW_LEAK,
  C_T_CONFIRM, C_HOST_TIMEOUT, C_SENSOR_STALE, C_SURFACES_FITTED, C_ROOM_FITTED, C_U_SURFACE, C_U_AIR, C_U_RH,
  C_FLOW_ZERO_V, C_FLOW_SPAN_V, C_FLOW_FS, C_COUNT
};
struct CfgSpec {
  const char *name;
  float def, lo, hi;
  bool integer;
};
extern const CfgSpec CFG_SPECS[C_COUNT];

float saturation_hpa(float t_c, bool over_ice);
float dew_point(float t_air_c, float rh_pct);
float frost_point(float t_air_c, float rh_pct);
float surface_margin(float t_surface, float dew, float frost);

struct Event {
  uint32_t seq, t_ms;
  char kind[24];
  char detail[64];
};
const int EVENT_RING = 32;

struct Outputs {
  float dew, frost, room_dew, margin, margin_unc, margins[3];
  int margin_probe;  // 1..3, 0 when there is no margin
  int end_warmup_needed;
};

class PurgeLogic {
 public:
  float cfg[C_COUNT];
  bool commissioned = false;
  Mode mode = MODE_OFF;
  Phase phase = PH_IDLE;
  int valve = 0;
  uint16_t faults = 1u << F_RESTARTED;  // every power-up starts here
  int dry = 0;
  int host_lost = 0;
  int flow_confirmed = 0;
  uint32_t last_host_ms = 0;
  Outputs out{};

  // Event ring, read by the host with "EVT? n"
  Event ring[EVENT_RING];
  uint32_t event_seq = 0;  // sequence number of the newest event

  PurgeLogic();
  void boot(uint32_t now_ms, bool config_defaults);
  void host_contact(uint32_t now_ms);
  // One command line without its checksum, e.g. "MODE AUTO". Writes "OK ..." or "ERR ..." to reply.
  bool command(uint32_t now_ms, const char *line, char *reply, size_t reply_size);
  bool set_config(const char *name, float value, char *reply, size_t reply_size);
  void step(uint32_t now_ms, const Reading surfaces[3], const Reading &air, const Reading &room, const Reading &flow);
  bool has(Fault f) const { return faults & (1u << f); }
  const Event *event_after(uint32_t seq) const;  // the oldest event newer than seq still in the ring, or null
  uint32_t oldest_seq() const { return event_seq > EVENT_RING ? event_seq - EVENT_RING + 1 : 1; }

 private:
  uint32_t valve_since_ = 0, low_since_ = 0, leak_since_ = 0, clear_since_ = 0, last_ms_ = 0;
  bool low_set_ = false, leak_set_ = false, clear_set_ = false, stepped_ = false;
  uint32_t prepurge_ms_ = 0;
  bool room_ok_ = false, cold_ = true;
  void event(uint32_t now_ms, const char *kind, const char *detail);
  void set_fault(Fault f, bool on, uint32_t now_ms, bool quiet = false);
  void set_valve(int value, uint32_t now_ms, const char *why);
  void set_phase(Phase p, uint32_t now_ms);
};
