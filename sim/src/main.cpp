// kpu-sim: functional simulator for KPU32 flat binaries.
//
// Exit status: the program's exit code (ecall exit), or
//   123  stopped at ebreak
//   124  instruction limit reached
//   125  trap
//   126  usage or load error

#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>
#include <vector>

#include "kpu/cpu.h"
#include "kpu/memory.h"
#include "kpu/stats.h"
#include "kpu/trap.h"

namespace {

void usage() {
  std::cerr << "usage: kpu-sim [options] program.bin\n"
               "  --trace          print every executed instruction to stderr\n"
               "  --stats          print instruction counts to stderr at exit\n"
               "  --stats-json F   write raw counters to file F (see tools/kpu_stats.py)\n"
               "  --disasm         disassemble the binary to stdout instead of running it\n"
               "  --max-insns N    stop after N instructions (default 100000000)\n"
               "  --mem-size N     memory size in bytes (default 16 MiB)\n";
}

bool parse_u64(const char* s, uint64_t& out) {
  char* end = nullptr;
  out = std::strtoull(s, &end, 0);
  return end && *end == '\0' && end != s;
}

}  // namespace

int main(int argc, char** argv) {
  bool trace = false, stats = false, disasm = false;
  uint64_t max_insns = 100'000'000, mem_size = 16u << 20;
  std::string path, stats_json;

  for (int i = 1; i < argc; ++i) {
    std::string a = argv[i];
    if (a == "--trace") {
      trace = true;
    } else if (a == "--stats") {
      stats = true;
    } else if (a == "--stats-json" && i + 1 < argc) {
      stats_json = argv[++i];
    } else if (a == "--disasm") {
      disasm = true;
    } else if (a == "--max-insns" && i + 1 < argc) {
      if (!parse_u64(argv[++i], max_insns)) return usage(), 126;
    } else if (a == "--mem-size" && i + 1 < argc) {
      if (!parse_u64(argv[++i], mem_size) || mem_size < 4096 || mem_size > 0xFFFFFFFFull)
        return usage(), 126;
    } else if (a == "-h" || a == "--help") {
      usage();
      return 0;
    } else if (!a.empty() && a[0] != '-' && path.empty()) {
      path = a;
    } else {
      usage();
      return 126;
    }
  }
  if (path.empty()) return usage(), 126;

  std::ifstream in(path, std::ios::binary);
  if (!in) {
    std::cerr << "kpu-sim: cannot open " << path << '\n';
    return 126;
  }
  std::vector<uint8_t> image((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());

  if (disasm) {
    for (std::size_t off = 0; off + 4 <= image.size(); off += 4) {
      uint32_t w = 0;
      for (int b = 0; b < 4; ++b) w |= static_cast<uint32_t>(image[off + b]) << (8 * b);
      const auto pc = static_cast<uint32_t>(off);
      char buf[32];
      std::snprintf(buf, sizeof buf, "%08x:  %08x  ", pc, w);
      std::cout << buf << kpu::disassemble(kpu::decode(w), pc) << '\n';
    }
    return 0;
  }

  kpu::Memory mem(mem_size);
  try {
    mem.load_image(image, 0);
  } catch (const std::exception& e) {
    std::cerr << "kpu-sim: " << e.what() << '\n';
    return 126;
  }

  kpu::Cpu cpu(mem, std::cout);
  // Stack starts at the top of memory, 8-byte aligned.
  cpu.reset(0, static_cast<uint32_t>(mem_size & ~uint64_t{7}));
  if (trace) cpu.set_trace(&std::cerr);

  int status = 0;
  const auto start = std::chrono::steady_clock::now();
  try {
    while (cpu.state() == kpu::Cpu::State::Running) {
      if (cpu.instret() >= max_insns) {
        std::cout.flush();
        std::cerr << "kpu-sim: instruction limit (" << max_insns << ") reached at pc 0x" << std::hex
                  << cpu.pc() << std::dec << '\n';
        status = 124;
        break;
      }
      cpu.step();
    }
    if (cpu.state() == kpu::Cpu::State::Exited) status = cpu.exit_code();
    if (cpu.state() == kpu::Cpu::State::Breakpoint) {
      std::cout.flush();
      std::cerr << "kpu-sim: ebreak at pc 0x" << std::hex << cpu.pc() << std::dec << '\n';
      status = 123;
    }
  } catch (const kpu::Trap& t) {
    std::cout.flush();
    std::cerr << "kpu-sim: trap: " << t.what() << " (pc 0x" << std::hex << cpu.pc() << std::dec
              << ")\n";
    status = 125;
  }
  const std::chrono::duration<double> elapsed = std::chrono::steady_clock::now() - start;
  std::cout.flush();
  if (stats) kpu::print_stats(std::cerr, cpu);
  if (!stats_json.empty()) {
    std::ofstream out(stats_json);
    kpu::write_stats_json(out, cpu, status, elapsed.count());
    out.close();
    if (!out) {
      std::cerr << "kpu-sim: cannot write " << stats_json << '\n';
      return 126;
    }
  }
  return status;
}
