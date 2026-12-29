#!/usr/bin/env python3
"""Check the tools against hand-worked encodings (golden_encodings.txt)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import kpuisa  # noqa: E402
from kpu_as import Assembler  # noqa: E402


def main() -> int:
    spec = kpuisa.load()
    asm = Assembler(spec)
    failures, seen = 0, set()
    for line in (Path(__file__).parent / "golden_encodings.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        word_text, pc_text, text = line.split(None, 2)
        word, pc = int(word_text, 16), int(pc_text, 0)
        seen.add(text.split()[0])
        got = asm.encode(text, pc, {})
        if got != word:
            print(f"{text}: assembled to {got:08x}, expected {word:08x}")
            failures += 1
        if spec.disassemble(word, pc) != text:
            print(f"{word:08x}: disassembled to {spec.disassemble(word, pc)!r}, expected {text!r}")
            failures += 1
    missing = [i.name for i in spec.instructions if i.name not in seen]
    if missing:
        print(f"no hand-worked encoding for: {', '.join(missing)}")
        failures += 1
    print(f"golden encodings: {len(seen)} instructions, {failures} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
