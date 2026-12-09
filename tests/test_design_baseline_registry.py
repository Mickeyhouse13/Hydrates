"""Protect against accidental conflation of V0.2 print CAD and Rev A engineering CAD."""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def test_active_v0_print_package_has_one_unambiguous_config():
    doc=json.loads((ROOT/"docs/design_baselines.json").read_text(encoding="utf-8"))
    actual=json.loads((ROOT/"outputs/prototype_v0_2/BAMBU_HANDOFF/MANIFEST_V0.2.json").read_text(encoding="utf-8"))
    assert doc["v0_2_nonfunctional_print_mockup"]["config"]==actual["config"]
    assert actual["n_universal_stl_files"]==doc["v0_2_nonfunctional_print_mockup"]["universal_stl_parts"]
    assert doc["v0_2_nonfunctional_print_mockup"]["physical_print_released"] is False
    assert doc["v0_2_nonfunctional_print_mockup"]["pressure_qualified"] is False
    assert doc["external_authorizations"]["methane_pressure"]=="NOT_GRANTED"
    assert doc["software"]["hardware_commands_permitted"] is False
