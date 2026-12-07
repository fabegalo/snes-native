# Architecture and implementation contracts

## Seven shared boundaries

These follow the logical architecture of fabegalo's x360-native, ps2-native,
ps3-native, xone-native and megadrive-native. They are not seven machine processes.

| Boundary | Implementation |
| --- | --- |
| Launcher/import/preparation | `scripts/snes.py`: inspect, import, prepare and supervise the actual native executable |
| Desktop launcher (optional) | `launcher/`: Qt 6 front end; `launcher/probe.py` reuses `scripts/content.py`, Prepare/Play run `scripts/snes.py`; no hardware or AOT code linked |
| Catalog | `scripts/content.py`: immutable source and payload SHA-256, copier header, revision, region, mapping, chip and save size |
| Offline AOT / native execution | `scripts/codegen.py`, `scripts/adapt.py`, CMake: address-bound operations with all four M/X widths; native SPC700 IPL/RAM operations |
| Integrated hardware | Pinned ares SFC CPU, SMP, S-DSP, PPU, memory, buses, scheduler, DMA/HDMA, interrupt and controller devices |
| Original / Native/Enhanced GPU | Original accurate software PPU; same canonical state is mandatory for any future enhanced renderer |
| Original software | User-supplied cartridge RESET code and SPC700 IPL; future BS-X/SGB firmware remains original software |
| Supervisor / adapters | `src/session.cpp`, `src/host_windows.cpp`: session lifetime, actual controller nodes, hardware reset, atomic SRAM and Win32/GDI/waveOut/XInput |

## Boot and timing

Ordinary SNES power-on initializes the single hardware machine and executes the
cart's RESET vector at bank 0 `$FFFC`. The launcher is a management tool, not a
replacement console shell. CPU versions, PPU revisions, PAL/NTSC clocks, coprocessors
and peripheral behavior require separate qualification. Current ares defaults are
5A22 revision 2, PPU1 revision 1 and PPU2 revision 3; that does not certify any named
physical model. SNES Jr. is not a claimed profile.

Native operations call the upstream bus/cycle semantic helpers. Fetch, operands,
stack traffic, dummy cycles, interrupts, DMA edges and device synchronization remain
in that machinery. PPU Original uses the accurate implementation. S-DSP consumes
the same APURAM written by the native SPC700; no host-generated substitute soundtrack
or independent audio CPU is used. RESET calls the hardware's reset path in the same
machine. Cartridge SRAM survives reset and is saved outside translation caches.
Battery-backed cartridge RAM is persisted; volatile cartridge RAM is allocated
without loading or writing a battery save file.

## Offline translation contract

This first backend is **instruction-granularity, address-bound AOT**, not an optimized
basic-block lifter. Preparation binds every ROM byte offset to compiled semantic
operations (four native M/X variants for the 65C816). At runtime, physical ROM
offsets come from the actual mapped bus. Dispatch uses those immutable address
entries, performs the original timed fetch, verifies its expected byte and invokes
the already compiled operation. Operands remain bus reads, so dynamic data and
modified operands retain hardware behavior. There is no runtime opcode switch,
instruction decoding, generated executable memory or compiler in the session.

Build-local overlays remove the upstream 65C816/SPC700 instruction dispatchers.
Calls to those entry points stop explicitly. Interrupt, wait/stop and instruction
semantic helpers remain. Unsupported enhancement-chip profiles are refused before
execution; their upstream source being linked for the shared device definitions
is not an enabled fallback or an AOT support claim.

SPC700 IPL operations bind to its separately hashed 64-byte image and address.
WRAM/APURAM code needs observed, hash-identified images prepared offline. A missing
entry stops with exit 3 and records a bounded image; only a later preparation can
add native operations. Variants are guarded by mapped address and expected opcode;
operand values are intentionally dynamic. Executing I/O, SRAM or other unprepared
executable mappings is an explicit miss. This conservative coverage strategy can
require many stops for self-modifying code and is not a completeness proof.

