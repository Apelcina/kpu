"""Load spec/stats.yaml and the statistics files kpu-run writes.

Shared by the header generator, kpu_stats.py and kpu_compare.py, so every number is
defined once, in the spec.
"""

from __future__ import annotations

import csv
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

import yaml

import kpuisa

ROOT = Path(__file__).resolve().parent.parent
STATS_SPEC = ROOT / "spec" / "stats.yaml"
SCHEMA_VERSION = 2
FORMATS = ("count", "number", "percent", "seconds")
# Columns of the condensed file that describe the run; the rest are counters.
META = ("test", "date", "commit", "model", "isa", "exit_status")
SAFE_TEXT = re.compile(r"[A-Za-z0-9][\w. +-]*")
ID_RE = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*")
TOKEN_RE = re.compile(r"\s*(?:(?P<id>" + ID_RE.pattern + r")|(?P<num>\d+)|(?P<op>[-+*/()]))")


class StatsError(Exception):
    pass


@dataclass(frozen=True)
class Stat:
    id: str
    group: str
    name: str
    about: str
    format: str
    better: str | None = None
    same_work: bool = False
    headline: bool = False
    when: str | None = None      # counters only
    formula: str | None = None   # calculated only
    tokens: tuple[tuple[str, str], ...] = ()  # of the formula; a counter is just itself

    @property
    def inputs(self) -> list[str]:
        """The counters this statistic needs."""
        return list(dict.fromkeys(text for kind, text in self.tokens if kind == "id"))

    def expression(self, ref: Callable[[str], str]) -> str:
        """The formula as text, with each counter replaced by ref(counter)."""
        # Spaces keep neighbours apart: "/ /" must not turn into Python's "//".
        return " ".join(ref(text) if kind == "id" else text for kind, text in self.tokens)

    def value(self, counters: Mapping[str, float]) -> float | None:
        """None if a counter was not measured, or on division by zero."""
        if any(i not in counters for i in self.inputs):
            return None
        index = {name: f"v[{n}]" for n, name in enumerate(self.inputs)}
        try:
            # Only names, integers and + - * / ( ) get past the tokenizer.
            return eval(self.expression(index.__getitem__), {"__builtins__": {}},
                        {"v": [counters[i] for i in self.inputs]})
        except ZeroDivisionError:
            return None


@dataclass(frozen=True)
class StatsSpec:
    counters: list[Stat]
    calculated: list[Stat]
    checks: list[tuple[str, str]]  # (total, prefix of its parts)

    def all(self) -> list[Stat]:
        """Every statistic, one group after another."""
        stats = self.counters + self.calculated
        order = {g: n for n, g in enumerate(dict.fromkeys(s.group for s in stats))}
        return sorted(stats, key=lambda s: order[s.group])

    def check(self, where: str, counters: Mapping[str, float]) -> None:
        for total, prefix in self.checks:
            parts = [v for k, v in counters.items() if k.startswith(prefix)]
            if total in counters and parts and sum(parts) != counters[total]:
                raise StatsError(f"{where}: {prefix}* counters add up to {sum(parts)}, not {counters[total]}")


def _tokenize(where: str, formula: str) -> tuple[tuple[str, str], ...]:
    pos, out = 0, []
    while pos < len(formula):
        m = TOKEN_RE.match(formula, pos)
        if not m:
            raise StatsError(f"{where}: bad formula near {formula[pos:]!r}")
        out.append((m.lastgroup, m[m.lastgroup]))
        pos = m.end()
    try:
        compile(" ".join("x" if k == "id" else t for k, t in out), where, "eval")
    except SyntaxError:
        raise StatsError(f"{where}: bad formula {formula!r}") from None
    return tuple(out)


def _stat(raw: dict, calculated: bool) -> Stat:
    where = f"statistic {raw.get('id')!r}" if isinstance(raw, dict) else "statistic"
    need = {"id", "group", "name", "about"} | ({"formula"} if calculated else {"when"})
    allow = need | {"format", "better"} | ({"same_work"} if calculated else {"headline"})
    if not isinstance(raw, dict) or need - raw.keys() or raw.keys() - allow:
        raise StatsError(f"{where}: needs {sorted(need)}, may have {sorted(allow - need)}")
    if not ID_RE.fullmatch(str(raw["id"])):
        raise StatsError(f"{where}: bad id")
    fmt = raw.get("format", "number" if calculated else "count")
    if fmt not in FORMATS:
        raise StatsError(f"{where}: unknown format {fmt!r}")
    if raw.get("better") not in (None, "higher", "lower"):
        raise StatsError(f"{where}: better must be higher or lower")
    fields = {**raw, "format": fmt}
    fields["tokens"] = _tokenize(where, raw["formula"] if calculated else raw["id"])
    return Stat(**fields)


