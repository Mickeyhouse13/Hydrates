"""Static engineering portal contract checks. Never require live instruments."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_revb_portal_has_engineering_pages():
    index = (ROOT / "engineering-portal" / "index.html").read_text(encoding="utf-8")
    for page in ("overview", "assembly", "components", "calculations", "validation", "documents"):
        assert f'id="{page}"' in index
        assert f'data-tab="{page}"' in index


def test_revb_viewer_uses_local_asset_and_provisional_warnings():
    viewer = (ROOT / "engineering-portal" / "revb_viewer.html").read_text(encoding="utf-8")
    assert "./revb_stage.glb" in viewer
    assert "CAD snapshot regenerated" in viewer
    assert "NOT qualified" in viewer
    assert "pressure" in viewer.lower()
    assert (ROOT / "outputs" / "revb" / "stage" / "revb_stage.glb").is_file()


def test_portal_never_contains_live_control_endpoints():
    index = (ROOT / "engineering-portal" / "index.html").read_text(encoding="utf-8")
    viewer = (ROOT / "engineering-portal" / "revb_viewer.html").read_text(encoding="utf-8")
    for forbidden in ('/api/control', '/api/actuate', 'ws://127.0.0.1', 'wss://'):
        assert forbidden not in index + viewer


def test_assembly_is_full_page_with_static_fallback_not_cross_origin_iframe():
    portal = (ROOT / "engineering-portal" / "index.html").read_text(encoding="utf-8")
    assembly = portal.split('<section id="assembly"', 1)[1].split('<section id="components"', 1)[0]
    assert '<iframe' not in assembly
    assert 'href="./revb_viewer.html"' in assembly
    assert 'src="./revb_stage_assembled.png"' in assembly
    assert 'revb_stage_exploded.png' in assembly
    assert 'revb_inlet_p712.png' in assembly
    assert 'Rev A model below' not in assembly
    assert 'public CDN' not in assembly


def test_viewer_keeps_fallback_until_glb_success_and_uses_vendored_assets():
    viewer = (ROOT / "engineering-portal" / "revb_viewer.html").read_text(encoding="utf-8")
    assert 'src="./revb_stage_assembled.png"' in viewer
    assert './vendor/three/three.module.js' in viewer
    assert 'cdn.jsdelivr.net' not in viewer
    assert 'r.domElement.style.display="none"' in viewer
    assert 'r.domElement.style.display="block"' in viewer
    assert 'Static preview remains visible' in viewer


def test_unified_monitoring_is_visible_and_explicitly_simulation_only():
    portal = (ROOT / "engineering-portal" / "index.html").read_text(encoding="utf-8")
    script = (ROOT / "engineering-portal" / "monitoring.js").read_text(encoding="utf-8")
    assert 'data-tab="monitor"' in portal
    assert '<section id="monitor"' in portal
    assert 'id="monitor-demo"' in portal
    assert './monitoring.js' in portal and './monitoring.css' in portal
    for view in ('telemetry', 'raman', 'imaging', 'experiments', 'instruments'):
        assert f'data-monitor-panel="{view}"' in portal
        assert f'data-monitor-view="{view}"' in portal
    assert 'SIMULATION / NOT CONNECTED TO LABORATORY INSTRUMENTS' in portal
    assert "origin: 'SIMULATION'" in script
    assert "mh100_SIMULATED_browser_demo.csv" in script
    for forbidden in ('wss://', '/api/control', '/api/actuate', 'setPressure', 'setHeater'):
        assert forbidden not in portal + script
