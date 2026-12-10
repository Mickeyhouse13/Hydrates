// MH-100 stage purge controller: Arduino UNO R4 Minima.
// Wiring: docs/stage_humidity/WIRING_IO_MAP.md. Protocol: Controller/stage_purge.py.
// Decisions: purge_logic.cpp (port of Controller/purge_logic.py). This file only does I/O.
//
// NOT YET COMPILED OR RUN ON HARDWARE. Build: Arduino IDE 2, board "Arduino UNO R4 Minima" (Renesas core),
// library "Adafruit MAX31865" (and its dependency "Adafruit BusIO"). Check every pin, the RTD type and the flow
// sensor scaling against the parts actually bought before powering the valve.
#include <Arduino.h>
#include <EEPROM.h>
#include <SPI.h>
#include <WDT.h>
#include <Wire.h>

#include <Adafruit_MAX31865.h>

#include "purge_logic.h"

#define FIRMWARE_VERSION "1.0.0"
#define BOARD_TAG "UNSET"  // write the unit's label here before flashing; reported as serial=

// RTD: PT100 on an Adafruit MAX31865 board (430 ohm reference). For a PT1000 board use 1000.0 and 4300.0.
const float RTD_NOMINAL = 100.0f;
const float RTD_REFERENCE = 430.0f;
const uint8_t RTD_CS[3] = {10, 9, 8};      // block surface beside the capillary; optional surface 2 and 3
const uint8_t SHT_COVER_ADDR = 0x44;       // SHT45 inside the cover, near the outlet
const uint8_t SHT_ROOM_ADDR = 0x45;        // optional room probe: an SHT4x variant at 0x45 (same bus)
const uint8_t FLOW_PIN = A0;               // Omron flow sensor analog output
const uint8_t VALVE_PIN = 7;               // MOSFET driver IN; 10 k pull-down keeps the valve closed during reset
const float ADC_REF_V = 5.0f;              // VERIFY: the Minima's analog reference is its 5 V rail
const float FLOW_MIN_VALID_V = 0.5f;       // below this the sensor is unpowered or its wire is broken
const uint32_t STEP_MS = 1000;
const uint32_t WATCHDOG_MS = 4000;

Adafruit_MAX31865 rtd[3] = {Adafruit_MAX31865(RTD_CS[0]), Adafruit_MAX31865(RTD_CS[1]),
                            Adafruit_MAX31865(RTD_CS[2])};
PurgeLogic logic;

struct Probe {
  Reading r{NAN, NAN, ST_ABSENT};
  uint32_t last_ok_ms = 0;
  bool have = false;
};
Probe surfaces[3], cover, room, flow;
float flow_volts = NAN;
uint32_t sample_ms = 0, sample_seq = 0, last_step_ms = 0;

// Line protocol: "<text> *HH\n", HH = CRC-8 (poly 0x07, init 0) of <text>
uint8_t crc8(const char *data, size_t n) {
  uint8_t crc = 0;
  for (size_t i = 0; i < n; i++) {
    crc ^= (uint8_t)data[i];
    for (int b = 0; b < 8; b++) crc = crc & 0x80 ? (uint8_t)((crc << 1) ^ 0x07) : (uint8_t)(crc << 1);
  }
  return crc;
}

void send(const char *text) {
  char tail[6];
  snprintf(tail, sizeof tail, " *%02X", crc8(text, strlen(text)));
  Serial.print(text);
  Serial.print(tail);
  Serial.print('\n');
}

// snprintf on this core may not print floats: format them by hand.
void put_float(char *&p, char *end, float v, int decimals) {
  if (isnan(v)) {
    p += snprintf(p, end - p, "nan");
    return;
  }
  long scale = 1;
  for (int i = 0; i < decimals; i++) scale *= 10;
  long n = lroundf(fabsf(v) * scale);
  p += snprintf(p, end - p, "%s%ld", v < 0 && n ? "-" : "", n / scale);
  if (decimals) p += snprintf(p, end - p, ".%0*ld", decimals, n % scale);
}

// Settings memory
const uint32_t STORE_MAGIC = 0x4D485047;  // "MHPG"
const uint16_t STORE_VERSION = 1;
struct Stored {
  uint32_t magic;
  uint16_t version;
  uint8_t commissioned;
  float cfg[C_COUNT];
  uint8_t crc;
};

bool load_settings() {
  Stored s;
  EEPROM.get(0, s);
  if (s.magic != STORE_MAGIC || s.version != STORE_VERSION ||
      s.crc != crc8((const char *)&s, offsetof(Stored, crc)))
    return false;
  char reply[64];
  for (int i = 0; i < C_COUNT; i++)
    if (!logic.set_config(CFG_SPECS[i].name, s.cfg[i], reply, sizeof reply)) return false;
  logic.commissioned = s.commissioned;
  return true;
}

void save_settings() {
  Stored s;
  memset(&s, 0, sizeof s);
  s.magic = STORE_MAGIC;
  s.version = STORE_VERSION;
  s.commissioned = logic.commissioned;
  memcpy(s.cfg, logic.cfg, sizeof s.cfg);
  s.crc = crc8((const char *)&s, offsetof(Stored, crc));
  EEPROM.put(0, s);
}

