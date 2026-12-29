# KPU project plan

KPU is an original 32-bit RISC architecture with its own toolchain, built in
public in phases. It has one signature idea: **a single machine-readable ISA
spec (`spec/kpu32.yaml`) is the only source of truth.** The assembler,
disassembler, simulator decoder and executor, the reference docs and (later)
the LLVM TableGen definitions are all generated from it, or driven by it.

Everything here is designed from scratch for this project.

## Target application

A creepy clock: **it stares at you, but only when you are not looking.** Look at it and
it is an ordinary clock. Look away and, after a random pause, its eyes turn to you.
Look back and they return to normal before you are sure of what you saw.

- A small camera finds a face, where it is, and whether it is turned toward the clock.
  Head direction is enough; eye gaze needs far more pixels per face.
- One small int8 neural network runs over a low-resolution grayscale frame. It is
  trained on a PC; KPU only runs it.
- The eyes are drawn on small screens, because motors would be heard.
- Noticing that someone looked back must be fast; turning toward them can be slow. When
  the face is lost, the eyes stay on the last place it was seen.
- Version 1 handles one person. A later version follows several, and stares at whoever
  is not looking.
- Images never leave the clock.
- Starting goal: 10 frames per second on a low-cost FPGA. The network size, clock
  frequency and goal are assumptions until the int8 kernel and the network have been
  measured.
- The camera, screens, serial port and timer are memory-mapped devices. The simulator
  models the same interface, so one program runs on both.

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
| 1 | ISA spec, generator, assembler, functional simulator | Hand-written assembly programs run on `kpu-run`; encoding round-trip tests are generated from the spec | 4-6 weeks at 10-15 h/week |
| 2 | Cycle-level simulator | 5-stage in-order pipeline with hazards and forwarding, I/D caches, TLB, branch predictor, performance counters, and a per-commit stats history in CI | 6-8 weeks |
| 3 | LLVM backend | TableGen generated from the spec, MC layer (asm/disasm/ELF), codegen for C, compiling and running CoreMark- and Embench-style benchmarks | 10-12 weeks |
| 4 | AI extension | int8 dot product, then rescale-and-clamp, then wider vectors; a matrix unit only if measurements justify it. Intrinsics first, then compiler use; the clock's network running with measured speedups | 8-10 weeks |
| 5 | RTL | SystemVerilog core verified against the simulator (lock-step trace compare) with Verilator; runs the clock on a low-cost FPGA | open-ended |
| - | Optional | MLIR path that lowers a tiny model to the matrix instructions | - |

## Performance reports

`tools/kpu_report.py` runs the benchmarks and compares the result with the previous
report. These reports are committed, under `reports/general-performance/`. The first
one is the starting point; weekly reports begin later. Other comparisons are made when wanted, for example
before and after a large change, and are not committed.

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
7. [x] Generated ISA reference (`docs/isa-reference.md`), checked in CI so it
   stays current.
8. [x] Demo programs: string functions, sorting, a small recursive program
   (calling convention). They are also the benchmarks, in `bench/`.
9. [ ] Write up: README walkthrough, design note on the encoding choices, and a
   short post.

**Phase 1 is done when** `cmake --build` plus `ctest` pass in CI, and the
generated docs, assembler and simulator all come from one spec edit. One demo:
add a new instruction to the YAML and it appears in the assembler,
disassembler, simulator and docs without hand-written changes besides its
formula.

## Non-goals (for now)

- Privileged architecture, interrupts and virtual memory. They come with the
  TLB in Phase 2, kept minimal.
- Compressed instructions or variable-length encoding.
- A C++ assembler. The Python one is temporary; LLVM MC replaces it in Phase 3.

## Engineering standards

A green test run is evidence, not the goal.

1. **Fix causes, not symptoms.** No special cases that exist only to make a test
   pass, and no weakening a test to match the code.
2. **Fail loudly.** Tools reject input they do not support, with a clear message.
   They never ignore or guess.
3. **State each fact once.** Encodings, register numbers and names come from the
   spec. Nothing else repeats them.
4. **Check against something independent.** Tools that share the spec also share
   its mistakes, so tests include hand-worked encodings and expected results.
5. **Test failures too.** Traps, bad input and limits get tests. Every
   instruction must be executed by a test program, and CI enforces it.
6. **Measure before adding hardware.** Each new instruction or unit needs a
   recorded before-and-after result, or it is removed.
7. **Write down shortcuts.** A temporary choice is listed below with the point at
   which it must be replaced.

### Known temporary choices

| Choice | Why it is not final | Replace by |
|---|---|---|
| One register file, operands named `rd`/`ra`/`rb` | Vector registers need more | Before the AI extension |
| `ecall` services for output and exit | Real hardware needs memory-mapped devices | Before the FPGA phase |
| Flat binary, one source file, no sections | Compiled programs need ELF and a linker | LLVM backend |

## Conventions

- C++20 for the simulator. Python 3 (with PyYAML) for tools.
- Development on Linux (WSL2 Ubuntu locally, `ubuntu-latest` in CI).
- One design note per significant change: `docs/notes/NNNN-title.md`, covering
  the problem, the options, the decision and how it was measured.
