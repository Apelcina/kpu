# 0001: KPU32 base ISA and spec format

## Problem

We need a small base ISA that is easy to simulate, pipeline (Phase 2) and
target from LLVM (Phase 3). It must leave clean opcode space for a
vector/matrix extension (Phase 4). We also need a spec format that can drive
every tool.

## Spec format: YAML

Options considered:

- YAML: readable, diffs well, and a Python generator needs only PyYAML.
- TOML: no extra dependency, but deeply nested encodings get verbose.
- Python DSL: flexible, but it mixes the spec with the generator, and other
  tools cannot read it.

Chosen: YAML. Semantics are one short C++ statement per instruction, written
against a tiny helper API (`R()`, `W()`, `load32()`, `npc = ...`). This is
pragmatic rather than a formal language like Sail, but it keeps one
instruction on one screen. Phase 5 will need RTL semantics, which are written
by hand and checked against the simulator, not generated.

## Encoding choices

- **Major opcode in bits 31:26.** Decoding starts with one switch on the top
  6 bits. Opcode `0x00` is reserved, so the all-zero word traps.
- **Five formats (R, I, S, B, J).** In R and I, `rd` is at 25:21 and `ra` at
  20:16. In S and B, the second source moves to 25:21, which keeps the 16-bit
  immediate in one contiguous block in every format. That means no
  immediate-scrambling logic, at the cost of a source register that changes
  position. That cost is a mux in Phase 5, which is acceptable.
- **16-bit immediates.** Branches reach ±128 KiB and `jal`/`j` reach ±128 MiB
  (offsets in words, relative to the branch's own PC).
- **Logical immediates are zero-extended.** So `lui rd, %hi(x)` followed by
  `ori rd, rd, %lo(x)` is exact, with no `+0x8000` carry adjustment.
- **Reserved bits must be zero.** For example, a shift immediate uses only 5
  of the 16 immediate bits. The rest are part of the decode mask, so they stay
  free for future use.
- **Division never traps.** Divide by zero gives all-ones (quotient) or the
  dividend (remainder). `INT_MIN / -1` gives `INT_MIN`. The simulator code has
  no undefined behaviour.
- **Opcode space.** `0x38`-`0x3E` stay free for the Phase 4 extension.

## Calling convention (draft)

| Register | ABI name | Role |
|---|---|---|
| r0 | zero | hardwired zero |
| r1-r8 | a0-a7 | arguments and return values (caller-saved) |
| r9-r18 | t0-t9 | temporaries (caller-saved) |
| r19-r28 | s0-s9 | saved (callee-saved); s0 doubles as the frame pointer |
| r29 | gp | global pointer |
| r30 | sp | stack pointer, 8-byte aligned |
| r31 | lr | link register (`jal` writes it) |

Simulator `ecall` services (service number in `a7`): 0 = exit(a0),
1 = putchar(a0), 2 = print signed decimal(a0).

## How it was checked

Generated round-trip tests encode, decode, disassemble and re-assemble every
instruction with random operands. `tests/asm/alu.s` self-checks the edge
cases of the arithmetic semantics.
