"""Merging data folders: every run, note and file arrives; clashing ids get new ones; sources stay unchanged."""
import hashlib
import json
import shutil
import sqlite3
import zipfile

from mh100_app import merge_data
from mh100_app.models import ExperimentCreate, Mode
from mh100_app.storage import Storage


def _tree_hashes(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def _make_store(folder, title="Run A"):
    st = Storage(folder)
    st.save_source_config({"mode": "LAB_CONTROLLER", "source": {"generator": "feeds"}}, "hash-1", None)
    exp = st.create_experiment(ExperimentCreate(title=title, conditions={"run_id": "run00001"}), Mode.LIVE)
    st.insert_run_context(
        {"run_id": "run00001", "experiment_id": exp.id, "name": title, "meta": {}, "template_snapshot": {"template": {"id": "B"}},
         "source_revision": 1, "source_mode": "LAB_CONTROLLER", "source_snapshot": {"revision": 1, "instruments": {}},
         "checklist": {}, "status": "ended", "created_utc": "2026-12-01T00:00:00+00:00", "idempotency_key": "key-1"},
        {"run_id": "run00001", "ts_utc": "2026-12-01T00:00:00+00:00", "kind": "created", "dedupe_key": "created",
         "detail": {"experiment_id": exp.id}})
    st.add_annotation(exp.id, "run00001", "note", "Bubble at the inlet", None, "req-1",
                      {"source_revision": 1, "chart": "thermal", "channel": "te", "time_basis": "elapsed",
                       "selection": None, "x_from": 1.0, "x_to": 2.0})
    first, _ = st.add_reactor_location(exp.id, "run00001", {"x_mm": 1}, None, "loc-1")
    st.add_reactor_location(exp.id, "run00001", {"x_mm": 2}, first["id"], "loc-2")
    st.save_raman_evidence(exp.id, {"x_cm1": [1, 2], "y": [3, 4], "source": "labspec", "kind": "spectrum"}, {"t_s": 5.0})
    d = st._exp_dir(exp.id)
    (d / "telemetry_samples.jsonl").write_text(json.dumps({"config_revision": 1, "values": {"te": {"value": 4.0}}}) + "\n",
                                               encoding="utf-8")
    (folder / "capillaries.json").write_text(json.dumps({"items": [title]}), encoding="utf-8")
    st.db.close()
    return exp.id


def test_merge_keeps_every_record_and_reports_conflicts(tmp_path):
    a, b, c, dest = (tmp_path / n for n in ("a", "b", "c", "dest"))
    eid = _make_store(a)
    shutil.copytree(a, b)
    shutil.copytree(a, c)  # an exact copy: everything in it is a duplicate
    # B shares A's ids but holds different records, a different source setup and one more spectrum.
    with sqlite3.connect(b / "experiments.db") as db:
        db.execute("UPDATE experiments SET title='Run B'")
        db.execute("UPDATE run_contexts SET name='Run B'")
        db.execute("UPDATE source_config_revisions SET content_hash='hash-2', config_json=? ",
                   (json.dumps({"mode": "LAB_CONTROLLER", "source": {"generator": "other"}}),))
    st_b = Storage(b)
    st_b.save_raman_evidence(eid, {"x_cm1": [1], "y": [9], "source": "labspec", "kind": "spectrum"}, {"t_s": 6.0})
    st_b.db.close()
    (b / "capillaries.json").write_text(json.dumps({"items": ["B"]}), encoding="utf-8")
    before = {n: _tree_hashes(f) for n, f in (("a", a), ("b", b), ("c", c))}

    report = merge_data.merge(dest, [("A", a), ("B", b), ("C", c)])

    # The sources are untouched.
    assert {n: _tree_hashes(f) for n, f in (("a", a), ("b", b), ("c", c))} == before
    # B's clashing experiment and run got new ids; C added nothing.
    kinds = {(x["source"], x["kind"]): x for x in report["id_conflicts"]}
    new_eid, new_run = kinds[("B", "experiment")]["new_id"], kinds[("B", "run")]["new_id"]
    assert {x["source"] for x in report["id_conflicts"]} == {"B"}
    assert {(x["source"], x["table"]) for x in report["duplicates"]} == {("C", "experiments"), ("C", "run_contexts")}
    assert report["sources"][2]["rows"] == {}
    assert report["revision_changes"] == [{"source": "B", "revision": 1, "now": 2}]

    st = Storage(dest)
    runs = {r["run_id"]: r for r in st.list_run_contexts()}
    assert set(runs) == {"run00001", new_run}
    assert runs["run00001"]["experiment_id"] == eid and runs[new_run]["experiment_id"] == new_eid
    assert runs[new_run]["source_revision"] == 2 and runs["run00001"]["source_revision"] == 1
    assert runs[new_run]["name"] == "Run B"
    assert st.get_experiment(new_eid).title == "Run B" and st.get_experiment(new_eid).conditions["run_id"] == new_run
    assert {e["kind"] for e in st.list_run_events(new_run)} == {"created"}
    assert json.loads(st.db.execute("SELECT detail_json FROM run_events WHERE run_id=?", (new_run,)).fetchone()[0]) == \
        {"experiment_id": new_eid}
    notes = st.db.execute("SELECT experiment_id, run_id, source_revision FROM run_annotations ORDER BY id").fetchall()
    assert [tuple(n) for n in notes] == [(eid, "run00001", 1), (new_eid, new_run, 2)]
    # Each run's correction still points at its own first location.
    locs = st.db.execute("SELECT id, experiment_id, supersedes FROM reactor_locations ORDER BY id").fetchall()
    first_of = {r[1]: r[0] for r in locs if r[2] is None}
    assert all(r[2] == first_of[r[1]] for r in locs if r[2] is not None) and len(locs) == 4
    # Files: both experiments complete; B's telemetry follows its renumbered revision; capillaries kept beside.
    assert len(list((st._exp_dir(eid) / "raman").glob("*.csv"))) == 1
    assert len(list((st._exp_dir(new_eid) / "raman").glob("*.csv"))) == 2
    assert json.loads((st._exp_dir(new_eid) / "telemetry_samples.jsonl").read_text())["config_revision"] == 2
    assert json.loads((st._exp_dir(eid) / "telemetry_samples.jsonl").read_text())["config_revision"] == 1
    assert json.loads((dest / "capillaries.json").read_text()) == {"items": ["Run A"]}
    assert json.loads((dest / "capillaries.from-B.json").read_text()) == {"items": ["B"]}
    # Exports of both still carry their attachments.
    for e in (eid, new_eid):
        st.update_experiment(e, status="stopped")
        archive = st.export_complete_archive(e)
        names = zipfile.ZipFile(archive).namelist()
        assert any(n.startswith("evidence/raman/") for n in names) and "MH100_EXPERIMENT_MANIFEST.json" in names
    assert (dest / "MERGE_REPORT.json").is_file()
    st.db.close()


def test_merging_again_adds_nothing(tmp_path):
    a, dest = tmp_path / "a", tmp_path / "dest"
    _make_store(a)
    merge_data.merge(dest, [("A", a)])
    first = sqlite3.connect(dest / "experiments.db").execute("SELECT count(*) FROM run_annotations").fetchone()
    report = merge_data.merge(dest, [("A", a)])
    assert report["id_conflicts"] == [] and report["file_conflicts"] == []
    assert sqlite3.connect(dest / "experiments.db").execute("SELECT count(*) FROM run_annotations").fetchone() == first


def test_destination_cannot_be_a_source(tmp_path):
    import pytest
    with pytest.raises(ValueError):
        merge_data.merge(tmp_path, [("self", tmp_path)])
