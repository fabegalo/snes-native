#include "native.hpp"
#include <sfc/sfc.hpp>
#include <gb/gb.hpp>
using namespace ares;

namespace snn {
std::span<const std::uint8_t> memory_bytes(unsigned kind) {
  static_assert(sizeof(n8)==1);
  auto bytes=[](const n8* data,unsigned size){return std::span<const std::uint8_t>(reinterpret_cast<const std::uint8_t*>(data),size);};
  using namespace SuperFamicom;
  switch(kind){
  case CartROM:
    if(cartridge.has.MCC)return bytes(mcc.rom.data(),mcc.rom.size());
    if(cartridge.has.SA1)return bytes(sa1.rom.data(),sa1.rom.size());
    if(cartridge.has.SuperFX)return bytes(superfx.rom.data(),superfx.rom.size());
    return bytes(cartridge.rom.data(),cartridge.rom.size());
  case WRAM: return bytes(cpu.wram,sizeof(cpu.wram));
  case CartRAM:
    if(cartridge.has.SuperFX)return bytes(superfx.ram.data(),superfx.ram.size());
    if(cartridge.has.SA1)return bytes(sa1.bwram.data(),sa1.bwram.size());
    return bytes(cartridge.ram.data(),cartridge.ram.size());
  case SA1IRAM: return bytes(sa1.iram.data(),sa1.iram.size());
  case GSUCache: return bytes(superfx.cache.buffer,sizeof(superfx.cache.buffer));
  case DownloadRAM: return bytes(mcc.psram.data(),mcc.psram.size());
  case BSMemory: return bytes(bsmemory.memory.data(),bsmemory.size());
  case SlotAROM: return bytes(sufamiturboA.rom.data(),sufamiturboA.rom.size());
  case SlotBROM: return bytes(sufamiturboB.rom.data(),sufamiturboB.rom.size());
  case SlotARAM: return bytes(sufamiturboA.ram.data(),sufamiturboA.ram.size());
  case SlotBRAM: return bytes(sufamiturboB.ram.data(),sufamiturboB.ram.size());
  case GBWRAM: return bytes(GameBoy::cpu.wram.data(),GameBoy::cpu.wram.size());
  case GBHRAM: return bytes(GameBoy::cpu.hram.data(),GameBoy::cpu.hram.size());
  case GBCartRAM: {
    auto ram=GameBoy::cartridge.board->nativeRAM();
    return bytes(ram.data(),ram.size());
  }
  default: return {};
  }
}

static CodeAddress physical(CodeAddress address){
  auto memory=memory_bytes(address.kind);
  if(memory.empty() || address.offset>=memory.size())return {};
  address.byte=memory[address.offset];
  return address;
}

CodeAddress sa1_address(unsigned pc){return physical(SuperFamicom::sa1.nativeAddress(pc));}

CodeAddress cpu_address(unsigned pc){
  using namespace SuperFamicom;
  auto address=bus.nativeCode(pc);
  if(address.kind==snn::MCC)address=mcc.nativeAddress(address.offset);
  if(address.kind==SA1MMC || address.kind==SA1BWRAM || address.kind==SA1IRAM)address=sa1.nativeCPU(address.kind,address.offset);
  auto memory=memory_bytes(address.kind);
  if(memory.empty())return {};
  if(address.kind==SlotAROM || address.kind==SlotBROM || address.kind==SlotARAM || address.kind==SlotBRAM)
    address.offset&=unsigned(memory.size()-1);
  if(address.offset>=memory.size())return {};
  address.byte=memory[address.offset];
  return address;
}

CodeAddress gb_address(unsigned pc){
  using namespace GameBoy;
  if(pc<256 && cartridge.bootromEnable && GameBoy::system.bootROM.size()==256)
    return {GBBoot,pc,unsigned(GameBoy::system.bootROM.read(pc))};
  if(pc<0x8000 || (pc>=0xa000 && pc<0xc000))
    return cartridge.board?cartridge.board->nativeAddress(pc):CodeAddress{};
  if(pc>=0xc000 && pc<0xfe00){
    unsigned offset=cpu.wramAddress(pc & 0x1fff);
    return {GBWRAM,offset,unsigned(cpu.wram.read(offset))};
  }
  if(pc>=0xff80 && pc<0xffff)return {GBHRAM,pc & 127,unsigned(cpu.hram.read(pc & 127))};
  return {};
}
}
