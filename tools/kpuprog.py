"""Self-describing test and benchmark programs.

A program's expected behaviour is written in comments in its source:
  # EXPECT-OUT: text      one line of expected stdout (repeatable; joined with \\n)
  # EXPECT-EXIT: N        expected exit status (default 0)
  # EXPECT-ERR: text      text that must appear in stderr (repeatable)
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import kpuisa
from kpu_as import Assembler


def run_program(sim: str, source: Path, work_dir: Path, options: list[str]) -> list[str]:
    """Assemble and run a program; return what differs from its expectations.
    Raises AsmError if it does not assemble."""
    text = source.read_text(encoding="utf-8")
    out_lines, err_texts, status = [], [], 0
    for line in map(str.strip, text.splitlines()):
        if line.startswith("# EXPECT-OUT:"):
            out_lines.append(line.removeprefix("# EXPECT-OUT:").removeprefix(" ") + "\n")
        elif line.startswith("# EXPECT-ERR:"):
            err_texts.append(line.split(":", 1)[1].strip())
        elif line.startswith("# EXPECT-EXIT:"):
            status = int(line.split(":", 1)[1])

    binary, _, _ = Assembler(kpuisa.load()).assemble(text)
    image = work_dir / f"{source.stem}.bin"
    image.write_bytes(binary)
    r = subprocess.run([sim, *options, str(image)], capture_output=True, text=True, timeout=60)
    problems = []
    if r.stdout != "".join(out_lines):
        problems.append(f"stdout is {r.stdout!r}, expected {''.join(out_lines)!r}")
    if r.returncode != status:
        problems.append(f"exit status {r.returncode}, expected {status}")
    problems += [f"stderr does not mention {t!r}" for t in err_texts if t not in r.stderr]
    if problems and r.stderr:
        problems.append(f"stderr: {r.stderr.strip()}")
    return problems
