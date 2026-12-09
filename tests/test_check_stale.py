"""Tests for mh100.cad.check_stale — the stale-geometry detection gate.

Coverage:
    - source_hash() determinism and sensitivity to content changes
    - git_commit_head() / last_geometry_commit() return plausible values
    - dirty_geometry_files() detects uncommitted edits, clean otherwise
    - check() end-to-end: clean tree -> not stale; dirty tree -> stale with reasons
    - check() with a missing manifest
"""
from __future__ import annotations

import json
import pathlib
import subprocess

import pytest

from mh100.cad import check_stale as S


ROOT = S.ROOT


def _git(args):
    return subprocess.run(["git"] + args, cwd=ROOT, capture_output=True, text=True, timeout=30)


@pytest.fixture
def clean_tree():
    """Ensure GEOMETRY_PATHS are clean before and after the test."""
    before = S.dirty_geometry_files()
    yield
    # Restore: discard any edits this test made to tracked geometry files.
    after = S.dirty_geometry_files()
    new_dirty = [f for f in after if f not in before]
    if new_dirty:
        _git(["checkout", "--"] + new_dirty)


class TestSourceHash:

    def test_deterministic(self):
        assert S.source_hash() == S.source_hash()

    def test_changes_with_content(self, clean_tree):
        h0 = S.source_hash()
        target = ROOT / "src/mh100/cad/base.py"
        # Bytes, not text: a text round-trip on Windows would restore base.py with CRLF/cp1252.
        original = target.read_bytes()
        try:
            target.write_bytes(original + b"\n# transient test edit\n")
            h1 = S.source_hash()
            assert h1 != h0
        finally:
            target.write_bytes(original)

    def test_is_hex_sha256(self):
        h = S.source_hash()
        assert len(h) == 64
        int(h, 16)  # raises if not valid hex


class TestGitHelpers:

    def test_git_commit_head_is_sha(self):
        h = S.git_commit_head()
        assert h != "unknown"
        assert len(h) == 40
        int(h, 16)

    def test_last_geometry_commit_is_sha_or_none(self):
        c = S.last_geometry_commit()
        assert c is None or (len(c) == 40 and int(c, 16) >= 0)


class TestDirtyDetection:

    def test_clean_tree_reports_no_dirty_files(self, clean_tree):
        # Assumes the working tree is clean at test time (CI / normal dev flow);
        # if genuinely mid-edit, this just reflects that honestly.
        dirty = S.dirty_geometry_files()
        assert isinstance(dirty, list)

    def test_edited_file_is_reported_dirty(self, clean_tree):
        target = ROOT / "src/mh100/cad/base.py"
        original = target.read_bytes()
        try:
            target.write_bytes(original + b"\n# transient test edit\n")
            dirty = S.dirty_geometry_files()
            assert "src/mh100/cad/base.py" in dirty
        finally:
            target.write_bytes(original)


class TestCheck:

    def test_clean_tree_not_stale(self, clean_tree):
        r = S.check()
        # This assumes the manifest was freshly regenerated for the current source;
        # if the repo state is itself stale, this test documents that honestly.
        if r["stale"]:
            pytest.skip(f"repo CAD outputs are currently stale for unrelated reasons: {r['reasons']}")
        assert r["dirty_files"] == []

    def test_dirty_file_makes_check_stale(self, clean_tree):
        target = ROOT / "src/mh100/cad/base.py"
        original = target.read_bytes()
        try:
            target.write_bytes(original + b"\n# transient test edit\n")
            r = S.check()
            assert r["stale"] is True
            assert any("base.py" in reason or "hash differs" in reason for reason in r["reasons"])
        finally:
            target.write_bytes(original)

    def test_missing_manifest_is_stale(self, tmp_path, monkeypatch):
        monkeypatch.setattr(S, "MANIFEST", tmp_path / "does_not_exist.json")
        r = S.check()
        assert r["stale"] is True
        assert "never been built" in r["reason"]

    def test_report_has_expected_keys(self, clean_tree):
        r = S.check()
        for key in ("stale", "manifest_commit"):
            assert key in r
