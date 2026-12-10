#pragma once
#include <cstdint>
#include <span>
namespace snn {
enum MemoryKind : unsigned {
  Unknown, CartROM, WRAM, CartRAM, DownloadRAM, BSMemory,
  SlotAROM, SlotBROM, SlotARAM, SlotBRAM, MCC,
  GBROM, GBBoot, GBWRAM, GBHRAM, GBCartRAM,
  GSUCache, GSUFixed, SA1IRAM,
  SA1MMC, SA1BWRAM  // S-CPU map tags resolved through the SA-1 queries
};
struct CodeAddress { unsigned kind=Unknown, offset=0, byte=0; };
CodeAddress cpu_address(unsigned);
CodeAddress gb_address(unsigned);
CodeAddress sa1_address(unsigned);
std::span<const std::uint8_t> memory_bytes(unsigned kind);
}
