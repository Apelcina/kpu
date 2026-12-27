#include "kpu/memory.h"

#include <algorithm>
#include <cstdio>
#include <stdexcept>
#include <string>

#include "kpu/trap.h"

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

Memory::Memory(std::size_t size) : bytes_(size, 0) {}

void Memory::load_image(const std::vector<uint8_t>& image, uint32_t base) {
  if (base > bytes_.size() || image.size() > bytes_.size() - base)
    throw std::runtime_error("program image does not fit in memory");
  std::copy(image.begin(), image.end(), bytes_.begin() + base);
}

void Memory::check(uint32_t addr, unsigned size, bool is_store) const {
  if (addr % size != 0)
    throw Trap(is_store ? TrapKind::MisalignedStore : TrapKind::MisalignedLoad, addr);
  if (static_cast<std::size_t>(addr) + size > bytes_.size())
    throw Trap(is_store ? TrapKind::StoreFault : TrapKind::LoadFault, addr);
}

uint32_t Memory::read(uint32_t addr, unsigned size) const {
  uint32_t v = 0;
  for (unsigned i = 0; i < size; ++i) v |= static_cast<uint32_t>(bytes_[addr + i]) << (8 * i);
  return v;
}

void Memory::write(uint32_t addr, unsigned size, uint32_t v) {
  for (unsigned i = 0; i < size; ++i) bytes_[addr + i] = static_cast<uint8_t>(v >> (8 * i));
}

uint8_t Memory::load8(uint32_t a) const { check(a, 1, false); return static_cast<uint8_t>(read(a, 1)); }
uint16_t Memory::load16(uint32_t a) const { check(a, 2, false); return static_cast<uint16_t>(read(a, 2)); }
uint32_t Memory::load32(uint32_t a) const { check(a, 4, false); return read(a, 4); }
void Memory::store8(uint32_t a, uint8_t v) { check(a, 1, true); write(a, 1, v); }
void Memory::store16(uint32_t a, uint16_t v) { check(a, 2, true); write(a, 2, v); }
void Memory::store32(uint32_t a, uint32_t v) { check(a, 4, true); write(a, 4, v); }

uint32_t Memory::fetch32(uint32_t a) const {
  if (a % 4 != 0) throw Trap(TrapKind::MisalignedFetch, a);
  if (static_cast<std::size_t>(a) + 4 > bytes_.size()) throw Trap(TrapKind::FetchFault, a);
  return read(a, 4);
}

}  // namespace kpu
