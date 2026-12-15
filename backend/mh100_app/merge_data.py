"""Merge MH-100 data folders into one, without changing any of them.

    python -m mh100_app.merge_data --into DEST --source LABEL=FOLDER [--source LABEL=FOLDER ...]

Each source is opened read-only and copied into DEST in the order given. DEST may be new or already hold
data. Nothing is ever overwritten:

* A run or experiment whose id is already in DEST with the same record is not copied twice (a duplicate).
  One with the same id and a different record is a conflict: the incoming one gets a new id, and every link
  to it (rows, JSON fields, its folder) follows. Both records stay.
* Numbered rows (events, notes, observations, analyses, ...) get new numbers; links between them follow.
* A source revision with the same content as one in DEST is shared; a different one gets a new number, and
  the copied runs, notes and telemetry files that name it follow.
* A file that would land on a different file of the same name is kept beside it as `<name>.from-<label>`.

Every decision is written to DEST/MERGE_REPORT.json and returned.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import secrets
import shutil
import sqlite3
import sys
from datetime import datetime, timezone

from .storage import Storage

# Rows numbered by the database. Their links: column -> table whose numbers it holds.
NUMBERED = {
    "events": {}, "run_events": {}, "run_annotations": {}, "evidence_observations": {},
    "reactor_locations": {"supersedes": "reactor_locations"}, "kinetics_fits": {}, "residence_estimates": {},
    "figure_specs": {}, "front_analyses": {}, "run_plan_tracking": {},
}
REVISION_COLUMNS = ("source_revision",)
ID_KEYS = {"experiment_id": "experiment", "run_id": "run"}
REVISION_KEYS = ("source_revision", "bound_revision", "config_revision", "revision")
BASE_FILES = ("capillaries.json", "gauges.json", "labspec_watch.json", "labspec_watch_seen.json", "te_log_checkpoint.json")


def _sha(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _columns(db: sqlite3.Connection, table: str) -> list[str]:
    return [c[1] for c in db.execute(f"PRAGMA table_info([{table}])")]


def _tables(db: sqlite3.Connection) -> set[str]:
    return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


class _Maps:
    def __init__(self):
        self.experiment: dict[str, str] = {}
        self.run: dict[str, str] = {}
        self.revision: dict[int, int] = {}
        self.numbered: dict[str, dict[int, int]] = {t: {} for t in NUMBERED}

    def remap_json(self, text):
        """Follow renamed ids inside a JSON column; anything that is not JSON is left as it is."""
        if not isinstance(text, str) or not (self.experiment or self.run or self.revision):
            return text
        try:
            value = json.loads(text)
        except ValueError:
            return text
        changed = self._walk(value)
        return json.dumps(value) if changed else text

    def _walk(self, value) -> bool:
        changed = False
        if isinstance(value, dict):
            for key, item in value.items():
                kind = ID_KEYS.get(key)
                table = getattr(self, kind) if kind else None
                if table is not None and isinstance(item, str) and item in table:
                    value[key] = table[item]
                    changed = True
                elif key in REVISION_KEYS and isinstance(item, int) and not isinstance(item, bool) and item in self.revision \
                        and self.revision[item] != item:
                    value[key] = self.revision[item]
                    changed = True
                else:
                    changed |= self._walk(item)
        elif isinstance(value, list):
            for item in value:
                changed |= self._walk(item)
        return changed


def _new_id(taken) -> str:
    while True:
        candidate = secrets.token_hex(4)
        if not taken(candidate):
            return candidate


def _copy_tree(src: pathlib.Path, dest: pathlib.Path, label: str, report: dict, where: str,
               rewrite_revisions: dict[int, int]) -> int:
    """Copy every file; a different file already at the same path is kept beside it, never replaced."""
    copied = 0
    for path in sorted(p for p in src.rglob("*") if p.is_file()):
        rel = path.relative_to(src)
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        rewrite = rewrite_revisions and path.name == "telemetry_samples.jsonl"
        if target.exists():
            if not rewrite and _sha(target) == _sha(path):
                continue
            kept = target.with_name(f"{target.stem}.from-{label}{target.suffix}")
            report["file_conflicts"].append({"source": label, "path": f"{where}/{rel.as_posix()}",
                                             "kept_as": f"{where}/{kept.relative_to(dest).as_posix()}"})
            target = kept
        if rewrite:
            _copy_samples(path, target, rewrite_revisions)
            report["rewritten_files"].append({"source": label, "path": f"{where}/{rel.as_posix()}",
                                              "change": f"config_revision renumbered {rewrite_revisions}"})
        else:
            shutil.copy2(path, target)
        copied += 1
    return copied


def _copy_samples(src: pathlib.Path, dest: pathlib.Path, revisions: dict[int, int]) -> None:
    with open(src, encoding="utf-8") as fin, open(dest, "w", encoding="utf-8", newline="") as fout:
        for line in fin:
            if line.strip():
                row = json.loads(line)
                if row.get("config_revision") in revisions:
                    row["config_revision"] = revisions[row["config_revision"]]
                line = json.dumps(row) + "\n"
            fout.write(line)


def merge(dest: str | pathlib.Path, sources: list[tuple[str, str | pathlib.Path]]) -> dict:
    dest = pathlib.Path(dest)
    for label, folder in sources:
        if pathlib.Path(folder).resolve() == dest.resolve():
            raise ValueError(f"Source {label} is the destination folder")
    store = Storage(dest)  # creates the current schema
    out = store.db
    report = {"merged_utc": datetime.now(timezone.utc).isoformat(), "destination": str(dest.resolve()),
              "sources": [], "id_conflicts": [], "duplicates": [], "revision_changes": [], "file_conflicts": [],
              "rewritten_files": [], "other_conflicts": []}
    for label, folder in sources:
        report["sources"].append(_merge_one(store, out, label, pathlib.Path(folder), report))
    (dest / "MERGE_REPORT.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    store.db.close()
    return report


def _merge_one(store: Storage, out: sqlite3.Connection, label: str, folder: pathlib.Path, report: dict) -> dict:
    db_path = folder / "experiments.db"
    summary = {"label": label, "folder": str(folder.resolve()), "rows": {}, "files": 0}
    if not db_path.is_file():
        summary["note"] = "no experiments.db"
        return summary
    src = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    have = _tables(src)
    maps = _Maps()

    def rows(table):
        return list(src.execute(f"SELECT * FROM [{table}]")) if table in have else []

    def insert(table, values: dict, *, keep_number=False):
        cols = [c for c in _columns(out, table) if c in values and (keep_number or c != "id")]
        cur = out.execute(f"INSERT INTO [{table}] ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                          [values[c] for c in cols])
        return cur.lastrowid

    def count(table, n=1):
        summary["rows"][table] = summary["rows"].get(table, 0) + n

    with out:
        # Source revisions: same content is shared, different content is renumbered.
        for r in rows("source_config_revisions"):
            same = out.execute("SELECT revision FROM source_config_revisions WHERE content_hash=? AND mode=? "
                               "ORDER BY revision=? DESC, revision LIMIT 1",
                               (r["content_hash"], r["mode"], r["revision"])).fetchone()
            if same:
                maps.revision[r["revision"]] = same[0]
                continue
            values = dict(r)
            taken = out.execute("SELECT 1 FROM source_config_revisions WHERE revision=?", (r["revision"],)).fetchone()
            if values.get("idempotency_key") and out.execute("SELECT 1 FROM source_config_revisions WHERE idempotency_key=?",
                                                             (values["idempotency_key"],)).fetchone():
                values["idempotency_key"] = f"{values['idempotency_key']}#from-{label}"
            if taken:
                del values["revision"]
                new = insert("source_config_revisions", values)
            else:
                new = insert("source_config_revisions", values, keep_number=True)
                out.execute("UPDATE sqlite_sequence SET seq=MAX(seq, ?) WHERE name='source_config_revisions'", (new,))
            maps.revision[r["revision"]] = new
            if new != r["revision"]:
                report["revision_changes"].append({"source": label, "revision": r["revision"], "now": new})
            sdir = folder / "source_configs" / f"rev_{r['revision']:06d}"
            if sdir.is_dir():
                summary["files"] += _copy_tree(sdir, store._source_dir(new), label, report, f"source_configs/rev_{new:06d}", {})
            count("source_config_revisions")
        if not out.execute("SELECT 1 FROM source_config_active").fetchone():
            act = rows("source_config_active")
            if act and act[0]["revision"] in maps.revision:
                out.execute("INSERT INTO source_config_active (id, revision, activated_utc) VALUES (1, ?, ?)",
                            (maps.revision[act[0]["revision"]], act[0]["activated_utc"]))

        # Experiments and runs keep their ids unless the id is already taken by a different record.
        def identity(table, key, kind):
            for r in rows(table):
                old = r[key]
                theirs = out.execute(f"SELECT * FROM [{table}] WHERE [{key}]=?", (old,)).fetchone()
                if theirs is None:
                    continue
                mine = {c: r[c] for c in r.keys() if c in _columns(out, table)}
                theirs = dict(zip(_columns(out, table), theirs))
                if all(theirs.get(c) == v for c, v in mine.items()):
                    getattr(maps, kind).setdefault(old, old)
                    report["duplicates"].append({"source": label, "table": table, "id": old})
                else:
                    new = _new_id(lambda c: out.execute(f"SELECT 1 FROM [{table}] WHERE [{key}]=?", (c,)).fetchone()
                                  or (store.base / "experiments" / c).exists())
                    getattr(maps, kind)[old] = new
                    report["id_conflicts"].append({"source": label, "kind": kind, "id": old, "new_id": new,
                                                   "reason": "a different record already has this id"})
        identity("experiments", "id", "experiment")
        identity("run_contexts", "run_id", "run")
        for r in rows("protocol_runs"):  # a protocol run shares its run's id
            if r["id"] not in maps.run and out.execute("SELECT 1 FROM protocol_runs WHERE id=?", (r["id"],)).fetchone():
                dup = out.execute("SELECT * FROM protocol_runs WHERE id=?", (r["id"],)).fetchone()
                if tuple(dup) == tuple(r[c] for c in _columns(out, "protocol_runs")):
                    maps.run[r["id"]] = r["id"]
                else:
                    maps.run[r["id"]] = _new_id(lambda c: out.execute("SELECT 1 FROM protocol_runs WHERE id=? UNION "
                                                                       "SELECT 1 FROM run_contexts WHERE run_id=?", (c, c)).fetchone())
                    report["id_conflicts"].append({"source": label, "kind": "run", "id": r["id"], "new_id": maps.run[r["id"]],
                                                   "reason": "a different protocol run already has this id"})
        duplicate_exp = {o for o, n in maps.experiment.items() if o == n}
        duplicate_run = {o for o, n in maps.run.items() if o == n}
        maps.experiment = {o: n for o, n in maps.experiment.items() if o != n}
        maps.run = {o: n for o, n in maps.run.items() if o != n}

        def follow(values: dict) -> dict:
            values = dict(values)
            for col, value in values.items():
                if col in ("experiment_id",) and value in maps.experiment:
                    values[col] = maps.experiment[value]
                elif col == "run_id" and value in maps.run:
                    values[col] = maps.run[value]
                elif col in REVISION_COLUMNS and value in maps.revision:
                    values[col] = maps.revision[value]
                elif col.endswith("_json") or col in ("conditions", "data_sources", "sample", "calibration",
                                                      "selection", "detail"):
                    values[col] = maps.remap_json(value)
            return values

        for r in rows("experiments"):
            if r["id"] in duplicate_exp:
                continue
            values = follow(dict(r))
            values["id"] = maps.experiment.get(r["id"], r["id"])
            insert("experiments", values, keep_number=True)
            count("experiments")
        for table, key in (("protocol_runs", "id"), ("run_contexts", "run_id")):
            for r in rows(table):
                if r[key] in duplicate_run:
                    continue
                values = follow(dict(r))
                values[key] = maps.run.get(r[key], r[key])
                if table == "run_contexts" and values.get("idempotency_key") and out.execute(
                        "SELECT 1 FROM run_contexts WHERE idempotency_key=?", (values["idempotency_key"],)).fetchone():
                    values["idempotency_key"] = f"{values['idempotency_key']}#from-{label}"
                    report["other_conflicts"].append({"source": label, "table": table, "id": values[key],
                                                      "issue": "request key already used; suffixed"})
                insert(table, values, keep_number=True)
                count(table)

        # Numbered rows: new numbers, links followed; an identical row already there is not copied twice.
        for table, links in NUMBERED.items():
            dest_cols = _columns(out, table)
            matched: set[int] = set()  # rows of DEST already paired with a row of this source
            for r in sorted(rows(table), key=lambda r: r["id"]):
                values = follow(dict(r))
                for col, target in links.items():
                    if values.get(col) is not None:
                        values[col] = maps.numbered[target].get(values[col], values[col])
                cols = [c for c in dest_cols if c != "id" and c in values]
                # Only a run or experiment that is in both folders can already have this row.
                if values.get("experiment_id") in duplicate_exp or values.get("run_id") in duplicate_run:
                    same = [i for (i,) in out.execute(f"SELECT id FROM [{table}] WHERE " + " AND ".join(f"[{c}] IS ?" for c in cols),
                                                      [values[c] for c in cols]) if i not in matched]
                    if same:
                        matched.add(same[0])
                        maps.numbered[table][r["id"]] = same[0]
                        continue
                if values.get("request_id") and out.execute(f"SELECT 1 FROM [{table}] WHERE experiment_id=? AND request_id=?",
                                                            (values.get("experiment_id"), values["request_id"])).fetchone():
                    values["request_id"] = f"{values['request_id']}#from-{label}"
                    report["other_conflicts"].append({"source": label, "table": table, "id": r["id"],
                                                      "issue": "request id already used with different content; suffixed"})
                if table == "run_events" and values.get("dedupe_key") and out.execute(
                        "SELECT 1 FROM run_events WHERE run_id=? AND dedupe_key=?", (values["run_id"], values["dedupe_key"])).fetchone():
                    values["dedupe_key"] = f"{values['dedupe_key']}#from-{label}"
                    report["other_conflicts"].append({"source": label, "table": table, "id": r["id"],
                                                      "issue": "event already recorded differently; kept both"})
                maps.numbered[table][r["id"]] = insert(table, values)
                count(table)

        for table, key in (("app_users", "username"), ("app_meta", "key")):
            for r in rows(table):
                theirs = out.execute(f"SELECT * FROM [{table}] WHERE [{key}]=?", (r[key],)).fetchone()
                values = dict(r)
                if theirs is not None:
                    if tuple(theirs) == tuple(r[c] for c in _columns(out, table)):
                        continue
                    values[key] = f"{r[key]}.from-{label}"
                    if table == "app_users":
                        values["disabled"] = 1
                    report["other_conflicts"].append({"source": label, "table": table, "id": r[key], "kept_as": values[key]})
                insert(table, values, keep_number=True)
                count(table)

    # Files: each experiment folder under its (possibly new) id; telemetry follows renumbered revisions.
    revisions_moved = {o: n for o, n in maps.revision.items() if o != n}
    exp_root = folder / "experiments"
    if exp_root.is_dir():
        for d in sorted(p for p in exp_root.iterdir() if p.is_dir()):
            eid = maps.experiment.get(d.name, d.name)
            summary["files"] += _copy_tree(d, store._exp_dir(eid), label, report, f"experiments/{eid}", revisions_moved)
    for name in BASE_FILES:
        path = folder / name
        if path.is_file():
            summary["files"] += _copy_tree_file(path, store.base / name, label, report)
    known = {"experiments.db", "experiments", "source_configs", "MERGE_REPORT.json", ".in_use.lock", *BASE_FILES}
    for path in sorted(folder.iterdir()):
        if path.name not in known and not path.name.startswith("experiments.db-"):
            target = store.base / "_merged_from" / label / path.name
            if path.is_dir():
                summary["files"] += _copy_tree(path, target, label, report, f"_merged_from/{label}/{path.name}", {})
            else:
                summary["files"] += _copy_tree_file(path, target, label, report)
            report["other_conflicts"].append({"source": label, "path": path.name,
                                              "issue": f"unknown item kept under _merged_from/{label}/"})
    summary["experiment_ids"] = {r["id"]: maps.experiment.get(r["id"], r["id"]) for r in rows("experiments")}
    summary["run_ids"] = {r["run_id"]: maps.run.get(r["run_id"], r["run_id"]) for r in rows("run_contexts")}
    src.close()
    return summary


def _copy_tree_file(path: pathlib.Path, target: pathlib.Path, label: str, report: dict) -> int:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if _sha(target) == _sha(path):
            return 0
        kept = target.with_name(f"{target.stem}.from-{label}{target.suffix}")
        report["file_conflicts"].append({"source": label, "path": path.name, "kept_as": kept.name,
                                         "note": "the destination's own file stays in use"})
        target = kept
    shutil.copy2(path, target)
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--into", required=True)
    parser.add_argument("--source", action="append", required=True, help="LABEL=FOLDER")
    args = parser.parse_args(argv)
    sources = [tuple(s.split("=", 1)) for s in args.source]
    report = merge(args.into, sources)
    json.dump({k: report[k] for k in ("sources", "id_conflicts", "duplicates", "revision_changes",
                                       "file_conflicts", "other_conflicts")}, sys.stdout, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
