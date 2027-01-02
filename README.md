# snes-native

[Português (Brasil)](README.pt-BR.md) · [Setup guide](https://fabegalo.github.io/native-projects/tutorials/#snes-native) · [Downloads](https://github.com/fabegalo/snes-native/releases)

Prepare a Super Nintendo or Super Famicom cartridge offline, then run its 65C816 and SPC700 code natively on your computer.

<p align="center">
  <img src="docs/assets/donkey-kong-country-2.png" width="320" height="240" alt="Diddy Kong jumping across the deck of a pirate ship" />
  <img src="docs/launcher-library.png" width="380" alt="Super Nintendo library with five cartridge covers" /><br />
  <sub>Donkey Kong Country 2 · First level after 4,800 frames and the Windows launcher library.</sub>
</p>

## Download and install

1. Get the [release for your system](https://github.com/fabegalo/snes-native/releases), compare its SHA-256 with the published digest and extract it to a folder you own. The binaries are unsigned.
2. Open `snes-native` and check **Settings → Preparation tools**. The first preparation also builds the shared hardware components and can take several minutes.
3. In **Firmware**, add the **64-byte SPC700 IPL** from your console. In **Library**, add your uncompressed `.sfc` or `.smc` cartridge. Games and firmware are not included.
4. Choose **Prepare**, then **Play**. Set keys in **Settings → Controls**. Press **Esc** or close the window to finish and write the save.

The launcher looks up missing covers on Libretro and caches them for offline use. Local images take priority. Disable downloads in **Settings**.

**RetroAchievements** is optional in launcher builds for Windows, Linux and macOS. Sign in under **Settings → RetroAchievements → Account** for casual mode on supported cartridges. Preparation uses the bundled library.

<details>
<summary>Requirements, adapters and saves</summary>

- **Windows 10/11** — Python, CMake and Ninja are included. The first preparation downloads and verifies LLVM 23.1.7 on Windows. Approve setup of missing Microsoft components on first preparation.
- **Linux** — glibc 2.39+, X11 or XWayland. Python, CMake and Ninja are bundled. Confirm setup of missing system components through APT, DNF or pacman.
- **macOS 14.4+** — Python, CMake and Ninja are bundled. Approve Apple’s developer tools prompt on first preparation if needed. The app is not notarized.
- Interactive play needs audio output. Super Game Boy, BS-X, Sufami Turbo and uPD7725 boards may require extra media in the game panel.
- **Save data** exports and imports battery saves of the same size, keeping a `.bak` on import. Packages keep `state/` in the user data folder, outside the installation. Override the folder with `SNN_DATA_DIR`. Check **About** for updates and extract new versions separately.

</details>

## Proven compatibility

Windows x64 sessions of *Super Mario World* and *Donkey Kong Country* showed working controls and audible sound. Full campaigns, hardware accuracy and interactive use on other platforms remain unverified. Super FX games can slow down under load. See the [test results](docs/evidence.md).

[Gothicvania v1.0.0](docs/gothicvania-native.png) also ran on Windows x64. Game by Tom D, art adapted from ansimuz (CC0).

If a session stops with **AOT_MISS** (exit 3), choose **Prepare** again to include the newly recorded code, then retry. The session never compiles code while playing.

## Build from source

<details>
<summary>Windows x64 · toolchain and commands</summary>

Use Git, Python 3.10+, Ninja and a C++20 compiler. On Windows, use an x64 developer shell with the Windows SDK and MSVC libraries. The bootstrap script verifies CMake 4.5.2 and CMake provisions LLVM 23.1.7 automatically. The launcher needs Qt 6.12.1.

```powershell
git clone --recurse-submodules https://github.com/fabegalo/snes-native.git
cd snes-native
$cmakeBin = python scripts/bootstrap_cmake.py
if ($LASTEXITCODE) { throw "CMake" }
$env:PATH = "$cmakeBin;$env:PATH"
python scripts/bootstrap_qt.py windows-x64 --root .local/qt --cache .local/release-cache
if ($LASTEXITCODE) { throw "Qt" }
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DSNN_LAUNCHER=ON "-DCMAKE_PREFIX_PATH=$PWD/.local/qt/windows-x64"
cmake --build build --parallel 3
ctest --test-dir build --output-on-failure
python scripts/snes.py prepare "game.sfc" --ipl "ipl.rom"
python scripts/snes.py play "game.sfc" --ipl "ipl.rom"
```

Use your own file paths. Run `python scripts/snes.py --help` for adapter and headless options.

To build with RetroAchievements, install the [optional SDK](https://github.com/fabegalo/native-achievements/tree/42862c413ccb1176c8495c46a29fd45ae7f65c5a), configure CMake with `-DNativeAchievements_DIR=<SDK folder>` and sign in under Settings. Casual mode supports compatible cartridges. It excludes Super Game Boy, BS-X and Sufami Turbo.

</details>

## Credits and license

[Architecture](docs/architecture.md) · Hardware based on [ares](https://github.com/ares-emulator/ares) · [BSD-3-Clause](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)

Independent project, unaffiliated with Nintendo.
