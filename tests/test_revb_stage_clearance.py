"""Regression checks for the proposed Rev B custom-stage assembly.

These checks use the actual CadQuery solids. A zero-volume contact is not proof
of retention, preload, thermal contact, glass seal, or pressure qualification.
"""
import pytest

pytest.importorskip("cadquery")

from mh100.cad.revb_stage import build_stage


@pytest.mark.parametrize("od_mm", [1.9, 2.05, 2.2])
def test_revb_cartridge_does_not_interpenetrate_cold_rail(od_mm):
    parts = {part.name: part for part in build_stage(od_mm=od_mm)}
    cartridge = parts["glass_cartridge"].wp
    rail = parts["cold_rail"].wp
    intersection = cartridge.intersect(rail)
    overlap_mm3 = sum(shape.Volume() for shape in intersection.vals())
    assert overlap_mm3 < 1.0e-5, (
        f"PEEK cartridge / copper rail volumetric interference at OD={od_mm} mm: "
        f"{overlap_mm3} mm^3"
    )


def test_revb_kimble_material_and_status():
    parts = {part.name: part for part in build_stage()}
    assert parts["glass_capillary"].material == "borosilicate"
    assert "KIMBLE" in parts["glass_capillary"].notes
    assert parts["cots_connection_transition"].provisional
    assert "not pressure-qualified" in parts["cots_connection_transition"].notes.lower()
