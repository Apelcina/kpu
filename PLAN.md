# KPU project plan

KPU is an original 32-bit RISC architecture with its own toolchain, built in
public in phases. It has one signature idea: **a single machine-readable ISA
spec (`spec/kpu32.yaml`) is the only source of truth.** The assembler,
disassembler, simulator decoder and executor, the reference docs and (later)
the LLVM TableGen definitions are all generated from it, or driven by it.

Everything here is designed from scratch for this project.

## Goals

- Show compiler work (LLVM backend), simulator work (functional and then
  cycle-level, with caches, TLB and counters) and ISA design in one coherent,
  reviewable codebase.
- Improve step by step: every change comes with a short design note in
  `docs/notes/`. CI runs the tests on every commit, and from Phase 2 it also
  records benchmark cycles, IPC and hit rates, so progress over time is
  visible.
- Keep each phase demoable on its own. Phase 1 is meant to be shown early.

## Phases

| # | Phase | Deliverable | Rough size |
|---|-------|-------------|------------|
| 1 | ISA spec, generator, assembler, functional simulator | Hand-written assembly programs run on `kpu-sim`; encoding round-trip tests are generated from the spec | 4-6 weeks at 10-15 h/week |
| 2 | Cycle-level simulator | 5-stage in-order pipeline with hazards and forwarding, I/D caches, TLB, branch predictor, performance counters, and a per-commit stats history in CI | 6-8 weeks |
| 3 | LLVM backend | TableGen generated from the spec, MC layer (asm/disasm/ELF), codegen for C, compiling and running CoreMark- and Embench-style benchmarks | 10-12 weeks |
| 4 | AI extension | Vector dot product, int8/bf16 MAC, a small matrix tile unit; intrinsics first, then compiler use; matmul and small NN kernels with measured speedups | 8-10 weeks |
| 5 | RTL | SystemVerilog core verified against the simulator (lock-step trace compare) with Verilator; runs on a low-cost FPGA | open-ended |
| - | Optional | MLIR path that lowers a tiny model to the matrix instructions | - |

## Phase 1 breakdown

1. [x] Repo, plan, spec format (YAML), generator skeleton, simulator skeleton,
   first test program.
2. [x] Complete the base ISA in the spec: ALU, mul/div,
   load/store, branches, jumps, `ecall`/`ebreak`.
3. [x] Spec validation: field overlap, encoding conflicts, reserved bits.
4. [x] Generated C++ decoder, executor and disassembler.
5. [x] Assembler: labels, expressions, `%hi`/`%lo`, data directives, spec-defined
   pseudo-instructions.
6. [x] Tests: generated encode/decode/disassemble round trip for every
   instruction; self-checking ALU edge-case program; hello and fib programs.
7. [ ] Generated ISA reference (`docs/isa-reference.md`), checked in CI so it
   stays current.
8. [ ] Demo programs: string functions, sorting, a small recursive program
   (calling convention).
9. [ ] Write up: README walkthrough, design note on the encoding choices, and a
   short post.

**Phase 1 is done when** `cmake --build` plus `ctest` pass in CI, and the
generated docs, assembler and simulator all come from one spec edit. One demo:
add a new instruction to the YAML and it appears in the assembler,
disassembler, simulator and docs without hand-written changes besides its
semantics line.

## Non-goals (for now)

- Privileged architecture, interrupts and virtual memory. They come with the
  TLB in Phase 2, kept minimal.
- Compressed instructions or variable-length encoding.
- A C++ assembler. The Python one is temporary; LLVM MC replaces it in Phase 3.

## Conventions

- C++20 for the simulator. Python 3 (with PyYAML) for tools.
- Development on Linux (WSL2 Ubuntu locally, `ubuntu-latest` in CI).
- One design note per significant change: `docs/notes/NNNN-title.md`, covering
  the problem, the options, the decision and how it was measured.
