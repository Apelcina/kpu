# 0002: Simulator statistics

## Problem

Every design change needs a before-and-after measurement. Two people read the
numbers: someone comparing runs, who wants a short table, and someone looking for a
cause, who wants everything. The metrics are the usual ones from computer
architecture textbooks.

## Decision

- **One file defines every statistic:** `spec/stats.yaml`. It holds the name, meaning,
  formula and format of each one, and lists those planned for later phases.
- **The simulator writes raw counters only**, never ratios. `kpu-run --stats=DIR`
  writes two files per program from the same counters:
  - `<program>.json`, detailed: every counter, including one per instruction.
  - `<program>.csv`, condensed: the counters listed in `spec/stats.yaml`.
- **A counter that is not measured is left out**, never written as zero. The
  functional model has no notion of time, so it reports no cycles or IPC.
- **Totals are checked.** Where parts must add up to a total, the tools refuse a file
  in which they do not.
- **Each file says what it measured:** the model, the ISA version, and the commit
  `kpu-run` was built from.
- Changes to a percentage are shown in points, changes to anything else in percent.

## Comparison workbooks

`tools/kpu_compare.py` builds a workbook from two runs: run A, run B and the change,
one row per test. It is made when needed.

| Option | For | Against |
|---|---|---|
| Fill in a template | Keeps formatting changes made by hand | Each new statistic means editing several sheets; git cannot show what changed |
| **Build it from the spec** | A new statistic appears by itself; the formulas exist once | Changes made by hand are lost when it is rebuilt |

A rate can mislead when two runs execute different numbers of instructions. Loading
4 bytes at once gives fewer loads but the same misses, so the hit rate drops although
the program is faster. Such rates are not marked better or worse in that case.

## Performance reports

`tools/kpu_report.py` runs `bench/`, keeps the run under
`reports/general-performance/runs/<date>/`, and compares it with the one before in
`<earlier date>_vs_<date>/`. It stores nothing if a benchmark gives a wrong result.
A change to a benchmark makes older runs incomparable, so give a changed program a
new name.

## Rules for later phases

- Every cycle is either useful or lost to exactly one cause, so the shares add up to
  100%. The simulator must check this, and must define which cause wins when several
  apply at once.
- Each metric is measured by the model that adds it, in the same change.
- Simulator speed depends on the host PC, so it is never used to judge a design.
- Also planned: the same counters every N instructions, to show program phases, and
  an optional TLB model. A prefetcher and its metrics are added only if measurements
  show a need. Multi-core metrics do not apply.

## How it was checked

- Counters are compared with counts worked out by hand for a small loop.
- Workbook formulas are worked out in the tests and compared with hand calculations,
  and were recalculated once with LibreOffice.
- The results the benchmarks expect are computed separately in Python.
- Inconsistent, unknown or renamed files and mistakes in `stats.yaml` are refused.
