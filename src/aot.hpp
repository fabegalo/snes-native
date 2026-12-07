#pragma once
#include <cstdint>
namespace snn {
inline constexpr unsigned contract_version = 1;
extern std::uint64_t cpu_retired, spc_retired;
extern bool blocked;
[[noreturn]] void missing(const char*, std::uint32_t);
void step_cpu();
void step_spc();
const char* rom_sha256();
const char* ipl_sha256();
const char* boards_sha256();
const char* board();
const char* region();
unsigned save_size();
bool persistent_save();
}
