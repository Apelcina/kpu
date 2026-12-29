# 0003: Instruction behaviour as formulas

## Problem

The spec described what each instruction does as a line of C++, which was pasted into
the simulator. Nothing else could use it. The LLVM backend would have needed every
behaviour written a second time, and the two could disagree. Mistakes in the C++, such
as using the wrong operand, were not caught when the spec was loaded.

## Options

| Option | `sra` | For | Against |
|---|---|---|---|
| **Readable formula** | `rd = sra(ra, rb)` | Easy to read and review; goes straight into the reference | Needs a parser |
| Nested lists | `[set, rd, [sra, ra, rb]]` | No parser; close to an LLVM pattern | Hard to read, easy to get wrong |
| Named template | `alu: sra` | Shortest | The behaviour moves into each tool, and unusual instructions need new templates |

## Decision

Readable formulas. `tools/kpusem.py` defines the language and turns each formula into a
tree. The syntax is a small subset of Python's, so Python's own parser does the reading.

- Values are 32 bits and wrap around. Signedness is in the operation (`lt_s`, `lt_u`).
- All values are read before anything is written, so `rd = pc + 4; pc = ra + imm` is
  right when `rd` and `ra` are the same register.
- An instruction makes at most one memory access, and a store stands alone, so a trap
  can never leave an instruction half done.
- Named operations are C++ functions in `sim/include/kpu/ops.h`. A new kind of
  operation is added there and to the list in `kpusem.py`.

The loader checks each formula against the rest of the instruction: every operand is
used, `pc + imm` goes with a PC-relative immediate, and the class (load, store, branch,
jump, system) matches what the formula does.

The tree also says which registers an instruction reads and writes. The Phase 2
pipeline needs that to detect when one instruction must wait for another.

## Limits

- LLVM patterns are not generated yet. Simple arithmetic, memory and branch patterns
  can come from the formulas; calls, stack frames, large constants and system
  instructions will be written by hand.
- What `ecall` does is still C++ in the simulator. Its formula only says which
  registers it reads.

## How it was checked

- The old and new simulator code ran side by side on 100,000 cases for each of the 46
  instructions, mixing edge values with random ones, including the same register used
  for several operands. Registers, memory, `pc` and system calls were identical. The
  check was a one-off, because it needs the old code.
- `tests/test_tools.py` checks that bad formulas are refused.
