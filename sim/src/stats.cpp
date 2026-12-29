#include "kpu/stats.h"

#include <array>
#include <cstddef>
#include <iomanip>
#include <ostream>

namespace kpu {

void print_stats(std::ostream& out, const Cpu& cpu) {
  out << "instructions retired: " << cpu.instret() << '\n';
  const auto& counts = cpu.op_counts();
  for (std::size_t i = 0; i < counts.size(); ++i) {
    if (counts[i] == 0) continue;
    out << "  " << std::left << std::setw(8) << kMnemonics[i] << ' ' << std::right << std::setw(12)
        << counts[i] << '\n';
  }
}

void write_stats_json(std::ostream& out, const Cpu& cpu, int status, double host_seconds) {
  const auto& counts = cpu.op_counts();
  std::array<u64, kNumClasses> by_class{};
  for (std::size_t i = 0; i < counts.size(); ++i)
    if (counts[i] != 0) by_class.at(static_cast<std::size_t>(kOpClass[i])) += counts[i];

  out << "{\n  \"schema\": \"kpu-stats\",\n  \"schema_version\": 1,\n"
      << "  \"isa\": \"" << kIsaName << ' ' << kIsaVersion << "\",\n"
      << "  \"exit_status\": " << status << ",\n  \"host_seconds\": " << host_seconds << ",\n  \"counters\": {\n"
      << "    \"instructions\": " << cpu.instret();
  for (std::size_t c = 0; c < kNumClasses; ++c)
    out << ",\n    \"class." << kClassNames[c] << "\": " << by_class[c];
  // Skip ILLEGAL (0), which never retires.
  for (std::size_t i = 1; i < counts.size(); ++i)
    out << ",\n    \"insn." << kMnemonics[i] << "\": " << counts[i];
  out << "\n  }\n}\n";
}

}  // namespace kpu
