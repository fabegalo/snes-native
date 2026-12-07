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
No sljit/JIT library is linked by this project.

## References, not dependencies

- bsnes: GPL-3.0-or-later core; no source incorporated.
- sp00nznet/snesrecomp: MIT; evaluated as a hardware/recompilation reference, no source incorporated.
- RetroPortingToolKit/snesrecomp: PolyForm Noncommercial 1.0.0; reference only, no source incorporated.
- MAME: GPL distribution with per-file licenses (its SNES driver is BSD-3-Clause); reference only, no source incorporated.
- fabegalo's native projects: shared architecture and BSD project conventions; the
  Win32 host adapter follows the author's megadrive-native adapter.

## Desktop launcher

The optional launcher in `launcher/` uses Qt 6 (Core, Gui, Qml, Quick, Quick Controls
and Svg), The Qt Company and contributors, under the LGPL-3.0. It links Qt dynamically
and is not built when Qt is absent; Qt is not vendored or fetched. A binary package
that ships the Qt libraries must include their license texts and allow them to be
replaced. The launcher's own code and artwork are BSD-3-Clause.

## Local validation inputs

[Gothicvania v1.0.0](https://github.com/donth77/snes-homebrew/releases/tag/v1.0.0)
is a separately obtained homebrew test input. Its repository code is MIT, Copyright
(c) 2026 Tom D, with CC0 art credited to ansimuz and PVSnesLib/snesmod components
under their respective terms. Test ROMs and their generated translations are not
redistributed here. This is test-software provenance, not a new linked dependency.

Original Nintendo software, the SPC700 IPL, user cartridge dumps, saves, captured
RAM and native translations of those inputs remain local and are not licensed or
distributed by snes-native. Supply only files you are authorized to use.
