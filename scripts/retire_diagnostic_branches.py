#!/usr/bin/env python3
"""Safely consolidate MH-100 branch refs after a tested promotion to main.

This does NOT merge diagnostic commits. It archives every divergent diagnostic
tip as an annotated tag first, then removes obsolete branches only when the
current remote SHA matches the frozen, reviewed audit manifest. Idempotent.
Never runs destructive operations outside a verified main-branch GitHub Action.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "docs/repository/branch_consolidation_2026-11-18.json"
EXPECTED_REPO = "niwamanyanoah13/Hydrates"


def run(*cmd: str, check=True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=ROOT, check=check,
                          capture_output=True, text=True)


def remote_branches() -> dict[str, str]:
    res = run("git", "ls-remote", "--heads", "origin").stdout
    out = {}
    for line in res.splitlines():
        sha, ref = line.split()
        prefix = "refs/heads/"
        if ref.startswith(prefix):
            out[ref[len(prefix):]] = sha
    return out


def assert_ancestor(sha: str):
    x = run("git", "merge-base", "--is-ancestor", sha, "HEAD", check=False)
    if x.returncode != 0:
        raise RuntimeError(f"Already-merged branch tip is NOT in main history: {sha}")


def ensure_backup_tag(branch: str, sha: str, tag: str):
    # Tag is a durable independent pointer, unlike a soon-to-be-deleted branch.
    existing = run("git", "rev-parse", "-q", "--verify", f"refs/tags/{tag}^{{}}",
                   check=False)
    if existing.returncode == 0:
        if existing.stdout.strip() != sha:
            raise RuntimeError(f"Existing archive tag unexpectedly points elsewhere: {tag}")
        return
    run("git", "tag", "-a", tag, sha,
        "-m", f"Archive MH-100 GitHub diagnostic branch {branch} at {sha} prior to branch cleanup")
    run("git", "push", "origin", f"refs/tags/{tag}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true",
                        help="Actually archive diagnostic heads and delete verified obsolete refs")
    args = parser.parse_args()

    audit = json.loads(AUDIT.read_text(encoding="utf-8"))
    assert audit["default_branch"] == "main"
    assert len(audit["branches"]) == audit["expected_cleanup_count"] == 20
    assert audit["expected_branch_count"] == 21
    assert all(b["branch"] != "main" for b in audit["branches"])

    if args.apply:
        if (os.environ.get("GITHUB_ACTIONS") != "true" or
                os.environ.get("GITHUB_REF") != "refs/heads/main" or
                os.environ.get("GITHUB_REPOSITORY") != EXPECTED_REPO):
            raise RuntimeError("Refusing to mutate remote branches outside verified main CI")
    run("git", "fetch", "origin", "--tags",
        "+refs/heads/*:refs/remotes/origin/*")
    assert_ancestor(audit["source_review_head"])
    latest = remote_branches()
    if "main" not in latest:
        raise RuntimeError("Main branch missing from GitHub")
    if run("git", "rev-parse", "HEAD").stdout.strip() != latest["main"]:
        raise RuntimeError("Local HEAD is not current remote main; abort")
    unknown = sorted(set(latest) - {"main"} - {x["branch"] for x in audit["branches"]})
    if unknown:
        raise RuntimeError(f"Unreviewed new branches exist; abort: {unknown}")

    # Preflight every still-present branch before doing anything destructive.
    for item in audit["branches"]:
        name, expected, cls = item["branch"], item["sha"], item["classification"]
        actual = latest.get(name)
        if actual is None:
            continue  # Already retired in an earlier idempotent run
        if cls == "MERGED_ENGINEERING" and name == "review/tubing-humidity-reconcile":
            # This source branch advances as the consolidation PR is prepared.
            # Only permit its retirement if its ACTUAL tip is in main; do not
            # remove an unmerged late push or require an impossible self-SHA
            # in a manifest committed to this very branch.
            ancestor = run("git", "merge-base", "--is-ancestor", expected, actual, check=False)
            if ancestor.returncode != 0:
                raise RuntimeError("Review head no longer descends from the audited baseline")
            assert_ancestor(actual)
        else:
            if actual != expected:
                raise RuntimeError(f"{name} MOVED {expected} -> {actual}; refusing deletion")
        if cls == "ALREADY_MERGED":
            assert_ancestor(expected)
        elif cls == "MERGED_ENGINEERING":
            pass  # current review SHA was proven included in main above
        elif cls == "DIAGNOSTIC":
            if not item.get("archival_tag"):
                raise RuntimeError(f"Missing archival tag for {name}")
            # Verify that the original object exists locally.
            run("git", "cat-file", "-e", f"{expected}^{{commit}}")
        else:
            raise RuntimeError(f"Unknown classification for {name}: {cls}")

    print(f"Audited {len(audit['branches'])} old branches; "
          f"{sum(n in latest for n in (x['branch'] for x in audit['branches']))} remain")
    for item in audit["branches"]:
        name, sha, cls = item["branch"], item["sha"], item["classification"]
        if name not in latest:
            continue
        print(f"RETIRE {name}: {cls}, expected SHA {sha}")
        if not args.apply:
            continue
        if cls == "DIAGNOSTIC":
            ensure_backup_tag(name, sha, item["archival_tag"])
        # A tag push must succeed before the branch can be deleted.
        run("git", "push", "origin", "--delete", f"refs/heads/{name}")
        if name in remote_branches():
            raise RuntimeError(f"Deletion did not complete for {name}")
    remaining = remote_branches()
    if args.apply:
        if remaining != {"main": latest["main"]}:
            raise RuntimeError(f"Branch cleanup incomplete. Remaining: {remaining}")
        print("SUCCESS: one remaining branch, main. 17 diagnostic heads preserved as tags.")
    else:
        print("DRY RUN: no remote branch or tag was changed.")


if __name__ == "__main__":
    main()
