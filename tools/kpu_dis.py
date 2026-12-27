#!/usr/bin/env python3
"""KPU disassembler for flat binaries, driven by the ISA spec."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import kpuisa


def main() -> int:
    ap = argparse.ArgumentParser(description="KPU disassembler")
    ap.add_argument("input")
    ap.add_argument("--base", type=lambda s: int(s, 0), default=0, help="load address (default 0)")
    ap.add_argument("--spec", default=str(kpuisa.DEFAULT_SPEC))
    args = ap.parse_args()
    spec = kpuisa.load(args.spec)
    data = Path(args.input).read_bytes()
    for off in range(0, len(data) - len(data) % 4, 4):
        word = int.from_bytes(data[off:off + 4], "little")
        pc = args.base + off
        print(f"{pc:08x}:  {word:08x}  {spec.disassemble(word, pc)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
