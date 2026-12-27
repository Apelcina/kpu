#pragma once

#include <array>
#include <cstdint>
#include <iosfwd>

#include "kpu/memory.h"
#include "kpu_isa_gen.h"

namespace kpu {

using u32 = uint32_t;
using s32 = int32_t;
using u64 = uint64_t;
using s64 = int64_t;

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

  // ---- helper API used by the spec's semantics snippets ----
  u32 R(unsigned i) const { return x_[i]; }
  void W(unsigned i, u32 v) {
    if (i != 0) x_[i] = v;
  }
  uint8_t load8(u32 a) const { return mem_.load8(a); }
  uint16_t load16(u32 a) const { return mem_.load16(a); }
  u32 load32(u32 a) const { return mem_.load32(a); }
  void store8(u32 a, uint8_t v) { mem_.store8(a, v); }
  void store16(u32 a, uint16_t v) { mem_.store16(a, v); }
  void store32(u32 a, u32 v) { mem_.store32(a, v); }
  void ecall();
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

// Arithmetic helpers with fully defined results (no C++ UB, no traps).
inline u32 div_s(u32 a, u32 b) {
  if (b == 0) return 0xFFFFFFFFu;
  if (a == 0x80000000u && b == 0xFFFFFFFFu) return a;
  return static_cast<u32>(static_cast<s32>(a) / static_cast<s32>(b));
}
inline u32 div_u(u32 a, u32 b) { return b == 0 ? 0xFFFFFFFFu : a / b; }
inline u32 rem_s(u32 a, u32 b) {
  if (b == 0) return a;
  if (a == 0x80000000u && b == 0xFFFFFFFFu) return 0;
  return static_cast<u32>(static_cast<s32>(a) % static_cast<s32>(b));
}
inline u32 rem_u(u32 a, u32 b) { return b == 0 ? a : a % b; }

}  // namespace kpu