Cache identity includes source/payload revision, region, IPL, capture hashes,
generator/runtime source, dependency lock, compiler identity, host architecture
and contract version. Executable and board-wiring hashes are verified before reuse;
the native session independently verifies ROM, IPL and board contracts. Only local
generated code contains translations of the user's inputs. No such code belongs in Git.

`adapt.py` checks the exact upstream commit and refuses a dirty dependency. It uses
exact adaptation anchors, audits all 256 instruction definitions, generates outside
the submodule, and writes before/after SHA-256 receipts to `build/adapted/adaptation.json`.
The overlay enables physical ROM identity lookup and timed native fetch entry points,
selects synchronous host delivery and embeds original upstream controller-pointer
sprites. It does not bypass emulated bus writes or synthesize firmware responses.

## Content and support boundaries

The raw cartridge importer accepts 32 KiB..8 MiB images, optional copier headers,
validated mapping identifiers and RESET vectors. It rejects ambiguous header scores.
It records revision/region and recognizes common enhancement-chip identifiers without
pretending to distinguish every physical board or DSP revision. Unknown metadata is
not mapped to a supported default. Archives, interleaving and ExLoROM remain outside
the importer. Standard LoROM/HiROM/ExHiROM wiring is declared in BML, protected by the
compiled contract and consumed by the same bus for CPU and DMA.

The initial regional configurations are NTSC and PAL hardware paths, with J/U metadata
kept distinct. An imported region or a successful test on one cartridge does not
qualify other regions, revisions, hardware models or every mapping. Evidence records
must state exactly what ran. Game Boy Color-only cartridges are outside SGB1/SGB2.

Next work is driven by shared failures: broaden native writable-code coverage and
memory mappings, validate saves and original game progression, then add Super FX and
SA-1 AOT, remaining chips, original SGB1/SGB2 processing/communication, Satellaview
MCC/BS Memory and authentic BS-X city/content flows, and Sufami Turbo. Each requires
its own firmware, hardware and timing evidence. Broadcast services or absent media
must not be fabricated to claim compatibility.

## Required reference comparison

Consulted 2026-12-07. External status claims are not evidence for snes-native.

| Project | Relevant observation | Decision |
| --- | --- | --- |
| [ares](https://github.com/ares-emulator/ares/tree/99a40a48677075c4b6b120ef69c656fe48fbed98/ares/sfc) | Unified CPU/SMP/DSP/PPU synchronization, timed bus accesses, original device models; ISC core | Pin and reuse hardware/semantic helpers; replace main CPU/SPC700 instruction dispatch offline |
| [bsnes](https://github.com/bsnes-emu/bsnes) | CPU reset/NMI/IRQ sequencing and synchronized PPU stepping; GPL-3.0-or-later core | Accuracy/behavior reference only; no code copied |
| [sp00nznet/snesrecomp](https://github.com/sp00nznet/snesrecomp) | MIT hardware toolkit over LakeSnes, shared PPU/APU/DMA and recomp helpers; title projects supply recompilation | Compare hardware integration and validation approach; do not adopt per-game ports or interpreted APU execution |
| [RetroPortingToolKit/snesrecomp](https://github.com/RetroPortingToolKit/snesrecomp) | Framework documents an interpreter tier and title-specific modifications; PolyForm Noncommercial license | Reference only; no restricted code incorporated and no fallback tier adopted |
| [MAME](https://github.com/mamedev/mame/blob/master/src/mame/nintendo/snes.cpp) | Driver documents board mappings and outstanding synchronization/peripheral limitations; whole distribution GPL, some files BSD | Documentation/behavior reference only; no source incorporated |

The fabegalo sibling projects were compared for immutable imports, seven logical
boundaries, native preparation, shared hardware ownership, original software UI,
bounded diagnostics, separate compatibility labels, evidence and dependency notices.
Their console-specific CPU/service behavior is not transplanted into SNES hardware.
