#!/usr/bin/env python3
"""Check the dashboard export against counts worked out by hand, and its column
list against the workbook it is pasted into."""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import kpuisa  # noqa: E402
from kpu_as import Assembler  # noqa: E402
from kpu_dashboard import COLUMNS  # noqa: E402
from test_stats import PROGRAM, expected  # noqa: E402

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
HEADER_ROW = "5"


def workbook_headers(sheet: str) -> list[str]:
    """Row 5 of a sheet, read with the standard library only."""
    with zipfile.ZipFile(ROOT / "docs" / "kpu-dashboard.xlsx") as z:
        strings = ["".join(t.text or "" for t in si.iterfind(".//m:t", NS))
                   for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iterfind("m:si", NS)]
        targets = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        rid = next(s.get(REL) for s in ET.fromstring(z.read("xl/workbook.xml")).iterfind(".//m:sheet", NS)
                   if s.get("name") == sheet)
        root = ET.fromstring(z.read("xl/" + targets[rid]))
    row = root.find(f".//m:row[@r='{HEADER_ROW}']", NS)
    return [strings[int(c.find("m:v", NS).text)] for c in row.iterfind("m:c", NS) if c.get("t") == "s"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", required=True)
    sim = ap.parse_args().sim
    failures = []

    def check(ok: bool, what: str) -> None:
        if not ok:
            failures.append(what)
            print(f"FAIL: {what}")

    ours = [h for h, _ in COLUMNS]
    for sheet in ("Run A", "Run B"):
        check(workbook_headers(sheet)[:len(ours)] == ours, f"columns match the workbook's {sheet} sheet")

    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        out = d / "out.tsv"

        def export(*args, design="Base ISA") -> subprocess.CompletedProcess:
            return subprocess.run([sys.executable, str(ROOT / "tools" / "kpu_dashboard.py"), "--design", design,
                                   "--commit", "g1234e56", "-o", str(out), *map(str, args)],
                                  capture_output=True, text=True, timeout=60)

        for n in (5, 10):
            image, _, _ = Assembler(kpuisa.load()).assemble(PROGRAM.format(n=n))
            (d / "p.bin").write_bytes(image)
            subprocess.run([sim, "--stats-json", str(d / f"loop{n}.json"), str(d / "p.bin")], check=True, timeout=60)

        r = export(d / "loop5.json", d / "loop10.json")
        check(r.returncode == 0, f"export works: {r.stderr}")
        with out.open(newline="") as fh:
            rows = list(csv.DictReader(fh, delimiter="\t"))
        check([x["Test"] for x in rows] == ["loop5", "loop10"], "one row per test, in the order given")
        names = {"alu": "ALU", "mul": "Multiply", "div": "Divide"}
        for x, n in zip(rows, (5, 10)):
            want = {"Instructions": str(5 * n + 5), "Design": "Base ISA", "Commit": "g1234e56"}
            for key, v in expected(n).items():
                if key.startswith("class."):
                    c = key.removeprefix("class.")
                    want[names.get(c, c.capitalize()) + " count"] = str(v)
            check({k: x[k] for k in want} == want, f"n={n}: {x}")
            check(float(x["Host seconds"]) > 0, "host time is recorded")
            check(x["Cycles"] == "" and x["AI count"] == "", "unmeasured counters are empty, not zero")

        # bad input is refused
        check("listed twice" in export(d / "loop5.json", d / "loop5.json").stderr, "duplicate tests are refused")
        for text in ("=1+1", "a\tb", ""):
            check("must start with" in export(d / "loop5.json", design=text).stderr, f"design {text!r} is refused")
        data = json.loads((d / "loop5.json").read_text())
        data["counters"]["cache.misses"] = 1
        (d / "new.json").write_text(json.dumps(data))
        check("no dashboard column" in export(d / "new.json").stderr, "a counter is never dropped silently")
        data = json.loads((d / "loop5.json").read_text())
        data["exit_status"] = 125
        (d / "trap.json").write_text(json.dumps(data))
        check("ended with status 125" in export(d / "trap.json").stderr, "failed run is flagged")

    print("dashboard: OK" if not failures else f"dashboard: {len(failures)} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())