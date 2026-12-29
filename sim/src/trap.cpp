#include "kpu/trap.h"

#include <cstdio>

namespace kpu {

const char* trap_name(TrapKind k) {
  switch (k) {
    case TrapKind::IllegalInstruction: return "illegal instruction";
    case TrapKind::MisalignedFetch: return "misaligned fetch";
    case TrapKind::FetchFault: return "fetch fault";
    case TrapKind::MisalignedLoad: return "misaligned load";
    case TrapKind::LoadFault: return "load fault";
    case TrapKind::MisalignedStore: return "misaligned store";
    case TrapKind::StoreFault: return "store fault";
    case TrapKind::BadEcall: return "bad ecall";
  }
  return "unknown trap";
}

static std::string trap_message(TrapKind kind, uint32_t addr, const std::string& detail) {
  char buf[64];
  std::snprintf(buf, sizeof buf, "%s at 0x%08x", trap_name(kind), addr);
  return detail.empty() ? std::string(buf) : std::string(buf) + " (" + detail + ")";
}

Trap::Trap(TrapKind kind, uint32_t addr, const std::string& detail)
    : std::runtime_error(trap_message(kind, addr, detail)), kind_(kind), addr_(addr) {}

}  // namespace kpu
