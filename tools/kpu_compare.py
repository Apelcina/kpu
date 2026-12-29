#!/usr/bin/env python3
"""Compare two runs in a workbook: run A, run B and the change between them.

  kpu_compare.py runs/a runs/b -o compare.xlsx

A run is a folder of statistics written by `kpu-run --stats=FOLDER`, with one test
per program. The workbook is built from spec/stats.yaml each time, with live
formulas, and shows only statistics that at least one run measured. Edits made to it
by hand are lost when it is built again.

Needs openpyxl (Ubuntu: sudo apt install python3-openpyxl).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    from openpyxl import Workbook
    from openpyxl.formatting.rule import FormulaRule
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
except ImportError:
    sys.exit("kpu_compare: needs openpyxl (Ubuntu: sudo apt install python3-openpyxl)")

import kpuisa
from kpustats import META, StatsError, StatsSpec, Test, load_run, load_spec

Run = dict[str, Test]
NUMBER_FORMAT = {"count": "#,##0", "number": "#,##0.00", "percent": "0.0%", "seconds": "0.000000"}
DASH = "–"
HEADER_ROW, FIRST_ROW = 4, 5  # of the run sheets
NAVY, BLUE, PALE = "1F3A5F", "3B5F8A", "E6EBF2"
LINE = Border(bottom=Side(style="thin", color="D0D5DB"))


def font(**kw) -> Font:
    return Font(name="Arial", size=kw.pop("size", 10), **kw)


def fill(color: str) -> PatternFill:
    return PatternFill("solid", fgColor=color)


def put(ws, row: int, col: int, value, *, fmt=None, align=None, bold=False, color=None, back=None, line=True):
    c = ws.cell(row, col, value)
    c.font = font(bold=bold, color=color)
    c.alignment = (Alignment(vertical="top", wrap_text=True) if align == "wrap"
                   else Alignment(horizontal=align, vertical="center"))
    if fmt:
        c.number_format = fmt
    if back:
        c.fill = fill(back)
    if line:
        c.border = LINE
    return c


def title(ws, text: str, note: str) -> None:
    put(ws, 1, 1, text, bold=True, line=False).font = font(size=14, bold=True)
    put(ws, 2, 1, note, color="444444", line=False)


def headers(ws, group_row: int, names: list[tuple[str, str]], left: int) -> None:
    """Two rows: the group, then the name of each column."""
    previous, shade = None, 0
    for i, (group, name) in enumerate(names, 1):
        shade ^= group != previous
        put(ws, group_row, i, group if group != previous else None, bold=True, color="FFFFFF",
            back=NAVY if shade else BLUE, line=False)
        previous = group
        c = put(ws, group_row + 1, i, name, bold=True, back=PALE)
        c.alignment = Alignment(horizontal="left" if i <= left else "right", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = 14 if i > left else 18
    ws.row_dimensions[group_row + 1].height = 32


def distinct(run: Run, key: str) -> str:
    return ", ".join(sorted({t.meta[key] for t in run.values()}))


class Comparison:
    def __init__(self, spec: StatsSpec, a: Run, b: Run, names: tuple[str, str]):
        self.spec, self.runs, self.names = spec, (a, b), names
        # Tests in both runs come first, so the averages cover one block of rows.
        self.both = [t for t in a if t in b]
        self.tests = self.both + [t for t in a if t not in b] + [t for t in b if t not in a]
        measured = {c for run in self.runs for t in run.values() for c in t.counters}
        self.counters = [c for c in spec.counters if c.id in measured]
        self.shown = [s for s in spec.all() if set(s.inputs) <= measured and (s.formula or s.headline)]
        # The result that decides which run is better, once time is modelled.
        self.main = "cycles" if self.both and all(
            "cycles" in run[t].counters for run in self.runs for t in self.both) else "instructions"

    # ---- run sheets: the recorded counters ----
    def run_sheet(self, wb, which: int) -> None:
        ws = wb.create_sheet("Run " + "AB"[which])
        title(ws, f"Run {'AB'[which]}: {self.names[which]}", "Recorded counters. Empty = not measured.")
        headers(ws, HEADER_ROW - 1, [("Run", m) for m in META] + [(c.group, c.name) for c in self.counters], len(META))
        for r, name in enumerate(self.runs[which], FIRST_ROW):
            t = self.runs[which][name]
            for i, key in enumerate(META, 1):
                put(ws, r, i, t.meta[key], align="left")
            for i, c in enumerate(self.counters, len(META) + 1):
                put(ws, r, i, t.counters.get(c.id), fmt=NUMBER_FORMAT[c.format], align="right", color="0000FF")
        ws.freeze_panes = ws.cell(FIRST_ROW, 2)

    def source(self, which: int, test: str, counter: str) -> str:
        """The cell of a run sheet that holds a counter."""
        col = len(META) + 1 + next(i for i, c in enumerate(self.counters) if c.id == counter)
        row = FIRST_ROW + list(self.runs[which]).index(test)
        return f"'Run {'AB'[which]}'!${get_column_letter(col)}${row}"

    def formula(self, which: int, test: str, stat) -> str:
        if test not in self.runs[which]:
            return DASH
        cells = [self.source(which, test, i) for i in stat.inputs]
        body = stat.expression(lambda i: self.source(which, test, i))
        # Every input is checked first, so IFERROR can only catch division by zero.
        return f'=IF(COUNT({",".join(cells)})<{len(cells)},"{DASH}",IFERROR({body},"{DASH}"))'

    # ---- the comparison ----
    def comparison_sheet(self, ws) -> None:
        ws.title = "Comparison"
        columns = [("Run", "Test"), ("Run", "Status")] + [(s.group, s.name) for s in self.shown]
        headers(ws, 4, columns, 2)
        n = len(self.tests)
        start = [7, 7 + n + 2, 7 + 2 * (n + 2)]
        for which, color in ((0, "2F6DB5"), (1, "B8651B")):
            run = self.runs[which]
            self.band(ws, start[which] - 1, len(columns), color, "   |   ".join(
                [f"RUN {'AB'[which]}: {self.names[which]}", f"model {distinct(run, 'model')}",
                 distinct(run, "isa"), f"commit {distinct(run, 'commit')}"]))
            for r, test in enumerate(self.tests, start[which]):
                put(ws, r, 1, test, align="left")
                status = "not in this run" if test not in run else (
                    "OK" if run[test].meta["exit_status"] == "0" else f"ended with {run[test].meta['exit_status']}")
                put(ws, r, 2, status, align="left", bold=status != "OK", color=None if status == "OK" else "C00000")
                for i, s in enumerate(self.shown, 3):
                    put(ws, r, i, self.formula(which, test, s), fmt=NUMBER_FORMAT[s.format], align="right")
        self.band(ws, start[2] - 1, len(columns), "4A4F57", "CHANGE FROM A TO B")
        for k, test in enumerate(self.tests):
            r = start[2] + k
            put(ws, r, 1, test, align="left")
            put(ws, r, 2, None)
            for i, s in enumerate(self.shown, 3):
                a, b = (f"{get_column_letter(i)}{start[w] + k}" for w in (0, 1))
                # Percentages change by points, everything else in percent.
                if s.format == "percent":
                    body, fmt = f"({b}-{a})*100", '+0.00" pts";-0.00" pts";0.00" pts"'
                else:
                    body, fmt = f'IF({a}={b},0,IF({a}=0,"new",{b}/{a}-1))', "+0.0%;-0.0%;0.0%"
                put(ws, r, i, f'=IF(COUNT({a},{b})<2,"{DASH}",{body})', fmt=fmt, align="right")
        self.colors(ws, start[2])
        title(ws, "KPU performance comparison", None)
        self.average(ws, start)
        notes = [f"Change: percentages change by points (pts), everything else in percent.  {DASH} = not measured or cannot be calculated.  Green = better, red = worse.",
                 "A rate without color cannot be judged alone, because the two runs executed different numbers of instructions."]
        for k, text in enumerate(notes):
            put(ws, start[2] + n + 1 + k, 1, text, color="444444", line=False)
        ws.freeze_panes = "C6"
        ws.sheet_view.showGridLines = False
        ws.page_setup.orientation = "landscape"
        ws.print_title_rows, ws.print_title_cols = "4:5", "A:A"

    @staticmethod
    def band(ws, row: int, width: int, color: str, text: str) -> None:
        for i in range(1, width + 1):
            ws.cell(row, i).fill = fill(color)
        ws.cell(row, 1, text).font = font(bold=True, size=11, color="FFFFFF")

    def average(self, ws, start: list[int]) -> None:
        if not self.both:
            put(ws, 2, 1, "The runs have no test in common.", bold=True, color="C00000", line=False)
            return
        col = get_column_letter(3 + next(i for i, s in enumerate(self.shown) if s.id == self.main))
        a, b = (f"{col}{s}:{col}{s + len(self.both) - 1}" for s in start[:2])
        ratio = f"GEOMEAN({a})/GEOMEAN({b})"
        text = (f'="Average speedup of B over A (geometric mean): "&TEXT({ratio},"0.00")&"x"' if self.main == "cycles"
                else f'="Average change in instructions executed (geometric mean): "&TEXT(1/({ratio})-1,"+0.0%;-0.0%;0.0%")')
        put(ws, 2, 1, text, bold=True, line=False)

    def colors(self, ws, first: int) -> None:
        instructions = get_column_letter(3 + next(i for i, s in enumerate(self.shown) if s.id == "instructions"))
        for i, s in enumerate(self.shown, 3):
            if s.better is None:
                continue
            col = get_column_letter(i)
            limit = 0.005 if s.format == "percent" else 0.0005  # what rounds to zero on screen
            same = f",ISNUMBER(${instructions}{first}),ABS(N(${instructions}{first}))<=0.01" if s.same_work else ""
            for sign, good in ((">", s.better == "higher"), ("<-", s.better == "lower")):
                ws.conditional_formatting.add(
                    f"{col}{first}:{col}{first + len(self.tests) - 1}",
                    FormulaRule(formula=[f"AND(ISNUMBER({col}{first}),{col}{first}{sign}{limit}{same})"],
                                font=Font(bold=True, color="1E7B34" if good else "C00000"),
                                fill=fill("E3F4E6" if good else "FBE3E1")))

    def definitions_sheet(self, wb) -> None:
        ws = wb.create_sheet("Definitions")
        title(ws, "What each statistic means", "From spec/stats.yaml, including statistics no simulator measures yet.")
        names = {c.id: c.name for c in self.spec.counters}
        when = {c.id: c.when for c in self.spec.counters}
        for i, (h, w) in enumerate([("Group", 24), ("Statistic", 30), ("Formula", 60), ("What it tells you", 70),
                                    ("Available", 12)], 1):
            put(ws, 4, i, h, bold=True, color="FFFFFF", back=NAVY)
            ws.column_dimensions[get_column_letter(i)].width = w
        for r, s in enumerate(self.spec.all(), 5):
            formula = "counted by the simulator" if s.formula is None else "".join(
                f" {t} " if t in "+-*/" else names.get(t, t) for _, t in s.tokens)
            row = (s.group, s.name, formula, s.about, max((when[i] for i in s.inputs), key=lambda w: (w != "now", w)))
            for i, text in enumerate(row, 1):
                put(ws, r, i, text, align="wrap")
        ws.freeze_panes = "A5"

    def workbook(self) -> Workbook:
        wb = Workbook()
        self.comparison_sheet(wb.active)
        self.run_sheet(wb, 0)
        self.run_sheet(wb, 1)
        self.definitions_sheet(wb)
        return wb


def compare(run_a: Path, run_b: Path, output: Path) -> Comparison:
    spec = load_spec()
    # resolve() so that a run given as "." still has a name
    c = Comparison(spec, load_run(run_a, spec), load_run(run_b, spec), (run_a.resolve().name, run_b.resolve().name))
    output.parent.mkdir(parents=True, exist_ok=True)
    c.workbook().save(output)
    return c


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_a", type=Path)
    ap.add_argument("run_b", type=Path)
    ap.add_argument("-o", "--output", type=Path, required=True, help="workbook to write (.xlsx)")
    args = ap.parse_args()
    if args.output.suffix != ".xlsx":
        ap.error("the output must end in .xlsx")
    try:
        c = compare(args.run_a, args.run_b, args.output)
    except (StatsError, kpuisa.SpecError, OSError) as e:
        print(f"kpu_compare: {e}", file=sys.stderr)
        return 1
    print(f"{args.output}: {len(c.both)} test(s) compared, {len(c.tests) - len(c.both)} in only one run")
    return 0


if __name__ == "__main__":
    sys.exit(main())
