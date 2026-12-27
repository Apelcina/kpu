#include "kpu/cpu.h"

#include <cstdio>
#include <ostream>
#include <string>

#include "kpu/trap.h"

namespace kpu {

namespace {
// ABI register numbers used by the ecall interface.
constexpr unsigned kA0 = 1;
constexpr unsigned kA7 = 8;
constexpr unsigned kSp = 30;
}  // namespace

Cpu::Cpu(Memory& mem, std::ostream& console) : mem_(mem), console_(console) {}

void Cpu::reset(u32 pc, u32 sp) {
  x_.fill(0);
  x_[kSp] = sp;
  pc_ = pc;
  state_ = State::Running;
  exit_code_ = 0;
  instret_ = 0;
  op_counts_.fill(0);
}

void Cpu::step() {
  const u32 word = mem_.fetch32(pc_);
  const Decoded d = decode(word);
  if (trace_) {
    char buf[32];
    std::snprintf(buf, sizeof buf, "%08x: %08x  ", pc_, word);
    *trace_ << buf << disassemble(d, pc_) << '\n';
  }
  execute(d);
  ++instret_;
  ++op_counts_[static_cast<std::size_t>(d.op)];
}

void Cpu::execute(const Decoded& d) {
  const u32 pc = pc_;
  u32 npc = pc + 4;
  switch (d.op) {
#include "kpu_exec_gen.inc"
    case Op::ILLEGAL:
    case Op::COUNT:
      {
      char buf[24];
      std::snprintf(buf, sizeof buf, "word 0x%08x", d.raw);
      throw Trap(TrapKind::IllegalInstruction, pc, buf);
    }
  }
  pc_ = npc;
}

void Cpu::ecall() {
  const u32 service = R(kA7);
  const u32 arg = R(kA0);
  switch (service) {
    case 0:  // exit(a0)
      exit_code_ = static_cast<int>(arg & 0xFF);
      state_ = State::Exited;
      break;
    case 1:  // putchar(a0)
      console_.put(static_cast<char>(arg & 0xFF));
      break;
    case 2:  // print signed decimal(a0)
      console_ << static_cast<s32>(arg);
      break;
    default:
      throw Trap(TrapKind::BadEcall, pc_, "service " + std::to_string(service));
  }
}

}  // namespace kpu
