# 0002: Simulator statistics

## Problem

Every design change needs a before-and-after measurement, in a form that CI can
store and two runs can be compared in. The metrics below are the usual ones from
computer architecture textbooks.

## Decision

- **The simulator writes raw counters only**, as JSON (`kpu-sim --stats-json`).
- **`tools/kpu_stats.py` computes every ratio**, prints its formula, and compares
  two runs. Each formula exists in one place.
- **A counter that is not measured is left out**, never written as zero. The
  functional simulator has no notion of time, so it reports no cycles or IPC.
- **Totals are checked.** The class and per-instruction counts must each add up to
  the instruction total, or the tool refuses the file.
- Instruction classes come from the ISA spec.
- Changes to a percentage are shown in points, changes to a count in percent.

## Metrics

Available now: instructions, instruction mix by class, count per instruction,
simulator speed (instructions / host seconds, in the dashboard only).

Planned for the cycle-level simulator (Phase 2):

| Group | Metric | Formula |
|---|---|---|
| Overall | IPC | instructions / cycles |
| Overall | CPI | cycles / instructions |
| Overall | Simulated time | cycles / clock frequency |
| Lost cycles | Front-end share | cycles lost waiting for instructions / cycles |
| Lost cycles | Back-end share | cycles lost waiting for data or a busy unit / cycles |
| Lost cycles | Share per cause | cycles lost to that cause / cycles |
| Pipeline | Load-use rate | loads whose result the next instruction needs / loads |
| Branches | Taken rate | taken / conditional branches |
| Branches | Misprediction rate | mispredicted / conditional branches |
| Branches | MPKI | 1000 x mispredicted / instructions |
| Each cache | Hit rate, for loads, stores and both | hits / accesses |
| Each cache | MPKI | 1000 x misses / instructions |
| Each cache | Misses by cause | compulsory, capacity or conflict misses / misses |
| Each cache | Write-backs | dirty lines evicted |
| Memory | Average access time | sum of load latencies / loads |
| Memory | Bandwidth | bytes transferred / cycles |
| Memory | Average latency | sum of request latencies / requests |
| AI unit | Throughput | int8 multiply-adds / cycles |
| AI unit | Utilization | busy cycles / cycles |
| Camera | Cycles per frame | cycles / frames |
| Simulator | Speed | simulated instructions, or cycles, / host seconds |

Every cycle is either useful or lost to exactly one cause, so the shares add up to
100%. The simulator must check this, and must define which cause wins when several
apply at once.

Also planned:

- **Intervals:** the same counters every N instructions, to show program phases.
- **Benchmark sets:** one row per program, with a geometric mean of the speedups.
- **TLB (optional model):** hit rate and page-walk cycles / cycles. The camera
  device does not need a TLB, so this is off by default.

Simulator speed depends on the host machine, so it is reported but never used to
judge a design. A prefetcher and its accuracy and coverage are added only if
measurements show a need. Multi-core and coherence metrics do not apply to a
single-core design.

Each metric is added together with the model that produces its counters.

## Dashboard workbook

`docs/kpu-dashboard.xlsx` compares two runs. Recorded counters are pasted into the
`Run A` and `Run B` sheets; the `Dashboard` sheet shows run A, run B and the change
between them, matching tests by name. The `Definitions` sheet explains every column.
The data it ships with is **made up**, not measured.

`tools/kpu_dashboard.py` writes the table to paste, one row per test. Cycle and cache
columns stay empty until Phase 2. A test checks that the tool's columns match the
workbook. The workbook's formulas repeat the ones above, so a change to one must be
made in both.

## How it was checked

`tests/test_stats.py` compares the counters with counts worked out by hand for a
small loop, checks the comparison arithmetic, and checks that bad files are refused.
