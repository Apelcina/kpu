#pragma once

#include <cstdint>

// The named operations of the ISA spec's formulas: one function per name in OPS in
// tools/kpusem.py. All results are fully defined, with no C++ undefined behaviour.
// Memory and system operations are members of Cpu.

namespace kpu {

using u32 = uint32_t;
using s32 = int32_t;
using u64 = uint64_t;
using s64 = int64_t;

inline u32 sll(u32 a, u32 n) { return a << (n & 31); }
inline u32 srl(u32 a, u32 n) { return a >> (n & 31); }
inline u32 sra(u32 a, u32 n) { return static_cast<u32>(static_cast<s32>(a) >> (n & 31)); }

inline u32 mulh_s(u32 a, u32 b) {
  return static_cast<u32>(static_cast<u64>(s64{static_cast<s32>(a)} * s64{static_cast<s32>(b)}) >> 32);
}
inline u32 mulh_u(u32 a, u32 b) { return static_cast<u32>((u64{a} * u64{b}) >> 32); }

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

inline u32 eq(u32 a, u32 b) { return a == b ? 1 : 0; }
inline u32 ne(u32 a, u32 b) { return a != b ? 1 : 0; }
inline u32 lt_s(u32 a, u32 b) { return static_cast<s32>(a) < static_cast<s32>(b) ? 1 : 0; }
inline u32 lt_u(u32 a, u32 b) { return a < b ? 1 : 0; }
inline u32 ge_s(u32 a, u32 b) { return static_cast<s32>(a) >= static_cast<s32>(b) ? 1 : 0; }
inline u32 ge_u(u32 a, u32 b) { return a >= b ? 1 : 0; }

}  // namespace kpu
