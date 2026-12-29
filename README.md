# KPU: an original 32-bit RISC CPU with a spec-driven toolchain

KPU is a CPU architecture and toolchain built from scratch, in public, in
phases: ISA, functional simulator, cycle-level simulator, LLVM backend, an
AI-oriented vector/matrix extension, and finally RTL on an FPGA. See
[PLAN.md](PLAN.md).

**The core idea: one machine-readable ISA spec generates everything else.**
[`spec/kpu32.yaml`](spec/kpu32.yaml) describes the instruction formats,
encodings, operand types, assembly syntax, pseudo-instructions and, for each
instruction, a short formula for what it does, such as `rd = sra(ra, rb)`. From that
file:

| Generated or driven by the spec | Where |
|---|---|
| C++ decoder (mask/match tables), executor and disassembler | `build/gen/kpu_isa_gen.h`, `build/gen/kpu_exec_gen.inc` |
| Assembler and disassembler (Python, driven by the spec at runtime) | `tools/kpu_as.py`, `tools/kpu_dis.py` |
| Encode/decode/disassemble round-trip tests for every instruction | `tests/test_roundtrip.py` |
| ISA reference manual | [`docs/isa-reference.md`](docs/isa-reference.md) |
| LLVM TableGen `.td` files | Phase 3 |

The generator also checks the spec itself: fields must not overlap, every
encoding must be unique (no two instructions can match the same word), and
reserved bits must be zero.

## Status

Phase 1, in progress: base ISA, generator, assembler and functional
simulator.

## Quick start (Linux / WSL2)

```sh
sudo apt install build-essential cmake ninja-build python3 python3-yaml python3-openpyxl git
cmake -S . -B build -G Ninja
cmake --build build
ctest --test-dir build --output-on-failure

# assemble and run a program
python3 tools/kpu_as.py tests/asm/hello.s -o hello.bin
./build/sim/kpu-run hello.bin
./build/sim/kpu-run --trace hello.bin   # per-instruction trace
python3 tools/kpu_dis.py hello.bin      # disassemble
```

## Measuring performance

`--stats` writes two files per program into a run folder: `hello.json` has every
counter, and `hello.csv` has the condensed set used for comparisons.

```sh
./build/sim/kpu-run --stats=build/runs/a hello.bin
python3 tools/kpu_stats.py build/runs/a/hello.json                       # inspect every number
python3 tools/kpu_compare.py build/runs/a build/runs/b -o build/a_vs_b.xlsx  # compare two runs
```

The workbook shows run A, run B and the change between them, with live formulas.
Every statistic is defined in [`spec/stats.yaml`](spec/stats.yaml).

`python3 tools/kpu_report.py` runs all programs in `bench/` and adds the result to
[`reports/general-performance`](reports/general-performance), compared with the
previous run.

After editing the spec, run `cmake --build build --target docs` to refresh the
ISA reference. A test fails if it is out of date.

## The KPU32 base ISA at a glance

- 32 general-purpose 32-bit registers. `r0` always reads as zero.
- Fixed 32-bit instructions with the 6-bit major opcode in the top bits. All
  formats keep register fields in the same places where they can.
- The all-zero word is a guaranteed illegal instruction, so running into
  zeroed memory traps at once.
- 16-bit immediates. `lui` plus a zero-extending `ori` builds any 32-bit
  constant, so `%hi`/`%lo` need no carry fix-up.
- Natural alignment is required for loads, stores and the PC.

Full details are in the generated
[ISA reference](docs/isa-reference.md) and in
[docs/notes/0001-base-isa.md](docs/notes/0001-base-isa.md).

## Layout

```
spec/       ISA spec and statistics definitions (the single sources of truth)
tools/      generators, assembler, disassembler, statistics tools (Python)
sim/        kpu-run, the simulator (C++20)
bench/      benchmark programs that check their own results
reports/    performance reports
tests/      assembly test programs and generated round-trip tests
docs/notes/ short design notes, one per significant change
```

## License

[Apache-2.0](LICENSE)
