#!/usr/bin/env python3
"""Check that the simulator's generated C++ decoder and disassembler agree with
the Python ones, on random encodings of every instruction plus random words
(which include illegal ones)."""

from __future__ import annotations

import argparse
import random
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import kpuisa  # noqa: E402
from test_roundtrip import random_word  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", required=True)
    ap.add_argument("--work-dir", default=".")
    args = ap.parse_args()

    spec = kpuisa.load()
    rng = random.Random(99)
    words = [random_word(i, rng) for i in spec.instructions for _ in range(50)]
    words += [rng.getrandbits(32) for _ in range(2000)]
    words += [0x00000000, 0xFFFFFFFF]
    path = Path(args.work_dir) / "disasm_check.bin"
    path.write_bytes(b"".join(w.to_bytes(4, "little") for w in words))

    r = subprocess.run([args.sim, "--disasm", str(path)], capture_output=True, text=True, check=True)
    got = r.stdout.splitlines()
    expected = [f"{4 * n:08x}:  {w:08x}  {spec.disassemble(w, 4 * n)}" for n, w in enumerate(words)]
    bad = [(e, g) for e, g in zip(expected, got) if e != g]
    if len(got) != len(expected):
        print(f"line count {len(got)} != {len(expected)}")
        return 1
    for e, g in bad[:20]:
        print(f"python: {e}\nsim:    {g}")
    print(f"{len(words) - len(bad)}/{len(words)} words agree")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
