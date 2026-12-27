#!/usr/bin/env python3
"""Generated round-trip test for every instruction in the spec.

For each instruction, build random encodings (fixed fields from the spec,
random operand fields), then check:
  decode(word) is that instruction (and only it),
  assemble(disassemble(word)) == word.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import kpuisa  # noqa: E402
from kpu_as import Assembler  # noqa: E402

SAMPLES_PER_INSN = 200


def random_word(insn: kpuisa.Instruction, rng: random.Random) -> int:
    values = {}
    for op in insn.operands:
        if op == "imm":
            values["imm"] = rng.randint(insn.imm.min, insn.imm.max)
        else:
            values[op] = rng.randrange(1 << insn.format.fields[op].width)
    return insn.encode(values)


def main() -> int:
    spec = kpuisa.load()
    asm = Assembler(spec)
    rng = random.Random(1234)
    failures = 0
    for insn in spec.instructions:
        for _ in range(SAMPLES_PER_INSN):
            word = random_word(insn, rng)
            pc = rng.randrange(0, 1 << 30) * 4
            matches = [i.name for i in spec.instructions if word & i.mask == i.match]
            if matches != [insn.name]:
                print(f"{insn.name}: 0x{word:08x} decodes as {matches}")
                failures += 1
                continue
            text = spec.disassemble(word, pc)
            try:
                back = asm.encode(text, pc, {})
            except Exception as e:  # noqa: BLE001
                print(f"{insn.name}: {text!r} at 0x{pc:x} failed to assemble: {e}")
                failures += 1
                continue
            if back != word:
                print(f"{insn.name}: 0x{word:08x} -> {text!r} -> 0x{back:08x}")
                failures += 1
    total = len(spec.instructions) * SAMPLES_PER_INSN
    print(f"round trip: {total - failures}/{total} passed over {len(spec.instructions)} instructions")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
