"""The formulas that say what each instruction does (`sem` in the ISA spec).

A formula is one or more statements separated by `;`:
  rd = ra + imm                          write a register
  pc = pc + imm                          jump
  if lt_s(ra, rb): pc = pc + imm         do it only if the comparison holds
  store32(ra + imm, rb)                  write memory
Names are the instruction's own operands (rd, ra, rb, imm), `pc` (the address of this
instruction) and registers by ABI name (lr). Every value is 32 bits and wraps around.
All values are read before anything is written, so `rd = pc + 4; pc = ra + imm` is
right even when rd and ra are the same register.

The syntax is a small subset of Python's, so Python's own parser reads it. The result
is a tree that any generator can use: the C++ one today, LLVM patterns later.
"""

from __future__ import annotations

import ast
from collections.abc import Collection, Iterator
from dataclasses import dataclass
from typing import Union


class FormulaError(Exception):
    pass


@dataclass(frozen=True)
class OpInfo:
    kind: str   # value, compare, load, store or system
    arity: int
    desc: str


# Symbols and the C++ operator of the same meaning are identical.
SYMBOLS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.BitAnd: "&", ast.BitOr: "|", ast.BitXor: "^"}

# In the C++ simulator each named operation is a function of the same name: in
# sim/include/kpu/ops.h, or a member of Cpu for memory and system operations.
OPS = {
    "sll": OpInfo("value", 2, "shift left; the amount is taken mod 32"),
    "srl": OpInfo("value", 2, "shift right, filling with zeros; the amount is taken mod 32"),
    "sra": OpInfo("value", 2, "shift right, copying the sign bit; the amount is taken mod 32"),
    "mulh_s": OpInfo("value", 2, "high 32 bits of the signed 64-bit product"),
    "mulh_u": OpInfo("value", 2, "high 32 bits of the unsigned 64-bit product"),
    "div_s": OpInfo("value", 2, "signed division, toward zero; x / 0 = -1, INT_MIN / -1 = INT_MIN"),
    "div_u": OpInfo("value", 2, "unsigned division; x / 0 = 0xFFFFFFFF"),
    "rem_s": OpInfo("value", 2, "signed remainder; x % 0 = x, INT_MIN % -1 = 0"),
    "rem_u": OpInfo("value", 2, "unsigned remainder; x % 0 = x"),
    "eq": OpInfo("compare", 2, "1 if equal, else 0"),
    "ne": OpInfo("compare", 2, "1 if not equal, else 0"),
    "lt_s": OpInfo("compare", 2, "1 if less than, signed, else 0"),
    "lt_u": OpInfo("compare", 2, "1 if less than, unsigned, else 0"),
    "ge_s": OpInfo("compare", 2, "1 if greater or equal, signed, else 0"),
    "ge_u": OpInfo("compare", 2, "1 if greater or equal, unsigned, else 0"),
    "load8_s": OpInfo("load", 1, "byte at an address, sign-extended"),
    "load8_u": OpInfo("load", 1, "byte at an address, zero-extended"),
    "load16_s": OpInfo("load", 1, "halfword at an address, sign-extended"),
    "load16_u": OpInfo("load", 1, "halfword at an address, zero-extended"),
    "load32": OpInfo("load", 1, "word at an address"),
    "store8": OpInfo("store", 2, "write the low byte of a value to an address"),
    "store16": OpInfo("store", 2, "write the low halfword of a value to an address"),
    "store32": OpInfo("store", 2, "write a value to an address"),
    "ecall": OpInfo("system", 2, "environment call: service number, argument"),
    "ebreak": OpInfo("system", 0, "stop at a breakpoint"),
}


@dataclass(frozen=True)
class Name:
    """An operand (rd, ra, rb, imm), `pc`, or a register by its ABI name."""
    name: str


@dataclass(frozen=True)
class Const:
    value: int


@dataclass(frozen=True)
class Op:
    name: str  # a symbol or a key of OPS
    args: tuple["Expr", ...]


Expr = Union[Name, Const, Op]


@dataclass(frozen=True)
class Assign:
    target: str  # a register operand, a register by ABI name, or pc
    value: Expr


