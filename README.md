<div align="center">

<img src="docs/assets/snes-native-banner.png" alt="snes-native — Super Nintendo and Super Famicom native AOT concept artwork" width="100%" />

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

## Download and install

Packages are published on [GitHub Releases](https://github.com/fabegalo/snes-native/releases).
They are **alpha pre-releases**: expect missing features and failures.
No clone, compiler setup for the launcher, or programming knowledge is needed to install them.

| Package | Status |
| --- | --- |
| `snes-native-<version>-windows-x64.zip` | Built and tested by CI. Launcher, preparation and interactive sessions validated with original software on the maintainer's Windows x64 machine ([evidence](docs/evidence.md)) |
| `snes-native-<version>-windows-arm64.zip` | Built and tested by CI. Not run on ARM64 hardware: unvalidated |
| `snes-native-<version>-linux-x64.tar.gz`, `…-linux-arm64.tar.gz` | Built and tested by CI, including an interactive SDL 3 session on dummy video/audio drivers. Never run on a real display, audio device or controller: unvalidated |
| `snes-native-<version>-macos-x64.zip`, `…-macos-arm64.zip` | Same as Linux: built and tested by CI, unvalidated on a real Mac display, audio device or controller |

A release is published only when all six packages pass their build, all tests, the content
verification and a clean-install smoke (prepare and run an owned test cartridge, headless and
in a session window) in CI. The release page shows the SHA-256 digest of each archive.

**Windows**

1. Download the zip and check it in PowerShell:
   `(Get-FileHash .\snes-native-<version>-windows-x64.zip -Algorithm SHA256).Hash`
   must equal the `sha256:` digest shown next to the file on the release page.
2. Extract it to a short path you own, for example `C:\Games\snes-native`. The package
   folder is only read; it can be replaced by a newer version at any time.
3. Run `snes-native.exe`. The binaries are not code-signed: Windows SmartScreen may ask
   you to confirm (*More info → Run anyway*).

**Linux**

1. Check the download: `sha256sum snes-native-<version>-linux-x64.tar.gz` must print the
   digest shown on the release page.
2. Extract it to a folder you own: `tar -xzf snes-native-<version>-linux-x64.tar.gz`.
3. Run `./snes-native` inside the extracted folder. Qt and SDL 3 come with the package.

**macOS**

1. Check the download: `shasum -a 256 snes-native-<version>-macos-arm64.zip` must print the
   digest shown on the release page.
2. Extract it (double-click or `ditto -x -k <zip> .`) to a folder you own.
3. The app is not notarized. Remove the download quarantine once, in Terminal:
   `xattr -dr com.apple.quarantine <extracted folder>`, then open `snes-native.app`.

### Requirements

- **Windows** 10 or 11, x64 (ARM64 unvalidated). To **prepare** games (once per game and
  version): the free
  [Microsoft C++ Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/)
  2022 or newer with *Desktop development with C++* and its *C++ Clang tools for Windows*
  component. Microsoft's headers and libraries cannot be redistributed, so they are not in
  the package. An LLVM in `C:\Program Files\LLVM` is also detected, still with the Build Tools.
  Python 3.15, CMake 3.31 and Ninja come with the package.
- **Linux** x64 or ARM64 with glibc 2.39 or newer (Ubuntu 24.04, Debian 13, Fedora 40 or
  newer) and an X11 or XWayland session. Qt's X11 platform may need
  `sudo apt install libxcb-cursor0`. To prepare games:
  `sudo apt install clang cmake ninja-build python3` (or your distribution's equivalents:
  Clang with C++20, CMake 3.24+, Ninja, Python 3.10+).
- **macOS** 12 or newer, Intel or Apple silicon. To prepare games: the Xcode Command Line
  Tools (`xcode-select --install`) and CMake, Ninja and Python 3.10+, for example
  `brew install cmake ninja python`.
- **Settings → Preparation tools** shows what is found and what is missing. Interactive
  sessions need an audio output device.
- Disk: 50–120 MB for the package, plus the prepared games in the data folder (see the
  [evidence](docs/evidence.md) for measured sizes). Tested on an 8-core x64 CPU with 40 GB RAM;
  the first preparation compiles the shared hardware and takes several minutes.

### First steps

1. **Firmware**: add the SPC700 IPL (exactly 64 bytes) dumped from your own console. Ordinary
   consoles have no other BIOS. Nothing is bundled.
2. **Library**: *Add files*, *Add folder* or drag and drop raw `.sfc` / `.smc` cartridges you own.
   Files are referenced in place and only read.
3. Adapter cartridges (Super Game Boy, BS-X, Sufami Turbo) and uPD7725 boards: choose their
   media in the game panel (see [Adapters](#build-from-source) below).
4. **Prepare** translates the cartridge offline and compiles its native machine.
5. **Play** opens the session window. Keys are set in **Settings → Controls**; Escape or closing
   the window ends the session and writes the save.
6. **Save data** in the game panel opens, exports or imports the cartridge's battery save. An
   import must have the same size; the previous save is kept as a `.bak` file.

Your data never lives in the package folder. It is in `%LOCALAPPDATA%\snes-native` on Windows
(Linux `~/.local/share/snes-native`, macOS `~/Library/Application Support/snes-native`;
`SNN_DATA_DIR` overrides it): `launcher/` (library, settings, controls), `content/`
(suggested ROM and firmware folders), `state/` (saves), `aot/` (prepared machines and the
last frame/audio diagnostics), `build/` (the shared compiled hardware) and `discovery/`.

### Updates

**About → Check for updates** asks GitHub Releases for a newer version in the chosen channel
(*Stable*, *Beta* or *Alpha*; *Automatic* follows the installed version). Nothing is downloaded
or installed automatically. To update, extract the new package to a new folder (or replace the
old one) and start it: library, settings, controls, firmware references and saves stay in the
data folder. Prepared machines are rebuilt once, because the version is part of their cache key.

### Proven compatibility

Only what is measured is claimed; the dated [evidence](docs/evidence.md) has the exact hashes,
counters and limits. Package validation for this release used the extracted Windows x64 package.

**Progress toward the first Stable release is 6 of 20 commercial games with observed gameplay on Windows x64.**
Five SNES cartridges and one Sufami Turbo game qualify. Fourteen more gameplay
demonstrations are needed. One additional Game Boy game lacks the original adapter
set. BS-X, homebrew, fixtures, revisions and replays do not increase this count.

The table combines evidence across versions. Cold means preparation without prior
captures. Duration in frames identifies one documented run. Reload requires seeing
the file in the game in another process. NT means not tested.

| Software | Cold | Boot | Gameplay and duration | Write | In-game reload | Campaign |
| --- | --- | --- | --- | --- | --- | --- |
| Yoshi's Island (USA) Rev 1, Super FX 2 | ✓ | ✓ | 1-1 reported earlier, 36,000. Welcome tutorial here, 7,200 | Initialized | Three NEW files | NT |
| A Link to the Past (USA) Rev 0 | ✓ | ✓ | Link's house, 6,000 | Registration | Slot 1, three hearts | NT |
| Super Mario World (USA) Rev 0 | ✓ | ✓ | Yoshi's House, 2,700 | Unchanged SRAM | Three empty files | NT |
| Donkey Kong Country (USA) Rev 2 | ✓ | ✓ | First level, 9,000 | No progress | NT | NT |
| Donkey Kong Country 2 (USA) Rev 1 | ✓ | ✓ | Pirate Panic, 9,000 | Initialization | Empty files | NT |
| Sailor Moon S Fuwa Fuwa Panic 2 (Japan), Sufami Turbo A | ✓ | ✓ | Match, 3,600 | n/a | n/a | NT |
| Donkey Kong (World) Rev 1, Super Game Boy | NT | NT | NT | NT | NT | NT |
| BS-X (Japan) Rev 1, no broadcast | ✓ | ✓ | Town, 6,200 | Registration | Town | NT |
| Gothicvania v1.0.0 (homebrew) | ✓ | ✓ | Jump and attack, 600 | n/a | n/a | NT |

The main gaps are sustained performance with audio, verified progress after a level,
more commercial games including PAL and enhancement chips, and full campaigns.

Gameplay was driven by recorded input unless a maintainer report is noted. Experimental,
without a validated commercial game: uPD7725 (DSP-1 family) and SA-1 (owned test programs
only), Super Game Boy (wiring fixture only), BS-X broadcasts and memory packs, Sufami Turbo
slot B, and every PAL cartridge. No game is certified complete, and physical-console
accuracy is not claimed.

### Known limitations

- Linux, macOS and Windows ARM64 sessions are not validated on real hardware: CI runs them
  only on SDL's dummy drivers (Linux/macOS) or headless (ARM64). Reports are welcome.
- Preparing a game needs a C++ compiler on your computer (Microsoft C++ Build Tools with Clang
  on Windows, Clang on Linux, Xcode Command Line Tools on macOS); they are not redistributable.
- Static preparation is not proven complete for any game. A session that reaches unprepared
  code stops with **AOT_MISS** (exit 3) instead of interpreting it; *Prepare* again includes
  what was recorded. Nothing is compiled while a game runs.
- Keyboard keys are configurable; controller 1 (XInput on Windows, any SDL gamepad on Linux and
  macOS) has a fixed layout. Physical controllers and the save UI of each game are not certified.
- Super FX games have little speed margin: on an idle Ryzen 7 5700X3D Yoshi's Island ran at
  62–71 fps (NTSC is 60), but at about 45 fps while other programs kept the processor busy. The
  pixel-accurate PPU takes about half of the frame time.
- Unsigned and unnotarized binaries; no automatic installer or self-update.

### Troubleshooting

| Symptom | What to do |
| --- | --- |
| *C++ build tools are missing* | Install the Build Tools with the components above, then *Settings → Preparation tools → Check again* |
| The first *Prepare* takes minutes | Expected: the shared hardware is compiled once; later games reuse it |
| *Add the SPC700 IPL…* / *must contain exactly 64 bytes* | Add your own 64-byte IPL dump on the Firmware page |
| *AOT_MISS* or exit code 3 | The session reached code that was not prepared. *Prepare* again, then play. Please report the game and the log |
| *session state is locked* | A previous session ended abnormally. After making sure no session is running, delete `session.lock` in the game's `state` folder |
| *No working waveOut audio device* / *No working audio device* | Connect or enable an audio output and start again |
| macOS: *"snes-native" cannot be opened* or *libSDL3 … not verified* | Run `xattr -dr com.apple.quarantine <extracted folder>` once |
| Linux: *could not load the Qt platform plugin "xcb"* | `sudo apt install libxcb-cursor0` (or your distribution's equivalent) |
| Build errors mentioning long paths | Extract the package to a short path such as `C:\Games\snes-native` |
| Antivirus removes `snn-machine.exe` | It is the machine compiled on your computer under `aot\`; allow the data folder |

The job log of the launcher shows the CLI output; the last frame (`last-frame.ppm`), the first
ten seconds of audio (`last-audio.wav`) and counters (`session-result.json`) are in the prepared
machine's folder under `aot\`. They are derived from your games: do not publish them.

### Licenses and attributions

Own code and the launcher: BSD-3-Clause ([LICENSE](LICENSE)). The package also contains ares
(ISC, with its bundled notices), Qt 6.8 (LGPL-3.0, linked dynamically and replaceable; the exact
sources are listed in `licenses/Qt/SOURCES.txt`), Python (PSF), CMake (BSD-3-Clause and its bundled
libraries), Ninja (Apache-2.0) and the Microsoft C++ runtime (Visual Studio redistribution terms)
on Windows, and SDL 3 (Zlib) on Linux and macOS.
See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and the package's `licenses/` folder.
No ROM, BIOS, firmware or translation of proprietary software is distributed. Super Nintendo and
Super Famicom are trademarks of Nintendo; this project is not affiliated with Nintendo.

## Build from source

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

Default keyboard (configurable with `--controls` or in the launcher): arrows = D-pad; Z/X = B/A; A/S = Y/X; Q/W = L/R; Shift = Select;
Enter = Start; F1 = hardware Reset; Escape/window close = exit. The Windows adapter
also maps XInput controller 1; the SDL 3 adapter (Linux/macOS, built when SDL 3 3.2+ is
found, `-DSNN_SDL3=ON` to require it) maps the first SDL gamepad in the same positions.
Physical controller behavior requires separate testing.
`--input-script recording.txt` accepts `first-frame end-frame Button` intervals
(end exclusive), entering through the same controller hardware. `--controls keys.txt` takes `Button Key` lines
(`Start Return`, `A K`); keys are A–Z, 0–9, F1–F12, arrows (Up/Down/Left/Right),
Return, Space, Shift,
Control, Tab and Backspace.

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
  An AOT_MISS stop is reported as such. Play needs Windows, or SDL 3 on Linux and macOS.
- From source, the library and settings live in `.local/launcher/`; a package uses its data folder (see [Download and install](#download-and-install)). Removing an entry never deletes files.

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

Windows x64 is the initial, validated host. Windows ARM64, Linux and macOS (through the
SDL 3 adapter) build and pass CI, but their interactive behavior on real hardware is
unqualified. Original software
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
