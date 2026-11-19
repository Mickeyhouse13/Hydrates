"""Part B: the V0 assembly manual and the measurable fit-check form."""
from __future__ import annotations

import pytest

pytest.importorskip("cadquery")

from mh100.cad import v0_assembly as A
from mh100.cad import v0_print as V


@pytest.mark.parametrize("path", ["A", "B"])
@pytest.mark.parametrize("wv", ["baseline_30mm", "extended_48mm"])
def test_assembly_sequence_covers_every_printed_part_for_this_config(path, wv):
    # v0_mockup_ok governs whether a part gets a 3D-printed envelope (the print manifest), which is a
    # narrower question than whether the part is physically present in the V0 mechanical mockup at all:
    # optical_cover/enclosure_window are real (or acrylic-surrogate) glass, never printed, but still
    # physically installed. The only parts genuinely absent from the V0 build are the undesigned TEC
    # preload springs (no fake print, no install -- Part A) and the bare signal/power cables (V0 has no
    # functional electronics at all).
    # cots_connection_transition is an ILLUSTRATIVE purchased COTS tubing/fitting placeholder (ECR Rev B
    # §3), not a printed/installed V0 part -- like the purchased cables, it has no V0 build step.
    NEVER_IN_V0_BUILD = {"cold_plate_spring_1", "cold_plate_spring_2", "cold_plate_spring_3", "cold_plate_spring_4",
                        "tec_lead_1", "tec_lead_2", "pt100_cable_inlet", "pt100_cable_mid", "pt100_cable_outlet",
                        "cots_connection_transition"}
    p, parts = V.v0_parts(path, wv)
    seq = A.assembly_sequence_rows(path, wv)
    seq_names = {r["part_name"] for r in seq}
    part_names = {x.name for x in parts}
    missing = (part_names - NEVER_IN_V0_BUILD) - seq_names
    assert missing == set(), f"parts physically present in the V0 config but never placed in the assembly sequence: {missing}"
    assert NEVER_IN_V0_BUILD & seq_names & part_names == set(), "a part that should never be installed in V0 was given an install step"


def test_assembly_sequence_steps_are_unique_and_contiguous():
    seq = A.assembly_sequence_rows("B", "baseline_30mm")
    steps = sorted(r["step"] for r in seq)
    assert steps == list(range(1, len(steps) + 1))


def test_assembly_sequence_never_claims_a_fastener_at_an_undesigned_interface():
    seq = A.assembly_sequence_rows("B", "baseline_30mm")
    for r in seq:
        if r["part_name"] in ("retaining_frame", "cartridge_end_inlet", "cartridge_end_outlet", "enclosure_lid"):
            f = r["fastening"].lower()
            # must read as "no screws/bolts" (omitted/undesigned/none), never claim one is actually used
            assert any(s in f for s in ("omit", "undesigned", "no screw", "no clamp", "no fastener", "none"))
            assert "bolted" not in f and "screwed" not in f


def test_tec_preload_never_mentioned_as_applied():
    manual = A.assembly_manual_markdown("B", "baseline_30mm")
    assert "BLOCKED" in manual
    assert "675 N" in manual
    # any mention of "preload" near a tec_module step must say it is NOT applied/installed, not that it is
    for line in manual.splitlines():
        if "tec_module" in line.lower() and "preload" in line.lower():
            assert any(s in line.lower() for s in ("no compression load", "no ", "not ", "blocked"))


def test_cartridge_removal_procedure_matches_the_documented_one():
    manual = A.assembly_manual_markdown("B", "baseline_30mm")
    assert "release at least one end fitting" in manual.lower()
    assert "capillary_routing.md" in manual


def test_connector_access_covers_every_port_in_the_register():
    rows = A.connector_access_rows()
    assert {r["port"] for r in rows} == set(A.PORTS)
    assert len(rows) == 18   # matches docs/interface_control_port_map.md "18 ports verified"


def test_feedthrough_mismatches_are_surfaced_not_hidden():
    rows = A.connector_access_rows()
    by_port = {r["port"]: r for r in rows}
    # TH-01's shell cut was undersized (5.0mm vs 13mm needed) until the 2026-11-17 CAD fix; the manual
    # must now say it matches, not still call for a workshop enlarge step.
    assert "match" in by_port["TH-01"]["shell_cut_status"].lower() and "13" in by_port["TH-01"]["shell_cut_status"]
    assert "enlarge" not in by_port["TH-01"]["shell_cut_status"].lower()
    # EN-01 still has no shell cut at all (not a mismatch this manual can silently paper over).
    assert "cut new" in by_port["EN-01"]["shell_cut_status"].lower()


@pytest.mark.parametrize("path", ["A", "B"])
@pytest.mark.parametrize("wv", ["baseline_30mm", "extended_48mm"])
@pytest.mark.parametrize("obj", ["10x", "50x"])
def test_manual_and_form_render_for_every_config(path, wv, obj):
    manual = A.assembly_manual_markdown(path, wv, obj)
    form = A.fit_check_form_markdown(path, wv, obj)
    assert "## 7. What this manual explicitly does not authorize" in manual
    assert "Sign-off" in form


def test_fit_check_nominal_values_come_from_live_params_not_hardcoded():
    from mh100.cad.parameters import Params
    rows10 = A.fit_check_form_rows("B", "baseline_30mm", "10x")
    rows_ext = A.fit_check_form_rows("B", "extended_48mm", "10x")
    row10 = next(r for r in rows10 if "window length" in r["check"])
    row_ext = next(r for r in rows_ext if "window length" in r["check"])
    assert "30.0" in row10["nominal_mm"]
    assert "48.0" in row_ext["nominal_mm"]


def test_write_assembly_manual_and_fit_check_form(tmp_path):
    m = A.write_assembly_manual("B", "baseline_30mm", out=tmp_path / "manual.md")
    f = A.write_fit_check_form("B", "baseline_30mm", out=tmp_path / "form.md")
    assert m.exists() and m.stat().st_size > 0
    assert f.exists() and f.stat().st_size > 0
