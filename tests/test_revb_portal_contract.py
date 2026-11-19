"""Static engineering portal contract checks. Never require live instruments."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_revb_portal_has_engineering_pages():
    index = (ROOT / "engineering-portal" / "index.html").read_text()
    for page in ("overview", "assembly", "components", "calculations", "validation", "documents"):
        assert f'id="{page}"' in index
        assert f'data-tab="{page}"' in index


def test_revb_viewer_uses_local_asset_and_provisional_warnings():
    viewer = (ROOT / "engineering-portal" / "revb_viewer.html").read_text()
    assert "./revb_stage.glb" in viewer
    assert "CAD snapshot regenerated" in viewer\n    assert "NOT qualified" in viewer
    assert "pressure" in viewer.lower()
    assert (ROOT / "outputs" / "revb" / "stage" / "revb_stage.glb").is_file()


def test_portal_never_contains_live_control_endpoints():
    index = (ROOT / "engineering-portal" / "index.html").read_text()
    viewer = (ROOT / "engineering-portal" / "revb_viewer.html").read_text()
    for forbidden in ('/api/control', '/api/actuate', 'ws://127.0.0.1', 'wss://'):
        assert forbidden not in index + viewer
