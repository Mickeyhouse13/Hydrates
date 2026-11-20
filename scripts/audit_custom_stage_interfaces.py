#!/usr/bin/env python3
"""Print the fail-closed custom-stage interface readiness report."""
from __future__ import annotations

import argparse
import json
import pathlib

from mh100.cad.custom_stage_interfaces import load_registry, readiness_report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--registry", type=pathlib.Path)
    parser.add_argument("--output", type=pathlib.Path)
    args = parser.parse_args()

    data = load_registry(args.registry) if args.registry else load_registry()
    report = readiness_report(data)
    rendered = json.dumps(report, indent=2) + "\n"
    print(rendered, end="")
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
