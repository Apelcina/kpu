// kpu-run: runs a KPU32 program (a flat binary) on a simulator model.
//
// Exit status: the program's exit code (ecall exit), or
//   123  stopped at ebreak
//   124  instruction limit reached
//   125  trap
//   126  usage, load or output error

#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <optional>
#include <string>
#include <vector>

#include "kpu/cpu.h"
#include "kpu/memory.h"
#include "kpu/stats.h"
#include "kpu/trap.h"

namespace {

namespace fs = std::filesystem;

// The only model so far. The cycle-level one is planned for Phase 2.
constexpr const char* kFunctional = "functional";

struct Options {
  std::string program, model = kFunctional;
  std::optional<fs::path> stats_dir;
  bool trace = false, disasm = false, help = false;
  uint64_t max_insns = 100'000'000, mem_size = 16u << 20;
};

void usage(std::ostream& out) {
  out << "usage: kpu-run [options] program.bin\n"
         "Options that take a value accept --name=value or --name value.\n"
         "  --model=NAME     simulator to use: functional (default)\n"
         "  --stats=DIR      write statistics to DIR: <program>.json has every counter,\n"
         "                   <program>.csv the condensed set for tools/kpu_compare.py\n"
         "  --trace          print every executed instruction to stderr\n"
         "  --disasm         disassemble the program to stdout instead of running it\n"
         "  --max-insns=N    stop after N instructions (default 100000000)\n"
         "  --mem-size=N     memory size in bytes (default 16 MiB)\n";
}

int fail(const std::string& message) {
  std::cerr << "kpu-run: " << message << '\n';
  return 126;
}

bool parse_u64(const std::string& s, uint64_t& out) {
  if (s.empty() || s[0] < '0' || s[0] > '9') return false;
  char* end = nullptr;
  out = std::strtoull(s.c_str(), &end, 0);
  return *end == '\0';
}

// Returns an error message, or nothing on success.
std::optional<std::string> parse(int argc, char** argv, Options& o) {
  for (int i = 1; i < argc; ++i) {
    const std::string arg = argv[i];
    if (arg.empty() || arg[0] != '-') {
      if (arg.empty() || !o.program.empty()) return "unexpected argument '" + arg + "'";
      o.program = arg;
      continue;
    }
    const auto eq = arg.find('=');
    const std::string name = arg.substr(0, eq);
    if (name == "--trace" || name == "--disasm" || name == "--help" || name == "-h") {
      if (eq != std::string::npos) return name + " takes no value";
      (name == "--trace" ? o.trace : name == "--disasm" ? o.disasm : o.help) = true;
      continue;
    }
    if (name != "--model" && name != "--stats" && name != "--max-insns" && name != "--mem-size")
      return "unknown option " + name;
    std::string value;
    if (eq != std::string::npos) {
      value = arg.substr(eq + 1);
    } else if (i + 1 < argc) {
      value = argv[++i];
    }
    if (value.empty()) return name + " needs a value";
    if (name == "--model") {
      if (value != kFunctional) return "unknown model '" + value + "' (available: functional)";
      o.model = value;
    } else if (name == "--stats") {
      o.stats_dir = value;
    } else if (name == "--max-insns") {
      if (!parse_u64(value, o.max_insns)) return "bad --max-insns '" + value + "'";
    } else if (!parse_u64(value, o.mem_size) || o.mem_size < 4096 || o.mem_size > 0xFFFFFFFFull) {
      return "bad --mem-size '" + value + "'";
    }
  }
  if (o.program.empty() && !o.help) return "no program given";
  return std::nullopt;
}

void disassemble_image(const std::vector<uint8_t>& image) {
  for (std::size_t off = 0; off + 4 <= image.size(); off += 4) {
    uint32_t w = 0;
    for (int b = 0; b < 4; ++b) w |= static_cast<uint32_t>(image[off + b]) << (8 * b);
    const auto pc = static_cast<uint32_t>(off);
    char buf[32];
    std::snprintf(buf, sizeof buf, "%08x:  %08x  ", pc, w);
    std::cout << buf << kpu::disassemble(kpu::decode(w), pc) << '\n';
  }
}

int run(kpu::Cpu& cpu, uint64_t max_insns) {
  // Program output must come before the message about how the program ended.
  const auto stopped = [&](const std::string& why, int status) {
    std::cout.flush();
    char pc[16];
    std::snprintf(pc, sizeof pc, "0x%x", cpu.pc());
    std::cerr << "kpu-run: " << why << " (pc " << pc << ")\n";
    return status;
  };
  try {
    while (cpu.state() == kpu::Cpu::State::Running) {
      if (cpu.instret() >= max_insns)
        return stopped("instruction limit (" + std::to_string(max_insns) + ") reached", 124);
      cpu.step();
    }
  } catch (const kpu::Trap& t) {
    return stopped(std::string("trap: ") + t.what(), 125);
  }
  if (cpu.state() == kpu::Cpu::State::Breakpoint) return stopped("ebreak", 123);
  return cpu.exit_code();
}

template <typename Writer>
bool write_file(const fs::path& path, Writer writer) {
  std::ofstream out(path);
  writer(out);
  out.close();
  if (!out) std::cerr << "kpu-run: cannot write " << path.string() << '\n';
  return static_cast<bool>(out);
}

}  // namespace

int main(int argc, char** argv) {
  Options o;
  if (const auto error = parse(argc, argv, o)) {
    fail(*error);
    usage(std::cerr);
    return 126;
  }
  if (o.help) return usage(std::cout), 0;

  std::ifstream in(o.program, std::ios::binary);
  if (!in || fs::is_directory(o.program)) return fail("cannot open " + o.program);
  const std::vector<uint8_t> image((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
  if (o.disasm) return disassemble_image(image), 0;

  kpu::RunInfo info;
  info.test = fs::path(o.program).stem().string();
  info.model = o.model;
  if (o.stats_dir) {
    // Find problems before a long run, not after it.
    if (!kpu::valid_test_name(info.test))
      return fail("--stats needs a program name of letters, digits, '_', '-' and '.', not '" + info.test + "'");
    std::error_code ec;
    fs::create_directories(*o.stats_dir, ec);
    if (ec) return fail("cannot create " + o.stats_dir->string() + ": " + ec.message());
  }

  kpu::Memory mem(o.mem_size);
  try {
    mem.load_image(image, 0);
  } catch (const std::exception& e) {
    return fail(e.what());
  }
  kpu::Cpu cpu(mem, std::cout);
  // Stack starts at the top of memory, 8-byte aligned.
  cpu.reset(0, static_cast<uint32_t>(o.mem_size & ~uint64_t{7}));
  if (o.trace) cpu.set_trace(&std::cerr);

  const auto start = std::chrono::steady_clock::now();
  info.exit_status = run(cpu, o.max_insns);
  info.host_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
  std::cout.flush();

  if (o.stats_dir) {
    const auto counters = kpu::collect_counters(cpu, info);
    const fs::path json = *o.stats_dir / (info.test + ".json"), csv = *o.stats_dir / (info.test + ".csv");
    if (!write_file(json, [&](std::ostream& out) { kpu::write_detailed(out, info, counters); }) ||
        !write_file(csv, [&](std::ostream& out) { kpu::write_condensed(out, info, counters); }))
      return 126;
  }
  return info.exit_status;
}