// Sensors
void update(Probe &p, bool fitted, bool ok, float value, float rh, uint32_t now) {
  if (!fitted) {
    p.r = {NAN, NAN, ST_ABSENT};
  } else if (ok) {
    p.r = {value, rh, ST_OK};
    p.last_ok_ms = now;
    p.have = true;
  } else if (p.have && now - p.last_ok_ms < (uint32_t)(logic.cfg[C_SENSOR_STALE] * 1000)) {
    p.r.status = ST_STALE;  // the last value, marked stale: never passed on as a fresh reading
  } else {
    p.r = {NAN, NAN, ST_FAIL};
  }
}

uint8_t sht_crc(const uint8_t *d) {  // Sensirion: poly 0x31, init 0xFF
  uint8_t crc = 0xFF;
  for (int i = 0; i < 2; i++) {
    crc ^= d[i];
    for (int b = 0; b < 8; b++) crc = crc & 0x80 ? (uint8_t)((crc << 1) ^ 0x31) : (uint8_t)(crc << 1);
  }
  return crc;
}

bool read_sht4x(uint8_t addr, float &t_c, float &rh) {
  Wire.beginTransmission(addr);
  Wire.write(0xFD);  // measure, high repeatability
  if (Wire.endTransmission() != 0) return false;
  delay(10);
  uint8_t d[6];
  if (Wire.requestFrom(addr, (uint8_t)6) != 6) return false;
  for (int i = 0; i < 6; i++) d[i] = Wire.read();
  if (sht_crc(d) != d[2] || sht_crc(d + 3) != d[5]) return false;
  t_c = -45.0f + 175.0f * ((d[0] << 8) | d[1]) / 65535.0f;
  rh = -6.0f + 125.0f * ((d[3] << 8) | d[4]) / 65535.0f;
  rh = rh < 0 ? 0 : rh > 100 ? 100 : rh;
  return true;
}

bool read_rtd(int i, float &t_c) {
  t_c = rtd[i].temperature(RTD_NOMINAL, RTD_REFERENCE);
  uint8_t fault = rtd[i].readFault();
  if (fault) {
    rtd[i].clearFault();
    return false;
  }
  return t_c > -100.0f && t_c < 150.0f;
}

void read_sensors(uint32_t now) {
  int fitted = (int)logic.cfg[C_SURFACES_FITTED];
  for (int i = 0; i < 3; i++) {
    float t = NAN;
    bool ok = i < fitted && read_rtd(i, t);
    update(surfaces[i], i < fitted, ok, t, NAN, now);
  }
  float t = NAN, rh = NAN;
  bool ok = read_sht4x(SHT_COVER_ADDR, t, rh);
  update(cover, true, ok, t, rh, now);
  bool room_fitted = logic.cfg[C_ROOM_FITTED] > 0.5f;
  ok = room_fitted && read_sht4x(SHT_ROOM_ADDR, t, rh);
  update(room, room_fitted, ok, t, rh, now);

  long sum = 0;
  for (int i = 0; i < 16; i++) sum += analogRead(FLOW_PIN);
  flow_volts = sum / 16.0f / 16383.0f * ADC_REF_V;
  float zero = logic.cfg[C_FLOW_ZERO_V], span = logic.cfg[C_FLOW_SPAN_V];
  ok = flow_volts >= FLOW_MIN_VALID_V && flow_volts <= zero + span + 0.3f;
  float slpm = (flow_volts - zero) / span * logic.cfg[C_FLOW_FS];
  update(flow, true, ok, slpm < 0 ? 0 : slpm, NAN, now);
}

// Replies
void reply_data() {
  static char line[600];
  char *p = line, *end = line + sizeof line;
  const Reading *s[3] = {&surfaces[0].r, &surfaces[1].r, &surfaces[2].r};
  p += snprintf(p, end - p, "DATA t_ms=%lu seq=%lu mode=%s phase=%s valve=%d faults=%u dry=%d flow=",
                (unsigned long)sample_ms, (unsigned long)sample_seq, MODE_NAMES[logic.mode],
                PHASE_NAMES[logic.phase], logic.valve, logic.faults, logic.dry);
  put_float(p, end, flow.r.value, 3);
  p += snprintf(p, end - p, " flow_st=%s flow_v=", STATUS_NAMES[flow.r.status]);
  put_float(p, end, flow_volts, 3);
  for (int i = 0; i < 3; i++) {
    p += snprintf(p, end - p, " s%d=", i + 1);
    put_float(p, end, s[i]->value, 2);
    p += snprintf(p, end - p, " s%d_st=%s", i + 1, STATUS_NAMES[s[i]->status]);
  }
  p += snprintf(p, end - p, " air_t=");
  put_float(p, end, cover.r.value, 2);
  p += snprintf(p, end - p, " air_rh=");
  put_float(p, end, cover.r.rh, 2);
  p += snprintf(p, end - p, " air_st=%s room_t=", STATUS_NAMES[cover.r.status]);
  put_float(p, end, room.r.value, 2);
  p += snprintf(p, end - p, " room_rh=");
  put_float(p, end, room.r.rh, 2);
  p += snprintf(p, end - p, " room_st=%s dew=", STATUS_NAMES[room.r.status]);
  put_float(p, end, logic.out.dew, 2);
  p += snprintf(p, end - p, " frost=");
  put_float(p, end, logic.out.frost, 2);
  p += snprintf(p, end - p, " room_dew=");
  put_float(p, end, logic.out.room_dew, 2);
  p += snprintf(p, end - p, " margin=");
  put_float(p, end, logic.out.margin, 2);
  p += snprintf(p, end - p, " probe=%d unc=", logic.out.margin_probe);
  put_float(p, end, logic.out.margin_unc, 2);
  p += snprintf(p, end - p, " flowok=%d host_lost=%d comm=%d endwarm=%d evt=%lu", logic.flow_confirmed,
                logic.host_lost, logic.commissioned, logic.out.end_warmup_needed, (unsigned long)logic.event_seq);
  send(line);
}

