# Architecture and implementation contracts

## Seven shared boundaries

These follow the logical architecture of fabegalo's x360-native, ps2-native,
ps3-native, xone-native and megadrive-native. They are not seven machine processes.

| Boundary | Implementation |
| --- | --- |
| Launcher/import/preparation | `scripts/snes.py`: inspect, import, prepare and supervise the actual native executable |
| Desktop launcher (optional) | `launcher/`: Qt 6 front end; `launcher/probe.py` reuses `scripts/content.py`, Prepare/Play run `scripts/snes.py`; no hardware or AOT code linked |
| Catalog | `scripts/content.py`: immutable source and payload SHA-256, copier header, revision, region, mapping, chip and save size; `scripts/family.py`: adapter profile, board wiring and read-only secondary media validation |
| Offline AOT / native execution | `scripts/codegen.py`, `scripts/adapt.py`, `scripts/family_adapt.py`, `scripts/ram_aot.py`, CMake: address-bound operations with all four M/X widths; native SPC700 IPL/RAM and SGB SM83 operations; `src/native.cpp` maps each fetch to its physical memory kind and offset |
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
Battery-backed cartridge and media RAM is persisted like a battery: changed bytes are
written atomically about every two seconds, at exit and after an AOT stop (the machine halts
before the unprepared instruction), never from a machine that failed to start. Volatile
cartridge RAM is allocated without loading or writing a battery save file.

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
semantic helpers remain. The uPD7725 overlay does the same for `uPD96050::exec()`:
each program word becomes a template argument of the upstream OP/RT/JP semantics, so
the generated `dsp-guest.cpp` binds all 2,048 program addresses of the hashed firmware
to code whose field decoding is resolved at compile time. NECDSP keeps its thread,
clock, `synchronize(cpu)` and DR/SR bus registers; each step still compares the word
the chip holds before running its compiled entry. The firmware is a secondary medium
in the cache identity, and the board text is copied from the pinned ares board database.

Super FX (approved 2026-12-09). The GSU overlay replaces the `GSU::instruction(n8)`
switch with 256 generated members whose register operand is a constant; the switch
entry stops. `SuperFX::main` keeps its thread, `step`/`synchronize(cpu)`, the R14 ROM
buffer, the delayed RAM write buffer, RON/RAN waits, CLSR/MS0 timing, both pixel caches,
PLOT/RPIX and the STOP IRQ; only "execute the pipeline byte" becomes `snn::step_gsu`.
The GSU executes the byte held in its one-byte pipeline, fetched earlier from cartridge
ROM, GSU RAM or the 512-byte instruction cache. The overlay records the physical origin
of every fetched byte: cache lines keep the ROM/RAM offset they were filled from, bytes
the CPU writes through `$3100-$32FF` become their own `GSUCache` kind, and the NOP that
STOP/power load is a fixed hardware value. `gsu-guest.cpp` binds (kind, offset, byte):
the whole hashed ROM, GSU-RAM variants (shared with the CPU's cartridge-RAM variants and
captures) and cache variants. A miss stops with `AOT_MISS cpu=gsu` and records a bounded
image of the origin memory. The CPU sees GSU ROM/RAM as `CartROM`/`CartRAM`; while the
GSU owns the ROM the CPU reads its fixed vectors, so a CPU fetch there fails the guard
instead of executing them. The board is the pinned ares `GSU-RAM` heuristic; work RAM
follows the extended header or 32 KiB, battery as in the pinned importer, and the
oscillator is the pinned 21.44 MHz. MARIO Chip 1 boards (Star Fox) take the CPU clock
on hardware; that clock and every chip revision (VCR) remain unqualified.

SA-1 (approved 2026-12-09). ares models the SA-1 as a `WDC65816` subclass, so the
1,024 generated mode variants serve it unchanged; `SA1::main` replaces only
`instruction()` with `snn::step_sa1`, keeping its interrupt, WAI/STP, RDYB/RESB, DMA,
character conversion, arithmetic, timers, bus-conflict stepping and synchronization.
Its native address query follows `SA1::read` and the MMC bank registers (ROM, 2 KiB
IRAM, linear BW-RAM); the bitmap BW-RAM view is not executable and stops. The S-CPU's
MMC, BW-RAM and IRAM maps get the same queries; `step_sa1` shares the CPU's prepared
tables. The static analysis reads ROM through the power-on MMC banks (CB..FB = 0..3) and
places S-CPU writes to `$3000-37FF` in I-RAM and to `$40-4F`/`$6000-7FFF` in BW-RAM.
For stores and block moves to `$0000-07FF` in banks `$00-3F` and `$80-BF`, it prepares
both S-CPU WRAM and SA-1 I-RAM candidates. Each fetch still checks the actual chip,
physical offset and byte. A captured I-RAM page also belongs to the shared WDC65816
table. Unknown code still stops the session. The SA-1 has its own retirement counter.

