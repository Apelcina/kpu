#!/usr/bin/env python3
"""Run the benchmark programs and add the result to a report.

  kpu_report.py

This runs every program in bench/, checks its output, and stores the statistics in
reports/general-performance/runs/<today>/. If there is an earlier run, it also writes
the comparison with the latest one to
reports/general-performance/<earlier>_vs_<today>/: compare.xlsx, and summary.md with
the main results. Nothing is stored if a program fails.
"""

from __future__ import annotations

import argparse
import datetime
import re
import shutil
import sys
import tempfile
from pathlib import Path

import kpuisa
from kpu_as import AsmError
from kpu_compare import DASH, Comparison, compare, distinct
from kpuprog import run_program
from kpustats import ROOT, StatsError, load_run, load_spec

DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def summary(c: Comparison) -> str:
    """The headline numbers as Markdown, readable without a spreadsheet."""
    lines = [f"# {c.names[0]} compared with {c.names[1]}", "",
             "| | Run A | Run B |", "|---|---|---|", f"| Date | {c.names[0]} | {c.names[1]} |"]
    for label, key in (("Commit", "commit"), ("Model", "model"), ("ISA", "isa")):
        lines.append(f"| {label} | {distinct(c.runs[0], key)} | {distinct(c.runs[1], key)} |")
    for stat in (s for s in c.shown if s.headline):
        lines += ["", f"## {stat.name}", "", "| Test | Run A | Run B | Change |", "|---|---:|---:|---:|"]
        for test in c.tests:
            a, b = (stat.value(run[test].counters) if test in run else None for run in c.runs)
            change = DASH if a is None or b is None or a == 0 else f"{100 * (b / a - 1):+.1f}%"
            lines.append(f"| {test} | " + " | ".join(DASH if v is None else f"{v:,}" for v in (a, b)) + f" | {change} |")
    return "\n".join(lines + ["", "Every statistic is in [compare.xlsx](compare.xlsx).", ""])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", default="general-performance", help="report to add to (default: %(default)s)")
    ap.add_argument("--sim", default=str(ROOT / "build" / "sim" / "kpu-run"))
    ap.add_argument("--model", default="functional")
    ap.add_argument("--bench", type=Path, default=ROOT / "bench", help="folder of programs to run")
    ap.add_argument("--reports", type=Path, default=ROOT / "reports")
    ap.add_argument("--date", default=datetime.date.today().isoformat(), help="name of the run (default: today)")
    ap.add_argument("--replace", action="store_true", help="replace a run that already exists for this date")
    args = ap.parse_args()
    try:
        datetime.date.fromisoformat(args.date)
    except ValueError:
        ap.error("--date must look like 2027-01-31")

    report = args.reports / args.name
    run_dir = report / "runs" / args.date
    if run_dir.exists() and not args.replace:
        print(f"kpu_report: {run_dir} exists; use --replace to measure again", file=sys.stderr)
        return 1
    programs = sorted(args.bench.glob("*.s"))
    if not programs:
        print(f"kpu_report: no programs in {args.bench}", file=sys.stderr)
        return 1
    try:
        with tempfile.TemporaryDirectory() as tmp:
            fresh = Path(tmp) / "run"
            for p in programs:
                problems = run_program(args.sim, p, Path(tmp), [f"--model={args.model}", f"--stats={fresh}"])
                if problems:
                    raise StatsError(f"{p.name}: " + "; ".join(problems))
            run = load_run(fresh, load_spec())  # refuse inconsistent numbers before storing them
            if run_dir.exists():
                shutil.rmtree(run_dir)
            shutil.copytree(fresh, run_dir)
        print(f"{run_dir}: {len(programs)} tests")
        if any(word in distinct(run, "commit") for word in ("-dirty", "unknown")):
            print("warning: built from code that is not committed, so this run cannot be repeated exactly",
                  file=sys.stderr)
        earlier = [d for d in sorted((report / "runs").iterdir()) if DATE_RE.fullmatch(d.name) and d.name < args.date]
        if not earlier:
            print("first run of this report, so there is nothing to compare with yet")
            return 0
        folder = report / f"{earlier[-1].name}_vs_{args.date}"
        c = compare(earlier[-1], run_dir, folder / "compare.xlsx")
        (folder / "summary.md").write_text(summary(c), encoding="utf-8", newline="\n")
        print(f"{folder}: compare.xlsx, summary.md")
    except (StatsError, AsmError, kpuisa.SpecError, OSError) as e:
        print(f"kpu_report: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
