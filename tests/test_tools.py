#!/usr/bin/env python3
"""Assembler error handling and spec validation checks."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import kpuisa  # noqa: E402
from kpu_as import Assembler, AsmError  # noqa: E402

failures = 0


def check(cond: bool, what: str) -> None:
    global failures
    if not cond:
        print(f"FAIL: {what}")
        failures += 1


def asm_fails(src: str, needle: str) -> None:
    try:
        Assembler(kpuisa.load()).assemble(src)
    except AsmError as e:
        check(needle in str(e), f"{src!r}: error {e!r} should mention {needle!r}")
        return
    check(False, f"{src!r} should not assemble")


def words(src: str) -> list[int]:
    b, _, _ = Assembler(kpuisa.load()).assemble(src)
    return [int.from_bytes(b[i:i + 4], "little") for i in range(0, len(b), 4)]


def spec_fails(mutate, needle: str) -> None:
    raw = yaml.safe_load(kpuisa.DEFAULT_SPEC.read_text(encoding="utf-8"))
    mutate(raw)
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8") as fh:
        yaml.safe_dump(raw, fh)
        path = fh.name
    try:
        kpuisa.load(path)
    except kpuisa.SpecError as e:
        check(needle in str(e), f"spec error {e!r} should mention {needle!r}")
        return
    finally:
        Path(path).unlink()
    check(False, f"mutated spec should be rejected ({needle})")


def insn(raw, name):
    return next(i for i in raw["instructions"] if i["name"] == name)


# ---- assembler errors ----
asm_fails("addi a0, a0, 40000", "out of range")
asm_fails("andi a0, a0, -1", "out of range")
asm_fails("slli a0, a0, 32", "out of range")
asm_fails("add a0, a1, q9", "unknown register")
asm_fails("beq a0, a1, nowhere", "undefined symbol")
asm_fails("frob a0", "unknown instruction")
asm_fails("x: nop\nx: nop", "redefined")
asm_fails(".byte 1\nnop", "misaligned")

# ---- li / la sizing and values ----
spec = kpuisa.load()
check(len(words("li a0, 5")) == 1, "small li is one instruction")
check(len(words("li a0, 0xffff")) == 1, "li of uimm16 is one instruction")
check(len(words("li a0, 0x12345678")) == 2, "large li is two instructions")
check(len(words("li a0, later\nlater: nop")) == 3, "li of forward label is lui+ori")
check(spec.disassemble(words("li a0, -1")[0]) == "addi a0, zero, -1", "li -1")
lui, ori = words("li t0, -100000")
check(spec.disassemble(lui) == f"lui t0, {(-100000 >> 16) & 0xffff}", "li negative hi")
check(spec.disassemble(ori) == f"ori t0, t0, {-100000 & 0xffff}", "li negative lo")

# ---- spec validation ----
spec_fails(lambda r: insn(r, "sub")["enc"].update(func=0), "encoding conflict")
spec_fails(lambda r: insn(r, "add").update(bogus=1), "unknown keys")
spec_fails(lambda r: r["formats"]["R"]["fields"].update(func=[11, 0]), "overlaps")
spec_fails(lambda r: insn(r, "addi")["enc"].update(op=0x38), "reserved")
spec_fails(lambda r: insn(r, "add").update(syntax="{rd}, {ra}"), "neither encoded nor operands")

print("tools: OK" if not failures else f"tools: {failures} failure(s)")
sys.exit(1 if failures else 0)