@dataclass(frozen=True)
class Formula:
    text: str
    effects: tuple[Assign | Op, ...]  # an Op here is a store or system operation
    condition: Op | None = None       # applies to every effect

    def exprs(self) -> Iterator[Expr]:
        """Every value the formula reads, including those inside others."""
        todo: list[Expr] = [self.condition] if self.condition else []
        for e in self.effects:
            todo += [e.value] if isinstance(e, Assign) else e.args
        while todo:
            e = todo.pop()
            yield e
            if isinstance(e, Op):
                todo += e.args

    def kinds(self) -> set[str]:
        """Kinds of every named operation used."""
        used = [e for e in self.exprs() if isinstance(e, Op)] + [e for e in self.effects if isinstance(e, Op)]
        return {OPS[o.name].kind for o in used if o.name in OPS}

    @property
    def reads(self) -> set[str]:
        """Names read: operands, ABI names of registers, imm and pc."""
        return {e.name for e in self.exprs() if isinstance(e, Name)}

    @property
    def writes(self) -> set[str]:
        """Names written: register operands, ABI names of registers and pc."""
        return {e.target for e in self.effects if isinstance(e, Assign)}


def parse(text: str, operands: Collection[str], registers: Collection[str]) -> Formula:
    """operands: this instruction's rd/ra/rb/imm; registers: ABI names."""
    try:
        body = ast.parse(text).body
    except (SyntaxError, ValueError):
        raise FormulaError(f"cannot parse {text!r}") from None
    if not body:
        raise FormulaError("the formula is empty")

    def fail(node: ast.AST, why: str):
        raise FormulaError(f"{why}: {ast.unparse(node)!r}")

    def expr(node: ast.AST) -> Expr:
        if isinstance(node, ast.Name):
            if node.id != "pc" and node.id not in operands and node.id not in registers:
                fail(node, "not an operand, a register or pc")
            return Name(node.id)
        if isinstance(node, ast.Constant):
            if type(node.value) is not int or not 0 <= node.value < 1 << 32:
                fail(node, "not a 32-bit number")
            return Const(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in SYMBOLS:
            return Op(SYMBOLS[type(node.op)], (expr(node.left), expr(node.right)))
        if isinstance(node, ast.Call):
            op = operation(node)
            if OPS[op.name].kind in ("store", "system"):
                fail(node, "gives no value")
            return op
        fail(node, "not allowed in a formula")

    def operation(node: ast.Call) -> Op:
        name = node.func.id if isinstance(node.func, ast.Name) else ""
        if name not in OPS or node.keywords:
            fail(node, "unknown operation")
        if len(node.args) != OPS[name].arity:
            fail(node, f"{name} takes {OPS[name].arity} value(s)")
        return Op(name, tuple(map(expr, node.args)))

    condition = None
    if len(body) == 1 and isinstance(body[0], ast.If):
        if body[0].orelse:
            fail(body[0], "else is not supported")
        condition = expr(body[0].test)
        if not isinstance(condition, Op) or condition.name not in OPS or OPS[condition.name].kind != "compare":
            fail(body[0].test, "the condition must be a comparison")
        body = body[0].body

    effects: list[Assign | Op] = []
    for node in body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            target = expr(node.targets[0])
            if target.name == "imm":
                fail(node, "imm cannot be written")
            effects.append(Assign(target.name, expr(node.value)))
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            op = operation(node.value)
            if OPS[op.name].kind not in ("store", "system"):
                fail(node, "the value is not used")
            effects.append(op)
        else:
            fail(node, "not allowed in a formula")

    # One instruction must not half happen: a store can trap, so nothing may go with it.
    if len(effects) > 1 and any(isinstance(e, Op) for e in effects):
        raise FormulaError(f"a store or system operation must stand alone: {text!r}")
    formula = Formula(text, tuple(effects), condition)
    if len(formula.writes) != len([e for e in effects if isinstance(e, Assign)]):
        raise FormulaError(f"written twice: {text!r}")
    if sum(isinstance(e, Op) and e.name in OPS and OPS[e.name].kind == "load" for e in formula.exprs()) > 1:
        raise FormulaError(f"more than one load: {text!r}")
    return formula
