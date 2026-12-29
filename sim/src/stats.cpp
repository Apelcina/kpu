#include "kpu/stats.h"

#include <algorithm>
#include <array>
#include <cctype>
#include <cstddef>
#include <ctime>
#include <ostream>
#include <sstream>
#include <utility>

#include "kpu_build_info.h"
#include "kpu_stats_gen.h"

namespace kpu {
namespace {

std::string today() {
  const std::time_t now = std::time(nullptr);
  std::array<char, 16> buf{};
  std::strftime(buf.data(), buf.size(), "%Y-%m-%d", std::localtime(&now));
  return buf.data();
}

// What describes the run, in the order both files use.
std::vector<std::pair<const char*, std::string>> describe(const RunInfo& info) {
  return {{"test", info.test},
          {"date", today()},
          {"commit", kBuildCommit},
          {"model", info.model},
          {"isa", std::string(kIsaName) + ' ' + kIsaVersion},
          {"exit_status", std::to_string(info.exit_status)}};
}

}  // namespace

bool valid_test_name(const std::string& name) {
  const auto simple = [](unsigned char c) { return std::isalnum(c) || c == '_' || c == '-' || c == '.'; };
  return !name.empty() && std::isalnum(static_cast<unsigned char>(name[0])) &&
         std::all_of(name.begin(), name.end(), simple);
}

std::vector<Counter> collect_counters(const Cpu& cpu, const RunInfo& info) {
  const auto& counts = cpu.op_counts();
  std::array<u64, kNumClasses> by_class{};
  for (std::size_t i = 0; i < counts.size(); ++i)
    if (counts[i] != 0) by_class.at(static_cast<std::size_t>(kOpClass[i])) += counts[i];

  std::ostringstream seconds;
  seconds << info.host_seconds;
  std::vector<Counter> out{{"instructions", std::to_string(cpu.instret())}, {"host_seconds", seconds.str()}};
  for (std::size_t c = 0; c < kNumClasses; ++c)
    out.push_back({std::string("class.") + kClassNames[c], std::to_string(by_class[c])});
  // Skip ILLEGAL (0), which never retires.
  for (std::size_t i = 1; i < counts.size(); ++i)
    out.push_back({std::string("insn.") + kMnemonics[i], std::to_string(counts[i])});
  return out;
}

void write_detailed(std::ostream& out, const RunInfo& info, const std::vector<Counter>& counters) {
  out << "{\n  \"schema\": \"kpu-stats\",\n  \"schema_version\": " << kStatsSchemaVersion << ",\n";
  for (const auto& [key, value] : describe(info)) out << "  \"" << key << "\": \"" << value << "\",\n";
  out << "  \"counters\": {";
  const char* sep = "\n";
  for (const Counter& c : counters) {
    out << sep << "    \"" << c.name << "\": " << c.value;
    sep = ",\n";
  }
  out << "\n  }\n}\n";
}

void write_condensed(std::ostream& out, const RunInfo& info, const std::vector<Counter>& counters) {
  std::string header, row;
  const auto add = [&](const std::string& name, const std::string& value) {
    if (!header.empty()) header += ',', row += ',';
    header += name;
    row += value;
  };
  for (const auto& [key, value] : describe(info)) add(key, value);
  for (const char* name : kCondensedCounters) {
    const auto it = std::find_if(counters.begin(), counters.end(), [&](const Counter& c) { return c.name == name; });
    if (it != counters.end()) add(it->name, it->value);
  }
  out << header << '\n' << row << '\n';
}

}  // namespace kpu
