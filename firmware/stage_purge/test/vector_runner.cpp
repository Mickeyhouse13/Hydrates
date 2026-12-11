// Replays test_vectors.h (made from the Python reference logic) through the C++ port.
//   g++ -std=c++17 -Wall -Wextra -Werror -o vector_runner ../purge_logic.cpp vector_runner.cpp && ./vector_runner
#include <math.h>
#include <stdio.h>
#include <string.h>

#include "test_vectors.h"

static int failures = 0;

static void check_int(const char *vec, long t, const char *what, long got, long want) {
  if (got != want) {
    printf("FAIL %s t=%ld %s: got %ld, want %ld\n", vec, t, what, got, want);
    failures++;
  }
}

static void check_str(const char *vec, long t, const char *what, const char *got, const char *want) {
  if (strcmp(got, want) != 0) {
    printf("FAIL %s t=%ld %s: got %s, want %s\n", vec, t, what, got, want);
    failures++;
  }
}

static void check_float(const char *vec, long t, const char *what, float got, float want) {
  // The board computes in single precision, the reference in double: 0.02 K is far below any probe's accuracy.
  bool same = (isnan(got) && isnan(want)) || (!isnan(got) && !isnan(want) && fabsf(got - want) <= 0.02f);
  if (!same) {
    printf("FAIL %s t=%ld %s: got %.4f, want %.4f\n", vec, t, what, (double)got, (double)want);
    failures++;
  }
}

int main() {
  int steps = 0;
  for (int v = 0; v < N_VECTORS; v++) {
    const Vector &vec = VECTORS[v];
    PurgeLogic logic;
    logic.commissioned = vec.commissioned;
    char reply[96];
    for (int c = 0; c < vec.n_config; c++) {
      if (!logic.set_config(vec.config[c].name, vec.config[c].value, reply, sizeof reply)) {
        printf("FAIL %s: setting %s refused: %s\n", vec.name, vec.config[c].name, reply);
        failures++;
      }
    }
    logic.boot(0, false);
    for (int s = 0; s < vec.n_steps; s++) {
      const VectorStep &st = vec.steps[s];
      if (st.cmd) check_int(vec.name, st.t_ms, st.cmd, logic.command(st.t_ms, st.cmd, reply, sizeof reply), st.cmd_ok);
      logic.step(st.t_ms, st.s, st.air, st.room, st.flow);
      check_str(vec.name, st.t_ms, "mode", MODE_NAMES[logic.mode], st.mode);
      check_str(vec.name, st.t_ms, "phase", PHASE_NAMES[logic.phase], st.phase);
      check_int(vec.name, st.t_ms, "valve", logic.valve, st.valve);
      check_int(vec.name, st.t_ms, "faults", logic.faults, st.faults);
      check_int(vec.name, st.t_ms, "dry", logic.dry, st.dry);
      check_float(vec.name, st.t_ms, "margin", logic.out.margin, st.margin);
      check_int(vec.name, st.t_ms, "margin_probe", logic.out.margin_probe, st.margin_probe);
      check_int(vec.name, st.t_ms, "flow_confirmed", logic.flow_confirmed, st.flow_confirmed);
      check_int(vec.name, st.t_ms, "end_warmup_needed", logic.out.end_warmup_needed, st.end_warmup_needed);
      check_int(vec.name, st.t_ms, "host_lost", logic.host_lost, st.host_lost);
      check_float(vec.name, st.t_ms, "dew", logic.out.dew, st.dew);
      check_float(vec.name, st.t_ms, "frost", logic.out.frost, st.frost);
      steps++;
    }
  }
  printf("%d scenarios, %d steps, %d failures\n", N_VECTORS, steps, failures);
  return failures ? 1 : 0;
}
