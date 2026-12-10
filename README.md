<div align="center">

<img src="docs/assets/snes-native-banner.webp" alt="snes-native — Super Nintendo and Super Famicom native AOT concept artwork" width="100%" />

</div>

<sub>Concept artwork, not a runtime screenshot. Super FX and other enhancement chips shown are future targets, not certified features.</sub>

# snes-native

**Original Super Nintendo software, offline native execution.**

[English](README.md) · [Português (Brasil)](README.pt-BR.md) · [Architecture](docs/architecture.md) · [Evidence](docs/evidence.md) · [Licenses](THIRD_PARTY_NOTICES.md)

Experimental C++20/CMake research for the Super Nintendo / Super Famicom family.
The management launcher identifies a cartridge, prepares address-bound 65C816 and
SPC700 operations offline, compiles a native machine and boots the cartridge's
RESET vector. One pinned ares hardware state supplies the buses, clocks, DMA/HDMA,
NMI/IRQ, PPU1/PPU2, WRAM/VRAM/OAM/CGRAM/SRAM and S-DSP. No console dashboard is invented.

**This is not a general compatibility or physical-hardware fidelity claim.**
See the dated evidence for actual execution results. Imported, compiled, rendered
and playable are separate states. No commercial game is certified playable.
No game, firmware, saved RAM or translation of proprietary software is distributed.

The maintainer's local Windows x64 tests of **Super Mario World (USA)** and
**Donkey Kong Country (USA, Rev 2)** reported good presentation, working audible
sound and controls. Full campaigns, in-game save/reload and hardware fidelity
remain unqualified. See the [session evidence](docs/evidence.md).

![Gothicvania running from its original homebrew cartridge through native operations](docs/gothicvania-native.png)

Actual Windows x64 native-session output: original Gothicvania v1.0.0, entered through
recorded SNES controller events. Homebrew by Tom D; CC0 art adapted from ansimuz.
This capture demonstrates the reached scene, not full-game or hardware certification.

## Build and use

Requirements: Git, Python 3.10+, CMake 3.24+, Ninja and Clang with C++20 support.
Windows x64 also requires the installed MSVC headers/libraries and Windows SDK.
Run from an x64 C++ developer shell with `clang-cl`, CMake and Ninja on PATH.
The project does not install a toolchain automatically.

```powershell
git clone --recurse-submodules https://github.com/fabegalo/snes-native.git
cd snes-native
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=clang-cl -DCMAKE_CXX_COMPILER=clang-cl
cmake --build build --parallel 3
ctest --test-dir build --output-on-failure
python scripts/snes.py import "content/roms/snes/your-game.sfc"
python scripts/snes.py prepare "content/roms/snes/your-game.sfc"
python scripts/snes.py play "content/roms/snes/your-game.sfc"
```

`prepare` performs the offline C++ generation and native compilation. It also
analyzes the original inputs for constant RAM writes, bounded code-generation
loops, constant ROM-to-RAM block moves, SM83 literal writes, SPC700 upload
streams, audio-port transfer routines and the transfers an uploaded audio-driver loader receives. These variants are compiled before the first session;
they do not require earlier gameplay captures. `play` reuses a matching cache.
The running machine never invokes a compiler. `preparation.json` records the
analysis and explicitly marks whole-game completeness as unproven. An unknown
variant still produces **AOT_MISS (exit 3)** rather than a hidden execution fallback.
Legacy RAM captures remain optional additional inputs for diagnosed cases.
There is no instruction-interpreter or JIT fallback for the main CPU, SPC700 or SGB SM83.

Place your own authorized files here (create the directories after cloning):

| Content | Local path |
| --- | --- |
| Raw SNES cartridges (`.sfc` / `.smc`) | `content/roms/snes/` |
| SPC700 IPL, exactly 64 bytes | `content/firmware/spc700/ipl.rom` |
| Original BS-X cartridge (experimental profile) | `content/firmware/satellaview/original/` |
| Modified BS-X dumps, kept separate | `content/firmware/satellaview/modified/` |
| SGB-compatible Game Boy cartridges (experimental profile) | `content/roms/super-game-boy/` |
| SGB1/SGB2 cartridge and 256-byte boot ROM | `content/firmware/super-game-boy/` |

Ordinary SNES consoles have no separate system boot BIOS. The audio processor's
IPL is required. `--ipl path/to/ipl.rom` overrides its default location. Archives
and interleaved dumps are not accepted. A 512-byte copier header is recognized;
the original file remains unchanged. Header metadata does not establish authenticity.
Game Boy Color-only software is incompatible with original SGB1/SGB2 hardware.

Adapter cartridges are recognized from their header and take their secondary media
as read-only options; media that does not belong to the profile is refused:

| Adapter (primary cartridge) | Options |
| --- | --- |
| Super Game Boy / Super Game Boy 2 | `--gb-rom <Game Boy cartridge>` and `--gb-boot <matching 256-byte boot ROM>`, both required; linear, MBC1, MBC3 and MBC5 mappers only |
| Satellaview / BS-X | `--bs-memory <512 KiB mask-ROM pack>`, or `--bs-flash <1 MiB pack>` with `--bs-flash-info <chip identity>`; no serial is invented |
| Sufami Turbo | `--slot-a` / `--slot-b <Sufami Turbo cartridge>` |

These profiles are experimental. Owned fixtures exercise their wiring, and the original
Sufami Turbo BIOS has run with a supplied cartridge, and the original BS-X cartridge
reached its own town and kept its player registration across sessions, without a
memory pack (see the evidence). Broadcast content, an original SGB boot and full
adapter behavior are not certified. The desktop launcher passes these options (below).

