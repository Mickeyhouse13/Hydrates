#!/usr/bin/env python3
"""Offline, hash-verified MH-100 experiment archive and fail-closed restore.

This deliberately operates on a STOPPED monitoring service, never on live
instrument acquisition. Database + scientific evidence must be a consistent
snapshot; the CLI detects changes in input files while archiving but cannot
guarantee an active writer has not modified them between inspections.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import pathlib
import shutil
import sqlite3
import sys
import tarfile
import tempfile
from datetime import datetime, timezone

MAX_MEMBER_BYTES = 4 * 1024**3  # intentional limit: prevent unbounded expansion of a bad archive
MAX_ARCHIVE_FILES = 100_000
MANIFEST = "MH100_BACKUP_MANIFEST.json"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check_db(db_path: pathlib.Path) -> None:
    if not db_path.is_file():
        raise ValueError("Missing experiments.db; is this an MH-100 data directory?")
    connection = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True)
    try:
        result = connection.execute("PRAGMA integrity_check").fetchone()
        if result is None or result[0] != "ok":
            raise ValueError("SQLite integrity_check failed: " + str(result))
        for name in ("experiments", "events", "protocol_runs"):
            row = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,)
            ).fetchone()
            if row is None:
                raise ValueError("Required SQLite table missing: " + name)
    finally:
        connection.close()


def source_files(directory: pathlib.Path) -> list[tuple[str, pathlib.Path]]:
    if not directory.is_dir():
        raise ValueError("Source data directory does not exist")
    items = []
    for f in sorted(directory.rglob("*")):
        if f.is_symlink():
            raise ValueError("Symlinks are not allowed in scientific data backups: " + str(f))
        if f.is_file():
            rel = f.relative_to(directory).as_posix()
            if not rel or rel.startswith("/") or ".." in pathlib.PurePosixPath(rel).parts:
                raise ValueError("Invalid data path: " + rel)
            if f.stat().st_size > MAX_MEMBER_BYTES:
                raise ValueError("Data file exceeds per-file archive size limit: " + rel)
            items.append((rel, f))
        elif not f.is_dir():
            raise ValueError("Unsupported file type in data directory: " + str(f))
    if len(items) > MAX_ARCHIVE_FILES:
        raise ValueError("Too many data files")
    return items


def backup(data_dir: pathlib.Path, output: pathlib.Path) -> dict:
    """Requires the FastAPI server and all recorders to be shut down."""
    data_dir = data_dir.resolve()
    output = output.resolve()
    if output.exists():
        raise FileExistsError("Refusing to overwrite an existing archive")
    if data_dir == output.parent or data_dir in output.parents:
        raise ValueError("Store the archive OUTSIDE the live data directory")
    check_db(data_dir / "experiments.db")
    files = source_files(data_dir)
    if not files:
        raise ValueError("No files to back up")
    manifest = {"format_version": 1, "system": "MH-100", "mode": "offline",
                "created_utc": datetime.now(timezone.utc).isoformat(),
                "files": {}}
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp_archive = output.with_name(output.name + ".incomplete")
    try:
        with tarfile.open(tmp_archive, mode="w:gz") as tar:
            for relative, source in files:
                content = source.read_bytes()
                manifest["files"][relative] = {"sha256": digest(content), "bytes": len(content)}
                info = tarfile.TarInfo(name="data/" + relative)
                info.size = len(content)
                info.mode = 0o600
                tar.addfile(info, io.BytesIO(content))
            metadata = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
            info = tarfile.TarInfo(MANIFEST)
            info.size = len(metadata)
            tar.addfile(info, io.BytesIO(metadata))
        # Fail if any input changed during archiving; require stopped server.
        for relative, source in files:
            if digest(source.read_bytes()) != manifest["files"][relative]["sha256"]:
                raise RuntimeError("Data changed during backup: " + relative)
        check_archive(tmp_archive)
        tmp_archive.rename(output)
        return manifest
    finally:
        if tmp_archive.exists():
            tmp_archive.unlink()


def check_archive(archive: pathlib.Path) -> tuple[dict, dict[str, bytes]]:
    """Read-only validation with no extraction; disallow links, traversal and duplicate members."""
    members = {}
    with tarfile.open(archive, mode="r:gz") as tar:
        infos = tar.getmembers()
        if len(infos) > MAX_ARCHIVE_FILES + 1:
            raise ValueError("Too many archive members")
        for info in infos:
            name = info.name
            parts = pathlib.PurePosixPath(name).parts
            if not info.isfile() or name.startswith("/") or any(p in ("", ".", "..") for p in parts):
                raise ValueError("Unsafe archive member: " + name)
            if name in members or info.size > MAX_MEMBER_BYTES:
                raise ValueError("Duplicate or oversized archive member: " + name)
            content = tar.extractfile(info).read()
            if len(content) != info.size:
                raise ValueError("Truncated archive member: " + name)
            members[name] = content
    if MANIFEST not in members:
        raise ValueError("Missing backup manifest")
    meta = json.loads(members.pop(MANIFEST))
    if meta.get("system") != "MH-100" or meta.get("format_version") != 1:
        raise ValueError("Not a supported MH-100 backup")
    if not isinstance(meta.get("files"), dict):
        raise ValueError("Invalid backup index")
    expected = {"data/" + k for k in meta["files"]}
    if set(members) != expected:
        raise ValueError("Archive file set differs from signed index")
    for relative, expected_meta in meta["files"].items():
        name = "data/" + relative
        if relative.startswith("/") or ".." in pathlib.PurePosixPath(relative).parts:
            raise ValueError("Unsafe indexed relative file")
        data = members[name]
        if len(data) != expected_meta["bytes"] or digest(data) != expected_meta["sha256"]:
            raise ValueError("Archive checksum mismatch: " + relative)
    if "data/experiments.db" not in members:
        raise ValueError("SQLite database not backed up")
    return meta, members


def restore(archive: pathlib.Path, destination: pathlib.Path) -> dict:
    if destination.exists():
        raise FileExistsError("Restore target already exists; choose a NEW empty path")
    meta, members = check_archive(archive)
    destination.parent.mkdir(parents=True, exist_ok=True)
    scratch = pathlib.Path(tempfile.mkdtemp(prefix=".mh100-restore-", dir=destination.parent))
    try:
        for name, content in members.items():
            rel = pathlib.PurePosixPath(name).relative_to("data")
            target = scratch.joinpath(*rel.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        check_db(scratch / "experiments.db")
        scratch.rename(destination)
    finally:
        if scratch.exists():
            shutil.rmtree(scratch)
    return meta


def main() -> int:
    p = argparse.ArgumentParser(description="MH-100 OFFLINE scientific data backup, verification and restore")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--backup", type=pathlib.Path, help="Existing data directory (service STOPPED)")
    group.add_argument("--verify", type=pathlib.Path, help="Existing backup .tar.gz")
    group.add_argument("--restore", type=pathlib.Path, help="Existing backup .tar.gz")
    p.add_argument("--output", type=pathlib.Path, help="New backup archive path")
    p.add_argument("--destination", type=pathlib.Path, help="New restore directory")
    args = p.parse_args()
    try:
        if args.backup:
            if not args.output:
                p.error("--backup requires --output")
            result = backup(args.backup, args.output)
        elif args.restore:
            if not args.destination:
                p.error("--restore requires --destination")
            result = restore(args.restore, args.destination)
        else:
            result, _ = check_archive(args.verify)
        print(f"Verified MH-100 offline archive: {len(result['files'])} files")
    except (OSError, ValueError, RuntimeError, tarfile.TarError, sqlite3.DatabaseError) as e:
        print(f"BLOCKED: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
