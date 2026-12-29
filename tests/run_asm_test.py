#!/usr/bin/env python3
"""Run one program and check it against the expectations in its source.
The format is described in tools/kpuprog.py."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from kpu_as import AsmError  # noqa: E402
from kpuprog import run_program  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", required=True)
    ap.add_argument("--work-dir", type=Path, default=Path("."))
    ap.add_argument("source", type=Path)
    args = ap.parse_args()
    args.work_dir.mkdir(parents=True, exist_ok=True)
    try:
        problems = run_program(args.sim, args.source, args.work_dir, [])
    except AsmError as e:
        problems = [str(e)]
    for p in problems:
        print(f"{args.source}: {p}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
