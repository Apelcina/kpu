#pragma once

#include <iosfwd>

#include "kpu/cpu.h"

namespace kpu {

// Human-readable instruction counts.
void print_stats(std::ostream& out, const Cpu& cpu);

// Raw counters as JSON, for tools/kpu_stats.py. Only counters this simulator
// really measures are written: a missing counter means "not measured", never 0.
// Ratios are left to the tool so each formula exists once.
// host_seconds is the real time the simulation took, not simulated time.
// The format is described in docs/notes/0002-statistics.md.
void write_stats_json(std::ostream& out, const Cpu& cpu, int status, double host_seconds);

}  // namespace kpu
