#!/usr/bin/env python3
"""Assemble one test program, run it on kpu-sim, check output and exit code.

Expectations live in the test source as comments:
  # EXPECT-OUT: text      one line of expected stdout (repeatable; joined with \\n)
  # EXPECT-EXIT: N        expected exit status (default 0)
  # EXPECT-ERR: text      text that must appear in stderr (repeatable)
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import kpuisa  # noqa: E402
from kpu_as import Assembler, AsmError  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", required=True)
    ap.add_argument("--work-dir", default=".")
    ap.add_argument("source")
    args = ap.parse_args()

    src = Path(args.source)
    text = src.read_text(encoding="utf-8")
    out_lines, err_texts, exit_code, has_out = [], [], 0, False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("# EXPECT-OUT:"):
            has_out = True
            out_lines.append(s[len("# EXPECT-OUT:"):].removeprefix(" "))
        elif s.startswith("# EXPECT-ERR:"):
            err_texts.append(s.split(":", 1)[1].strip())
        elif s.startswith("# EXPECT-EXIT:"):
            exit_code = int(s.split(":", 1)[1])
    expected_out = "\n".join(out_lines) + ("\n" if has_out else "")

    try:
        binary, _, _ = Assembler(kpuisa.load()).assemble(text)
    except AsmError as e:
        print(f"{src}:{e}")
        return 1
    bin_path = Path(args.work_dir) / (src.stem + ".bin")
    bin_path.write_bytes(binary)

    r = subprocess.run([args.sim, "--stats", str(bin_path)], capture_output=True, text=True, timeout=60)
    ok = True
    if r.stdout != expected_out:
        print(f"stdout mismatch\n--- expected\n{expected_out!r}\n--- got\n{r.stdout!r}")
        ok = False
    if r.returncode != exit_code:
        print(f"exit status {r.returncode}, expected {exit_code}")
        ok = False
    for text in err_texts:
        if text not in r.stderr:
            print(f"stderr does not mention {text!r}")
            ok = False
    sys.stderr.write(r.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