Unsupported enhancement-chip profiles are refused before
execution; their upstream source being linked for the shared device definitions
is not an enabled fallback or an AOT support claim.

SPC700 IPL operations bind to its separately hashed 64-byte image and address.
`scripts/ram_aot.py` now derives writable-code candidates directly from the hashed
original inputs, before execution. It tracks constant 65C816 registers and operand
widths, binary arithmetic and known branch conditions, indexed writes and bounded
generation loops, and constant MVN/MVP copies with supported ROM wiring.
It starts with the reset direct page as a candidate and tracks TCD changes.
For absolute stores it recognizes PEA followed by two PLB instructions, using
the high byte for DBR. An untracked PLB retains the original bank-zero
candidate. The analysis tracks known direct-page pointer/length cells,
indexed and indirect ROM reads, absolute
and long ROM loads (absolute data reads assume DBR equals the code's bank; a wrong
assumption only adds a guarded variant that never matches), destinations in WRAM,
battery cartridge RAM following the declared LoROM/HiROM masks and the BS-X SRAM
pages (`$10-17:5000-5FFF`), with BS-X ROM read through the MCC's power-on LoROM view; GSU
work RAM and the CPU's GSU cache window over the GSU-RAM board's ROM views (a cache window
byte is placed at all 32 possible CBR alignments, since CBR is unknown offline); general
DMA from ROM to WRAM through WMDATA (`$2180`, modes 0/2/6), with the channel registers, WMADD
and `$420B` tracked like other constant stores and DAS/A1T/WMADD advanced in channel order;
small JSR/JSL call chains into audio uploaders or DMA routines, carrying registers and
direct-page cells; and constant data/destination writes to the SNES audio ports.
I/O acknowledgement loops have an analysis-only fall-through summary; no hardware
acknowledgement, upload or state is fabricated in the native machine. It also
co-analyzes audio-driver loaders: when a constant CPU path ends an IPL upload with
a jump, the bytes that path uploaded run offline in a symbolic SPC700 subset until
their first port-0 wait. Each port-0 handshake from a constant CPU path that is not
in IPL mode is a snapshot, and each loader wait (a `$F4` read branching to itself)
consumes one, mirroring the CPU acknowledgement summary. Known stores after the first
handshake become guarded candidates; unknown values, opcodes or control flow end
the run, within explicit step budgets. It also
recognizes bounded, terminated SPC700 upload streams and literal SM83 WRAM/HRAM
writes. A single SPC block needs a stack initialization signature near entry and
a terminating jump to its base. An immediately following complete driver at the
same base may supply the signature for a bootstrap. The symbolic loader tracks
initial copies from the bootstrap under both direct-page selections, stopping
at the first port wait. A jump into a later contiguous block must stay within
the leading run of code. Two sparse blocks can qualify when the first jumps
internally to stack setup and the stream terminates at its base.
For split streams, a stronger prologue and at least three complete blocks
must identify a unique second 32 KiB ROM window.
The scan stops after 128 MiB of candidate pairs. Ambiguous continuations add no
bindings. The native CPU still performs every transfer through the original bus.
Sparse native bindings retain the physical destination and expected byte;
holes in an upload are never filled with invented instructions. All propagation
and instruction decoding for this analysis happen offline, without starting a
discovery game session or writing originals.

Candidate analysis is conservative: ROM data may resemble an upload or instruction
sequence. Such over-approximations only add guarded address/byte variants. They do
not change any bus write, CPU state, timing or actual upload. This is not full
control-flow or decompression analysis. Unknown loads end constant propagation;
loops, calls, analysis steps, variants and aggregate output have explicit budgets. `preparation.json`
therefore records `complete: false`; no whole-game coverage proof is claimed.

Whole images (cartridge and secondary-media ROM, captured RAM pages) keep direct
offset arrays. Sparse static variants are emitted as one sorted table of
`(memory kind, offset, expected byte)` keys searched in logarithmic time; the
address and byte guard is unchanged.

Observed hash-identified RAM images remain optional additional offline inputs.
For an SPC700 capture the offline pass considers at most 256 indexed copy
loops, each with a 1 KiB source window. It also tracks narrow immediate masks
through at most eight operations into an absolute store in the next 32 bytes
of code. The captured target byte must be one of the possible results. Only
the remaining guarded values are added, capped at 65,536 address/byte pairs.
A genuinely missing entry still stops with exit 3 and records a bounded image.
Only a later offline build can add operations. Variants remain guarded by mapped
address and expected opcode, while operands are dynamic bus reads. There is no
generic opcode-indexed dispatcher for unprepared RAM or interpreter/JIT fallback.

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
not mapped to a supported default.

