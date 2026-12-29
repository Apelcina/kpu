#!/usr/bin/env python3
"""The results the benchmarks expect, computed independently in Python."""

from __future__ import annotations

import re
import sys
from pathlib import Path

BENCH = Path(__file__).resolve().parent.parent / "bench"
MASK = 0xFFFFFFFF


def signed(x: int) -> int:
    return x - (1 << 32) if x >> 31 else x


def fib() -> int:
    a, b = 0, 1
    for _ in range(27):
        a, b = b, a + b
    return a


def sort() -> int:
    state, h = 1, 0
    for _ in range(6):
        values = []
        for _ in range(4096):
            state = (state * 1103515245 + 12345) & MASK
            values.append(state >> 1)
        for v in sorted(values):
            h = (h * 31 + v) & MASK
    return signed(h)


def string_ops() -> int:
    h, letter = 0, ord("a")
    for _ in range(200):
        text = ""
        for _ in range(1023):
            text += chr(letter)
            letter = letter + 7 if letter + 7 <= ord("z") else letter + 7 - 26
        h = (h + len(text)) & MASK
        for c in text:
            h = (h * 31 + ord(c.upper() if c >= "m" else c)) & MASK
    return signed(h)


def main() -> int:
    results = {"fib": fib(), "sort": sort(), "string_ops": string_ops()}
    bad = [f"no independent result for {p.name}" for p in BENCH.glob("*.s") if p.stem not in results]
    for name, value in results.items():
        found = re.findall(r"^# EXPECT-OUT: (.*)$", (BENCH / f"{name}.s").read_text(encoding="utf-8"), re.MULTILINE)
        if found != [str(value)]:
            bad.append(f"{name}.s expects {found}, but the result is {value}")
    print("\n".join(bad) or "benchmark results: OK")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
