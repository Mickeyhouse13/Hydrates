"""Write test_vectors.json and test_vectors.h from the reference logic (Controller/purge_logic.py).

    python firmware/stage_purge/test/make_vectors.py          # rewrite both files
    python firmware/stage_purge/test/make_vectors.py --check  # fail if they are out of date

Each scenario boots the logic, then runs one-second steps. A step may send a command first; its readings and the
outputs the reference logic produced are recorded. test_purge_logic.py replays the JSON through the Python model,
and vector_runner.cpp replays the header through the C++ port, so both must produce the same outputs.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "Controller"))
import purge_logic as pl  # noqa: E402

OUTPUT_KEYS = ("mode", "phase", "valve", "faults", "dry", "margin", "margin_probe", "flow_confirmed",
               "end_warmup_needed", "host_lost", "dew", "frost")


def stage(block=21.0, air=(22.0, 45.0), room=None, flow=0.0, s2=None, fail=()):
    """Readings for one step. None = probe not fitted; names in `fail` read as failed."""
    def reading(value, rh=math.nan, name=""):
        if value is None:
            return {"v": None, "rh": None, "st": "absent"}
        if name in fail:
            return {"v": None, "rh": None, "st": "fail"}
        return {"v": value, "rh": None if math.isnan(rh) else rh, "st": "ok"}
    return {"s": [reading(block, name="s1"), reading(s2, name="s2"), reading(None)],
            "air": reading(air[0], air[1], "air"), "room": reading(*(room or (None,)), name="room"),
            "flow": reading(flow, name="flow")}


def _reading(item) -> pl.Reading:
    nan = math.nan
    return pl.Reading(nan if item["v"] is None else item["v"], item["st"], nan if item["rh"] is None else item["rh"])


def run(scenario: dict) -> dict:
    logic = pl.PurgeLogic(commissioned=scenario.get("commissioned", False))
    for key, value in scenario.get("config", {}).items():
        logic.config[key] = pl.check_config(key, value)
    logic.boot(0)
    steps = []
    for t_ms, cmd, readings in scenario["steps"]:
        result = None
        if cmd:
            name, _, arg = cmd.partition(" ")
            result = logic.command(t_ms, name, arg)[0]
        out = logic.step(t_ms, [_reading(s) for s in readings["s"]], _reading(readings["air"]),
                         _reading(readings["room"]), _reading(readings["flow"]))
        expect = {k: (None if isinstance(out[k], float) and math.isnan(out[k]) else
                      round(out[k], 3) if isinstance(out[k], float) else out[k]) for k in OUTPUT_KEYS}
        steps.append({"t_ms": t_ms, "cmd": cmd, "cmd_ok": result, "in": readings, "expect": expect})
        logic.events.clear()
    return {"name": scenario["name"], "commissioned": scenario.get("commissioned", False),
            "config": scenario.get("config", {}), "steps": steps}


def seconds(start: int, stop: int, cmds: dict | None = None, **reading):
    """Steps at start..stop-1 s with the same readings; cmds maps a second to a command sent at that step."""
    cmds = cmds or {}
    return [(s * 1000, cmds.get(s), stage(**reading)) for s in range(start, stop)]


def scenarios() -> list[dict]:
    fast = {"t_prepurge_s": 5, "t_clear_s": 3, "t_confirm_s": 3, "host_timeout_s": 600}
    out = []
    out.append({"name": "manual_purge_confirms_flow_and_dries", "config": fast, "steps": [
        *seconds(0, 2, {1: "ACK"}, flow=0.0),
        *seconds(2, 4, {2: "MODE MANUAL"}, flow=0.0),
        *seconds(4, 8, flow=0.8),
        *seconds(8, 10, {9: "MODE OFF"}, flow=0.0)]})
    out.append({"name": "auto_refused_until_commissioned_and_acknowledged", "config": fast, "steps": [
        *seconds(0, 1, {0: "MODE AUTO"}),
        *seconds(1, 2, {1: "COMMISSION"}),
        *seconds(2, 3, {2: "MODE AUTO"}),
        *seconds(3, 4, {3: "ACK"}),
        *seconds(4, 5, {4: "MODE AUTO"}, flow=0.0)]})
    out.append({"name": "auto_cycle_with_room_dew_point", "commissioned": True, "config": {**fast, "room_fitted": 1},
                "steps": [
                    *seconds(0, 2, {0: "ACK", 1: "MODE AUTO"}, room=(22.0, 45.0), flow=0.0),
                    *seconds(2, 9, room=(22.0, 45.0), flow=0.8),
                    *seconds(9, 12, block=-10.0, air=(15.0, 3.0), room=(22.0, 45.0), flow=0.8),
                    *seconds(12, 14, block=11.0, air=(18.0, 3.0), room=(22.0, 45.0), flow=0.8),
                    *seconds(14, 20, block=20.0, air=(20.0, 3.0), room=(22.0, 45.0), flow=0.8),
                    *seconds(20, 22, block=20.0, air=(20.0, 3.0), room=(22.0, 45.0), flow=0.0)]})
    out.append({"name": "auto_without_room_needs_operator_end", "commissioned": True, "config": fast, "steps": [
        *seconds(0, 2, {0: "ACK", 1: "MODE AUTO"}, flow=0.0),
        *seconds(2, 9, flow=0.8),
        *seconds(9, 11, {10: "END_WARMUP"}, block=-5.0, air=(16.0, 4.0), flow=0.8),
        *seconds(11, 14, block=21.0, air=(21.0, 4.0), flow=0.8),
        *seconds(14, 16, {14: "END_WARMUP"}, block=21.0, air=(21.0, 4.0), flow=0.8),
        *seconds(16, 17, block=21.0, air=(21.0, 4.0), flow=0.0)]})
    out.append({"name": "probe_failure_holds_auto_purge_and_hides_dry", "commissioned": True,
                "config": {**fast, "room_fitted": 1}, "steps": [
                    *seconds(0, 2, {0: "ACK", 1: "MODE AUTO"}, room=(22.0, 45.0), flow=0.8),
                    *seconds(2, 9, room=(22.0, 45.0), flow=0.8),
                    *seconds(9, 11, block=-8.0, air=(15.0, 3.0), room=(22.0, 45.0), flow=0.8),
                    *seconds(11, 16, block=21.0, air=(21.0, 3.0), room=(22.0, 45.0), flow=0.8),
                    *seconds(16, 18, block=21.0, air=(21.0, 3.0), room=(22.0, 45.0), flow=0.0),
                    *seconds(18, 21, block=21.0, air=(21.0, 3.0), room=(22.0, 45.0), flow=0.0, fail=("s1",)),
                    *seconds(21, 23, block=21.0, air=(21.0, 3.0), room=(22.0, 45.0), flow=0.8, fail=("s1",))]})
    # Room dew point at 22 C / 45 % is 9.55 C, so the warm-up purge ends above 11.55 C (clear margin 2 K) and the valve
    # reopens only below 11.05 C (hysteresis 0.5 K): 11.3 C keeps it closed, 10.5 C reopens it.
    out.append({"name": "warmup_end_has_hysteresis", "commissioned": True, "config": {**fast, "room_fitted": 1}, "steps": [
        *seconds(0, 2, {0: "ACK", 1: "MODE AUTO"}, room=(22.0, 45.0), flow=0.8),
        *seconds(2, 9, room=(22.0, 45.0), flow=0.8),
        *seconds(9, 11, block=-5.0, air=(15.0, 3.0), room=(22.0, 45.0), flow=0.8),
        *seconds(11, 16, block=12.0, air=(18.0, 3.0), room=(22.0, 45.0), flow=0.8),
        *seconds(16, 19, block=11.3, air=(18.0, 3.0), room=(22.0, 45.0), flow=0.0),
        *seconds(19, 21, block=10.5, air=(18.0, 3.0), room=(22.0, 45.0), flow=0.8)]})
    out.append({"name": "no_flow_and_flow_when_closed", "config": fast, "steps": [
        *seconds(0, 2, {0: "ACK", 1: "MODE MANUAL"}, flow=0.0),
        *seconds(2, 7, flow=0.0),
        *seconds(7, 9, flow=0.8),
        *seconds(9, 10, {9: "MODE OFF"}, flow=0.5),
        *seconds(10, 15, flow=0.5),
        *seconds(15, 17, flow=0.0)]})
    out.append({"name": "frost_basis_and_extra_probe", "config": {**fast, "surfaces_fitted": 2}, "steps": [
        *seconds(0, 2, {0: "ACK", 1: "MODE MANUAL"}, block=-5.0, s2=-4.0, air=(10.0, 20.0), flow=0.8),
        *seconds(2, 4, block=-5.0, s2=-6.0, air=(10.0, 20.0), flow=0.8),
        *seconds(4, 6, block=-5.0, s2=-6.0, air=(10.0, 20.0), flow=0.8, fail=("s2",))]})
    out.append({"name": "dry_hysteresis", "config": {**fast, "margin_warn_k": 3.0, "margin_hyst_k": 0.5}, "steps": [
        *seconds(0, 2, {0: "ACK", 1: "MODE MANUAL"}, block=11.5, air=(20.0, 50.0), flow=0.8),
        *seconds(2, 4, block=12.6, air=(20.0, 50.0), flow=0.8),
        *seconds(4, 6, block=12.0, air=(20.0, 50.0), flow=0.8),
        *seconds(6, 8, block=11.6, air=(20.0, 50.0), flow=0.8),
        *seconds(8, 10, block=12.0, air=(20.0, 50.0), flow=0.8)]})
    out.append({"name": "host_lost_keeps_mode", "config": {**fast, "host_timeout_s": 3}, "steps": [
        *seconds(0, 2, {0: "ACK", 1: "MODE MANUAL"}, flow=0.8),
        *seconds(2, 8, flow=0.8),
        *seconds(8, 9, {8: "MODE MANUAL"}, flow=0.8)]})
    out.append({"name": "config_limits", "steps": [
        *seconds(0, 1, {0: "CFG margin_warn_k=0.1"}),
        *seconds(1, 2, {1: "CFG margin_warn_k=4"}),
        *seconds(2, 3, {2: "CFG nonsense=1"}),
        *seconds(3, 4, {3: "MODE SIDEWAYS"})]})
    return out


def header(vectors: list[dict]) -> str:
    def num(v):
        return "NAN" if v is None else repr(float(v)) + "f"

    def reading(r):
        return f"{{{num(r['v'])}, {num(r['rh'])}, ST_{r['st'].upper()}}}"

    lines = ["// Generated by make_vectors.py from Controller/purge_logic.py. Do not edit.",
             "#pragma once", "#include \"../purge_logic.h\"", "", "struct VectorStep {",
             "  long t_ms; const char *cmd; int cmd_ok;  // cmd_ok: -1 no command",
             "  Reading s[3]; Reading air; Reading room; Reading flow;",
             "  const char *mode; const char *phase; int valve; int faults; int dry; float margin; int margin_probe;",
             "  int flow_confirmed; int end_warmup_needed; int host_lost; float dew; float frost;", "};",
             "struct VectorConfig { const char *name; float value; };",
             "struct Vector { const char *name; int commissioned; int n_config; const VectorConfig *config;",
             "  int n_steps; const VectorStep *steps; };", ""]
    for i, vec in enumerate(vectors):
        cfg = ", ".join(f"{{\"{k}\", {float(v)!r}f}}" for k, v in vec["config"].items()) or "{\"\", 0.0f}"
        lines.append(f"static const VectorConfig CFG_{i}[] = {{{cfg}}};")
        lines.append(f"static const VectorStep STEPS_{i}[] = {{")
        for step in vec["steps"]:
            e, r = step["expect"], step["in"]
            cmd = f"\"{step['cmd']}\"" if step["cmd"] else "nullptr"
            ok = -1 if step["cmd_ok"] is None else int(step["cmd_ok"])
            lines.append(f"  {{{step['t_ms']}, {cmd}, {ok}, {{{', '.join(reading(s) for s in r['s'])}}}, "
                         f"{reading(r['air'])}, {reading(r['room'])}, {reading(r['flow'])}, "
                         f"\"{e['mode']}\", \"{e['phase']}\", {e['valve']}, {e['faults']}, {e['dry']}, "
                         f"{num(e['margin'])}, {e['margin_probe']}, {e['flow_confirmed']}, "
                         f"{e['end_warmup_needed']}, {e['host_lost']}, {num(e['dew'])}, {num(e['frost'])}}},")
        lines.append("};")
    lines.append("static const Vector VECTORS[] = {")
    for i, vec in enumerate(vectors):
        lines.append(f"  {{\"{vec['name']}\", {int(vec['commissioned'])}, {len(vec['config'])}, CFG_{i}, "
                     f"{len(vec['steps'])}, STEPS_{i}}},")
    lines += ["};", f"static const int N_VECTORS = {len(vectors)};", ""]
    return "\n".join(lines)


def main() -> int:
    vectors = [run(s) for s in scenarios()]
    files = {HERE / "test_vectors.json": json.dumps({"generated_by": "make_vectors.py", "vectors": vectors},
                                                     indent=1) + "\n",
             HERE / "test_vectors.h": header(vectors)}
    if "--check" in sys.argv:
        stale = [p.name for p, text in files.items() if not p.exists() or p.read_text(encoding="utf-8") != text]
        if stale:
            print("out of date:", ", ".join(stale), "- run make_vectors.py")
            return 1
        print("test vectors current")
        return 0
    for path, text in files.items():
        path.write_text(text, encoding="utf-8", newline="\n")
    print(f"{len(vectors)} scenarios, {sum(len(v['steps']) for v in vectors)} steps")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
