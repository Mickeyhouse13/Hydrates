import pytest

cq = pytest.importorskip("cadquery", exc_type=ImportError,
                         reason="CadQuery unavailable (blocked by Application Control on this host)")


def test_placeholder_cad_import():
    assert cq is not None
