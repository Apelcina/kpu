#!/usr/bin/env python3
"""Inspect the detailed statistics of one test, or compare two.

  kpu_stats.py runs/a/fib.json                    every number for one test
  kpu_stats.py runs/a/fib.json runs/b/fib.json    before, after and change
  --csv FILE                                      also write the table as CSV

This includes the count of every instruction, which the condensed file and the
workbooks leave out. Statistics are defined in spec/stats.yaml. One that was not
measured is left out rather than shown as zero.
"""

from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import dataclass

import kpuisa
from kpustats import StatsError, StatsSpec, Test, load_detailed, load_spec


@dataclass(frozen=True)
class Metric:
    group: str
    name: str
    formula: str
    value: float
    format: str

    def show(self) -> str:
        if self.format == "percent":
            return f"{100 * self.value:.2f}%"
        if self.format == "seconds":
            return f"{self.value:.6f}"
        return f"{self.value:,.0f}" if self.format == "count" else f"{self.value:,.2f}"


def metrics(spec: StatsSpec, test: Test) -> list[Metric]:
    out = []
    for s in spec.all():
        v = s.value(test.counters)
        if v is not None:
            out.append(Metric(s.group, s.name, s.formula or "counted", v, s.format))
    used = [(n, k.removeprefix("insn.")) for k, n in test.counters.items() if k.startswith("insn.") and n]
    for n, name in sorted(used, key=lambda x: (-x[0], x[1])):
        out.append(Metric("Instruction counts", name, "counted", n, "count"))
    return out


def change(a: Metric, b: Metric) -> str:
    if a.format == "percent":
        return f"{100 * (b.value - a.value):+.2f} points"
    if a.value == 0:
        return "+0.00%" if b.value == 0 else "n/a"
    return f"{100 * (b.value - a.value) / a.value:+.2f}%"


def compare_rows(a: list[Metric], b: list[Metric]) -> list[list[str]]:
    da, db = ({(m.group, m.name): m for m in ms} for ms in (a, b))
    rows = []
    for key in list(da) + [k for k in db if k not in da]:
        ma, mb = da.get(key), db.get(key)
        m = ma or mb
        # Zero instruction counts are dropped by metrics(), so absence means 0
        # there. Anywhere else it means the run did not measure it.
        gone = "0" if m.group == "Instruction counts" else "not measured"
        if ma and mb:
            delta = change(ma, mb)
        elif ma and gone == "0":
            delta = "-100.00%"
        else:
            delta = "n/a"
        rows.append([m.group, m.name, ma.show() if ma else gone, mb.show() if mb else gone, delta, m.formula])
    order = {g: i for i, g in enumerate(dict.fromkeys(r[0] for r in rows))}
    return sorted(rows, key=lambda r: order[r[0]])


def print_table(header: list[str], rows: list[list[str]]) -> None:
    widths = [max(len(r[i]) for r in [header] + rows) for i in range(1, len(header))]
    numeric = range(1, len(header) - 2)  # value columns, right-aligned

    def line(cells: list[str]) -> str:
        return "  ".join(c.rjust(w) if i in numeric else c.ljust(w)
                         for i, (c, w) in enumerate(zip(cells, widths))).rstrip()

    group = None
    print("  " + line(header[1:]))
    for r in rows:
        if r[0] != group:
            group = r[0]
            print(f"\n{group}")
        print("  " + line(r[1:]))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("test")
    ap.add_argument("other", nargs="?", help="second file to compare against the first")
    ap.add_argument("--csv", help="also write the table to this file")
    args = ap.parse_args()
    try:
        spec = load_spec()
        paths = [args.test] + ([args.other] if args.other else [])
        tests = [load_detailed(p, spec) for p in paths]
    except (StatsError, kpuisa.SpecError) as e:
        print(f"kpu_stats: {e}", file=sys.stderr)
        return 1
    for path, t in zip(paths, tests):
        if t.meta["exit_status"] != "0":
            print(f"warning: {path} ended with status {t.meta['exit_status']}", file=sys.stderr)
    a = metrics(spec, tests[0])
    if args.other:
        header = ["Group", "Metric", "Before", "After", "Change", "Formula"]
        rows = compare_rows(a, metrics(spec, tests[1]))
    else:
        header = ["Group", "Metric", "Value", "Formula"]
        rows = [[m.group, m.name, m.show(), m.formula] for m in a]
    print_table(header, rows)
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerows([header] + rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
