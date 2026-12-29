#!/usr/bin/env python3
"""Turn kpu-sim statistics into a table for docs/kpu-dashboard.xlsx.

  kpu_dashboard.py --design "Base ISA" runs/a/*.json -o run_a.tsv

Each input is one test, named after its file (fib.json -> fib). The output is
tab-separated with a header row: open it, copy everything, and paste it at A5 of
the workbook's "Run A" or "Run B" sheet. Counters the simulator did not measure
are left empty, never written as zero.
"""

from __future__ import annotations

import argparse
import csv
import datetime
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from kpu_stats import StatsError, load

ROOT = Path(__file__).resolve().parent.parent

# The workbook's pasted columns, in order, and the counter behind each one. None
# means no simulator measures it yet; name the counter here when one does.
# tests/test_dashboard.py checks this list against the workbook.
COLUMNS: list[tuple[str, str | None]] = [
    ("Test", "@test"), ("Date", "@date"), ("Commit", "@commit"), ("Design", "@design"),
    ("Instructions", "instructions"),
    ("Cycles", None),
    ("Clock (MHz)", None),
    ("Cache hit time (cycles)", None),
    ("Frames", None),
    ("Host seconds", "@host_seconds"),
    ("ALU count", "class.alu"),
    ("Multiply count", "class.mul"),
    ("Divide count", "class.div"),
    ("Load count", "class.load"),
    ("Store count", "class.store"),
    ("Branch count", "class.branch"),
    ("Jump count", "class.jump"),
    ("System count", "class.system"),
    ("AI count", None),
    ("Useful cycles", None),
    ("I-cache miss cycles", None),
    ("Mispredict cycles", None),
    ("Jump redirect cycles", None),
    ("Load-use cycles", None),
    ("Address wait cycles", None),
    ("D-cache load miss cycles", None),
    ("Store buffer full cycles", None),
    ("Multiply/divide busy cycles", None),
    ("AI unit busy cycles", None),
    ("Page walk cycles", None),
    ("Load-use loads", None),
    ("Taken branches", None),
    ("Mispredicted branches", None),
    ("Instruction fetches", None),
    ("I-cache misses", None),
    ("D-cache load misses", None),
    ("D-cache store misses", None),
    ("First-access misses", None),
    ("Capacity misses", None),
    ("Conflict misses", None),
    ("Write-backs", None),
    ("Sum of load times", None),
    ("Memory requests", None),
    ("Sum of request times", None),
    ("Bytes read", None),
    ("Bytes written", None),
    ("TLB misses", None),
    ("int8 multiply-adds", None),
    ("AI unit busy cycles", None),
]


def git_commit() -> str:
    """The checked-out commit, as g<hash>: without the g, a spreadsheet would
    read a hash such as 1234e56 as a number."""
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "describe", "--always", "--dirty", "--exclude", "*"],
                           capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        raise StatsError("cannot read the git commit; pass --commit") from None
    return "g" + r.stdout.strip()


def check_text(what: str, text: str) -> str:
    # A leading = + - or @ would be pasted as a formula; a tab or newline would
    # move the cells after it.
    if not re.fullmatch(r"[A-Za-z0-9][^\t\r\n\"]*", text):
        raise StatsError(f"{what} {text!r} must start with a letter or digit, without tabs, quotes or newlines")
    return text


def table(paths: list[str], design: str, commit: str) -> list[list[str]]:
    known = {source for _, source in COLUMNS}
    rows = []
    for path in paths:
        data = load(path)
        if data["exit_status"] != 0:
            print(f"warning: {path} ended with status {data['exit_status']}", file=sys.stderr)
        counters = data["counters"]
        for name in counters:
            if not name.startswith("insn.") and name not in known:
                raise StatsError(f"{path}: counter {name} has no dashboard column")
        fields: dict[str, Callable[[], object]] = {
            "@test": lambda: check_text("test name", Path(path).stem),
            "@date": lambda: datetime.date.fromtimestamp(Path(path).stat().st_mtime).isoformat(),
            "@commit": lambda: commit,
            "@design": lambda: design,
            "@host_seconds": lambda: data.get("host_seconds", ""),
        }
        rows.append([str(fields[s]() if s in fields else counters.get(s, "")) for _, s in COLUMNS])
    names = [row[0] for row in rows]
    twice = sorted({n for n in names if names.count(n) > 1})
    if twice:
        raise StatsError(f"test listed twice: {', '.join(twice)}")
    return [[header for header, _ in COLUMNS]] + rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="+", help="files written by kpu-sim --stats-json")
    ap.add_argument("--design", required=True, help="short description of the design measured")
    ap.add_argument("--commit", help="commit measured (default: the one checked out now)")
    ap.add_argument("-o", "--output", required=True, help="tab-separated file to write")
    args = ap.parse_args()
    try:
        commit = check_text("commit", args.commit) if args.commit else git_commit()
        rows = table(args.runs, check_text("design", args.design), commit)
        with open(args.output, "w", newline="", encoding="utf-8") as fh:
            csv.writer(fh, delimiter="\t", lineterminator="\n").writerows(rows)
    except (StatsError, OSError) as e:
        print(f"kpu_dashboard: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())