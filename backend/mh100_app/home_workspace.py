"""Home mode: a run exported at the lab joins a separate workspace on another computer, where it can be analysed offline.

Home mode (``MH100_HOME=1``) connects to no instrument, cannot record a run, and keeps its own data folder; it refuses to open
the lab record. Opening a run package there verifies it (package_reopen.py) and then adds its run to the workspace's own
database under the ids it had at the lab, so every link between the run, its evidence, its marks, its fits and its figures
still holds. Work done at home is added beside it and the opened package itself is never changed.

Nothing already in the workspace is ever replaced. A package adds all of its run or none of it:

    added           the run is now in the workspace
    already         this run, with this very content, is there already; nothing was changed
    conflict        an id in the package is taken by a different record; nothing was changed, and the package stays readable
    not_portable    an older package without the stored record; it can be read but not added

Marks, fits and figures made at home are numbered from HOME_NUMBERS up, so they never take a number the lab has used."""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import shutil
import sqlite3
import tempfile
from datetime import datetime, timezone
from importlib import metadata

from . import __version__

PACKAGE_VERSION = 3
RECORD_FORMAT = "mh100-run-record/1"
RECORD = "run/record.json"
SOURCE_FILES = ("samples.json", "source.csv")
HOME_NUMBERS = 100_000
# Tables whose row number other records point to: the number is kept. The two event logs are only ever read in order.
KEPT_NUMBERS = ("run_annotations", "evidence_observations", "reactor_locations", "kinetics_fits", "residence_estimates",
                "figure_specs", "front_analyses", "run_plan_tracking")
EXPERIMENT_TABLES = ("events", *KEPT_NUMBERS)
TABLES = {"experiments", "run_contexts", "protocol_runs", "run_events", "source_config_revisions", *EXPERIMENT_TABLES}
REVIEW_FILES = ("outcome_reviews.json", "onset_reviews.json")       # review history: home reviews are appended to it
REGISTRIES = {"capillaries": "capillary", "studies": "study"}
LIBRARIES = ("numpy", "scipy", "pandas", "CoolProp")


# ------------------------------------------------------------------------------------------------ at the lab: what is packed

def _rows(db: sqlite3.Connection, table: str, column: str, value) -> list[dict]:
    order = "id" if table not in ("run_contexts", "source_config_revisions") else "rowid"
    return [dict(r) for r in db.execute(f"SELECT * FROM [{table}] WHERE [{column}]=? ORDER BY {order}", (value,))]


def record(storage, exp, ctx) -> dict:
    """The run's stored rows, exactly as kept, plus the registry entries it names."""
    db, run_id = storage.db, ctx["run_id"] if ctx else None
    tables = {"experiments": _rows(db, "experiments", "id", exp.id)}
    tables |= {t: _rows(db, t, "experiment_id", exp.id) for t in EXPERIMENT_TABLES}
    if ctx:
        tables |= {"run_contexts": _rows(db, "run_contexts", "run_id", run_id), "run_events": _rows(db, "run_events", "run_id", run_id),
                   "protocol_runs": _rows(db, "protocol_runs", "id", run_id),
                   "source_config_revisions": _rows(db, "source_config_revisions", "revision", ctx["source_revision"])}
    from . import capillaries, studies
    meta = (ctx or {}).get("meta") or {}
    cap, study = (meta.get("capillary") or {}).get("registry_id"), (meta.get("study") or {}).get("id")
    return {"format": RECORD_FORMAT, "experiment_id": exp.id, "run_id": run_id, "tables": tables,
            "capillaries": [c for c in capillaries._load() if cap and c.get("id") == cap],
            "studies": [s for s in studies._load() if study and s.get("id") == study]}


def source_files(storage, ctx) -> dict[str, bytes]:
    """The imported readings the run is bound to (empty for a run recorded from instruments: its samples are evidence)."""
    folder = storage._source_dir(ctx["source_revision"]) if ctx else None
    return {f"run/source/{n}": (folder / n).read_bytes() for n in SOURCE_FILES if folder and (folder / n).is_file()}


