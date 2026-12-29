#!/usr/bin/env python3
"""Check exported statistics against counts worked out by hand, and the
report tool's arithmetic and error handling."""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))
import kpuisa  # noqa: E402
import kpustats  # noqa: E402
from kpu_as import Assembler  # noqa: E402

# A loop that runs N times. By hand, for N iterations:
#   alu:    2 before the loop + 1 per iteration + 2 to exit = N + 4
#   load, mul, store, branch: N each;  system: 1
PROGRAM = """
        li   t0, {n}
        li   t1, 0x100
loop:   lw   t2, 0(t1)
        mul  t2, t2, t0
        sw   t2, 0(t1)
        addi t0, t0, -1
        bnez t0, loop
        li   a0, 0
        li   a7, 0
        ecall
"""


def expected(n: int) -> dict[str, int]:
    return {"instructions": 5 * n + 5, "class.alu": n + 4, "class.mul": n, "class.div": 0,
            "class.load": n, "class.store": n, "class.branch": n, "class.jump": 0, "class.system": 1}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", required=True)
    sim = ap.parse_args().sim
    failures = []

    def check(ok: bool, what: str) -> None:
        if not ok:
            failures.append(what)
            print(f"FAIL: {what}")

    def report(*args) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(TOOLS / "kpu_stats.py"), *map(str, args)],
                              capture_output=True, text=True, timeout=60)

    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        for n in (5, 10):
            image, _, _ = Assembler(kpuisa.load()).assemble(PROGRAM.format(n=n))
            (d / f"{n}.bin").write_bytes(image)
            r = subprocess.run([sim, f"--stats={d}", str(d / f"{n}.bin")], timeout=60)
            check(r.returncode == 0, f"n={n} exits with 0")
            data = json.loads((d / f"{n}.json").read_text())
            got = {k: v for k, v in data["counters"].items() if k in expected(n)}
            check(got == expected(n), f"n={n}: counters {got} != {expected(n)}")
            check(data["counters"]["insn.addi"] == n + 4, f"n={n}: addi count")
            # the condensed file agrees, and holds exactly the counters in the spec
            with (d / f"{n}.csv").open(newline="") as fh:
                (row,) = csv.DictReader(fh)
            check({k: int(row[k]) for k in expected(n)} == expected(n), f"n={n}: condensed counters {row}")
            now = {c.id for c in kpustats.load_spec().counters if c.when == "now"}
            check(set(row) - set(kpustats.META) == now, f"condensed columns are the measured counters: {set(row) ^ now}")
            check({k for k in data["counters"] if not k.startswith("insn.")} == now,
                  "every counter except insn.* is defined in spec/stats.yaml")
            check(row["test"] == str(n) and row["model"] == "functional" and float(row["host_seconds"]) > 0, f"details {row}")

        r = report(d / "5.json", d / "10.json", "--csv", d / "out.csv")
        check(r.returncode == 0, f"compare works: {r.stderr}")
        rows = {(x["Group"], x["Metric"]): x for x in csv.DictReader((d / "out.csv").open())}
        total = rows[("Overall", "Instructions")]
        check((total["Before"], total["After"], total["Change"]) == ("30", "55", "+83.33%"), f"totals {total}")
        # loads: 5/30 = 16.67%, 10/55 = 18.18%, difference 1.52 points
        load = rows[("Instruction mix", "Load %")]
        check((load["Before"], load["After"], load["Change"]) == ("16.67%", "18.18%", "+1.52 points"), f"loads {load}")
        check(report(d / "5.json").returncode == 0, "single report works")

        # a trapping program still reports what ran, and says how it ended
        (d / "trap.bin").write_bytes(b"\0\0\0\0")
        r = subprocess.run([sim, f"--stats={d}", str(d / "trap.bin")],
                           capture_output=True, timeout=60)
        data = json.loads((d / "trap.json").read_text())
        check(r.returncode == 125 and data["exit_status"] == "125" and data["counters"]["instructions"] == 0,
              "trap is recorded")
        check(report(d / "trap.json").returncode == 0, "a run with no instructions can be reported")
        check("ended with status 125" in report(d / "5.json", d / "trap.json").stderr, "failed run is flagged")

        # bad input is refused
        bad = json.loads((d / "5.json").read_text())
        bad["counters"]["class.load"] += 1
        (d / "bad.json").write_text(json.dumps(bad))
        check("add up to" in report(d / "bad.json").stderr, "inconsistent counters are refused")
        (d / "other.json").write_text("{}")
        check("not a kpu-stats file" in report(d / "other.json").stderr, "foreign JSON is refused")

        # command line
        def run(*args) -> subprocess.CompletedProcess:
            return subprocess.run([sim, *map(str, args)], capture_output=True, text=True, timeout=60)

        program = d / "5.bin"
        (d / "a b.bin").write_bytes(program.read_bytes())
        for args, text in [((f"--stats={program}/x", program), "cannot create"), (("--model=cycle", program), "unknown model"),
                           (("--stats=", program), "needs a value"), (("--trace=1", program), "takes no value"),
                           (("--bogus", program), "unknown option"), ((program, "extra"), "unexpected argument"),
                           (("--max-insns=-1", program), "bad --max-insns"), ((), "no program given"),
                           ((d / "none.bin",), "cannot open"), ((d,), "cannot open"),
                           ((f"--stats={d}", d / "a b.bin"), "program name")]:
            r = run(*args)
            check(r.returncode == 126 and text in r.stderr, f"{args}: status {r.returncode}, {r.stderr!r}")
        check(run("--model", "functional", program).returncode == 0, "a value may follow as a separate argument")
        r = run("--max-insns=3", program)
        check(r.returncode == 124 and "limit (3)" in r.stderr, "instruction limit")

        # mistakes in the statistics spec are refused
        good = kpustats.STATS_SPEC.read_text(encoding="utf-8")
        for old, new, text in [("instructions / cycles", "instructions / cyles", "unknown counter"),
                               ("instructions / cycles", "instructions / / cycles", "bad formula"),
                               ("instructions / cycles", "instructions ** cycles", "bad formula"),
                               ("instructions / cycles", "len(x)", "unknown counter"),
                               ("id: cpi", "id: ipc", "used twice"), ("better: lower", "better: less", "better must be"),
                               ("id: class.alu", "id: class.fpu", "unknown counter"),
                               ("same_work: true", "samework: true", "may have")]:
            (d / "stats.yaml").write_text(good.replace(old, new, 1), encoding="utf-8")
            try:
                kpustats.load_spec(d / "stats.yaml")
                check(False, f"spec with {new!r} is refused")
            except kpustats.StatsError as e:
                check(text in str(e), f"spec with {new!r}: {e}")

    print("stats: OK" if not failures else f"stats: {len(failures)} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