Adapter cartridges select an experimental profile: SGB1/SGB2 (ICD with a native
SM83 over the Game Boy cartridge and its 256-byte boot ROM), Satellaview/BS-X (MCC,
download RAM and a BS Memory pack) and Sufami Turbo (two slots). Their secondary
media are read-only options with size, header and mapper checks; CGB-only software,
unqualified Game Boy mappers and BS flash packs without explicit chip identity are
refused. `family_adapt.py` derives the MCC native address query from the pinned
mapping code instead of duplicating it. Owned fixtures exercise this wiring; it is
not evidence that original SGB or BS-X firmware boots. Archives, interleaving and ExLoROM remain outside
the importer. Standard LoROM/HiROM/ExHiROM wiring is declared in BML, protected by the
compiled contract and consumed by the same bus for CPU and DMA.

The initial regional configurations are NTSC and PAL hardware paths, with J/U metadata
kept distinct. An imported region or a successful test on one cartridge does not
qualify other regions, revisions, hardware models or every mapping. Evidence records
must state exactly what ran. Game Boy Color-only cartridges are outside SGB1/SGB2.

Next work is driven by shared failures: broaden native writable-code coverage and
memory mappings, validate saves and original game progression, then add Super FX and
SA-1 AOT and remaining chips, and qualify the adapter profiles with original SGB1/SGB2
boot and communication, authentic BS-X city/content flows and more Sufami Turbo media. Each requires
its own firmware, hardware and timing evidence. Broadcast services or absent media
must not be fabricated to claim compatibility.

## Binary distribution

The version comes from Conventional Commits: `scripts/compute_version.py` applies the rules
of x360-native's `compute-version.ps1`, continuing from the published v0.1.0-alpha.2. A
release tag is the computed version, optionally with its channel suffix; CI builds
`<computed>-ci.<run>` and a checkout `<computed>-dev`. CI and `scripts/package.py` write
`VERSION`, which CMake (launcher `LAUNCHER_VERSION`, `snn-machine --version` and the session
result's `version`), `snes.py --version`, the preparation fingerprint, package names,
manifests and the updater read.
`scripts/package.py` builds one archive per OS/architecture on its own native CI runner.
The archive holds the launcher, the CLI scripts, the runtime sources, an exported subset of
the pinned ares tree (raw Git blobs listed in `external/ares-source.json`; `adapt.py`
verifies every blob id when no `.git` exists, so build-local adaptations still start from
the exact pin) and, on Windows, Python, CMake, Ninja and the C++ runtime from hash-pinned
official archives; on Linux and macOS, the Qt runtime and SDL 3 built from its pinned source. `verify_package.py` checks the exact file set, SHA-256 of every file,
binary architecture and the absence of cartridges, firmware, saves, caches and diagnostics.

A package root is identified by `package-manifest.json` and is read-only. All writable data
goes to `SNN_DATA_DIR` (default `%LOCALAPPDATA%\snes-native`): `build/`, `aot/`, `state/`,
`content/`, `discovery/` and `launcher/`. A new version replaces the package folder and keeps
the data; the version in the fingerprint forces one rebuild of prepared machines. Preparation
still runs only from the launcher or CLI before a session, never from a running machine.

Keyboard bindings are a host-adapter setting: `--controls` takes `Button Key` lines and maps
them onto the same controller port; XInput keeps a fixed map.

The interactive host adapter is selected at build time and only exchanges frames, PCM samples
and button states with the shared machine: Win32 (window, waveOut, XInput) on Windows, and
`src/host_sdl.cpp` over SDL 3 (window, audio stream, gamepad) on Linux and macOS. Both pace a
session by keeping at most eight 1,024-frame audio blocks queued, keep the same default keys
and positional controller-1 layout, and leave bus, clock, interrupt, DMA, PPU and S-DSP
state untouched. Without SDL 3 a Linux/macOS machine is headless-only. The update check
(`scripts/update.py`) only reads GitHub Releases and orders `alpha < beta < rc < stable`;
it downloads nothing. A platform is published only when it has an interactive host adapter
and its CI build, tests, package verification and clean-install smoke pass; on Linux and
macOS that smoke includes an SDL session on dummy video/audio drivers. Publication is not
execution validation: only platforms with recorded original-software sessions on real
hardware (Windows x64 today) are marked `execution_validated`.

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
