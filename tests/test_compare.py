#!/usr/bin/env python3
"""Check the comparison workbook and the report tool.

Workbook formulas are followed to the run sheets and worked out here, then compared
with values calculated by hand. Exits with 77 (skipped) without openpyxl."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    from openpyxl import load_workbook
except ImportError:
    print("skipped: needs openpyxl (Ubuntu: sudo apt install python3-openpyxl)")
    sys.exit(77)

TOOLS = Path(__file__).resolve().parent.parent / "tools"
META = "test,date,commit,model,isa,exit_status"
DASH = "–"


def write_test(folder: Path, name: str, status: int = 0, **counters) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    keys = {k.replace("__", "."): v for k, v in counters.items()}
    (folder / f"{name}.csv").write_text(
        ",".join([META, *keys]) + "\n" +
        ",".join([name, "2027-01-05", "g1234e56", "cycle", "KPU32 0.1.0", str(status), *map(str, keys.values())]) + "\n")


def evaluate(wb, formula):
    """Work out a formula of the shape the tool writes for run A and run B."""
    if not str(formula).startswith("="):
        return formula
    m = re.fullmatch(r'=IF\(COUNT\((.*?)\)<(\d+),"–",IFERROR\((.*),"–"\)\)', formula)
    assert m, f"unexpected formula {formula}"

    def cell(ref: re.Match):
        return wb[ref[1]][ref[2].replace("$", "")].value

    ref = re.compile(r"'(Run [AB])'!(\$[A-Z]+\$\d+)")
    if sum(isinstance(cell(r), (int, float)) for r in ref.finditer(m[1])) < int(m[2]):
        return DASH
    try:
        return eval(ref.sub(lambda r: repr(cell(r)), m[3]))
    except ZeroDivisionError:
        return DASH


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", required=True)
    sim = ap.parse_args().sim
    failures = []

    def check(ok: bool, what: str) -> None:
        if not ok:
            failures.append(what)
            print(f"FAIL: {what}")

    def tool(name: str, *args) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(TOOLS / name), *map(str, args)],
                              capture_output=True, text=True, timeout=60)

    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        out = d / "out" / "compare.xlsx"
        # "loop" is in both runs, "old" only in A, "new" only in B and it trapped.
        # The file order differs from the test order on purpose.
        write_test(d / "a", "loop", instructions=1000, cycles=2000, class__alu=800, class__load=200, class__store=0,
                   dcache__load_misses=10, dcache__store_misses=0)
        write_test(d / "a", "old", instructions=50, cycles=70)
        write_test(d / "b", "loop", instructions=500, cycles=800, class__alu=450, class__load=50, class__store=0,
                   dcache__load_misses=10, dcache__store_misses=0)
        write_test(d / "b", "a_new", 125, instructions=7)
        r = tool("kpu_compare.py", d / "a", d / "b", "-o", out)
        check(r.returncode == 0, f"compare works: {r.stderr}")
        wb = load_workbook(out)
        ws = wb["Comparison"]
        column = {ws.cell(5, i).value: i for i in range(1, ws.max_column + 1)}
        # three tests: run A in rows 7-9, run B in 12-14, change in 17-19
        tests = [ws.cell(r, 1).value for r in range(7, 10)]
        check(tests == ["loop", "old", "a_new"], f"shared tests come first: {tests}")

        def value(row: int, name: str):
            return evaluate(wb, ws.cell(row, column[name]).value)

        for row, name, want in [
                (7, "IPC", 0.5), (12, "IPC", 0.625), (7, "CPI", 2.0), (7, "D-cache load hit %", 0.95),
                (12, "D-cache load hit %", 0.8), (7, "Load %", 0.2),
                (7, "D-cache store hit %", DASH),  # no stores: undefined, not 100%
                (8, "Load %", DASH),               # not measured
                (13, "Cycles", DASH),              # test not in run B
                (14, "Instructions", 7)]:
            check(value(row, name) == want, f"row {row} {name}: {value(row, name)}, not {want}")
        check("Simulated time (ms)" not in column, "a statistic that no run measured is left out")
        check([ws.cell(r, 2).value for r in (7, 9, 13, 14)] == ["OK", "not in this run", "not in this run", "ended with 125"],
              "status column")
        ipc = ws.cell(17, column["IPC"]).coordinate[:-2]
        check(f"{ipc}7" in ws.cell(17, column["IPC"]).value and f"{ipc}12" in ws.cell(17, column["IPC"]).value,
              "the change compares the same test in both runs")

        # bad input is refused
        write_test(d / "sum", "x", instructions=10, class__alu=9)
        write_test(d / "column", "x", instructions=10, unheard_of=1)
        write_test(d / "name", "x", instructions=10)
        (d / "name" / "x.csv").rename(d / "name" / "y.csv")
        (d / "empty").mkdir()
        for run, text in (("sum", "add up to"), ("column", "not in stats.yaml"), ("name", "renamed"),
                          ("empty", "no statistics")):
            check(text in tool("kpu_compare.py", d / "a", d / run, "-o", out).stderr, f"run {run!r} is refused")

        # reports, with a small program in place of the benchmarks
        bench = d / "bench"
        bench.mkdir()
        body = "        li a0, 0\n        li a7, 0\n        ecall\n"
        (bench / "tiny.s").write_text(body)
        report = d / "reports" / "general-performance"

        def make(date: str, *args) -> subprocess.CompletedProcess:
            return tool("kpu_report.py", "--sim", sim, "--bench", bench, "--reports", d / "reports", "--date", date, *args)

        r = make("2027-01-05")
        check(r.returncode == 0 and "nothing to compare" in r.stdout, f"first report: {r.stderr}")
        check({p.name for p in (report / "runs" / "2027-01-05").iterdir()} == {"tiny.csv", "tiny.json"}, "both files are kept")
        check("--replace" in make("2027-01-05").stderr, "a run is not overwritten by accident")
        (bench / "tiny.s").write_text("        nop\n" * 3 + body)
        for date in ("2027-01-12", "2027-01-19"):
            check(make(date).returncode == 0, f"report {date}")
        check({p.name for p in report.iterdir()} ==
              {"runs", "2027-01-05_vs_2027-01-12", "2027-01-12_vs_2027-01-19"}, "each run is compared with the one before")
        text = (report / "2027-01-05_vs_2027-01-12" / "summary.md").read_text(encoding="utf-8")
        check("| tiny | 3 | 6 | +100.0% |" in text, f"summary: {text}")
        (bench / "tiny.s").write_text("# EXPECT-OUT: hi\n" + body)
        r = make("2027-01-26")
        check(r.returncode == 1 and not (report / "runs" / "2027-01-26").exists(), "a wrong result is not stored")

    print("compare: OK" if not failures else f"compare: {len(failures)} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
