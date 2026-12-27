#pragma once

#include <cstdint>
#include <stdexcept>
#include <string>

namespace kpu {

enum class TrapKind {
  IllegalInstruction,
  MisalignedFetch,
  FetchFault,
  MisalignedLoad,
  LoadFault,
  MisalignedStore,
  StoreFault,
  BadEcall,
};

const char* trap_name(TrapKind k);

// Phase 1 has no trap handlers: a trap stops the simulation.
class Trap : public std::runtime_error {
 public:
  Trap(TrapKind kind, uint32_t addr, const std::string& detail = {});
  TrapKind kind() const { return kind_; }
  uint32_t addr() const { return addr_; }

 private:
  TrapKind kind_;
  uint32_t addr_;
};

}  // namespace kpu
