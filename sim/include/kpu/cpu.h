#pragma once

#include <array>
#include <cstdint>
#include <iosfwd>

#include "kpu/memory.h"
#include "kpu/ops.h"
#include "kpu_isa_gen.h"

namespace kpu {

// Functional (instruction-accurate) KPU32 model. Decode, execute and
// disassembly come from code generated from spec/kpu32.yaml.
class Cpu {
 public:
  enum class State { Running, Exited, Breakpoint };

  Cpu(Memory& mem, std::ostream& console);

  void reset(u32 pc, u32 sp);
  void step();  // one instruction; throws Trap

  State state() const { return state_; }
  int exit_code() const { return exit_code_; }
  u32 pc() const { return pc_; }
  u32 reg(unsigned i) const { return x_[i]; }
  u64 instret() const { return instret_; }
  const std::array<u64, static_cast<std::size_t>(Op::COUNT)>& op_counts() const { return op_counts_; }

  void set_trace(std::ostream* trace) { trace_ = trace; }

 private:
  void execute(const Decoded& d);

  // ---- used by the code generated from the spec's formulas ----
  u32 R(unsigned i) const { return x_[i]; }
  void W(unsigned i, u32 v) {
    if (i != 0) x_[i] = v;
  }
  u32 load8_s(u32 a) const { return static_cast<u32>(s32{static_cast<int8_t>(mem_.load8(a))}); }
  u32 load8_u(u32 a) const { return mem_.load8(a); }
  u32 load16_s(u32 a) const { return static_cast<u32>(s32{static_cast<int16_t>(mem_.load16(a))}); }
  u32 load16_u(u32 a) const { return mem_.load16(a); }
  u32 load32(u32 a) const { return mem_.load32(a); }
  void store8(u32 a, u32 v) { mem_.store8(a, static_cast<uint8_t>(v)); }
  void store16(u32 a, u32 v) { mem_.store16(a, static_cast<uint16_t>(v)); }
  void store32(u32 a, u32 v) { mem_.store32(a, v); }
  void ecall(u32 service, u32 arg);
  void ebreak() { state_ = State::Breakpoint; }

  Memory& mem_;
  std::ostream& console_;
  std::ostream* trace_ = nullptr;
  std::array<u32, kNumRegs> x_{};
  u32 pc_ = 0;
  State state_ = State::Running;
  int exit_code_ = 0;
  u64 instret_ = 0;
  std::array<u64, static_cast<std::size_t>(Op::COUNT)> op_counts_{};
};

}  // namespace kpu
