# Performance reports

`general-performance/` is measured with `python3 tools/kpu_report.py`. The first run
is the starting point; weekly runs begin later.

- `runs/<date>/` holds the statistics of one run: a detailed `.json` and a condensed
  `.csv` per benchmark.
- `<date A>_vs_<date B>/` compares two runs in a row: `summary.md` has the main
  results, `compare.xlsx` has all of them.

The functional simulator does not model time, so for now the reports show how many
instructions each benchmark needs. Cycles and cache results come with Phase 2.
