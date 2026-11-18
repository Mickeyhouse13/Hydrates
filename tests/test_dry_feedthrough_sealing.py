"""Tests for the dry (non-pressure-rated) feedthrough sealing selection (roadmap item 2 follow-on)."""
import pathlib

from mh100.cad import penetrations
from mh100.cad.parameters import Params
from mh100.validation import dry_feedthrough_sealing as dfs

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_all_eight_dry_ports_are_covered():
    assert set(dfs.SEALS) == {"PW-01", "IN-03", "IN-03b", "TH-01", "TH-02", "EN-01", "EN-02", "IN-04"}


def test_verify_reports_no_problems():
    assert dfs.verify() == []


def test_wetted_pressure_boundary_ports_are_excluded():
    # FL-01...07 and IN-01/IN-02 are process-wetted; this module must never size a seal for them
    assert not ({"FL-01", "FL-02", "FL-03", "FL-04", "FL-05", "FL-06", "FL-07", "IN-01", "IN-02"} & set(dfs.SEALS))


def test_shell_cuts_fix_for_en01_en02_in04_holds():
    # Updated 2026-11-17: EN-01/EN-02/IN-04 used to have NO shell cut at all (checked against the real
    # function, not asserted from memory); shell_cuts() now cuts all three at their real, already-drawn
    # positions. This test checks the FIXED state holds -- if a future change silently drops one of these
    # cuts again, this (and verify()) must notice.
    cuts = penetrations.shell_cuts(Params())
    assert len(cuts) == 9  # 2 coolant + 1 PW-01 bundled gland + 3 PT100 + EN-01 + EN-02 + IN-04, T2 topology
    for pid in ("EN-01", "EN-02", "IN-04"):
        assert dfs.SEALS[pid]["cad_cut_exists"] is True


def test_th01_shell_cut_matches_the_selected_fitting_not_just_tube_clearance():
    """Audit finding, 2026-11-17: the TH-01/TH-02 shell cut used to be sized from the 4 mm tube
    envelope plus clearance (5.0 mm), not the SMC KQ2E04-00 bulkhead union's real 13 mm mounting
    hole -- the fitting body, not the bare tube, is what actually has to pass through the wall.
    Measures the real solid's bounding box, not just the metadata dict, so a future change to
    shell_cuts() that regresses the diameter (even while leaving SEALS untouched) gets caught."""
    p = Params()
    cuts = penetrations.shell_cuts(p)
    coolant_cuts = cuts[:2]  # first two entries are the TH-01/TH-02 coolant holes, per shell_cuts()
    for cut in coolant_cuts:
        bb = cut.val().BoundingBox()
        diameter = max(bb.xlen, bb.zlen)
        assert abs(diameter - p.coolant_feedthrough_mount_hole_d) < 1e-6
        assert abs(diameter - 13.0) < 1e-6  # the real, selected part's spec -- not a parameter round-trip tautology
    # the insulation-layer passage (a different, internal cut) stays sized to the bare 4 mm tube --
    # only the shell wall needs the fitting-body clearance, not the insulation the tube passes through.
    ins_cuts = penetrations.insulation_channels(p)
    bb = ins_cuts[0].val().BoundingBox()
    assert abs(max(bb.xlen, bb.zlen) - (p.coolant_line_d + 2 * p.penetration_clearance)) < 1e-6


def test_tube_ports_share_the_same_real_bulkhead_part():
    parts = {dfs.SEALS[p]["part"] for p in ("TH-01", "TH-02", "EN-01", "EN-02")}
    assert len(parts) == 1 and "KQ2E04-00" in next(iter(parts))


def test_pw01_shape_corrected_from_slot_to_round():
    # PW-01 used to be flagged as a rectangular clearance slot (wrong shape, not just undersized).
    # Updated 2026-11-17: shell_cuts() now cuts one round 6 mm bundled-gland hole for PW-01 instead --
    # check the fix against the real cut geometry, not just the metadata dict.
    s = dfs.SEALS["PW-01"]
    assert s["shape"] == "round"
    cuts = penetrations.shell_cuts(Params())
    pw01_cut = cuts[2]  # shell_cuts(): [TH-01, TH-02, PW-01, IN-03 x3, EN-01, EN-02, IN-04]
    bb = pw01_cut.val().BoundingBox()
    # a round cut's bbox is square in its cut plane (y-z here); a slot's would not be
    assert abs(bb.xlen - bb.zlen) < 1e-6
    assert abs(bb.xlen - s["cad_hole_mm"]) < 1e-6


def test_doc_matches_the_code_that_generates_it():
    live = (ROOT / "docs" / "dry_feedthrough_sealing.md").read_text(encoding="utf-8")
    assert live == dfs._md()


def test_doc_states_the_fix_and_is_not_a_fabrication_release():
    txt = (ROOT / "docs" / "dry_feedthrough_sealing.md").read_text(encoding="utf-8")
    assert "Not a fabrication release" in txt
    # historical record of what was wrong before the 2026-11-17 fix (EN-01/EN-02/IN-04 had no cut at all)
    assert "NO shell cut" in txt
    # the fix itself must be stated, not just the historical gap
    assert "CAD correction applied 2026-11-17" in txt


def test_port_map_open_items_point_at_the_new_doc():
    txt = (ROOT / "docs" / "interface_control_port_map.md").read_text(encoding="utf-8")
    assert "dry_feedthrough_sealing.md" in txt
    assert "every enclosure penetration is drawn as a hole; none is sealed in the model." not in txt
