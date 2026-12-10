#pragma once
#include <cstdint>
#include "native.hpp"
namespace snn {
inline constexpr unsigned contract_version = 4;
extern std::uint64_t cpu_retired, spc_retired;
extern std::uint64_t gb_retired, dsp_retired, gsu_retired, sa1_retired;
extern CodeAddress gsu_origin;
extern bool blocked;
[[noreturn]] void missing(const char*, std::uint32_t);
void step_cpu();
void step_spc();
void step_gb();
void step_dsp();
void step_gsu(CodeAddress origin, unsigned opcode);
void step_sa1();
const char* rom_sha256();
const char* ipl_sha256();
const char* boards_sha256();
const char* board();
const char* region();
unsigned save_size();
bool persistent_save();
const char* profile();
const char* media_sha256(const char* role);
const char* media_source_sha256(const char* role);
unsigned media_size(const char* role);
unsigned media_offset(const char* role);
unsigned media_ram_size(const char* role);
bool media_battery(const char* role);
const char* gb_mapper();
}
