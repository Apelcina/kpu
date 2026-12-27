#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

namespace kpu {

// Flat little-endian physical memory starting at address 0. Accesses must be
// naturally aligned and in range, or they raise a Trap.
class Memory {
 public:
  explicit Memory(std::size_t size);

  std::size_t size() const { return bytes_.size(); }
  void load_image(const std::vector<uint8_t>& image, uint32_t base);

  uint8_t load8(uint32_t addr) const;
  uint16_t load16(uint32_t addr) const;
  uint32_t load32(uint32_t addr) const;
  void store8(uint32_t addr, uint8_t v);
  void store16(uint32_t addr, uint16_t v);
  void store32(uint32_t addr, uint32_t v);

  // Instruction fetch: separate so faults are reported as fetch faults.
  uint32_t fetch32(uint32_t addr) const;

 private:
  void check(uint32_t addr, unsigned size, bool is_store) const;
  uint32_t read(uint32_t addr, unsigned size) const;
  void write(uint32_t addr, unsigned size, uint32_t v);

  std::vector<uint8_t> bytes_;
};

}  // namespace kpu