For a bounded headless session:

```powershell
python scripts/snes.py play "content/roms/snes/your-game.sfc" --headless --frames 600
```

Keyboard: arrows = D-pad; Z/X = B/A; A/S = Y/X; Q/W = L/R; Shift = Select;
Enter = Start; F1 = hardware Reset; Escape/window close = exit. The Windows adapter
also maps XInput controller 1. Physical controller behavior requires separate testing.
`--input-script recording.txt` accepts `first-frame end-frame Button` intervals
(end exclusive), entering through the same controller hardware.

Imports, generated sources, compiled machines, discovery images, state and diagnostics
stay in ignored `.local/`. Cartridge saves use `.local/state/<ROM SHA-256>/save.ram`,
outside disposable AOT caches, with length validation and atomic replacement.
Adapter profiles use `.local/state/<profile>/<SHA-256>/`; battery-backed secondary
media saves use `.local/state/media/<media SHA-256>/`.
The launcher prevents simultaneous sessions from sharing a save directory. A forced
termination can leave `session.lock`; remove it only after verifying the session ended.
Diagnostics retain the last frame (PPM), the first ten seconds of 48 kHz stereo PCM
(WAV), and actual retirement/output counters (JSON). Discovery is bounded to
1 GiB / 200 files per ROM/IPL combination. Do not publish these proprietary inputs.

### Desktop launcher

**snes-native** is an optional Qt 6 desktop front end over `scripts/snes.py`: a sidebar
with Home, Library, Firmware, Settings and About, in English or Brazilian Portuguese.
It links no hardware or AOT code and does not imitate a console menu.

- **Library** references your `.sfc` / `.smc` cartridges in place; originals are only
  read. `scripts/content.py` identifies each file, so mapping, enhancement chip and
  region come from the same importer the CLI uses. A PNG/JPEG/WebP with the same
  basename, beside the file or in a `covers/` folder, replaces the generated cartridge art.
- **Firmware** selects the 64-byte SPC700 IPL passed to the CLI with `--ipl`.
- **Adapter media**: for an SGB, BS-X or Sufami Turbo cartridge, the game panel references
  its media (Game Boy cartridge and SGB boot ROM, BS Memory pack, slot A/B cartridges) and
  passes them as the CLI options above; the CLI validates them and reports refusals.
- **Prepare / Play** run `snes.py prepare|play`, showing the CLI's stages and output.
  An AOT_MISS stop is reported as such. Play needs Windows x64.
- The library and settings live in `.local/launcher/`. Removing an entry never deletes files.

With Qt 6.4+ on `CMAKE_PREFIX_PATH`, the project build includes it (`SNN_LAUNCHER=AUTO`,
the default, skips it without Qt; `ON` requires Qt, `OFF` omits it). It can also be
built alone; on Windows, windeployqt copies the Qt runtime next to the executable:

```powershell
cmake -S launcher -B build/launcher -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH=<Qt>/msvc2022_64
cmake --build build/launcher
ctest --test-dir build/launcher --output-on-failure
```

The tests import synthetic files only and drive the real window offscreen.

## Scope

The first execution profile is a standard cartridge with no enhancement CPU.
The importer recognizes LoROM, HiROM and ExHiROM headers and identifies common chips;
unsupported or ambiguous hardware is rejected at preparation. Standard wiring is
shared by CPU fetches, data accesses and DMA through the same bus.

Windows x64 is the initial host. Linux x64 and macOS Apple Silicon remain targets;
their interactive adapters and runtime behavior are unqualified. Original software
PPU is selected. Native/Enhanced rendering is not implemented and must preserve the
same state, effects and timing when added.

Super Game Boy 1/2, Satellaview/BS-X and Sufami Turbo have experimental adapter
profiles (above); each still needs its own original-firmware evidence. uPD7725 boards
(the DSP-1/1B/2/3/4 family) have an experimental `necdsp` profile: the pinned ares board
wiring, your 8 KiB program+data firmware dump via `--dsp-firmware`, and every program
address bound offline to compiled semantics; the uPD7725 interpreter is removed. Only an
owned uPD7725 test program has run; no DSP game or Nintendo DSP firmware is validated.
Super FX cartridges have an experimental `superfx` profile: the pinned ares GSU-RAM board
and GSU device, with the GSU opcode dispatcher removed; each executed byte is bound offline
by its physical origin (cartridge ROM, GSU RAM or a CPU-written cache line). Only an owned
Super FX test cartridge has run; no Super FX game is validated (none is available locally),
and the MARIO Chip 1 clock (Star Fox) uses the pinned 21.44 MHz assumption, unqualified.
SA-1 cartridges have an experimental `sa1` profile: the pinned ares SA-1 board and device,
with the SA-1 running the same offline 65C816 operations as the main CPU in its own context,
bound through its MMC, I-RAM and BW-RAM addresses. Only an owned SA-1 test cartridge has
run; no SA-1 game is validated (none is available locally). uPD96050 (ST010/ST011), CX4, S-DD1, SPC7110, other documented boards, SNES Jr./SFC Jr. and
peripheral variants require independent implementation and evidence. Upstream device code or
a shared CPU does not establish support. The original BS-X city/menu is cartridge
software; it runs from the original cartridge, and no system BIOS UI is fabricated.

See [architecture and source comparison](docs/architecture.md),
[dependency pin](deps.lock.json), [maintenance policy](AGENTS.md) and
[third-party notices](THIRD_PARTY_NOTICES.md). Own code is BSD-3-Clause.
No affiliation with Nintendo or the reference projects.