def software() -> dict:
    """What computed the results in the package."""
    from . import analysis_eligibility, figure_runs_api, run_review
    libraries = {}
    for name in LIBRARIES:
        try:
            libraries[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            libraries[name] = None
    return {"app": __version__, "eligibility_rule": analysis_eligibility.RULE_VERSION, "run_review_rule": run_review.RULE_VERSION,
            "figure_recipe": figure_runs_api.RECIPE_FORMAT, "libraries": libraries}


def _run_ids(value) -> set[str]:
    if isinstance(value, dict):
        own = {value["run_id"]} if isinstance(value.get("run_id"), str) else set()
        return own.union(*[_run_ids(v) for v in value.values()])
    return set().union(*[_run_ids(v) for v in value]) if isinstance(value, list) else set()


def dependencies(storage, exp, ctx, resolve) -> list[dict]:
    """The other runs a saved figure or kinetics fit of this run needs. They are not inside this package."""
    own, out = {exp.id, ctx["run_id"] if ctx else exp.id}, []
    items = [("figure", r["id"], (r["payload"]["spec"] or {}).get("title"),
              {s["run"] for s in r["payload"]["spec"].get("series") or []}) for r in storage.list_figure_specs(exp.id)]
    items += [("kinetics_fit", r["id"], None, _run_ids(r["payload"])) for r in storage.list_kinetics_fits(exp.id)]
    for kind, number, title, keys in items:
        for key in sorted(keys):
            other, other_ctx = resolve(key)
            run_id = other_ctx["run_id"] if other_ctx else other.id if other else key
            if run_id in own or (other is not None and other.id in own):
                continue
            out.append({"used_by": kind, "id": number, "title": title, "run_id": run_id,
                        "run_name": other_ctx["name"] if other_ctx else other.title if other else None,
                        "present_at_export": other is not None})
    return out


# ------------------------------------------------------------------------------------------------ at home: the workspace

def prepare(storage) -> None:
    """Start home numbering above anything a lab has used."""
    with storage.db as db:
        for table in (*KEPT_NUMBERS, "source_config_revisions"):
            if db.execute("UPDATE sqlite_sequence SET seq=MAX(seq, ?) WHERE name=?", (HOME_NUMBERS, table)).rowcount == 0:
                db.execute("INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)", (table, HOME_NUMBERS))


def _read(path: pathlib.Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _sha(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _content(root: pathlib.Path, files: list[dict]) -> str:
    """One number for the run's record and originals: the same run exported twice gives the same one."""
    h = hashlib.sha256((root / RECORD).read_bytes())
    for f in sorted(files, key=lambda f: f["path"]):
        h.update(f"{f['path']}\0{f['sha256']}\n".encode())
    return h.hexdigest()


def _added(storage, pid: str) -> dict | None:
    r = storage.db.execute("SELECT value FROM app_meta WHERE key=?", (f"home_package:{pid}",)).fetchone()
    return json.loads(r["value"]) if r else None


def _result(status: str, message: str, rec: dict | None = None, **more) -> dict:
    return {"status": status, "message": message, "run_id": (rec or {}).get("run_id") or (rec or {}).get("experiment_id"), **more}


_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def _usable(rec, manifest: dict) -> bool:
    """The stored record is one this version knows, and every row in it belongs to the one run the package is about."""
    if not isinstance(rec, dict) or rec.get("format") != RECORD_FORMAT or not isinstance(rec.get("tables"), dict):
        return False
    eid, rid, tables = rec.get("experiment_id"), rec.get("run_id"), rec["tables"]
    if not (_ID.match(str(eid)) and (rid is None or _ID.match(str(rid))) and eid == manifest.get("experiment_id") and set(tables) <= TABLES):
        return False
    if [r.get("id") for r in tables.get("experiments") or []] != [eid]:
        return False
    return (all(r.get("experiment_id") == eid for t in EXPERIMENT_TABLES for r in tables.get(t) or [])
            and all(r.get("run_id") == rid for t in ("run_contexts", "run_events") for r in tables.get(t) or [])
            and all(r.get("id") == rid for r in tables.get("protocol_runs") or []))


def _conflicts(storage, rec: dict) -> list[str]:
    db, tables, out = storage.db, rec["tables"], []

    def taken(table, column, value):
        return db.execute(f"SELECT * FROM [{table}] WHERE [{column}]=?", (value,)).fetchone()

    if rec["run_id"] and (taken("run_contexts", "run_id", rec["run_id"]) or taken("protocol_runs", "id", rec["run_id"])):
        out.append(f"run {rec['run_id']}")
    if taken("experiments", "id", rec["experiment_id"]) or storage._exp_dir(rec["experiment_id"]).exists():
        out.append(f"experiment {rec['experiment_id']}")
    if out:                                                 # the run itself is here: its records are too, no need to list them
        return out
    for r in tables.get("source_config_revisions") or []:
        mine = taken("source_config_revisions", "revision", r["revision"])
        if mine is not None and mine["content_hash"] != r["content_hash"]:
            out.append(f"source revision {r['revision']}")
    for table in KEPT_NUMBERS:
        out += [f"{table.replace('_', ' ')} #{r['id']}" for r in tables.get(table) or [] if taken(table, "id", r["id"])]
    return out


def _insert(db: sqlite3.Connection, table: str, row: dict) -> None:
    have = [c[1] for c in db.execute(f"PRAGMA table_info([{table}])")]
    cols = [c for c in have if c in row and not (c == "id" and table in ("events", "run_events"))]
    db.execute(f"INSERT INTO [{table}] ({','.join(f'[{c}]' for c in cols)}) VALUES ({','.join('?' * len(cols))})", [row[c] for c in cols])


def _join_registries(storage, rec: dict) -> list[str]:
    """Capillaries and studies the run names. An entry the workspace already has is kept as it is; a different one is reported."""
    notes = []
    for name, what in REGISTRIES.items():
        path = storage.base / f"{name}.json"
        have = (_read(path) or {}).get(name) or []
        mine, new = {i.get("id"): i for i in have}, []
        for item in rec.get(name) or []:
            if item.get("id") not in mine:
                new.append(item)
            elif mine[item["id"]] != item:
                notes.append(f"The {what} {item['id']} is described differently in this workspace; the workspace's own entry was kept.")
        if new:
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps({name: have + new}, indent=1, ensure_ascii=False), encoding="utf-8")
            tmp.replace(path)
    return notes


def add(storage, pid: str, root: pathlib.Path) -> dict:
    """Add a verified, unpacked package's run to the workspace: all of it, or nothing."""
    rec, manifest = _read(root / RECORD), _read(root / "MH100_EXPERIMENT_MANIFEST.json") or {}
    if not _usable(rec, manifest):
        return _result("not_portable", "This package was exported before runs could be added to a home workspace. It can be read here; "
                                       "to analyse the run, export it again at the lab.")
    files = manifest.get("files") or []
    changed = [f["path"] for f in files if not (root / "evidence" / f["path"]).is_file() or _sha(root / "evidence" / f["path"]) != f["sha256"]]
    if changed:
        return _result("damaged", f"The opened copy of this package no longer matches its manifest ({changed[0]}). Nothing was added.", rec)
    content = _content(root, files)
    same = [k["value"] for k in storage.db.execute("SELECT value FROM app_meta WHERE key LIKE 'home_package:%'")
            if json.loads(k["value"])["content_sha256"] == content]
    if same:
        return _result("already", "This run is already in your home workspace with the same content. Nothing was changed.", rec)
    conflicts = _conflicts(storage, rec)
    if conflicts:
        return _result("conflict", f"Not added: your home workspace already has a different record for {', '.join(conflicts[:4])}"
                       + (f" and {len(conflicts) - 4} more" if len(conflicts) > 4 else "")
                       + ". The existing record was not changed. This package can still be read here.", rec, conflicts=conflicts)
    tables, eid = rec["tables"], rec["experiment_id"]
    target = storage._exp_dir(eid)
    target.parent.mkdir(parents=True, exist_ok=True)
    incoming = pathlib.Path(tempfile.mkdtemp(dir=storage.base, prefix=".adding-"))
    placed: list[pathlib.Path] = []
    try:
        (incoming / "run").mkdir()
        for f in files:
            copy = incoming / "run" / f["path"]
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / "evidence" / f["path"], copy)
        with storage.db as db:
            for r in tables.get("source_config_revisions") or []:
                if db.execute("SELECT 1 FROM source_config_revisions WHERE revision=?", (r["revision"],)).fetchone():
                    continue                                        # the same revision came with an earlier run
                _insert(db, "source_config_revisions", r)
                names = [n for n in SOURCE_FILES if (root / "run" / "source" / n).is_file()]
                folder = storage._source_dir(r["revision"])
                if names and not folder.exists():
                    folder.mkdir(parents=True)
                    placed.append(folder)
                    for n in names:
                        shutil.copy2(root / "run" / "source" / n, folder / n)
            for table in ("experiments", "protocol_runs", "run_contexts", "run_events", *EXPERIMENT_TABLES):
                for r in tables.get(table) or []:
                    _insert(db, table, r)
            db.execute("INSERT INTO app_meta (key, value) VALUES (?, ?)", (f"home_package:{pid}", json.dumps(
                {"added_utc": datetime.now(timezone.utc).isoformat(), "run_id": rec["run_id"], "experiment_id": eid, "content_sha256": content})))
            (incoming / "run").rename(target)
            placed.append(target)
    except sqlite3.IntegrityError as e:
        for p in placed:
            shutil.rmtree(p, ignore_errors=True)
        return _result("conflict", f"Not added: a record in this package clashes with one in your home workspace ({e}). "
                                   "The existing record was not changed.", rec, conflicts=[str(e)])
    except Exception:
        for p in placed:
            shutil.rmtree(p, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(incoming, ignore_errors=True)
    return _result("added", "Added to your home workspace. The run opens in every analysis page, and what you save is kept beside it.",
                   rec, notes=_join_registries(storage, rec))


def state(storage, pid: str, run_manifest: dict, resolve) -> dict:
    """Whether a package's run is in the workspace, and which runs its figures still need."""
    added = _added(storage, pid)
    if added is None:                                                   # another export of the same run may have been the one added
        eid = run_manifest.get("experiment_id")
        other = [json.loads(r["value"]) for r in storage.db.execute("SELECT value FROM app_meta WHERE key LIKE 'home_package:%'")]
        other_export = next((o for o in other if o["experiment_id"] == eid), None)
    deps = [d | {"in_workspace": resolve(d["run_id"])[0] is not None} for d in run_manifest.get("dependencies") or []]
    return {"added": added is not None, "added_utc": (added or {}).get("added_utc"),
            "run_id": ((added or {}).get("run_id") or (added or {}).get("experiment_id")),
            "other_export_added": added is None and other_export is not None, "dependencies": deps}


def check(storage, pid: str, root: pathlib.Path, eligibility) -> dict | None:
    """Compare the run in the workspace with the package it came from: the originals byte for byte, and the eligibility verdicts."""
    added = _added(storage, pid)
    if added is None:
        return None
    files = (_read(root / "MH100_EXPERIMENT_MANIFEST.json") or {}).get("files") or []
    folder, changed, extended = storage._exp_dir(added["experiment_id"]), [], []
    for f in files:
        p = folder / f["path"]
        if p.is_file() and _sha(p) == f["sha256"]:
            continue
        before, now = _read(root / "evidence" / f["path"]), _read(p)
        if f["path"] in REVIEW_FILES and isinstance(before, list) and isinstance(now, list) and now[:len(before)] == before:
            extended.append(f["path"])
        else:
            changed.append(f["path"])
    exported = {i["analysis"]: i for i in (_read(root / "run" / "analysis_eligibility.json") or {}).get("analyses") or []}
    here = {i["analysis"]: i for i in eligibility(added["run_id"] or added["experiment_id"])["analyses"]}
    differs = [{"analysis": k, "exported": v["status"], "here": (here.get(k) or {}).get("status")} for k, v in exported.items()
               if (here.get(k) or {}).get("status") != v["status"] or (here.get(k) or {}).get("codes") != v["codes"]]
    return {"originals": len(files), "changed": changed, "reviewed_here": extended, "eligibility_differs": differs}
