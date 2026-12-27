"""Load, validate and query the KPU ISA spec (spec/kpu32.yaml).

Every tool (generator, assembler, disassembler, tests) goes through this
module, so the checks here protect all of them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SPEC = REPO_ROOT / "spec" / "kpu32.yaml"

REG_FIELDS = ("rd", "ra", "rb")
PLACEHOLDER_RE = re.compile(r"\{(\w+)\}")


class SpecError(Exception):
    pass


@dataclass(frozen=True)
class Field:
    name: str
    hi: int
    lo: int

    @property
    def width(self) -> int:
        return self.hi - self.lo + 1

    @property
    def mask(self) -> int:
        return ((1 << self.width) - 1) << self.lo

    def extract(self, word: int) -> int:
        return (word >> self.lo) & ((1 << self.width) - 1)

    def insert(self, word: int, value: int) -> int:
        return (word & ~self.mask) | ((value << self.lo) & self.mask)


@dataclass(frozen=True)
class Format:
    name: str
    desc: str
    fields: dict[str, Field]


@dataclass(frozen=True)
class ImmKind:
    name: str
    field: str
    signed: bool
    bits: int
    scale: int
    pcrel: bool

    @property
    def min(self) -> int:
        return -(1 << (self.bits - 1)) if self.signed else 0

    @property
    def max(self) -> int:
        return (1 << (self.bits - 1)) - 1 if self.signed else (1 << self.bits) - 1

    def decode(self, raw: int) -> int:
        """Raw field bits (already masked to `bits`) -> immediate value."""
        if self.signed and raw & (1 << (self.bits - 1)):
            raw -= 1 << self.bits
        return raw * self.scale


@dataclass
class Instruction:
    name: str
    format: Format
    enc: dict[str, int]
    syntax: str
    sem: str
    desc: str
    imm: ImmKind | None = None
    mask: int = 0
    match: int = 0
    operands: list[str] = field(default_factory=list)  # placeholders in syntax order

    def encode(self, values: dict[str, int]) -> int:
        """values: register numbers for rd/ra/rb, raw (unscaled) field value for 'imm'."""
        word = self.match
        for name in self.operands:
            if name == "imm":
                f = self.format.fields[self.imm.field]
                raw = values["imm"] & ((1 << self.imm.bits) - 1)
                word = f.insert(word, raw)
            else:
                word = self.format.fields[name].insert(word, values[name])
        return word

    def decode_fields(self, word: int) -> dict[str, int]:
        out = {}
        for name in self.operands:
            if name == "imm":
                raw = self.format.fields[self.imm.field].extract(word) & ((1 << self.imm.bits) - 1)
                out["imm"] = self.imm.decode(raw)
            else:
                out[name] = self.format.fields[name].extract(word)
        return out


@dataclass
class Pseudo:
    name: str
    syntax: str
    expand: list[str]


@dataclass
class Spec:
    name: str
    version: str
    insn_bits: int
    reg_count: int
    reg_names: dict[int, str]          # ABI names, for printing
    reg_lookup: dict[str, int]         # every accepted spelling -> number
    formats: dict[str, Format]
    immediates: dict[str, ImmKind]
    reserved_opcodes: list[int]
    instructions: list[Instruction]
    pseudos: list[Pseudo]
    by_name: dict[str, Instruction] = field(default_factory=dict)

    def decode(self, word: int) -> Instruction | None:
        for insn in self.instructions:
            if word & insn.mask == insn.match:
                return insn
        return None

    def disassemble(self, word: int, pc: int = 0) -> str:
        insn = self.decode(word)
        if insn is None:
            return f".word 0x{word:08x}"
        vals = insn.decode_fields(word)

        def sub(m: re.Match) -> str:
            name = m.group(1)
            if name == "imm":
                if insn.imm.pcrel:
                    return f"0x{(pc + vals['imm']) & 0xFFFFFFFF:x}"
                return str(vals["imm"])
            return self.reg_names[vals[name]]

        ops = PLACEHOLDER_RE.sub(sub, insn.syntax)
        return f"{insn.name} {ops}".rstrip()


def _check_keys(where: str, d: dict, allowed: set[str], required: set[str]) -> None:
    if not isinstance(d, dict):
        raise SpecError(f"{where}: expected a mapping")
    extra = set(d) - allowed
    if extra:
        raise SpecError(f"{where}: unknown keys {sorted(extra)}")
    missing = required - set(d)
    if missing:
        raise SpecError(f"{where}: missing keys {sorted(missing)}")


def load(path: str | Path = DEFAULT_SPEC) -> Spec:
    with open(path, encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    _check_keys("top level", raw, {"isa", "registers", "formats", "immediates",
                                   "reserved_opcodes", "instructions", "pseudos"},
                {"isa", "registers", "formats", "immediates", "instructions"})
    isa = raw["isa"]
    insn_bits = int(isa.get("insn_bits", 32))
    word_mask = (1 << insn_bits) - 1

    # ---- registers ----
    regs = raw["registers"]
    count = int(regs["count"])
    prefix = regs.get("prefix", "r")
    reg_names = {i: f"{prefix}{i}" for i in range(count)}
    reg_lookup = {f"{prefix}{i}": i for i in range(count)}
    for num, name in (regs.get("names") or {}).items():
        if not 0 <= int(num) < count:
            raise SpecError(f"register name {name!r}: number {num} out of range")
        reg_names[int(num)] = name
        reg_lookup[name] = int(num)
    for name, num in (regs.get("aliases") or {}).items():
        reg_lookup[name] = int(num)

    # ---- formats ----
    formats: dict[str, Format] = {}
    for fname, fdef in raw["formats"].items():
        _check_keys(f"format {fname}", fdef, {"desc", "fields"}, {"fields"})
        fields = {}
        used = 0
        for name, (hi, lo) in fdef["fields"].items():
            f = Field(name, int(hi), int(lo))
            if not (0 <= f.lo <= f.hi < insn_bits):
                raise SpecError(f"format {fname}: field {name} [{hi}:{lo}] out of range")
            if used & f.mask:
                raise SpecError(f"format {fname}: field {name} overlaps another field")
            used |= f.mask
            fields[name] = f
        if used != word_mask:
            raise SpecError(f"format {fname}: fields leave bits uncovered (mask 0x{used:08x})")
        if "op" not in fields:
            raise SpecError(f"format {fname}: needs an 'op' field")
        formats[fname] = Format(fname, fdef.get("desc", ""), fields)
    op_fields = {(f.fields["op"].hi, f.fields["op"].lo) for f in formats.values()}
    if len(op_fields) != 1:
        raise SpecError("all formats must place 'op' at the same bits")

    # ---- immediates ----
    immediates: dict[str, ImmKind] = {}
    for iname, idef in raw["immediates"].items():
        _check_keys(f"immediate {iname}", idef, {"field", "signed", "bits", "scale", "pcrel"},
                    {"field", "signed"})
        immediates[iname] = ImmKind(iname, idef["field"], bool(idef["signed"]),
                                    int(idef.get("bits", 0)), int(idef.get("scale", 1)),
                                    bool(idef.get("pcrel", False)))

    reserved = [int(x) for x in raw.get("reserved_opcodes") or []]

    # ---- instructions ----
    instructions: list[Instruction] = []
    by_name: dict[str, Instruction] = {}
    for idef in raw["instructions"]:
        where = f"instruction {idef.get('name', '?')}"
        _check_keys(where, idef, {"name", "format", "enc", "imm", "syntax", "sem", "desc"},
                    {"name", "format", "enc", "syntax", "sem", "desc"})
        name = idef["name"]
        if name in by_name:
            raise SpecError(f"{where}: duplicate name")
        fmt = formats.get(idef["format"])
        if fmt is None:
            raise SpecError(f"{where}: unknown format {idef['format']!r}")
        imm = None
        if "imm" in idef:
            imm0 = immediates.get(idef["imm"])
            if imm0 is None:
                raise SpecError(f"{where}: unknown immediate kind {idef['imm']!r}")
            if imm0.field not in fmt.fields:
                raise SpecError(f"{where}: format {fmt.name} has no field {imm0.field}")
            fw = fmt.fields[imm0.field].width
            bits = imm0.bits or fw
            if bits > fw:
                raise SpecError(f"{where}: immediate wider than field {imm0.field}")
            imm = ImmKind(imm0.name, imm0.field, imm0.signed, bits, imm0.scale, imm0.pcrel)

        mask = match = 0
        for fname_, val in idef["enc"].items():
            f = fmt.fields.get(fname_)
            if f is None:
                raise SpecError(f"{where}: enc names unknown field {fname_}")
            if not 0 <= int(val) < (1 << f.width):
                raise SpecError(f"{where}: enc value for {fname_} does not fit")
            mask |= f.mask
            match = f.insert(match, int(val))
        # reserved upper bits of a narrow immediate must be zero
        if imm is not None:
            f = fmt.fields[imm.field]
            if imm.bits < f.width:
                mask |= f.mask & ~(((1 << imm.bits) - 1) << f.lo)

        operands = PLACEHOLDER_RE.findall(idef["syntax"])
        for op in operands:
            if op == "imm":
                if imm is None:
                    raise SpecError(f"{where}: syntax uses {{imm}} but no imm kind given")
            elif op not in REG_FIELDS or op not in fmt.fields:
                raise SpecError(f"{where}: syntax operand {{{op}}} is not a field of {fmt.name}")
            if op != "imm" and op in idef["enc"]:
                raise SpecError(f"{where}: operand {op} is also fixed in enc")
        if imm is not None and "imm" not in operands:
            raise SpecError(f"{where}: imm kind given but syntax has no {{imm}}")
        if len(set(operands)) != len(operands):
            raise SpecError(f"{where}: operand repeated in syntax")
        # every field must be either fixed by enc or an operand
        covered = set(idef["enc"]) | {o for o in operands if o != "imm"}
        if imm is not None:
            covered.add(imm.field)
        uncovered = set(fmt.fields) - covered
        if uncovered:
            raise SpecError(f"{where}: fields {sorted(uncovered)} neither encoded nor operands")

        op_val = fmt.fields["op"].extract(match)
        if "op" not in idef["enc"]:
            raise SpecError(f"{where}: enc must fix 'op'")
        if op_val in reserved:
            raise SpecError(f"{where}: uses reserved major opcode 0x{op_val:02x}")

        insn = Instruction(name, fmt, dict(idef["enc"]), idef["syntax"], idef["sem"],
                           str(idef["desc"]), imm, mask, match, operands)
        instructions.append(insn)
        by_name[name] = insn

    # ---- encoding conflicts: two instructions match a common word ----
    for i, a in enumerate(instructions):
        for b in instructions[i + 1:]:
            common = a.mask & b.mask
            if (a.match ^ b.match) & common == 0:
                raise SpecError(f"encoding conflict: {a.name} and {b.name} can match the same word")

    # ---- pseudos ----
    pseudos = []
    for pdef in raw.get("pseudos") or []:
        _check_keys(f"pseudo {pdef.get('name', '?')}", pdef, {"name", "syntax", "expand"},
                    {"name", "syntax", "expand"})
        if pdef["name"] in by_name:
            raise SpecError(f"pseudo {pdef['name']}: clashes with a real instruction")
        pseudos.append(Pseudo(pdef["name"], pdef["syntax"], list(pdef["expand"])))

    return Spec(isa["name"], str(isa.get("version", "")), insn_bits, count, reg_names,
                reg_lookup, formats, immediates, reserved, instructions, pseudos, by_name)


if __name__ == "__main__":
    import sys
    s = load(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SPEC)
    print(f"{s.name} {s.version}: {len(s.instructions)} instructions, "
          f"{len(s.pseudos)} pseudos, {len(s.formats)} formats - OK")
