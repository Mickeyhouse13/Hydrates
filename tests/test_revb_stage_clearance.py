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


@pytest.mark.parametrize("od_mm", [1.9, 2.05, 2.2])
def test_revb_stage_thermal_stack_contacts_without_bulk_intersection(od_mm):
    parts = {part.name: part for part in build_stage(od_mm=od_mm)}
    stack = [
        "cold_rail", "cold_spreader", "tec_module",
        "hot_spreader", "heat_sink", "stage_base",
    ]
    for upper_name, lower_name in zip(stack, stack[1:]):
        upper = parts[upper_name]
        lower = parts[lower_name]
        overlap_mm3 = sum(sh.Volume() for sh in upper.wp.intersect(lower.wp).vals())
        assert overlap_mm3 < 1e-5, (
            f"{upper_name} intersects {lower_name} by {overlap_mm3:.5f} mm^3"
        )
        upper_bottom_z = upper.bbox()[4]
        lower_top_z = lower.bbox()[5]
        assert abs(upper_bottom_z - lower_top_z) < 1e-5, (
            f"Thermal stack has vertical gap at {upper_name}/{lower_name}: "
            f"{upper_bottom_z - lower_top_z:.5f} mm"
        )


@pytest.mark.parametrize("od_mm", [1.9, 2.05, 2.2])
def test_glass_is_not_colliding_with_cartridge_and_rail(od_mm):
    parts = {part.name: part for part in build_stage(od_mm=od_mm)}
    glass = parts["glass_capillary"].wp
    for name in ("glass_cartridge", "cold_rail"):
        v = sum(x.Volume() for x in glass.intersect(parts[name].wp).vals())
        assert v < 1e-5, f"Glass collision with {name}: {v} mm^3"


def test_thermoelectric_stack_is_not_heating_qualified_by_geometry():
    parts = {part.name: part for part in build_stage()}
    assert "preload" in parts["tec_module"].notes.lower()
    assert parts["tec_module"].provisional
