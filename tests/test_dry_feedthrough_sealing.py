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


def test_shell_cuts_live_finding_still_holds():
    # the doc's claim that EN-01/EN-02/IN-04 have no shell cut is checked against the real function,
    # not asserted from memory -- if someone adds those cuts later, this test (and verify()) must notice
    cuts = penetrations.shell_cuts(Params())
    assert len(cuts) == 6  # 2 coolant + 1 TEC slot + 3 PT100, for the default T2 topology
    for pid in ("EN-01", "EN-02", "IN-04"):
        assert dfs.SEALS[pid]["cad_cut_exists"] is False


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


def test_pw01_flagged_as_wrong_shape_not_just_undersized():
    s = dfs.SEALS["PW-01"]
    assert s.get("cad_cut_shape") and "slot" in s["cad_cut_shape"].lower()


def test_doc_matches_the_code_that_generates_it():
    live = (ROOT / "docs" / "dry_feedthrough_sealing.md").read_text(encoding="utf-8")
    assert live == dfs._md()


def test_doc_corrects_the_prior_overstatement_and_is_not_a_fabrication_release():
    txt = (ROOT / "docs" / "dry_feedthrough_sealing.md").read_text(encoding="utf-8")
    assert "Not a fabrication release" in txt
    assert "NO shell cut" in txt
    assert "overstated" in txt.lower()


def test_port_map_open_items_point_at_the_new_doc():
    txt = (ROOT / "docs" / "interface_control_port_map.md").read_text(encoding="utf-8")
    assert "dry_feedthrough_sealing.md" in txt
    assert "every enclosure penetration is drawn as a hole; none is sealed in the model." not in txt
