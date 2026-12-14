"""Local-first storage: sqlite for metadata, CSV/JSON/npz for bulk data.

Layout (under a configurable base dir, default ./mh100_data):
  experiments.db          sqlite – experiment metadata, event log
  experiments/
    <id>/
      telemetry.csv       sensor time-series
      telemetry.json      provenance metadata
      raman/              <t_s>.csv spectra
      video.npz           recorded frames (optional)
      events.jsonl        event records
      notes.md            operator notes
"""
from __future__ import annotations

import csv
import hashlib
import json
import pathlib
import sqlite3
import tempfile
import uuid
import zipfile
from datetime import datetime, timezone

from .identity import current_actor
from .channels import CHANNELS
from .models import Experiment, ExperimentCreate, Mode


def _db(base: pathlib.Path) -> sqlite3.Connection:
    base.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(base / "experiments.db"))
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS experiments (
        id TEXT PRIMARY KEY,
        title TEXT,
        notes TEXT,
        operator TEXT,
        sample TEXT,
        conditions TEXT,
        calibration TEXT,
        data_sources TEXT,
        mode TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'created',
        created_utc TEXT NOT NULL,
        started_t_s REAL,
        stopped_t_s REAL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        experiment_id TEXT,
        t_s REAL,
        label TEXT,
        detail TEXT,
        channel TEXT,
        FOREIGN KEY (experiment_id) REFERENCES experiments(id)
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS protocol_runs (
        id TEXT PRIMARY KEY,
        template_id TEXT NOT NULL,
        template_params TEXT,
        experiment_id TEXT,
        status TEXT NOT NULL,
        created_utc TEXT NOT NULL,
        updated_utc TEXT NOT NULL,
        state_json TEXT NOT NULL
    )""")
    # Run Control (Step 2): one lab run = protocol run + experiment record + the Instrument Setup revision it is
    # bound to. run_id is the canonical user-facing id (same as protocol_runs.id).
    db.execute("""CREATE TABLE IF NOT EXISTS run_contexts (
        run_id TEXT PRIMARY KEY,
        experiment_id TEXT,
        name TEXT NOT NULL,
        meta_json TEXT NOT NULL,
        template_snapshot_json TEXT NOT NULL,
        source_revision INTEGER NOT NULL,
        source_mode TEXT NOT NULL,
        source_snapshot_json TEXT NOT NULL,
        checklist_json TEXT NOT NULL,
        status TEXT NOT NULL,
        created_utc TEXT NOT NULL,
        started_utc TEXT,
        paused_utc TEXT,
        paused_total_s REAL NOT NULL DEFAULT 0,
        ended_utc TEXT,
        idempotency_key TEXT UNIQUE
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS run_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT NOT NULL,
        ts_utc TEXT NOT NULL,
        kind TEXT NOT NULL,
        step_index INTEGER,
        detail_json TEXT NOT NULL,
        dedupe_key TEXT,
        UNIQUE (run_id, dedupe_key)
    )""")
    # Experimental Portal (Step 3): operator notes and review flags on a record. Independent of the run lifecycle.
    # Keyed by the experiment id (every run and every legacy record has one); run_id is stored for convenience.
    db.execute("""CREATE TABLE IF NOT EXISTS run_annotations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        experiment_id TEXT NOT NULL,
        run_id TEXT,
        kind TEXT NOT NULL,
        text TEXT NOT NULL,
        flag_type TEXT,
        created_utc TEXT NOT NULL,
        resolved_utc TEXT,
        request_id TEXT,
        UNIQUE (experiment_id, request_id)
    )""")
    # Live Monitoring (Step 4): operator notes pinned to a chart point or interval. Added in place so existing databases migrate.
    have = {r[1] for r in db.execute("PRAGMA table_info(run_annotations)").fetchall()}
    for col, ddl in (("source_revision", "INTEGER"), ("chart", "TEXT"), ("channel", "TEXT"), ("time_basis", "TEXT"),
                     ("selection", "TEXT"), ("x_from", "REAL"), ("x_to", "REAL")):
        if col not in have:
            db.execute(f"ALTER TABLE run_annotations ADD COLUMN {col} {ddl}")
    # Imaging & Raman evidence review (Step 5): operator observations on a saved frame or spectrum (candidate onset, hydrate
    # front, Raman peak markers). Evidence files and their provenance sidecars stay on disk; this table holds only the
    # operator's marks, each tied to the canonical run, the experiment and one evidence file of that experiment.
    db.execute("""CREATE TABLE IF NOT EXISTS evidence_observations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        experiment_id TEXT NOT NULL,
        run_id TEXT,
        evidence_id TEXT NOT NULL,
        kind TEXT NOT NULL,
        status TEXT NOT NULL,
        data_json TEXT NOT NULL,
        note TEXT,
        assignment TEXT,
        created_utc TEXT NOT NULL,
        actor TEXT,
        reviewed_utc TEXT,
        reviewed_by TEXT,
        request_id TEXT,
        UNIQUE (experiment_id, request_id)
    )""")
    # Reactor Map: where things were on the stage for this run (viewing window, Raman spot, sensors). Append-only; a correction is a
    # new row that names the row it supersedes.
    db.execute("""CREATE TABLE IF NOT EXISTS reactor_locations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        experiment_id TEXT NOT NULL,
        run_id TEXT,
        payload_json TEXT NOT NULL,
        supersedes INTEGER,
        created_utc TEXT NOT NULL,
        actor TEXT,
        request_id TEXT,
        UNIQUE (experiment_id, request_id)
    )""")
    # Formation Kinetics: a saved model fit over selected saved front analyses (inputs snapshot, parameters, uncertainty, residuals).
    db.execute("""CREATE TABLE IF NOT EXISTS kinetics_fits (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        experiment_id TEXT NOT NULL,
        run_id TEXT,
        payload_json TEXT NOT NULL,
        created_utc TEXT NOT NULL,
        actor TEXT,
        request_id TEXT,
        UNIQUE (experiment_id, request_id)
    )""")
    # Hydrodynamics: a saved residence-time estimate. Geometry, the flow sources used and the stated assumptions are stored with the
    # computed result and never edited; a new save is a new row (idempotent per request_id).
    db.execute("""CREATE TABLE IF NOT EXISTS residence_estimates (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        experiment_id TEXT NOT NULL,
        run_id TEXT,
        payload_json TEXT NOT NULL,
        created_utc TEXT NOT NULL,
        actor TEXT,
        request_id TEXT,
        UNIQUE (experiment_id, request_id)
    )""")
    # Figure Studio: a saved figure spec over run series (explicit time alignment) with a hash of the data it produced.
    db.execute("""CREATE TABLE IF NOT EXISTS figure_specs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        experiment_id TEXT NOT NULL,
        run_id TEXT,
        payload_json TEXT NOT NULL,
        created_utc TEXT NOT NULL,
        actor TEXT,
        request_id TEXT,
        UNIQUE (experiment_id, request_id)
    )""")
    # Hydrate front propagation (Step 6): a saved Run Analysis. The inputs (chosen front marks, axis, interval) and the computed
    # result are stored together and never edited; a new save is a new row. Marks and frames it points to are immutable.
    db.execute("""CREATE TABLE IF NOT EXISTS front_analyses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        experiment_id TEXT NOT NULL,
        run_id TEXT,
        created_utc TEXT NOT NULL,
        actor TEXT,
        request_id TEXT,
        payload_json TEXT NOT NULL,
        UNIQUE (experiment_id, request_id)
    )""")
    # Live Monitoring follow-up: a plan the operator explicitly tracks for a run (steps, tolerances, time origin). The P-T
    # rehearsal clock is never stored; Overview and P-T compare the same run samples with this stored plan.
    db.execute("""CREATE TABLE IF NOT EXISTS run_plan_tracking (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        experiment_id TEXT NOT NULL,
        run_id TEXT,
        plan_revision TEXT NOT NULL,
        plan_name TEXT,
        plan_json TEXT NOT NULL,
        tol_t REAL NOT NULL,
        tol_p REAL NOT NULL,
        time_basis TEXT NOT NULL,
        origin_x REAL NOT NULL,
        origin_kind TEXT NOT NULL,
        source_revision INTEGER,
        created_utc TEXT NOT NULL,
        stopped_utc TEXT,
        request_id TEXT,
        UNIQUE (experiment_id, request_id)
    )""")
    # Per-user access (Viewer / Operator) and the acting user recorded on run events, notes and plan tracking.
    db.execute("""CREATE TABLE IF NOT EXISTS app_users (
        username TEXT PRIMARY KEY,
        role TEXT NOT NULL CHECK (role IN ('viewer','operator')),
        password_hash TEXT NOT NULL,
        created_utc TEXT NOT NULL,
        disabled INTEGER NOT NULL DEFAULT 0
    )""")
    db.execute("CREATE TABLE IF NOT EXISTS app_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    for table, col in (("run_events", "actor"), ("run_annotations", "actor"), ("run_plan_tracking", "actor")):
        have_t = {r[1] for r in db.execute(f"PRAGMA table_info({table})").fetchall()}
        if col not in have_t:
            db.execute(f"ALTER TABLE {table} ADD COLUMN {col} TEXT")
    # Instrument Setup: immutable configuration revisions + a single active pointer.
    db.execute("""CREATE TABLE IF NOT EXISTS source_config_revisions (
        revision INTEGER PRIMARY KEY AUTOINCREMENT,
        created_utc TEXT NOT NULL,
        mode TEXT NOT NULL,
        idempotency_key TEXT UNIQUE,
        content_hash TEXT NOT NULL,
        config_json TEXT NOT NULL,
        n_samples INTEGER NOT NULL DEFAULT 0
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS source_config_active (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        revision INTEGER NOT NULL,
        activated_utc TEXT NOT NULL
    )""")
    db.commit()
    return db


class Storage:
    def __init__(self, base: str | pathlib.Path = "mh100_data"):
        self.base = pathlib.Path(base)
        self.db = _db(self.base)

    # -- experiments --------------------------------------------------------

    def create_experiment(self, req: ExperimentCreate, mode: Mode) -> Experiment:
        eid = str(uuid.uuid4())[:8]
        now = datetime.now(timezone.utc).isoformat()
        self.db.execute(
            "INSERT INTO experiments (id,title,notes,operator,sample,conditions,calibration,data_sources,mode,status,created_utc) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (eid, req.title, req.notes, req.operator,
             json.dumps(req.sample) if req.sample else None,
             json.dumps(req.conditions) if req.conditions else None,
             json.dumps(req.calibration) if req.calibration else None,
             json.dumps(req.data_sources) if req.data_sources else None,
             mode.value, "created", now),
        )
        self.db.commit()
        d = self._exp_dir(eid)
        (d / "raman").mkdir(parents=True, exist_ok=True)
        return self._row_to_exp(self.db.execute("SELECT * FROM experiments WHERE id=?", (eid,)).fetchone())

    def get_experiment(self, eid: str) -> Experiment | None:
        r = self.db.execute("SELECT * FROM experiments WHERE id=?", (eid,)).fetchone()
        return self._row_to_exp(r) if r else None

    def list_experiments(self) -> list[Experiment]:
        return [self._row_to_exp(r) for r in self.db.execute("SELECT * FROM experiments ORDER BY created_utc DESC").fetchall()]

    def update_experiment(self, eid: str, **kw):
        sets = ", ".join(f"{k}=?" for k in kw)
        self.db.execute(f"UPDATE experiments SET {sets} WHERE id=?", (*kw.values(), eid))
        self.db.commit()

    def delete_experiment(self, eid: str):
        self.db.execute("DELETE FROM experiments WHERE id=?", (eid,))
        self.db.execute("DELETE FROM events WHERE experiment_id=?", (eid,))
        self.db.commit()
        import shutil
        d = self._exp_dir(eid)
        if d.exists():
            shutil.rmtree(d)

    # -- protocol runs --------------------------------------------------------
    # Full state is stored as a JSON snapshot (state_json) on every mutation, the same
    # pattern used for Experiment.sample/conditions above. This module does not try to
    # reconstruct a live ProtocolRun object from storage; the API layer keeps the live
    # objects in memory for the lifetime of the process and uses storage for durability,
    # listing, and export.

    def save_protocol_run(self, run_id: str, template_id: str, template_params: dict,
                           experiment_id: str | None, status: str, state: dict):
        now = datetime.now(timezone.utc).isoformat()
        exists = self.db.execute("SELECT 1 FROM protocol_runs WHERE id=?", (run_id,)).fetchone()
        if exists:
            self.db.execute(
                "UPDATE protocol_runs SET template_id=?, template_params=?, experiment_id=?, status=?, updated_utc=?, state_json=? WHERE id=?",
                (template_id, json.dumps(template_params), experiment_id, status, now, json.dumps(state), run_id),
            )
        else:
            self.db.execute(
                "INSERT INTO protocol_runs (id,template_id,template_params,experiment_id,status,created_utc,updated_utc,state_json) VALUES (?,?,?,?,?,?,?,?)",
                (run_id, template_id, json.dumps(template_params), experiment_id, status, now, now, json.dumps(state)),
            )
        self.db.commit()

    def get_protocol_run_state(self, run_id: str) -> dict | None:
        r = self.db.execute("SELECT * FROM protocol_runs WHERE id=?", (run_id,)).fetchone()
        return json.loads(r["state_json"]) if r else None

    def list_protocol_runs(self) -> list[dict]:
        rows = self.db.execute("SELECT id,template_id,experiment_id,status,created_utc,updated_utc FROM protocol_runs ORDER BY created_utc DESC").fetchall()
        return [dict(r) for r in rows]

    def delete_protocol_run(self, run_id: str):
        self.db.execute("DELETE FROM protocol_runs WHERE id=?", (run_id,))
        self.db.commit()

    # -- lab runs (Run Control) ----------------------------------------------

    def insert_run_context(self, ctx: dict, first_event: dict):
        """Atomically: the run context row and its 'created' event, or neither."""
        with self.db:
            self.db.execute(
                "INSERT INTO run_contexts (run_id,experiment_id,name,meta_json,template_snapshot_json,source_revision,source_mode,"
                "source_snapshot_json,checklist_json,status,created_utc,idempotency_key) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (ctx["run_id"], ctx["experiment_id"], ctx["name"], json.dumps(ctx["meta"]), json.dumps(ctx["template_snapshot"]),
                 ctx["source_revision"], ctx["source_mode"], json.dumps(ctx["source_snapshot"]), json.dumps(ctx["checklist"]),
                 ctx["status"], ctx["created_utc"], ctx.get("idempotency_key")))
            self._insert_run_event(first_event)

    def _insert_run_event(self, ev: dict) -> bool:
        cur = self.db.execute(
            "INSERT OR IGNORE INTO run_events (run_id,ts_utc,kind,step_index,detail_json,dedupe_key,actor) VALUES (?,?,?,?,?,?,?)",
            (ev["run_id"], ev["ts_utc"], ev["kind"], ev.get("step_index"), json.dumps(ev.get("detail", {})), ev.get("dedupe_key"),
             ev.get("actor") or current_actor()))
        return cur.rowcount == 1

    def add_run_event(self, ev: dict) -> bool:
        """Returns False when an event with the same (run_id, dedupe_key) already exists (a retry)."""
        with self.db:
            return self._insert_run_event(ev)

    def update_run_context(self, run_id: str, **fields):
        cols = {"status", "started_utc", "paused_utc", "paused_total_s", "ended_utc", "checklist_json", "experiment_id"}
        bad = set(fields) - cols
        if bad:
            raise ValueError(f"unknown run context fields {bad}")
        sets = ", ".join(f"{k}=?" for k in fields)
        with self.db:
            self.db.execute(f"UPDATE run_contexts SET {sets} WHERE run_id=?", (*fields.values(), run_id))

    def delete_run_context(self, run_id: str):
        with self.db:
            self.db.execute("DELETE FROM run_events WHERE run_id=?", (run_id,))
            self.db.execute("DELETE FROM run_contexts WHERE run_id=?", (run_id,))

    @staticmethod
    def _ctx_row(r) -> dict:
        d = dict(r)
        for k_in, k_out in (("meta_json", "meta"), ("template_snapshot_json", "template_snapshot"),
                            ("source_snapshot_json", "source_snapshot"), ("checklist_json", "checklist")):
            d[k_out] = json.loads(d.pop(k_in))
        return d

    def get_run_context(self, run_id: str) -> dict | None:
        r = self.db.execute("SELECT * FROM run_contexts WHERE run_id=?", (run_id,)).fetchone()
        return self._ctx_row(r) if r else None

    def get_run_context_by_key(self, key: str) -> dict | None:
        r = self.db.execute("SELECT * FROM run_contexts WHERE idempotency_key=?", (key,)).fetchone()
        return self._ctx_row(r) if r else None

    def get_run_context_by_experiment(self, eid: str) -> dict | None:
        r = self.db.execute("SELECT * FROM run_contexts WHERE experiment_id=?", (eid,)).fetchone()
        return self._ctx_row(r) if r else None

    def list_run_contexts(self) -> list[dict]:
        return [self._ctx_row(r) for r in self.db.execute("SELECT * FROM run_contexts ORDER BY created_utc DESC").fetchall()]

    def list_run_events(self, run_id: str) -> list[dict]:
        rows = self.db.execute("SELECT * FROM run_events WHERE run_id=? ORDER BY id", (run_id,)).fetchall()
        return [{"id": r["id"], "run_id": r["run_id"], "ts_utc": r["ts_utc"], "kind": r["kind"], "step_index": r["step_index"],
                 "detail": json.loads(r["detail_json"]), "actor": r["actor"]} for r in rows]

    # -- portal annotations (notes / review flags) ---------------------------------

    def add_annotation(self, eid: str, run_id: str | None, kind: str, text: str, flag_type: str | None,
                       request_id: str | None, monitor: dict | None = None) -> tuple[dict, bool]:
        """Insert with a SERVER timestamp. Returns (row, created); a repeated request_id returns the first row.
        `monitor` pins the note to a chart selection: source_revision, chart, channel, time_basis, selection, x_from, x_to."""
        now = datetime.now(timezone.utc).isoformat()
        m = monitor or {}
        with self.db:
            cur = self.db.execute(
                "INSERT OR IGNORE INTO run_annotations (experiment_id,run_id,kind,text,flag_type,created_utc,request_id,"
                "source_revision,chart,channel,time_basis,selection,x_from,x_to,actor) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (eid, run_id, kind, text, flag_type, now, request_id, m.get("source_revision"), m.get("chart"), m.get("channel"),
                 m.get("time_basis"), m.get("selection"), m.get("x_from"), m.get("x_to"), current_actor()))
            created = cur.rowcount == 1
        if created:
            r = self.db.execute("SELECT * FROM run_annotations WHERE id=?", (cur.lastrowid,)).fetchone()
        else:
            r = self.db.execute("SELECT * FROM run_annotations WHERE experiment_id=? AND request_id=?", (eid, request_id)).fetchone()
        return dict(r), created

    # -- evidence observations (Step 5) ------------------------------------------------

    @staticmethod
    def _observation_row(r) -> dict:
        d = dict(r)
        d["data"] = json.loads(d.pop("data_json"))
        return d

    def add_observation(self, eid: str, run_id: str | None, evidence_id: str, kind: str, status: str, data: dict,
                        note: str | None, request_id: str | None) -> tuple[dict, bool]:
        """Insert with a SERVER timestamp and the acting user. A repeated request_id returns the first row (created=False)."""
        now = datetime.now(timezone.utc).isoformat()
        with self.db:
            cur = self.db.execute(
                "INSERT OR IGNORE INTO evidence_observations (experiment_id,run_id,evidence_id,kind,status,data_json,note,created_utc,actor,request_id)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (eid, run_id, evidence_id, kind, status, json.dumps(data, sort_keys=True), note, now, current_actor(), request_id))
            created = cur.rowcount == 1
        if created:
            r = self.db.execute("SELECT * FROM evidence_observations WHERE id=?", (cur.lastrowid,)).fetchone()
        else:
            r = self.db.execute("SELECT * FROM evidence_observations WHERE experiment_id=? AND request_id=?", (eid, request_id)).fetchone()
        return self._observation_row(r), created

    def add_reactor_location(self, eid: str, run_id: str | None, payload: dict, supersedes: int | None, request_id: str | None) -> tuple[dict, bool]:
        now = datetime.now(timezone.utc).isoformat()
        with self.db:
            cur = self.db.execute("INSERT OR IGNORE INTO reactor_locations (experiment_id,run_id,payload_json,supersedes,created_utc,actor,request_id) VALUES (?,?,?,?,?,?,?)",
                                  (eid, run_id, json.dumps(payload, sort_keys=True), supersedes, now, current_actor(), request_id))
            created = cur.rowcount == 1
        r = (self.db.execute("SELECT * FROM reactor_locations WHERE id=?", (cur.lastrowid,)) if created else
             self.db.execute("SELECT * FROM reactor_locations WHERE experiment_id=? AND request_id=?", (eid, request_id))).fetchone()
        return self._location_row(r), created

    @staticmethod
    def _location_row(r) -> dict:
        d = dict(r)
        d["payload"] = json.loads(d.pop("payload_json"))
        return d

    def list_reactor_locations(self, eid: str) -> list[dict]:
        return [self._location_row(r) for r in
                self.db.execute("SELECT * FROM reactor_locations WHERE experiment_id=? ORDER BY id", (eid,)).fetchall()]

    def add_kinetics_fit(self, eid: str, run_id: str | None, payload: dict, request_id: str | None) -> tuple[dict, bool]:
        now = datetime.now(timezone.utc).isoformat()
        with self.db:
            cur = self.db.execute("INSERT OR IGNORE INTO kinetics_fits (experiment_id,run_id,payload_json,created_utc,actor,request_id) VALUES (?,?,?,?,?,?)",
                                  (eid, run_id, json.dumps(payload, sort_keys=True), now, current_actor(), request_id))
            created = cur.rowcount == 1
        r = (self.db.execute("SELECT * FROM kinetics_fits WHERE id=?", (cur.lastrowid,)) if created else
             self.db.execute("SELECT * FROM kinetics_fits WHERE experiment_id=? AND request_id=?", (eid, request_id))).fetchone()
        return self._kfit_row(r), created

    @staticmethod
    def _kfit_row(r) -> dict:
        d = dict(r)
        d["payload"] = json.loads(d.pop("payload_json"))
        return d

    def list_kinetics_fits(self, eid: str) -> list[dict]:
        return [self._kfit_row(r) for r in self.db.execute("SELECT * FROM kinetics_fits WHERE experiment_id=? ORDER BY id", (eid,)).fetchall()]

    def add_figure_spec(self, eid: str, run_id: str | None, payload: dict, request_id: str | None) -> tuple[dict, bool]:
        now = datetime.now(timezone.utc).isoformat()
        with self.db:
            cur = self.db.execute("INSERT OR IGNORE INTO figure_specs (experiment_id,run_id,payload_json,created_utc,actor,request_id) VALUES (?,?,?,?,?,?)",
                                  (eid, run_id, json.dumps(payload, sort_keys=True), now, current_actor(), request_id))
            created = cur.rowcount == 1
        r = (self.db.execute("SELECT * FROM figure_specs WHERE id=?", (cur.lastrowid,)) if created else
             self.db.execute("SELECT * FROM figure_specs WHERE experiment_id=? AND request_id=?", (eid, request_id))).fetchone()
        return self._fspec_row(r), created

    @staticmethod
    def _fspec_row(r) -> dict:
        d = dict(r)
        d["payload"] = json.loads(d.pop("payload_json"))
        return d

    def list_figure_specs(self, eid: str) -> list[dict]:
        return [self._fspec_row(r) for r in self.db.execute("SELECT * FROM figure_specs WHERE experiment_id=? ORDER BY id", (eid,)).fetchall()]

    def add_residence_estimate(self, eid: str, run_id: str | None, payload: dict, request_id: str | None) -> tuple[dict, bool]:
        now = datetime.now(timezone.utc).isoformat()
        with self.db:
            cur = self.db.execute("INSERT OR IGNORE INTO residence_estimates (experiment_id,run_id,payload_json,created_utc,actor,request_id) VALUES (?,?,?,?,?,?)",
                                  (eid, run_id, json.dumps(payload, sort_keys=True), now, current_actor(), request_id))
            created = cur.rowcount == 1
        r = (self.db.execute("SELECT * FROM residence_estimates WHERE id=?", (cur.lastrowid,)) if created else
             self.db.execute("SELECT * FROM residence_estimates WHERE experiment_id=? AND request_id=?", (eid, request_id))).fetchone()
        return self._residence_row(r), created

    @staticmethod
    def _residence_row(r) -> dict:
        d = dict(r)
        d["payload"] = json.loads(d.pop("payload_json"))
        return d

    def list_residence_estimates(self, eid: str) -> list[dict]:
        return [self._residence_row(r) for r in
                self.db.execute("SELECT * FROM residence_estimates WHERE experiment_id=? ORDER BY id", (eid,)).fetchall()]

    def list_observations(self, eid: str) -> list[dict]:
        return [self._observation_row(r) for r in
                self.db.execute("SELECT * FROM evidence_observations WHERE experiment_id=? ORDER BY id", (eid,)).fetchall()]

    def review_observation(self, eid: str, obs_id: int, status: str, assignment: str | None) -> dict | None:
        now = datetime.now(timezone.utc).isoformat()
        with self.db:
            cur = self.db.execute("UPDATE evidence_observations SET status=?, assignment=?, reviewed_utc=?, reviewed_by=? "
                                  "WHERE id=? AND experiment_id=? AND kind='peak'", (status, assignment, now, current_actor(), obs_id, eid))
        if cur.rowcount != 1:
            return None
        return self._observation_row(self.db.execute("SELECT * FROM evidence_observations WHERE id=?", (obs_id,)).fetchone())

    # -- front propagation analyses (Step 6) ----------------------------------------------

    def add_front_analysis(self, eid: str, run_id: str | None, payload: dict, request_id: str | None) -> tuple[dict, bool]:
        now = datetime.now(timezone.utc).isoformat()
        with self.db:
            cur = self.db.execute("INSERT OR IGNORE INTO front_analyses (experiment_id,run_id,created_utc,actor,request_id,payload_json) VALUES (?,?,?,?,?,?)",
                                  (eid, run_id, now, current_actor(), request_id, json.dumps(payload, sort_keys=True)))
            created = cur.rowcount == 1
        if created:
            r = self.db.execute("SELECT * FROM front_analyses WHERE id=?", (cur.lastrowid,)).fetchone()
        else:
            r = self.db.execute("SELECT * FROM front_analyses WHERE experiment_id=? AND request_id=?", (eid, request_id)).fetchone()
        return self._analysis_row(r), created

    @staticmethod
    def _analysis_row(r) -> dict:
        d = dict(r)
        d["payload"] = json.loads(d.pop("payload_json"))
        return d

    def list_front_analyses(self, eid: str) -> list[dict]:
        return [self._analysis_row(r) for r in self.db.execute("SELECT * FROM front_analyses WHERE experiment_id=? ORDER BY id", (eid,)).fetchall()]

    def list_all_front_analyses(self) -> list[dict]:
        return [self._analysis_row(r) for r in self.db.execute("SELECT * FROM front_analyses ORDER BY id").fetchall()]

    # -- users ---------------------------------------------------------------------

    def count_users(self) -> int:
        """Accounts ever created, disabled ones included: disabling the last person must never switch access control off."""
        return self.db.execute("SELECT COUNT(*) FROM app_users").fetchone()[0]

    def upsert_user(self, username: str, role: str, password_hash: str) -> None:
        with self.db:
            self.db.execute(
                "INSERT INTO app_users (username,role,password_hash,created_utc,disabled) VALUES (?,?,?,?,0) "
                "ON CONFLICT(username) DO UPDATE SET role=excluded.role, password_hash=excluded.password_hash, disabled=0",
                (username, role, password_hash, datetime.now(timezone.utc).isoformat()))

    def get_user(self, username: str) -> dict | None:
        r = self.db.execute("SELECT * FROM app_users WHERE username=?", (username,)).fetchone()
        return dict(r) if r else None

    def list_users(self) -> list[dict]:
        return [{k: r[k] for k in ("username", "role", "created_utc", "disabled")}
                for r in self.db.execute("SELECT * FROM app_users ORDER BY username").fetchall()]

    def disable_user(self, username: str) -> bool:
        with self.db:
            return self.db.execute("UPDATE app_users SET disabled=1 WHERE username=?", (username,)).rowcount > 0

    def meta(self, key: str, make) -> str:
        """A stored value, created on first use (session signing secret)."""
        r = self.db.execute("SELECT value FROM app_meta WHERE key=?", (key,)).fetchone()
        if r:
            return r[0]
        v = make()
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO app_meta (key,value) VALUES (?,?)", (key, v))
        return self.db.execute("SELECT value FROM app_meta WHERE key=?", (key,)).fetchone()[0]

    # -- plan tracking (explicit, per run) ---------------------------------------

    def start_plan_tracking(self, eid: str, run_id: str | None, rec: dict, request_id: str | None) -> tuple[dict, bool]:
        """Track a plan for the run; the previous tracking (if any) is closed. A repeated request_id returns the first row."""
        now = datetime.now(timezone.utc).isoformat()
        with self.db:
            if request_id:
                dup = self.db.execute("SELECT * FROM run_plan_tracking WHERE experiment_id=? AND request_id=?", (eid, request_id)).fetchone()
                if dup:
                    return dict(dup), False
            self.db.execute("UPDATE run_plan_tracking SET stopped_utc=? WHERE experiment_id=? AND stopped_utc IS NULL", (now, eid))
            cur = self.db.execute(
                "INSERT INTO run_plan_tracking (experiment_id,run_id,plan_revision,plan_name,plan_json,tol_t,tol_p,time_basis,origin_x,"
                "origin_kind,source_revision,created_utc,request_id,actor) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (eid, run_id, rec["plan_revision"], rec.get("plan_name"), rec["plan_json"], rec["tol_t"], rec["tol_p"], rec["time_basis"],
                 rec["origin_x"], rec["origin_kind"], rec.get("source_revision"), now, request_id, current_actor()))
        return dict(self.db.execute("SELECT * FROM run_plan_tracking WHERE id=?", (cur.lastrowid,)).fetchone()), True

    def stop_plan_tracking(self, eid: str) -> bool:
        now = datetime.now(timezone.utc).isoformat()
        with self.db:
            cur = self.db.execute("UPDATE run_plan_tracking SET stopped_utc=? WHERE experiment_id=? AND stopped_utc IS NULL", (now, eid))
        return cur.rowcount > 0

    def plan_tracking_history(self, eid: str) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT * FROM run_plan_tracking WHERE experiment_id=? ORDER BY id", (eid,)).fetchall()]

    def list_annotations(self, eid: str) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT * FROM run_annotations WHERE experiment_id=? ORDER BY id", (eid,)).fetchall()]

    def resolve_annotation(self, eid: str, ann_id: int) -> dict | None:
        now = datetime.now(timezone.utc).isoformat()
        with self.db:
            self.db.execute("UPDATE run_annotations SET resolved_utc=COALESCE(resolved_utc, ?) WHERE id=? AND experiment_id=? AND kind='flag'",
                            (now, ann_id, eid))
        r = self.db.execute("SELECT * FROM run_annotations WHERE id=? AND experiment_id=?", (ann_id, eid)).fetchone()
        return dict(r) if r else None

    # -- telemetry persistence ----------------------------------------------

    def append_telemetry(self, eid: str, frame: dict):
        d = self._exp_dir(eid)
        d.mkdir(parents=True, exist_ok=True)
        csv_path = d / "telemetry.csv"
        vals = frame.get("values", {})
        channels = sorted(vals.keys())
        write_header = not csv_path.exists()
        with open(csv_path, "a", newline="") as f:
            w = csv.writer(f)
            if write_header:
                w.writerow(["t_s"] + channels)
            row = [frame.get("t_s", "")]
            for ch in channels:
                s = vals[ch]
                row.append(s.get("value") if isinstance(s, dict) else "")
            w.writerow(row)
        # Lossless per-sample provenance alongside the analysis-friendly wide CSV.
        # Never silently convert replayed/simulated measurements into LIVE data.
        with open(d / "telemetry_samples.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(frame, separators=(",", ":"), allow_nan=False) + "\n")
        meta_path = d / "telemetry.json"
        if not meta_path.exists():
            kinds = {sample.get("kind") for sample in vals.values() if isinstance(sample, dict)}
            replay_kind = "simulated" if kinds == {"simulated"} else "measured"
            meta_path.write_text(json.dumps({
                "mode": frame.get("mode"), "kind": replay_kind,
                "units": {k: CHANNELS[k].unit for k in vals if k in CHANNELS},
                "provenance": "See telemetry_samples.jsonl for every sample's kind, quality, source and timestamp",
                "format_version": 1
            }, indent=2) + "\n", encoding="utf-8")

    def save_raman(self, eid: str, t_s: float, x: list, y: list):
        d = self._exp_dir(eid) / "raman"
        d.mkdir(parents=True, exist_ok=True)
        with open(d / f"{t_s:.3f}.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["x_cm1", "y"])
            for xi, yi in zip(x, y):
                w.writerow([xi, yi])


    def save_raman_evidence(self, eid: str, spectrum: dict, capture: dict) -> dict:
        """Record ONE operator-requested, READ-ONLY spectrum snapshot with provenance."""
        d = self._exp_dir(eid) / "raman"
        d.mkdir(parents=True, exist_ok=True)
        stem = f"{capture['t_s']:.3f}_{uuid.uuid4().hex[:10]}"
        csv_path = d / (stem + ".csv")
        meta_path = d / (stem + ".json")
        with csv_path.open("x", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["wavenumber_cm1", "intensity"])
            writer.writerows(zip(spectrum["x_cm1"], spectrum["y"]))
        metadata = {**capture, "source": spectrum.get("source"),
                    "kind": spectrum.get("kind"),
                    "source_file_mtime_unix_s": spectrum.get("source_file_mtime_unix_s"),
                    "timestamp_source": spectrum.get("timestamp_source"),
                    "n_points": len(spectrum["x_cm1"]),
                    "data_file": csv_path.relative_to(self._exp_dir(eid)).as_posix()}
        meta_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        return {"file": metadata["data_file"],
                "metadata": meta_path.relative_to(self._exp_dir(eid)).as_posix(),
                "source": metadata["source"], "kind": metadata["kind"],
                "t_s": capture["t_s"]}

    def save_image_evidence(self, eid: str, image, frame_meta: dict, capture: dict) -> dict:
        """Store the grayscale frame as PNG without claiming physical pixel calibration."""
        import numpy as np
        from PIL import Image
        arr = np.asarray(image)
        if arr.ndim != 2 or arr.dtype != np.uint8 or arr.size == 0:
            raise ValueError("Camera frame must be a nonempty uint8 grayscale image")
        d = self._exp_dir(eid) / "images"
        d.mkdir(parents=True, exist_ok=True)
        stem = f"{capture['t_s']:.3f}_{uuid.uuid4().hex[:10]}"
        image_path = d / (stem + ".png")
        meta_path = d / (stem + ".json")
        Image.fromarray(arr).save(image_path, format="PNG")
        metadata = {**capture, "image_file": image_path.relative_to(self._exp_dir(eid)).as_posix(),
                    "frame_metadata": frame_meta,
                    "pixel_scale_calibrated": frame_meta.get("um_per_px") is not None and
                                              frame_meta.get("um_per_px_sigma") is not None}
        meta_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        return {"file": metadata["image_file"],
                "metadata": meta_path.relative_to(self._exp_dir(eid)).as_posix(),
                "source": frame_meta.get("source"), "kind": frame_meta.get("kind"),
                "t_s": capture["t_s"]}


    def export_complete_archive(self, eid: str, extra: dict[str, bytes] | None = None):
        """Create a bounded-RAM ZIP of STOPPED experiment evidence + SHA256 manifest.

        The API must deny running experiments before invoking this method.
        Scientific files are copied byte-for-byte; no derived "measured" data
        are produced. The caller owns and must close the returned temp file.
        """
        if self.get_experiment(eid) is None:
            raise ValueError("Experiment does not exist")
        files = self.evidence_file_index(eid)
        if len(files) > 100_000:
            raise ValueError("Too many evidence files to export")
        stream = tempfile.SpooledTemporaryFile(max_size=16 * 1024 * 1024, mode="w+b")
        try:
            base = self._exp_dir(eid)
            with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as zipf:
                for info in files:
                    relative = info["path"]
                    file = base / relative
                    if file.is_symlink() or not file.is_file():
                        raise ValueError("Unsafe or missing evidence file: " + relative)
                    zipf.write(file, arcname="evidence/" + relative)
                    # Detect a file changed during archive creation, including
                    # accidental acquisition or a concurrent external file writer.
                    import hashlib
                    sha = hashlib.sha256()
                    with file.open("rb") as source:
                        for block in iter(lambda: source.read(1024 * 1024), b""):
                            sha.update(block)
                    if sha.hexdigest() != info["sha256"]:
                        raise RuntimeError("Evidence changed during export: " + relative)
                for arcname, payload in sorted((extra or {}).items()):
                    zipf.writestr(arcname, payload)                 # run package files: derived listings, never instrument data
                manifest = {"format_version": 2, "experiment_id": eid,
                            "scientific_evidence_kind": "original_mode_labelled_file_evidence",
                            "files": files, "run_package_files": sorted((extra or {}).keys()),
                            "run_package_sha256": {n: hashlib.sha256(b).hexdigest() for n, b in sorted((extra or {}).items())}, "external_hardware_verified": False}
                zipf.writestr("MH100_EXPERIMENT_MANIFEST.json",
                              json.dumps(manifest, indent=2, sort_keys=True) + "\n")
            stream.seek(0)
            return stream
        except Exception:
            stream.close()
            raise

    def evidence_file_index(self, eid: str) -> list[dict]:
        """List evidence paths/hashes; never return bytes in this listing."""
        exp = self.get_experiment(eid)
        if exp is None:
            raise ValueError("Experiment does not exist")
        root = self._exp_dir(eid)
        out = []
        for path in sorted(root.rglob("*")):
            if path.is_file():
                data = path.read_bytes()
                out.append({"path": path.relative_to(root).as_posix(),
                            "size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
        return out

    def append_event(self, eid: str, ev: dict):
        self.db.execute("INSERT INTO events (experiment_id,t_s,label,detail,channel) VALUES (?,?,?,?,?)",
                        (eid, ev.get("t_s"), ev.get("label"), ev.get("detail"), ev.get("channel")))
        self.db.commit()
        d = self._exp_dir(eid)
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "events.jsonl", "a") as f:
            f.write(json.dumps(ev) + "\n")

    # -- export -------------------------------------------------------------

    def experiment_files(self, eid: str) -> list[pathlib.Path]:
        d = self._exp_dir(eid)
        if not d.exists():
            return []
        return sorted(d.rglob("*"))

    def export_json(self, eid: str) -> dict:
        exp = self.get_experiment(eid)
        if not exp:
            return {}
        d = self._exp_dir(eid)
        result = exp.model_dump(mode="json")
        csv_path = d / "telemetry.csv"
        if csv_path.exists():
            with open(csv_path) as f:
                reader = csv.DictReader(f)
                result["telemetry"] = list(reader)
        events_path = d / "events.jsonl"
        if events_path.exists():
            result["events"] = [json.loads(l) for l in events_path.read_text().splitlines() if l.strip()]
        metadata_path = d / "telemetry.json"
        if metadata_path.exists():
            result["telemetry_metadata"] = json.loads(metadata_path.read_text())
        provenance_path = d / "telemetry_samples.jsonl"
        if provenance_path.exists():
            result["telemetry_samples"] = [json.loads(l) for l in provenance_path.read_text().splitlines() if l.strip()]
        return result

    # -- helpers ------------------------------------------------------------

    def _exp_dir(self, eid: str) -> pathlib.Path:
        return self.base / "experiments" / eid

    @staticmethod
    def _row_to_exp(r) -> Experiment:
        return Experiment(
            id=r["id"], title=r["title"], notes=r["notes"], operator=r["operator"],
            sample=json.loads(r["sample"]) if r["sample"] else {},
            conditions=json.loads(r["conditions"]) if r["conditions"] else {},
            calibration=json.loads(r["calibration"]) if r["calibration"] else {},
            data_sources=json.loads(r["data_sources"]) if r["data_sources"] else {},
            mode=Mode(r["mode"]), status=r["status"],
            created_utc=r["created_utc"],
            started_t_s=r["started_t_s"], stopped_t_s=r["stopped_t_s"],
            files=[],
        )


    # -- instrument setup: source configuration revisions ---------------------
    # Each successful save is a new immutable revision. Activation is one transaction: the revision row and
    # the active pointer commit together or not at all, so a failed save leaves the previous revision active.

    def _source_dir(self, revision: int) -> pathlib.Path:
        return self.base / "source_configs" / f"rev_{revision:06d}"

    def _config_row(self, row) -> dict:
        return {"revision": row["revision"], "created_utc": row["created_utc"], "mode": row["mode"],
                "n_samples": row["n_samples"], "config": json.loads(row["config_json"])}

    def find_source_config_by_key(self, key: str) -> dict | None:
        r = self.db.execute("SELECT * FROM source_config_revisions WHERE idempotency_key=?", (key,)).fetchone()
        return self._config_row(r) if r else None

    def get_active_source_config(self) -> dict | None:
        r = self.db.execute(
            "SELECT v.* , a.activated_utc FROM source_config_active a JOIN source_config_revisions v ON v.revision=a.revision WHERE a.id=1"
        ).fetchone()
        if not r:
            return None
        out = self._config_row(r)
        out["activated_utc"] = r["activated_utc"]
        return out

    def list_source_configs(self) -> list[dict]:
        rows = self.db.execute("SELECT * FROM source_config_revisions ORDER BY revision DESC").fetchall()
        return [self._config_row(r) for r in rows]

    def save_source_config(self, config: dict, content_hash: str, idempotency_key: str | None,
                           samples: list[dict] | None = None, raw_csv: str | None = None) -> dict:
        """Create a revision and activate it atomically. Raises (leaving the old revision active) on any failure."""
        import shutil
        now = datetime.now(timezone.utc).isoformat()
        tmp = self.base / "source_configs" / f".tmp-{uuid.uuid4().hex}"
        final: pathlib.Path | None = None
        try:
            if samples is not None:
                tmp.mkdir(parents=True, exist_ok=True)
                (tmp / "samples.json").write_text(json.dumps(samples), encoding="utf-8")
                if raw_csv is not None:
                    (tmp / "source.csv").write_text(raw_csv, encoding="utf-8")
            cur = self.db.execute(
                "INSERT INTO source_config_revisions (created_utc,mode,idempotency_key,content_hash,config_json,n_samples) VALUES (?,?,?,?,?,?)",
                (now, config["mode"], idempotency_key, content_hash, json.dumps(config), len(samples or [])))
            revision = cur.lastrowid
            if samples is not None:
                final = self._source_dir(revision)
                final.parent.mkdir(parents=True, exist_ok=True)
                tmp.rename(final)
            self.db.execute(
                "INSERT INTO source_config_active (id,revision,activated_utc) VALUES (1,?,?) "
                "ON CONFLICT(id) DO UPDATE SET revision=excluded.revision, activated_utc=excluded.activated_utc", (revision, now))
            self.db.commit()
        except Exception:
            self.db.rollback()
            for d in (tmp, final):
                if d is not None and d.exists():
                    shutil.rmtree(d, ignore_errors=True)
            raise
        return self.get_active_source_config()

    def load_source_samples(self, revision: int) -> list[dict]:
        p = self._source_dir(revision) / "samples.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
