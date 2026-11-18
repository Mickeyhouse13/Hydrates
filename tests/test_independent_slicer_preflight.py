"""Regression checks for independent slicer log analysis (no CAD/slicer dependency)."""
from scripts.validate_prusaslicer_cli import count_xy_extrusion_moves


def test_positive_only_for_g1_xy_and_e_commands():
    sample = """
;G1 X2 Y4 E0.5
G1 E1
G0 X2 Y4
G1 X10.1 Y4.2 E0.11 F1200
G1 X10.3 E0.14
G1 Z0.4 E0.24
G1 X11 Y13 E0.3
"""
    assert count_xy_extrusion_moves(sample) == 3


def test_no_extrusion_is_not_a_slicer_pass():
    assert count_xy_extrusion_moves("") == 0
    assert count_xy_extrusion_moves("G1 X2 Y3\nG1 E2\n") == 0
