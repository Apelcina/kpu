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
asm_fails(".space", "number of arguments")
asm_fails(".word", "number of arguments")
asm_fails("nop\n.space -4", "negative")
asm_fails(".space 4, 256", "not a byte")
asm_fails("foo: nop\n.equ foo, 99", "redefined")
asm_fails("a0: nop", "register name")
asm_fails(".data\n.word 1", "unsupported directive")
asm_fails('.ascii "\\x"', "bad string")
asm_fails("beq a0, a1, far\n.space 200000\nfar: nop", "out of range")

# ---- data directives ----
image, _, _ = Assembler(kpuisa.load()).assemble(".space 3, 0xff\n.balign 4\n.half -2\n.byte 'A', 1")
check(image == bytes([255, 255, 255, 0, 0xFE, 0xFF, 65, 1]), f"data directives gave {image!r}")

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

# ---- instruction formulas ----
def sem_fails(name: str, sem: str, needle: str) -> None:
    spec_fails(lambda r: insn(r, name).update(sem=sem), needle)


sem_fails("add", "rd = ra +", "cannot parse")
sem_fails("add", "", "empty")
sem_fails("add", "W(rd, R(ra) + R(rb));", "unknown operation")  # the old C++ form
sem_fails("add", "rd = ra + rc", "not an operand")
sem_fails("add", "rd = ra + imm", "not an operand")
sem_fails("add", "rd = ra + ra", "does not use ['rb']")
sem_fails("add", "rd = ra / rb", "not allowed")
sem_fails("add", "rd = ra + -rb", "not allowed")
sem_fails("add", "rd = ra + rb + 0x100000000", "not a 32-bit number")
sem_fails("add", "rd = ra + rb + True", "not a 32-bit number")
sem_fails("add", "rd = sra(ra)", "takes 2")
sem_fails("add", "rd = frob(ra, rb)", "unknown operation")
sem_fails("add", "ra + rb", "not allowed")
sem_fails("add", "sll(ra, rb)", "not used")
sem_fails("add", "rd = ra; rd = rb", "written twice")
sem_fails("add", "rd = store32(ra, rb)", "gives no value")
sem_fails("add", "rd = load32(ra + rb)", "class 'alu' does not match")
sem_fails("addi", "imm = ra; rd = ra", "cannot be written")
sem_fails("addi", "rd = pc + imm + ra", "PC-relative")
sem_fails("lw", "rd = load32(ra + imm) + load32(ra)", "more than one load")
sem_fails("sw", "store32(ra + imm, rb); ra = ra + 4", "must stand alone")
sem_fails("beq", "if ra: pc = pc + imm; rb = ra", "must be a comparison")
sem_fails("beq", "if ra - rb: pc = pc + imm", "must be a comparison")
sem_fails("beq", "if eq(ra, rb): pc = pc + imm\nelse: pc = ra", "else is not supported")
sem_fails("beq", "pc = pc + imm + ra + rb", "class 'branch' does not match")
sem_fails("beq", "if eq(ra, rb): pc = imm", "PC-relative")

jalr = spec.by_name["jalr"].sem
check((jalr.reads, jalr.writes) == ({"pc", "ra", "imm"}, {"rd", "pc"}), "registers jalr reads and writes")
ecall = spec.by_name["ecall"].sem
check((ecall.reads, ecall.writes) == ({"a7", "a0"}, set()), "registers ecall reads and writes")
blt = spec.by_name["blt"].sem
check((blt.reads, blt.writes) == ({"pc", "ra", "rb", "imm"}, {"pc"}), "registers blt reads and writes")

# ---- spec validation ----
spec_fails(lambda r: insn(r, "sub")["enc"].update(func=0), "encoding conflict")
spec_fails(lambda r: insn(r, "add").update(bogus=1), "unknown keys")
spec_fails(lambda r: insn(r, "add").update({"class": "bogus"}), "unknown class")
spec_fails(lambda r: r["formats"]["R"]["fields"].update(func=[11, 0]), "overlaps")
spec_fails(lambda r: insn(r, "addi")["enc"].update(op=0x38), "reserved")
spec_fails(lambda r: insn(r, "add").update(syntax="{rd}, {ra}"), "neither encoded nor operands")

spec_fails(lambda r: r["registers"]["aliases"].update(fp=99), "out of range")
spec_fails(lambda r: r["registers"]["names"].update({5: "a0"}), "already taken")
spec_fails(lambda r: r["registers"].update(alias={}), "unknown keys")
spec_fails(lambda r: r["isa"].update(xlenn=3), "unknown keys")
spec_fails(lambda r: r["formats"]["R"]["fields"].update(rb=[15, 12], func=[11, 0]), "does not address")
spec_fails(lambda r: r["immediates"]["pcrel16"].update(scale=0), "power of two")
spec_fails(lambda r: r["pseudos"][0].update(expand=["bogus zero"]), "unknown instruction")
spec_fails(lambda r: r["pseudos"][1].update(expand=["or {rd}, {zz}, zero"]), "unknown operands")
spec_fails(lambda r: r["pseudos"].append(dict(r["pseudos"][0])), "duplicate name")

print("tools: OK" if not failures else f"tools: {failures} failure(s)")
sys.exit(1 if failures else 0)
