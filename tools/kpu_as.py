#!/usr/bin/env python3
"""KPU assembler, driven entirely by the ISA spec.

Two passes over the source: pass 1 expands pseudo-instructions, fixes the size
of every statement and assigns label addresses; pass 2 evaluates expressions
and encodes. Output is a flat little-endian binary loaded at address 0.

Syntax:
  label:                      labels (several per line allowed)
  add a0, a1, a2              instructions, operands as in the spec's `syntax`
  lw  t0, 8(sp)
  li  a0, 0x12345678          load any 32-bit constant (1 or 2 instructions)
  la  a0, msg                 load an address (lui + ori)
  # comment, // comment
Expressions: integers (dec, 0x, 0b, 'c'), symbols, + - * / << >> & | ^ ~ ( ),
  %hi(x) = bits 31:16 of x, %lo(x) = bits 15:0 of x.
Directives: .word .half .byte .ascii .asciz/.string .space n[, fill] .balign
  .p2align
  .equ/.set (each name once); .text .globl .global are accepted and ignored.
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import kpuisa

SYMBOL_RE = re.compile(r"[A-Za-z_.$][\w.$]*")
LABEL_RE = re.compile(r"^\s*([A-Za-z_.$][\w.$]*)\s*:(?!:)")
REG_PLACEHOLDERS = ("rd", "ra", "rb")
# Harmless in a single-file flat image. Section directives other than .text are
# rejected, because ignoring them would put data somewhere unexpected.
IGNORED_DIRECTIVES = {".text", ".globl", ".global"}
# directive -> (min, max) argument count; None = no limit
DIRECTIVE_ARGS = {
    ".equ": (2, 2), ".set": (2, 2), ".word": (1, None), ".half": (1, None), ".byte": (1, None),
    ".ascii": (1, None), ".asciz": (1, None), ".string": (1, None),
    ".space": (1, 2), ".balign": (1, 1), ".p2align": (1, 1),
}


class AsmError(Exception):
    pass


class Undefined(AsmError):
    pass


# --------------------------------------------------------------------------
# expressions
# --------------------------------------------------------------------------

TOKEN_RE = re.compile(r"""
    \s*(?:
      (?P<num>0[xX][0-9a-fA-F_]+|0[bB][01_]+|\d+)
    | (?P<chr>'(?:\\.|[^'\\])')
    | (?P<fn>%hi|%lo)
    | (?P<id>[A-Za-z_.$][\w.$]*)
    | (?P<op><<|>>|[-+*/&|^~()])
    )""", re.VERBOSE)


def tokenize(s: str) -> list[tuple[str, str]]:
    pos, toks = 0, []
    s = s.rstrip()
    while pos < len(s):
        m = TOKEN_RE.match(s, pos)
        if not m or m.end() == pos:
            raise AsmError(f"bad expression near {s[pos:]!r}")
        pos = m.end()
        kind = m.lastgroup
        toks.append((kind, m.group(kind)))
    return toks


class ExprParser:
    # precedence, low to high
    BINOPS = [("|",), ("^",), ("&",), ("<<", ">>"), ("+", "-"), ("*", "/")]

    def __init__(self, text: str, symbols: dict[str, int]):
        self.toks = tokenize(text)
        self.i = 0
        self.symbols = symbols
        if not self.toks:
            raise AsmError("empty expression")

    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else (None, None)

    def take(self):
        t = self.peek()
        self.i += 1
        return t

    def parse(self) -> int:
        v = self.binary(0)
        if self.i != len(self.toks):
            raise AsmError(f"unexpected {self.peek()[1]!r} in expression")
        return v

    def binary(self, level: int) -> int:
        if level == len(self.BINOPS):
            return self.unary()
        v = self.binary(level + 1)
        while self.peek()[0] == "op" and self.peek()[1] in self.BINOPS[level]:
            op = self.take()[1]
            r = self.binary(level + 1)
            if op == "|": v |= r
            elif op == "^": v ^= r
            elif op == "&": v &= r
            elif op == "<<": v <<= r
            elif op == ">>": v >>= r
            elif op == "+": v += r
            elif op == "-": v -= r
            elif op == "*": v *= r
            elif op == "/":
                if r == 0:
                    raise AsmError("division by zero in expression")
                q = abs(v) // abs(r)
                v = q if (v < 0) == (r < 0) else -q
        return v

    def unary(self) -> int:
        kind, val = self.peek()
        if kind == "op" and val in "-+~":
            self.take()
            v = self.unary()
            return -v if val == "-" else (~v if val == "~" else v)
        return self.primary()

    def primary(self) -> int:
        kind, val = self.take()
        if kind == "num":
            return int(val.replace("_", ""), 0)
        if kind == "chr":
            return ord(ast.literal_eval(val))
        if kind == "id":
            if val not in self.symbols:
                raise Undefined(f"undefined symbol {val!r}")
            return self.symbols[val]
        if kind == "fn":
            if self.take() != ("op", "("):
                raise AsmError(f"{val} needs parentheses")
            v = self.binary(0)
            if self.take() != ("op", ")"):
                raise AsmError(f"missing ) after {val}(")
            return (v >> 16) & 0xFFFF if val == "%hi" else v & 0xFFFF
        if (kind, val) == ("op", "("):
            v = self.binary(0)
            if self.take() != ("op", ")"):
                raise AsmError("missing )")
            return v
        raise AsmError(f"unexpected {val!r} in expression")


def evaluate(text: str, symbols: dict[str, int]) -> int:
    return ExprParser(text, symbols).parse()


# --------------------------------------------------------------------------
# source handling
# --------------------------------------------------------------------------

def strip_comment(line: str) -> str:
    out, i, quote = [], 0, None
    while i < len(line):
        c = line[i]
        if quote:
            out.append(c)
            if c == "\\" and i + 1 < len(line):
                out.append(line[i + 1])
                i += 1
            elif c == quote:
                quote = None
        elif c in "\"'":
            quote = c
            out.append(c)
        elif c == "#" or line.startswith("//", i):
            break
        else:
            out.append(c)
        i += 1
    return "".join(out).strip()


def split_mnemonic(line: str) -> tuple[str, str]:
    parts = line.strip().split(None, 1)
    return (parts[0], parts[1] if len(parts) > 1 else "") if parts else ("", "")


def split_args(s: str) -> list[str]:
    """Split on commas outside quotes and parentheses."""
    args, cur, depth, quote, i = [], [], 0, None, 0
    while i < len(s):
        c = s[i]
        if quote:
            cur.append(c)
            if c == "\\" and i + 1 < len(s):
                cur.append(s[i + 1])
                i += 1
            elif c == quote:
                quote = None
        elif c in "\"'":
            quote = c
            cur.append(c)
        elif c == "(":
            depth += 1
            cur.append(c)
        elif c == ")":
            depth -= 1
            cur.append(c)
        elif c == "," and depth == 0:
            args.append("".join(cur).strip())
            cur = []
        else:
            cur.append(c)
        i += 1
    if cur or args:
        args.append("".join(cur).strip())
    return args


def syntax_regex(syntax: str) -> re.Pattern:
    parts = kpuisa.PLACEHOLDER_RE.split(syntax)
    rx = r"^\s*"
    for i, p in enumerate(parts):
        if i % 2 == 0:
            for ch in p:
                rx += r"\s*" if ch.isspace() else r"\s*" + re.escape(ch) + r"\s*"
        elif p in REG_PLACEHOLDERS:
            rx += rf"(?P<{p}>[A-Za-z_$][\w$]*)"
        else:
            rx += rf"(?P<{p}>.+?)"
    return re.compile(rx + r"\s*$")


@dataclass
class Stmt:
    lineno: int
    source: str
    kind: str                     # 'insn' | 'data' | 'align' | 'space'
    addr: int = 0
    size: int = 0
    lines: list[str] = field(default_factory=list)   # expanded real instructions
    directive: str = ""
    args: list[str] = field(default_factory=list)


class Assembler:
    def __init__(self, spec: kpuisa.Spec):
        self.spec = spec
        self.insn_rx = {i.name: syntax_regex(i.syntax) for i in spec.instructions}
        self.pseudos = {p.name: (syntax_regex(p.syntax), p.expand) for p in spec.pseudos}

    # ---- single instruction ----
    def reg(self, name: str) -> int:
        n = self.spec.reg_lookup.get(name)
        if n is None:
            raise AsmError(f"unknown register {name!r}")
        return n

    def encode(self, line: str, pc: int, symbols: dict[str, int]) -> int:
        mnem, rest = split_mnemonic(line)
        insn = self.spec.by_name.get(mnem.lower())
        if insn is None:
            raise AsmError(f"unknown instruction {mnem!r}")
        m = self.insn_rx[insn.name].match(rest)
        if not m:
            raise AsmError(f"bad operands for {insn.name}: expected '{insn.syntax}', got {rest.strip()!r}")
        values = {}
        for op in insn.operands:
            text = m.group(op)
            if op == "imm":
                v = evaluate(text, symbols)
                k = insn.imm
                if k.pcrel:
                    # offsets wrap around the 32-bit address space
                    v = ((v - pc + (1 << 31)) % (1 << 32)) - (1 << 31)
                    if v % k.scale:
                        raise AsmError(f"{insn.name}: target offset {v} is not a multiple of {k.scale}")
                raw = v // k.scale if k.scale != 1 else v
                if not k.min <= raw <= k.max:
                    what = "offset" if k.pcrel else "immediate"
                    raise AsmError(f"{insn.name}: {what} {v} out of range for {k.name}")
                values["imm"] = raw
            else:
                values[op] = self.reg(text)
        return insn.encode(values)

    def expand(self, line: str, symbols: dict[str, int], depth: int = 0) -> list[str]:
        """Expand pseudos/li into real instruction lines (pass 1, size fixed here)."""
        if depth > 8:
            raise AsmError("pseudo-instruction expansion too deep")
        mnem, rest = split_mnemonic(line)
        mnem = mnem.lower()
        if mnem in self.spec.by_name:
            return [f"{mnem} {rest}".strip()]
        if mnem == "li":
            args = split_args(rest)
            if len(args) != 2:
                raise AsmError("li expects: li rd, value")
            rd, expr = args
            try:
                v = evaluate(expr, symbols)
                if not -(1 << 31) <= v < (1 << 32):
                    raise AsmError(f"li: value {v} does not fit in 32 bits")
                if -0x8000 <= v <= 0x7FFF:
                    return [f"addi {rd}, zero, {v}"]
                if 0 <= v <= 0xFFFF:
                    return [f"ori {rd}, zero, {v}"]
            except Undefined:
                pass
            return [f"lui {rd}, %hi({expr})", f"ori {rd}, {rd}, %lo({expr})"]
        if mnem in self.pseudos:
            rx, templates = self.pseudos[mnem]
            m = rx.match(rest)
            if not m:
                raise AsmError(f"bad operands for pseudo {mnem}")
            out = []
            for t in templates:
                filled = kpuisa.PLACEHOLDER_RE.sub(lambda g: m.group(g.group(1)).strip(), t)
                out += self.expand(filled, symbols, depth + 1)
            return out
        raise AsmError(f"unknown instruction {mnem!r}")

    def define(self, symbols: dict[str, int], name: str, value: int) -> None:
        if not SYMBOL_RE.fullmatch(name):
            raise AsmError(f"bad symbol name {name!r}")
        if name in self.spec.reg_lookup:
            raise AsmError(f"symbol {name!r} is a register name")
        if name in symbols:
            raise AsmError(f"symbol {name!r} redefined")
        symbols[name] = value

    # ---- whole file ----
    def assemble(self, text: str) -> tuple[bytes, dict[str, int], list[Stmt]]:
        symbols: dict[str, int] = {}
        stmts: list[Stmt] = []
        pc = 0
        # pass 1
        for lineno, raw in enumerate(text.splitlines(), 1):
            try:
                line = strip_comment(raw)
                while (m := LABEL_RE.match(line)):
                    self.define(symbols, m.group(1), pc)
                    line = line[m.end():].strip()
                if not line:
                    continue
                word, rest = split_mnemonic(line)
                word = word.lower()
                if word.startswith("."):
                    args = split_args(rest)
                    if word in IGNORED_DIRECTIVES:
                        continue
                    if word not in DIRECTIVE_ARGS:
                        raise AsmError(f"unknown or unsupported directive {word}")
                    lo, hi = DIRECTIVE_ARGS[word]
                    if len(args) < lo or (hi is not None and len(args) > hi):
                        raise AsmError(f"wrong number of arguments for {word}")
                    if word in (".equ", ".set"):
                        self.define(symbols, args[0], evaluate(args[1], symbols))
                        continue
                    st = Stmt(lineno, raw, "data", directive=word, args=args)
                    if word == ".word":
                        st.size = 4 * len(args)
                    elif word == ".half":
                        st.size = 2 * len(args)
                    elif word == ".byte":
                        st.size = len(args)
                    elif word in (".ascii", ".asciz", ".string"):
                        st.args = [self.string(a) + (b"\0" if word != ".ascii" else b"") for a in args]
                        st.size = sum(len(a) for a in st.args)
                    elif word == ".space":
                        st.kind = "space"
                        st.size = evaluate(args[0], symbols)
                        if st.size < 0:
                            raise AsmError(".space size is negative")
                    elif word in (".balign", ".p2align"):
                        st.kind = "align"
                        n = evaluate(args[0], symbols)
                        if not 0 <= n <= 1 << 16 or (word == ".p2align" and n > 16):
                            raise AsmError("alignment out of range")
                        align = n if word == ".balign" else 1 << n
                        if align <= 0 or align & (align - 1):
                            raise AsmError("alignment must be a power of two")
                        st.size = (-pc) % align
                    if word in (".word", ".half") and pc % (4 if word == ".word" else 2):
                        raise AsmError(f"{word} at misaligned address 0x{pc:x}")
                else:
                    if pc % 4:
                        raise AsmError(f"instruction at misaligned address 0x{pc:x} (add .balign 4)")
                    st = Stmt(lineno, raw, "insn")
                    st.lines = self.expand(line, symbols)
                    st.size = 4 * len(st.lines)
                st.addr = pc
                pc += st.size
                stmts.append(st)
            except AsmError as e:
                raise AsmError(f"line {lineno}: {e}") from None

        # pass 2
        out = bytearray(pc)
        for st in stmts:
            try:
                a = st.addr
                if st.kind == "insn":
                    for i, ln in enumerate(st.lines):
                        w = self.encode(ln, a + 4 * i, symbols)
                        out[a + 4 * i:a + 4 * i + 4] = w.to_bytes(4, "little")
                elif st.kind == "data":
                    if st.directive in (".ascii", ".asciz", ".string"):
                        for b in st.args:
                            out[a:a + len(b)] = b
                            a += len(b)
                    else:
                        n = {".word": 4, ".half": 2, ".byte": 1}[st.directive]
                        for arg in st.args:
                            v = evaluate(arg, symbols)
                            if not -(1 << (8 * n - 1)) <= v < (1 << (8 * n)):
                                raise AsmError(f"value {v} does not fit in {st.directive}")
                            out[a:a + n] = (v & ((1 << (8 * n)) - 1)).to_bytes(n, "little")
                            a += n
                elif st.kind == "space" and len(st.args) == 2:
                    fill = evaluate(st.args[1], symbols)
                    if not 0 <= fill <= 0xFF:
                        raise AsmError(f".space fill {fill} is not a byte")
                    out[a:a + st.size] = bytes([fill]) * st.size
                # otherwise 'space' and 'align' leave zeros
            except AsmError as e:
                raise AsmError(f"line {st.lineno}: {e}") from None
        return bytes(out), symbols, stmts

    @staticmethod
    def string(arg: str) -> bytes:
        if len(arg) < 2 or arg[0] != '"' or arg[-1] != '"':
            raise AsmError(f"expected a quoted string, got {arg!r}")
        try:
            return ast.literal_eval(arg).encode("utf-8")
        except (SyntaxError, ValueError):
            raise AsmError(f"bad string {arg}") from None


def main() -> int:
    ap = argparse.ArgumentParser(description="KPU assembler")
    ap.add_argument("input")
    ap.add_argument("-o", "--output", help="output binary (default: input with .bin)")
    ap.add_argument("-l", "--listing", action="store_true", help="print a listing to stdout")
    ap.add_argument("--spec", default=str(kpuisa.DEFAULT_SPEC))
    args = ap.parse_args()

    try:
        spec = kpuisa.load(args.spec)
    except kpuisa.SpecError as e:
        print(f"{args.spec}: spec error: {e}", file=sys.stderr)
        return 1
    src = Path(args.input)
    try:
        binary, symbols, stmts = Assembler(spec).assemble(src.read_text(encoding="utf-8"))
    except AsmError as e:
        print(f"{src}:{e}", file=sys.stderr)
        return 1
    out = Path(args.output) if args.output else src.with_suffix(".bin")
    out.write_bytes(binary)
    if args.listing:
        for st in stmts:
            first = binary[st.addr:st.addr + min(st.size, 4)]
            word = int.from_bytes(first, "little") if first else 0
            print(f"{st.addr:08x}  {word:08x}  {st.source.strip()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