def load_spec(path: Path = STATS_SPEC, isa: kpuisa.Spec | None = None) -> StatsSpec:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or raw.keys() != {"counters", "calculated", "checks"}:
        raise StatsError("top level must have counters, calculated and checks")
    counters = [_stat(r, False) for r in raw["counters"]]
    calculated = [_stat(r, True) for r in raw["calculated"]]
    for what in ("id", "name"):
        seen = [getattr(s, what) for s in counters + calculated]
        twice = {x for x in seen if seen.count(x) > 1}
        if twice:
            raise StatsError(f"{what} used twice: {', '.join(sorted(twice))}")
    known = {c.id for c in counters}
    for s in calculated:
        if set(s.inputs) - known:
            raise StatsError(f"statistic {s.id!r}: unknown counter {', '.join(sorted(set(s.inputs) - known))}")
    checks = []
    for c in raw["checks"]:
        if c.keys() != {"total", "parts"} or c["total"] not in known or not c["parts"].endswith(".*"):
            raise StatsError(f"bad check {c}")
        checks.append((c["total"], c["parts"][:-1]))
    classes = {f"class.{c}" for c in (isa or kpuisa.load()).classes}
    listed = {c.id for c in counters if c.id.startswith("class.") and c.when == "now"}
    if classes != listed:
        raise StatsError(f"instruction classes differ from the ISA spec: {', '.join(sorted(classes ^ listed))}")
    return StatsSpec(counters, calculated, checks)


@dataclass(frozen=True)
class Test:
    meta: dict[str, str]
    counters: dict[str, float]


def _finish(where: str, spec: StatsSpec, meta: dict, counters: dict) -> Test:
    for key in META:
        if not SAFE_TEXT.fullmatch(str(meta.get(key, ""))):
            raise StatsError(f"{where}: bad or missing {key}")
    if "instructions" not in counters:
        raise StatsError(f"{where}: no instruction count")
    spec.check(where, counters)
    return Test({k: str(meta[k]) for k in META}, counters)


def load_detailed(path: str | Path, spec: StatsSpec) -> Test:
    """Read one detailed (JSON) file."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise StatsError(f"{path}: {e}") from None
    if not isinstance(data, dict) or data.get("schema") != "kpu-stats":
        raise StatsError(f"{path}: not a kpu-stats file")
    if data.get("schema_version") != SCHEMA_VERSION:
        raise StatsError(f"{path}: unsupported schema version {data.get('schema_version')}")
    return _finish(str(path), spec, data, data["counters"])


def _number(where: str, text: str) -> float:
    try:
        return int(text) if text.isdigit() else float(text)
    except ValueError:
        raise StatsError(f"{where}: {text!r} is not a number") from None


def load_run(folder: str | Path, spec: StatsSpec) -> dict[str, Test]:
    """Read every condensed (CSV) file in a run folder, by test name."""
    known = {c.id for c in spec.counters}
    tests = {}
    for path in sorted(Path(folder).glob("*.csv")):
        with path.open(newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        if len(rows) != 1 or None in rows[0] or None in rows[0].values():
            raise StatsError(f"{path}: expected a header and one complete row")
        extra = set(rows[0]) - set(META) - known
        if extra:
            raise StatsError(f"{path}: columns not in {STATS_SPEC.name}: {', '.join(sorted(extra))}")
        counters = {k: _number(f"{path}: {k}", v) for k, v in rows[0].items() if k in known}
        test = _finish(str(path), spec, rows[0], counters)
        if test.meta["test"] != path.stem:
            raise StatsError(f"{path}: holds the test {test.meta['test']!r}; was it renamed?")
        tests[path.stem] = test
    if not tests:
        raise StatsError(f"{folder}: no statistics here (make some with kpu-run --stats={folder})")
    return tests
