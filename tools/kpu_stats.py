#!/usr/bin/env python3
"""Report on kpu-sim statistics, or compare two runs.

  kpu_stats.py run.json                 report one run
  kpu_stats.py before.json after.json   compare two runs
  --csv FILE                            also write the table for a spreadsheet

Input is the raw-counter JSON written by `kpu-sim --stats-json`. Every derived
number is defined once, in metrics() below, and printed with its formula. A
metric whose counters were not measured is left out rather than shown as zero.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import dataclass


class StatsError(Exception):
    pass


@dataclass(frozen=True)
class Metric:
    group: str
    name: str
    formula: str
    value: float
    is_percent: bool = False

    def show(self) -> str:
        return f"{self.value:.2f}%" if self.is_percent else f"{self.value:,}"


def load(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as e:
        raise StatsError(f"{path}: {e}") from None
    if not isinstance(data, dict) or data.get("schema") != "kpu-stats":
        raise StatsError(f"{path}: not a kpu-stats file")
    if data.get("schema_version") != 1:
        raise StatsError(f"{path}: unsupported schema version {data.get('schema_version')}")
    c = data["counters"]
    for prefix in ("class.", "insn."):
        total = sum(v for k, v in c.items() if k.startswith(prefix))
        if total != c["instructions"]:
            raise StatsError(f"{path}: {prefix}* counters add up to {total}, not {c['instructions']}")
    return data


def metrics(c: dict[str, int]) -> list[Metric]:
    total = c["instructions"]
    out = [Metric("Overall", "Instructions", "instructions retired", total)]
    if total == 0:
        return out  # percentages of nothing are undefined
    for key, n in c.items():
        if key.startswith("class."):
            name = key.removeprefix("class.")
            out.append(Metric("Instruction mix", name, f"{name} / instructions", 100 * n / total, True))
    used = [(n, k.removeprefix("insn.")) for k, n in c.items() if k.startswith("insn.") and n]
    for n, name in sorted(used, key=lambda x: (-x[0], x[1])):
        out.append(Metric("Instruction counts", name, "times executed", n))
    return out


def change(a: Metric, b: Metric) -> str:
    if a.is_percent:
        return f"{b.value - a.value:+.2f} points"
    if a.value == 0:
        return "n/a"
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
    ap.add_argument("run")
    ap.add_argument("other", nargs="?", help="second run to compare against the first")
    ap.add_argument("--csv", help="also write the table to this file")
    args = ap.parse_args()
    try:
        first = load(args.run)
        a = metrics(first["counters"])
        if args.other:
            second = load(args.other)
            for path, d in ((args.run, first), (args.other, second)):
                if d["exit_status"] != 0:
                    print(f"warning: {path} ended with status {d['exit_status']}", file=sys.stderr)
            header = ["Group", "Metric", "Before", "After", "Change", "Formula"]
            rows = compare_rows(a, metrics(second["counters"]))
        else:
            header = ["Group", "Metric", "Value", "Formula"]
            rows = [[m.group, m.name, m.show(), m.formula] for m in a]
    except StatsError as e:
        print(f"kpu_stats: {e}", file=sys.stderr)
        return 1
    print_table(header, rows)
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerows([header] + rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
