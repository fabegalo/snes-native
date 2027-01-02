# Third-party notices

Own code is BSD-3-Clause; see [LICENSE](LICENSE).

## Integrated dependency

[ares](https://github.com/ares-emulator/ares), commit
`99a40a48677075c4b6b120ef69c656fe48fbed98`, is pinned in [deps.lock.json](deps.lock.json)
and the `external/ares` submodule. The SFC hardware/CPU semantics, nall and libco
used here are covered by the ISC grant, Copyright (c) 2004-2025 ares team, Near et al.
All upstream copyright, permission and disclaimer notices are retained in the
submodule and apply to build-local adaptations. This does not relicense ares as BSD.

The ares image support links qoi/qon, MIT, Copyright (c) 2025 Roger Sanders,
based on QOI, Copyright (c) 2021 Dominic Szablewski. The nall support contains
additional permissive/public-domain utilities with their original notices.
Retain the complete [upstream license bundle](external/ares/LICENSE), its per-file
notices and [qoi/qon notices](external/ares/thirdparty/qon/qoi2.h) in distributions.
Only the targets named in CMakeLists.txt are built; the ares repository contains
other independently licensed third-party code that is not automatically a dependency.
No sljit/JIT library is linked or executed by this project. Binary packages carry an
exported subset of the pinned ares sources, verified by Git blob id, for offline
preparation; it includes headers that nall references: sljit (BSD-2-Clause, Copyright
Zoltan Herczeg), xxHash (BSD-2-Clause, Copyright Yann Collet) and sse2neon (MIT,
Copyright SSE2NEON Contributors), with their notices in the files.

## References, not dependencies

- bsnes: GPL-3.0-or-later core; no source incorporated.
- sp00nznet/snesrecomp: MIT; evaluated as a hardware/recompilation reference, no source incorporated.
- RetroPortingToolKit/snesrecomp: PolyForm Noncommercial 1.0.0; reference only, no source incorporated.
- MAME: GPL distribution with per-file licenses (its SNES driver is BSD-3-Clause); reference only, no source incorporated.
- fabegalo's native projects: shared architecture and BSD project conventions; the
  Win32 host adapter follows the author's megadrive-native adapter.

## Desktop launcher

The optional launcher in `launcher/` uses Qt 6 (Core, Gui, Network, OpenGL, Qml, Quick,
Quick Controls, Quick Dialogs, Quick Effects, Quick Layouts, Quick Shapes, Labs
FolderListModel and Svg, plus the image-format plugins), The Qt Company and contributors,
under the LGPL-3.0. It links Qt dynamically and is not built when Qt is absent; Qt is not
vendored in the repository. The launcher's own code and artwork are BSD-3-Clause.

## Binary packages

Release packages are built by [GitHub Actions](.github/workflows/ci.yml) from a tagged
commit and contain, besides own code and the ares subset above:

| Component | License | Notices in the package |
| --- | --- | --- |
| Qt 6.12.1 libraries and plugins | LGPL-3.0, with third-party code under the licenses in its `LICENSES/` | `licenses/Qt/<module>/` (license texts and `ATTRIBUTIONS.txt` from Qt's `qt_attribution.json`); `licenses/Qt/SOURCES.txt` lists the exact source archives and SHA-256 |
| Python 3.15.3 (embedded on Windows, standalone on Linux and macOS) | PSF License 2.0 and the licenses of its bundled libraries | `licenses/Python/LICENSE.txt` |
| CMake 4.5.2 | BSD-3-Clause and its bundled libraries (curl, libarchive, liblzma, librhash, libuv, nghttp2, rapidhash, cppdap, zlib, zstd, KWSys) | `licenses/CMake/` |
| Ninja 1.13.2 | Apache-2.0 | `licenses/Ninja/LICENSE.txt` |
| Microsoft Visual C++ runtime DLLs (Windows) | Visual Studio redistribution terms | `licenses/Microsoft/Redist.txt` |
| SDL 3.4.22 headers, shared library and CMake package (Linux, macOS) | Zlib, Copyright (C) 1997-2026 Sam Lantinga | `licenses/SDL3/LICENSE.txt` |

Tool archives are downloaded from their official releases and checked against the SHA-256
pins in [deps.lock.json](deps.lock.json); SDL 3 is built in CI from its pinned source archive.
The Qt libraries are separate DLLs/shared objects (`lib/` with `qt.conf` on Linux, the app
bundle's `Frameworks/` on macOS) and can be replaced by a compatible Qt build; Qt sources are obtainable
from the URLs in `SOURCES.txt`. Packages do not contain the Microsoft C++ Build Tools,
Windows SDK, LLVM/Clang, the Xcode tools or a Linux compiler; the launcher requests platform setup when needed.

## Local validation inputs

[Gothicvania v1.0.0](https://github.com/donth77/snes-homebrew/releases/tag/v1.0.0)
is a separately obtained homebrew test input. Its repository code is MIT, Copyright
(c) 2026 Tom D, with CC0 art credited to ansimuz and PVSnesLib/snesmod components
under their respective terms. Test ROMs and their generated translations are not
redistributed here. This is test-software provenance, not a new linked dependency.

Original Nintendo software, the SPC700 IPL, user cartridge dumps, saves, captured
RAM and native translations of those inputs remain local and are not licensed or
distributed by snes-native. Supply only files you are authorized to use.

## RetroAchievements

The launcher and prepared sessions use [NativeAchievements](https://github.com/fabegalo/native-achievements/tree/42862c413ccb1176c8495c46a29fd45ae7f65c5a)
(BSD-3-Clause) and [rcheevos v12.5.0](https://github.com/RetroAchievements/rcheevos/tree/1433173220a7eaede6a9ed7a18e94117be1821e0)
(MIT). Desktop packages include both notices in
`tools/achievements/LICENSE-native-achievements.txt` and `tools/achievements/LICENSE-rcheevos.txt`.

## Cartridge cover index

The launcher embeds a separate [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)
index derived from [No-Intro and libretro-database contributors](https://github.com/libretro/libretro-database/blob/ebd053693daaf0b355afad39ef9a0d4d0c892f2f/metadat/no-intro/Nintendo%20-%20Super%20Nintendo%20Entertainment%20System.dat).
It pairs cartridge checksums with matching regional filenames in
[Libretro Thumbnails](https://github.com/libretro-thumbnails/Nintendo_-_Super_Nintendo_Entertainment_System).
Cover images are optional downloads and remain the property of their respective owners.

## Windows compiler

Windows builds and first preparation use [LLVM 23.1.7](https://github.com/llvm/llvm-project/releases/tag/llvmorg-23.1.7) under Apache-2.0 with LLVM exceptions. The bootstrap verifies the official archive against the SHA-256 in [deps.lock.json](deps.lock.json) before extracting its tools and headers.
