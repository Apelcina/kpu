#!/usr/bin/env python3
"""Generate the C++ list of condensed counters from spec/stats.yaml."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import kpuisa
import kpustats
from kpu_gen import write_output


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    try:
        spec = kpustats.load_spec()
    except (kpustats.StatsError, kpuisa.SpecError) as e:
        print(f"{kpustats.STATS_SPEC}: {e}", file=sys.stderr)
        return 1
    names = "".join(f'    "{c.id}",\n' for c in spec.counters)
    write_output(Path(args.out),
                 "// Generated from spec/stats.yaml by tools/kpu_stats_gen.py. Do not edit.\n"
                 "#pragma once\n\nnamespace kpu {\n\n"
                 f"inline constexpr int kStatsSchemaVersion = {kpustats.SCHEMA_VERSION};\n\n"
                 "// Counters that go in the condensed file, if the model measures them.\n"
                 f"inline constexpr const char* kCondensedCounters[] = {{\n{names}}};\n\n}}  // namespace kpu\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
