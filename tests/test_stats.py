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
            r = subprocess.run([sim, "--stats-json", str(d / f"{n}.json"), str(d / f"{n}.bin")], timeout=60)
            check(r.returncode == 0, f"n={n} exits with 0")
            data = json.loads((d / f"{n}.json").read_text())
            got = {k: v for k, v in data["counters"].items() if not k.startswith("insn.")}
            check(got == expected(n), f"n={n}: counters {got} != {expected(n)}")
            check(data["counters"]["insn.addi"] == n + 4, f"n={n}: addi count")

        r = report(d / "5.json", d / "10.json", "--csv", d / "out.csv")
        check(r.returncode == 0, f"compare works: {r.stderr}")
        rows = {(x["Group"], x["Metric"]): x for x in csv.DictReader((d / "out.csv").open())}
        total = rows[("Overall", "Instructions")]
        check((total["Before"], total["After"], total["Change"]) == ("30", "55", "+83.33%"), f"totals {total}")
        # loads: 5/30 = 16.67%, 10/55 = 18.18%, difference 1.52 points
        load = rows[("Instruction mix", "load")]
        check((load["Before"], load["After"], load["Change"]) == ("16.67%", "18.18%", "+1.52 points"), f"loads {load}")
        check(report(d / "5.json").returncode == 0, "single report works")

        # a trapping program still reports what ran, and says how it ended
        (d / "trap.bin").write_bytes(b"\0\0\0\0")
        r = subprocess.run([sim, "--stats-json", str(d / "trap.json"), str(d / "trap.bin")],
                           capture_output=True, timeout=60)
        data = json.loads((d / "trap.json").read_text())
        check(r.returncode == 125 and data["exit_status"] == 125 and data["counters"]["instructions"] == 0,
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
        r = subprocess.run([sim, "--stats-json", str(d / "none" / "x.json"), str(d / "5.bin")],
                           capture_output=True, timeout=60)
        check(r.returncode == 126, "unwritable statistics file is an error")

    print("stats: OK" if not failures else f"stats: {len(failures)} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