void reply_events(uint32_t after) {
  char line[140];
  uint32_t oldest = logic.oldest_seq();
  uint32_t lost = (after + 1 < oldest && logic.event_seq >= oldest) ? oldest - (after + 1) : 0;
  uint32_t last = logic.event_seq;
  int sent = 0;
  for (const Event *e = logic.event_after(after); e && sent < 16; e = logic.event_after(e->seq), sent++) {
    snprintf(line, sizeof line, "EVT seq=%lu t_ms=%lu kind=%s detail=%s", (unsigned long)e->seq,
             (unsigned long)e->t_ms, e->kind, e->detail);
    send(line);
    last = e->seq;
  }
  snprintf(line, sizeof line, "END last=%lu lost=%lu", (unsigned long)last, (unsigned long)lost);
  send(line);
}

void reply_config() {
  static char line[600];
  char *p = line, *end = line + sizeof line;
  p += snprintf(p, end - p, "CFG");
  for (int i = 0; i < C_COUNT; i++) {
    p += snprintf(p, end - p, " %s=", CFG_SPECS[i].name);
    put_float(p, end, logic.cfg[i], CFG_SPECS[i].integer ? 0 : 3);
  }
  send(line);
}

void handle(char *line) {
  size_t n = strlen(line);
  if (n < 4 || line[n - 4] != ' ' || line[n - 3] != '*') {
    send("ERR crc");
    return;
  }
  unsigned int check = strtoul(line + n - 2, nullptr, 16);
  line[n - 4] = 0;
  if (check != crc8(line, n - 4)) {
    send("ERR crc");
    return;
  }
  uint32_t now = millis();
  logic.host_contact(now);
  char reply[96];
  if (strcmp(line, "ID?") == 0) {
    snprintf(reply, sizeof reply, "ID model=MH100-STAGE-PURGE fw=%s serial=%s commissioned=%d", FIRMWARE_VERSION,
             BOARD_TAG, logic.commissioned);
    send(reply);
  } else if (strcmp(line, "READ") == 0) {
    reply_data();
  } else if (strncmp(line, "EVT?", 4) == 0) {
    reply_events(strtoul(line + 4, nullptr, 10));
  } else if (strcmp(line, "CFG?") == 0) {
    reply_config();
  } else {
    bool ok = logic.command(now, line, reply, sizeof reply);
    if (ok && (strncmp(line, "CFG ", 4) == 0 || strstr(line, "COMMISSION"))) save_settings();
    digitalWrite(VALVE_PIN, logic.valve ? HIGH : LOW);
    send(reply);
  }
}

void setup() {
  digitalWrite(VALVE_PIN, LOW);
  pinMode(VALVE_PIN, OUTPUT);  // closed from the first instruction; the pull-down held it closed until now
  Serial.begin(115200);
  Wire.begin();
  analogReadResolution(14);
  for (int i = 0; i < 3; i++) rtd[i].begin(MAX31865_3WIRE);
  bool defaults = !load_settings();
  if (defaults) {
    for (int i = 0; i < C_COUNT; i++) logic.cfg[i] = CFG_SPECS[i].def;
    logic.commissioned = false;
  }
  logic.boot(millis(), defaults);
  WDT.begin(WATCHDOG_MS);  // a stalled loop resets the board: valve closed, mode OFF, Auto disarmed
}

void loop() {
  static char buf[128];
  static size_t len = 0;
  static bool overflow = false;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      buf[len] = 0;
      if (overflow) send("ERR line too long");
      else if (len) handle(buf);
      len = 0;
      overflow = false;
    } else if (len < sizeof buf - 1) {
      buf[len++] = c;
    } else {
      overflow = true;
    }
  }
  uint32_t now = millis();
  if (now - last_step_ms >= STEP_MS) {
    last_step_ms = now;
    sample_ms = now;  // acquisition time of this sample, on the board's clock
    read_sensors(now);
    Reading s[3] = {surfaces[0].r, surfaces[1].r, surfaces[2].r};
    logic.step(now, s, cover.r, room.r, flow.r);
    digitalWrite(VALVE_PIN, logic.valve ? HIGH : LOW);
    sample_seq++;
  }
  WDT.refresh();
}
