#pragma once

#include <iosfwd>
#include <string>
#include <vector>

#include "kpu/cpu.h"

namespace kpu {

struct Counter {
  std::string name;
  std::string value;
};

struct RunInfo {
  std::string test;   // program name; must pass valid_test_name()
  std::string model;
  int exit_status = 0;
  double host_seconds = 0;  // real time the simulation took, not simulated time
};

// Names go into file names, JSON and CSV unquoted, so only simple ones are allowed.
bool valid_test_name(const std::string& name);

// Everything the functional model measures. A counter that is not measured is left
// out, never written as 0. Ratios are left to the tools: see spec/stats.yaml.
std::vector<Counter> collect_counters(const Cpu& cpu, const RunInfo& info);

// Detailed file (JSON): every counter.
void write_detailed(std::ostream& out, const RunInfo& info, const std::vector<Counter>& counters);

// Condensed file (CSV, one header and one row): the counters listed in
// spec/stats.yaml, for tools/kpu_compare.py.
void write_condensed(std::ostream& out, const RunInfo& info, const std::vector<Counter>& counters);

}  // namespace kpu
