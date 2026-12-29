#!/usr/bin/env python3
"""Every instruction in the spec must be executed by at least one test program."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import kpuisa  # noqa: E402
from kpu_as import Assembler  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", required=True)
    args = ap.parse_args()
    spec = kpuisa.load()
    executed: set[str] = set()
    with tempfile.TemporaryDirectory() as tmp:
        for src in sorted((Path(__file__).parent / "asm").glob("*.s")):
            binary, _, _ = Assembler(spec).assemble(src.read_text(encoding="utf-8"))
            path = Path(tmp) / f"{src.stem}.bin"
            path.write_bytes(binary)
            subprocess.run([args.sim, f"--stats={tmp}", str(path)], capture_output=True, timeout=60)
            counters = json.loads(path.with_suffix(".json").read_text())["counters"]
            executed |= {k.removeprefix("insn.") for k, n in counters.items() if k.startswith("insn.") and n}
    missing = [i.name for i in spec.instructions if i.name not in executed]
    print(f"{len(spec.instructions) - len(missing)}/{len(spec.instructions)} instructions executed")
    if missing:
        print(f"never executed: {', '.join(missing)}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
