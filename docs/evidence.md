# Execution evidence

Evidence applies to the exact input hash, hardware profile, dependency pin and
native module. Build/test success is not playable status or physical accuracy.

## 2026-12-07 — initial integration

Host: Windows x64; Clang 22.1.8; CMake 3.31.6; ares
`99a40a48677075c4b6b120ef69c656fe48fbed98`.

- Read-only cartridge identification, copier-header/payload identity, standard
  mapping declarations, unsupported-chip refusal metadata, generated address/fetch
  guards, small/large LoROM SRAM wiring, ExHiROM bank masking, regional/model
  boundaries and corrupted discovery-image rejection: five regression tests passed.
- The supplied SPC700 IPL has 64 bytes, SHA-256
  `c95f88b299030d5afa55b1031e2b5ef2dff650c4b4e6bb6f8b1359436521278f`.
  The file stays in ignored local content; it is not in the repository.
- User-supplied cartridges and firmware were organized locally with before/after
  SHA-256 equality; no original bytes changed. Modified BS-X images stay separate.
- Gothicvania v1.0.0, SHA-256
  `11d32045c69839309490676fe2dd46e3385806f79c8dad279c2d1f4ffa6027df`:
  one SPC700 RAM image was captured after an explicit stop at `$0400`, then prepared
  offline. A new headless session completed 600 frames with 331,201 native 65C816
  operations, 2,357,323 native SPC700 operations, 479,147 stereo sample frames and
  438,801 nonzero sample frames. No fallback was used.
- Recorded Start/Right/B/Y input completed a separate 600-frame regression:
  2,445,477 native 65C816 and 2,259,712 native SPC700 operations; 220 pressed input
  polls. Original level graphics, jump/attack and the original Game Over were
  visually observed in separate captures. The screenshot in README is frame 180.
  This does not establish level completion or sustained playability.
- A Windows window/audio session completed 600 frames in 9,950 ms without host
  adapter errors: 479,147 stereo sample frames, 392,071 nonzero frames, 220 pressed
  polls. GDI presentation and waveOut submission executed. Human-confirmed audible
  output and physical keyboard/gamepad input remain separate, unverified evidence.
- The native-software regression rejects a changed ROM, changed IPL and changed
  board wiring with errors, checks real native retirement, pixels, PCM and controller
  polling, and verifies that the original ROM's SHA-256 remains unchanged.
- User-supplied Super Mario World (USA), revision 0, SHA-256
  `0838e531fe22c077528febe14cb3ff7c492f1f5fa8de354192bdff7137c27f5b`:
  explicit stops at SPC700 `$0500` and CPU WRAM `$7F8000` produced one image each.
  After offline preparation, a new 600-frame session completed with 8,109,513
  native 65C816 and 2,651,437 native SPC700 operations, 479,144 stereo sample frames
  and 238,284 nonzero frames. This is boot/output evidence, not certified gameplay.
  Cartridge SRAM length is 2,048 bytes. Game progression saves are not certified.
- Final regression with the completed source passed on both Gothicvania and the
  supplied Super Mario World revision. Super Mario World's private SRAM fixture
  used a nonuniform 2,048-byte pattern (SHA-256
  `b2a8170614e23194ae2951423d601987f518ce2f11205d7b0b708080103b9f76`);
  native load, atomic writeback and a second process's reload matched. A wrong
  SRAM length was refused. This is a persistence contract check, not an in-game save.
- A 400-frame Gothicvania session with Start/Right and Reset at frames 200–201
  completed through the existing hardware reset path without a miss or restarting
  the host process: 1,525,947 native 65C816 operations, 1,569,984 SPC700 operations,
  319,344 stereo sample frames, 214,981 nonzero frames. Recorded input is not
  evidence of a physical controller.

## 2026-12-07 — maintainer's interactive tests

The maintainer reported that Super Mario World and Donkey Kong Country looked
good, with working audible sound and controls. This is human confirmation of the
host output and input path for these local Windows x64 sessions. The input device,
levels reached and objectives completed were not specified; no physical XInput
pad, completed level or full-game certification is inferred.

| Original cartridge | Interactive session result |
| --- | --- |
| Super Mario World (USA), revision 0; SHA-256 `0838e531fe22c077528febe14cb3ff7c492f1f5fa8de354192bdff7137c27f5b` | 16,677 frames in 279,252 ms; 226,998,860 native 65C816 and 73,159,078 native SPC700 operations; 13,319,596 stereo sample frames, 11,883,096 nonzero; 6,289 pressed input polls; session finished without an AOT miss |
| Donkey Kong Country (USA), revision 2; SHA-256 `628147468c3539283197f58f03b94df49758a332831857481ea9cc31645f0527` | 5,950 frames in 99,080 ms; 76,113,038 native 65C816 and 28,967,908 native SPC700 operations; 4,752,110 stereo sample frames, 4,240,344 nonzero; 3,786 pressed input polls; session finished without an AOT miss |

Donkey Kong Country uses the standard HiROM profile. Its initial explicit stops
at SPC700 `$04B8` and `$05E8` produced two RAM images, prepared offline before the
interactive session. The original cartridge and audio firmware were unchanged;
no title-specific runtime code or interpreted fallback was added.

Super Mario World's 2,048-byte SRAM changed during its session and was written
back. Donkey Kong Country's SRAM remained unchanged. Neither observation proves
an in-game progression save or its successful reload through the game's own UI.

## 2026-12-07: writable-code preparation from original inputs

Contract 3 adds static input analysis to preparation. It derives guarded physical
address/byte variants from constant code writes, indexed generation loops,
ROM-to-RAM block moves, audio upload blocks and constant audio-port transfer
routines. SM83 literal WRAM/HRAM writes are also analyzed. No interpreter or JIT
was added to the native machine, and no game-specific runtime patch was added.

`tests/preparation_smoke.py` prepares once in a newly created private cache and
then runs once. It never retries a miss. It asserts there were no discovery inputs
before preparation and no new captures after execution, and verifies the original
ROM, media and firmware hashes remained unchanged. All saves are private.

| Input | Cold preparation and native execution |
| --- | --- |
| Owned constructed-WRAM fixture | 120 frames; a routine assembled with individual constant writes executes natively from WRAM and writes the expected `0x5a` to private cartridge save RAM |
| Super Mario World (USA), SHA-256 `0838e531fe22c077528febe14cb3ff7c492f1f5fa8de354192bdff7137c27f5b` | 600 frames; 8,109,513 native 65C816 and 2,651,437 SPC700 operations; 479,144 stereo sample frames, 238,284 nonzero; no miss or capture. The generated OAM routine is prepared from its ROM construction loop, rather than from an observed WRAM page |
| Donkey Kong Country (USA), Rev 2, SHA-256 `628147468c3539283197f58f03b94df49758a332831857481ea9cc31645f0527` | 600 frames; 10,654,334 native 65C816 and 2,973,550 SPC700 operations; 479,147 stereo sample frames, 277,203 nonzero; no miss or capture. Static transfer analysis covers the loader and driver at the previously missing SPC700 addresses `$04B8` and `$05E8` |
| Original Sufami STBIOS, SHA-256 `edacb453da14f825f05d1134d6035f4bf034e55f7cfb97c70c4ee107eabc7342`, with Sailor Moon Sailor Stars: Fuwafuwa Panic 2, payload SHA-256 `f73bda08743565e0bd101632ebbac2d363d703a3ab39d23f49d95217cab29269` | 3,600 frames with scripted menu input; 54,933,533 native 65C816 and 15,556,500 SPC700 operations; 2,875,201 stereo sample frames, 2,576,499 nonzero; 70 pressed input polls; no miss or capture. This crosses the previous CPU `$A0:173D` stop without an earlier gameplay session |

Nine focused static-analysis tests cover constant and unknown sources, CPU widths,
RAM banks, block moves, computed indexed-write loops, sparse upload blocks, SM83
HRAM writes and an indirect ROM-to-audio-port uploader call with constant parameters.
The five content/AOT and six adapter/media tests also pass.

These are bounded headless execution results. Audible host playback, a complete
campaign, every menu choice and physical hardware conformance are not inferred.
`preparation.json` deliberately records `complete: false`: unrecognized computed
writes, decompression and indirect code sources still require further analysis.
The old capture path remains available for diagnosis; it is not used by these
cold-preparation acceptance checks.

## 2026-12-07: audio-driver loader co-analysis

Donkey Kong Country 2 (USA) (En,Fr), revision 1, SHA-256
`b79c2bb86f6fc76e1fc61c62fc16d51c664c381e58bc2933be643bbc4d8b610c`, first stopped
cold with `AOT_MISS cpu=spc pc=0x672` at frame 58. Its CPU code uploads a 136-byte
SPC700 loader to `$04D8` through the IPL. That loader then receives two bytes per
handshake at an address taken from the ports, and patches the address into its own
operands. The second CPU transfer is constant: `$EE:0088`, destination `$0560`,
`$067F` words. The IPL-only port model could not place those bytes.

The loader co-analysis in `scripts/ram_aot.py` (see the architecture) found one
loader entry and 14 handshake sequences, and prepared 3,629 additional guarded SPC700
variants. These cover every byte of `$0560–$125D` in the earlier diagnostic image;
the image was not an input to the new preparation. No runtime code, title rule or
interpreter was added.

| Cold preparation and native execution | Result |
| --- | --- |
| Donkey Kong Country 2, 600 frames | 10,342,391 native 65C816 and 2,958,744 SPC700 operations; 479,147 stereo sample frames, 343,298 nonzero; no miss or capture |
| Same prepared machine, 3,600 frames with recorded Start/B/Right input | 40,237,112 native 65C816 and 17,488,324 SPC700 operations; 2,875,201 stereo sample frames, 2,520,967 nonzero; 1,274 pressed polls; no miss or capture. The last frame shows the original first-level title card |
| Super Mario World, Donkey Kong Country Rev 2, owned WRAM fixture | Unchanged counters from the earlier cold results; no miss or capture |

The ten static-analysis, five content/AOT and six adapter/media Python contracts and
seven CTest entries pass. The new contract shows that an IPL-uploaded loader places
later handshake data, and that nothing is placed once the loader is absent.
Gameplay beyond the title card, audible host playback and level completion were
not observed.

## 2026-12-09: original BS-X town and adapter RAM code

Host: Windows x64 (AMD Ryzen 7 5700X3D); same toolchain and ares pin.

The original BS-X cartridge, *BS-X: Sore wa Namae o Nusumareta Machi no Monogatari*
(Japan) (Rev 1), payload SHA-256
`3ce321496edc5d77038de2034eb3fb354d7724afd0bc7fd0319f3eb5d57b984d`, first stopped
cold with `AOT_MISS cpu=cpu pc=0x105974` at frame 118. Its ROM routine
`REP #$30; LDX #$0312; LDA $80C5D0,X; STA $10598C,X; DEX; DEX; BPL` copies a JML
table into the BS-X SRAM, and `LDA $C98E; STA $105974...` places RTL stubs before
it. The analysis only accepted WRAM destinations and had no BS-X ROM view. It now
follows SRAM destinations and absolute/long ROM loads (see the architecture); 8,478
guarded CPU variants were prepared. No memory pack, broadcast data, clock data,
title rule or capture was supplied.

| Cold preparation and native execution, no memory pack | Result |
| --- | --- |
| 1,800 frames, no input | Original BS-X title screen; 39,376,453 native 65C816 and 7,613,138 SPC700 operations; 1,437,569 stereo sample frames, 1,313,817 nonzero; no miss |
| 6,200 frames, recorded Start/A input | The cartridge's own name registration, then its town; 110,464,505 native 65C816 and 26,289,433 SPC700 operations; 4,764,444 nonzero of 4,951,780 sample frames; 224 pressed polls; SRAM written, SHA-256 `d929ac04c3666a9e9898e6228f4fd77a4ed5573af8248fbc5830e844dc5b524f` |
| New process with that SRAM, 3,200 frames, Start/A only | The cartridge skipped registration and returned to its town; loaded and final SRAM SHA-256 equal (above); no miss |

This shows in-game persistence of the BS-X player registration through the
cartridge's own save path. Satellite broadcasts, downloads, memory packs, the
satellaview clock and later town locations were not exercised.

Two identical input runs differed by tens of retired operations. The cause is ares's
power-on entropy. `System::power` fills WRAM, APU RAM and the S-DSP/PPU registers from
a generator seeded by `clock()`, like the undefined power-on state of the hardware.

Two runs of 600 frames from fresh private state show the effect:

| Run | 65C816 operations | SPC700 operations | Nonzero sample frames |
| --- | --- | --- | --- |
| Default, run 1 | 12,672,799 | 2,565,850 | 355,394 |
| Default, run 2 | 12,672,818 | 2,565,741 | 355,395 |
| `--deterministic-entropy`, both runs | 12,672,820 | 2,565,762 | 355,393 |

Both default runs had the same SRAM hash. The `--deterministic-entropy` flag sets ares's
own `Deterministic Entropy` option, which seeds that generator with 0, and the two runs
became identical. Normal sessions keep the default.

The Satellaview `$2192` clock still reads host local time. It did not change these
counters, but runs that reach it are not reproducible.

Clean headless throughput for 3,600 BS-X frames with no competing process:
97.1–99.1 fps for both the previous linear lookup and the new sorted-key lookup,
so BS-X runs at about 1.6× real time and the lookup change is neutral there.
Runs that overlapped other projects' builds (51–66 fps) are not counted.

Regressions with the new analysis, each a fresh private cache with no capture:
the owned WRAM fixture, Super Mario World, Donkey Kong Country Rev 2 and Donkey
Kong Country 2 (600 frames) and the Sufami STBIOS menu run (3,600 frames) produced
the same counters as the earlier records. Super Mario World reached Yoshi's House
after its own file creation (2,700 frames of recorded Start/A input) and a
20,000-frame randomized input run finished without a miss; its SRAM was written by
the game, which is not a progression save. A 20,000-frame randomized Donkey Kong
Country run finished without a miss, but stayed in the attract sequence.

Longer cold-prepared sessions with deliberate recorded input, no miss in any:

| Original cartridge | Result |
| --- | --- |
| Donkey Kong Country Rev 2, 9,000 frames | File select, first level (Jungle Hijinx) played with Diddy and Donkey Kong, lives lost, original Game Over back to file select; 127,287,550 native 65C816 and 43,880,535 SPC700 operations; 5,931,965 nonzero of 7,188,098 sample frames; 14,241 pressed polls |
| Donkey Kong Country 2 Rev 1, 9,000 frames | First level (Pirate Panic) played; 91,938,876 native 65C816 and 43,739,439 SPC700 operations; 6,010,547 nonzero of 7,188,098 sample frames. The game initialized SRAM (SHA-256 `fea299bd…`); a new process with it showed three empty files, so this is not a progression save |
| Sufami STBIOS, Sailor Moon cartridge in slot A and slot B, 3,600 frames | Same menu input reached the slot-A game's match; counters differ from the slot-A-only run by 39 CPU operations. Slot-B content execution is not shown. The cartridge has no RAM |

An original Game Boy cartridge, Donkey Kong (World) (Rev 1) (SGB Enhanced), MBC1,
SHA-256 `b490c89efe718633b07381def66ce0ed58a5075aabe40c6e644baf2b408a76f4`, ran in
the owned SGB1 wiring fixture (owned SNES program, owned SM83 boot stub, owned
SPC700 loop) for 1,800 frames: 10,807,645 native SM83 operations, 1,430,261 nonzero
of 1,437,569 sample frames from the Game Boy APU, no miss. The fixture does not
display the Game Boy screen and no original SGB cartridge or boot ROM is available
locally, so this is SM83/mapper/APU evidence only, not an SGB boot, border, palette
or communication result.

The same battery-backed Sufami image in both slots is now refused: media saves
are keyed by media identity, so both slots would share one file.

`python tests/family_smoke.py all` passed: SGB1, SGB2, BS-X and Sufami Turbo owned
fixtures each completed 90 frames without a block; the SGB fixtures retired
541,565 and 528,816 SM83 operations with 71,805 nonzero sample frames. These are
wiring fixtures, not original adapter firmware. Eleven static-analysis contracts
and seven CTest entries pass.

## 2026-12-09: native uPD7725 (DSP family) execution

The ares uPD7725 dispatcher is removed in the build-local overlay. Every program
address of the supplied firmware is bound offline to a compiled step; NECDSP keeps
its thread, oscillator and CPU synchronization. `python tests/necdsp_smoke.py` builds
an owned HiROM cartridge on the pinned ares `SHVC-1K1B-01` wiring with an owned
eight-word uPD7725 program (not Nintendo firmware). Cold preparation and a 30-frame
session retired 471,751 65C816, 127,607 SPC700 and 3,783,616 uPD7725 native operations
without a block. The CPU passed `0xABCD` through DR, polled SR.RQM, received `0xBE01`
(the DSP program adds `0x1234`) and stored it in battery SRAM. A firmware file
differing in one byte was refused by the native module before execution.

The same test then runs a second owned program on NTSC and PAL cartridges. After one
input word, it returns ten results through eleven DR/RQM handshakes, all checked byte
for byte in SRAM. The results exercise:

- ADD, XOR, SHR1, XCHG and INC, plus SUB with the zero flag and JZA;
- SBB with the cross-accumulator borrow;
- a DEC/JNZB loop;
- data RAM with DPINC;
- the K×L product through M;
- a data-ROM word through RP;
- LCALL/RT.

The NTSC run retired 471,725 65C816, 127,607 SPC700 and 3,783,615 uPD7725 operations.
The PAL run retired 558,991, 152,604 and 4,524,778. A contract checks that every board
`necdsp_board` selects exists in the pinned ares database, with the processor and its
program ROM, data ROM and data RAM all wired. The boards are 1K0N, 1K1B, 1B0N, 1B5B
and 2B3B.

The cartridge header does not distinguish a ≤1 MiB LoROM board with RAM that has the
DSP at `$20-3f` (1B5B) from one with the DSP at `$60-6f` (ares's generic `NEC-LOROM-RAM`).
`necdsp_board` picks 1B5B, and this choice still needs an original cartridge.

Not established: DSP-1 firmware behavior, Super Mario Kart or any DSP game, the
1B/2/3/4 programs, and physical timing. No DSP game or firmware is available locally.

## 2026-12-09: native Super FX (GSU) execution

The ares GSU opcode switch is removed in the build-local overlay; the executed pipeline
byte is bound offline by its physical origin (see the architecture). `python
tests/superfx_smoke.py` builds an owned 64 KiB LoROM cartridge (ROM+GSU+RAM+battery,
32 KiB GSU RAM from the extended header) on the pinned ares `GSU-RAM` board, prepares it
cold and runs 30 frames each on the NTSC and PAL hardware paths. No capture was used.

The CPU copies its wait loop to WRAM with MVN (prepared statically), starts an owned GSU
program in ROM and waits while the GSU owns the ROM. The GSU program runs from ROM and
from cache lines filled from ROM: `CACHE`, `IBT`/`IWT`, `WITH`+`MULT` (5 × 7), a `LOOP`
summing 10..1 with its delay slot, `STW` to GSU RAM, a delayed ROM-buffer `GETB`,
`COLOR`/`PLOT` filling one pixel-cache line and one partial line flushed with read-merge,
`RPIX` and `STOP` with its IRQ flag. The CPU then reads GSU RAM and R4 through `$3008`,
acknowledges `$3031`, and copies 16 bytes of GSU code into the cache window; that code
runs at the cache offset the remaining CBR selects and stores `$77`.

| Hardware path | Result |
| --- | --- |
| NTSC | 471,683 native 65C816, 127,607 SPC700 and 87 GSU operations; no block |
| PAL | 558,949 native 65C816, 152,604 SPC700 and 87 GSU operations; no block |

Both persisted the same 32 KiB GSU RAM, equal byte for byte to the expected image:
products and sums, `$A5` from the ROM buffer, RPIX = 2, `$80` (IRQ flag), the 2 bpp
planes `00 FF` at `$1000` and the merged `FF BF` at `$1100`. Regressions after the change:
the owned WRAM, uPD7725 and four adapter fixtures reproduced their recorded counters.

Not established: any Super FX game (Star Fox, Yoshi's Island and Doom are not available
locally), MARIO Chip 1 clocking, GSU revisions, multiply-result corner cases with
CLSR+MS0 (noted upstream), and physical timing.

## 2026-12-09: native SA-1 execution

The SA-1 runs the same offline 65C816 operations as the main CPU, in its own ares
context and bus, bound through its MMC, I-RAM and BW-RAM address queries (see the
architecture). `python tests/sa1_smoke.py` builds an owned 64 KiB SA-1 cartridge
(ROM+RAM+battery, 8 KiB BW-RAM) on the pinned ares `SA1-RAM` board, prepares it cold
and runs 30 frames each on the NTSC and PAL hardware paths. No capture was used.

The S-CPU enables its I-RAM/BW-RAM writes, copies a routine into I-RAM with MVN
(prepared statically as I-RAM variants), sets CRV and releases the SA-1. The SA-1,
running from ROM through the MMC, enables its own writes, multiplies `$1234 × $5678`
(signed) and divides 1000 by 7 (unsigned) in its arithmetic unit, stores both results
in BW-RAM through `$40:0000`, calls the I-RAM routine with its stack in I-RAM and posts
message 5. The S-CPU waits on SFR, then copies BW-RAM and I-RAM bytes through its
`$6000` and `$3000` maps.

| Hardware path | Result |
| --- | --- |
| NTSC | 471,745 native 65C816 (S-CPU) and 763,680 native SA-1 operations; no block |
| PAL | 559,011 native 65C816 (S-CPU) and 904,955 native SA-1 operations; no block |

Both persisted the same BW-RAM, equal byte for byte to the expected image
(`60 00 26 06` product, `$5A` from I-RAM code, quotient 142, remainder 6, and the two
S-CPU copies). The Super FX, owned WRAM, uPD7725 and four adapter fixtures reproduced
their recorded counters after this change.

Not established: any SA-1 game (Super Mario RPG and Kirby Super Star are not available
locally), SA-1 DMA and character conversion, timers, IRQ/NMI between the processors,
the bitmap BW-RAM view, MMC bank switching under load and physical timing.

## 2026-12-09: cold commercial regressions after the coprocessor work

`tests/preparation_smoke.py` reran the following games after the GSU, SA-1 and uPD7725
changes. Each ran 600 frames from a fresh cache, without discovery inputs:

| Game | 65C816 operations | SPC700 operations | Sample frames | Result |
| --- | --- | --- | --- | --- |
| Super Mario World | 8,109,513 | 2,651,437 | 238,284 nonzero | Identical to the earlier cold records |
| Donkey Kong Country Rev 2 | 10,654,334 | 2,973,550 | 277,203 nonzero | Identical to the earlier cold records |
| Donkey Kong Country 2 Rev 1 (new record) | 10,342,391 | 2,958,744 | 343,298 nonzero of 479,147 | — |

No run had a miss or a capture. No level completion, progression save or game-UI
save/restore was run in this pass. Gothicvania is not available locally.

## 2026-12-10: static writable-code bound by bytes

Preparation of The Legend of Zelda: A Link to the Past (USA), SHA-256
`66871d66be19ad2c34c927d6b14cd8eb6fc3181965b6e517cb361f7316009cfb`, stopped at the
8,192-run limit: static analysis found 37,703 CPU write variants in 11,684 runs, most
of them single bytes. Each byte is one sparse key, so the bound is now the existing
16 MiB of candidate bytes. Zelda totals 360,086 bytes; DKC2 already used 4,974,335.

Cold preparation then built the machine. A headless run with private save and
discovery directories reached 1,200 frames: 15,120,792 native 65C816 and 5,101,184
SPC700 operations, 958,357 stereo sample frames, 652,357 nonzero, no miss or capture.
Pixels, input and progression were not checked in this run.

## 2026-12-11: v0.1.0-alpha.2 six-platform release

Release workflow run 48681117509 built tag `v0.1.0-alpha.2` (commit `11f1284`) on native
Windows, Linux and macOS runners for x64 and ARM64. All six passed the build, the tests, the
package verification and the clean-install smoke with the owned test cartridge: two headless
sessions and one interactive session (Win32 on Windows; SDL 3 on SDL's dummy video and audio
drivers on Linux and macOS), each 120 frames, not blocked, with nonzero sample counts and the
save reloaded. Those sessions measured boot, frames and sample production only: the test
cartridge is silent (`nonzero_audio` 0), and no real display, audio device or controller was
used. The six archives were published as a pre-release; v0.1.0-alpha.1 was withdrawn. The
Windows x64 original-software results below were measured on alpha.1, whose Windows session
code alpha.2 does not change.

## 2026-12-10: v0.1.0-alpha.1 Windows x64 package, clean install

`scripts/package.py` built `snes-native-0.1.0-alpha.1-windows-x64.zip` from the working tree.
The games below ran from that build. The final candidate came from commit `9a13b45` with
`source_dirty: false`: 48,526,590 bytes, SHA-256
`bf78bc474ea626b6f3883fd50f836171fd39f1ff7b92ef981951fb31df456940`, 4,053 files and
116,289,130 bytes extracted. `release_manifest.py --require windows-x64` accepted it.
`verify_package.py` accepted each candidate,
and it was extracted outside the repository with a private, empty `SNN_DATA_DIR`. All
preparation used the package's own Python 3.15.2, CMake 3.31.6 and Ninja, plus the installed
Build Tools/clang-cl. `tests/package_smoke.py --launcher` passed: the owned fixture was
prepared cold and ran twice with its save reloaded, and two launcher automation runs passed
(import, then restore with 5 entries and 4 ready). On the final candidate this also checked
save export/import and key bindings.

Original inputs, each prepared cold in that data directory with no captures, then run
headless with recorded input. A second session checked the battery save:

| Input | Prepare | Session | 65C816 / SPC700 operations | Nonzero sample frames | Pressed polls | Result |
| --- | --- | --- | --- | --- | --- | --- |
| Super Mario World (USA) | 149 s (includes the shared hardware build) | 2,700 frames | 37,279,397 / 11,821,173 | 1,580,575 of 2,156,381 | 131 | Yoshi's House message; written save reloaded by hash |
| Donkey Kong Country (USA) Rev 2 | 80 s | 9,000 frames | 127,287,550 / 43,880,535 | 5,931,965 of 7,188,098 | 14,241 | Game Over back to *Select a Game*; no file was saved in this script, so the save stayed unchanged |
| Donkey Kong Country 2 (USA) Rev 1 | 72 s | 9,000 frames; 4,800 frames for the picture | 91,940,237 / 43,739,739 | 6,010,654 of 7,188,098 | 9,641 | First level on the ship at 4,800 frames; written save reloaded by hash |
| Gothicvania v1.0.0 | 16 s | 600 frames; 200 frames for the picture | 1,761,730 / 2,254,710 | 432,094 of 479,147 | 220 | Level graphics and the attack at 200 frames; walking right ends in the original Game Over by 600 frames. No battery save |
| BS-X (Japan) Rev 1 | 22 s | 6,200 + 3,200 frames | 110,464,867 / 26,289,503 | 4,764,406 of 4,951,780 | 224 | Registration and town; the second session loaded the written save and returned to the town |
| Sufami Turbo BIOS + Sailor Moon S Fuwa Fuwa Panic 2 (slot A) | 25 s | 3,600 frames | 54,933,533 / 15,556,500 | 2,576,499 of 2,875,201 | 70 | Match screen of the slot-A game. No battery save |

No session was blocked or missed code. Every original file kept its SHA-256, and no
`session.lock` remained. The data directory held 76 MB of shared hardware build, 13–122 MB
per prepared input (346 MB in total) and 64 KB of saves.

An interactive package session of Super Mario World opened the window and waveOut output.
It used a `--controls` file (Start = K, A = L) and ran 1,156 frames in 21.7 s on a shared,
loaded host: 548,670 nonzero of 923,212 sample frames and 86 polls with buttons pressed,
from keyboard messages posted to the window. A normal window close (WM_CLOSE) ended it.
The save was rewritten with an unchanged hash, and no lock or `snn-machine` process remained.
Audible sound, a physical keyboard/controller and frame pacing on an idle host were not
judged in this pass. The launcher automation now also covers save export/import (a
different size is refused, the previous save is backed up) and key binding/reset.
Linux, macOS and Windows ARM64 packages were not built or run locally; they depend on the
first CI run.

## 2026-12-14: first Super FX game, Zelda gameplay and battery persistence

Host: Windows x64, same toolchain and ares pin. Headless runs used `--deterministic-entropy`,
private state and recorded input. Other projects' compilers kept 10–13 of 16 logical
processors busy, so no elapsed time below is a speed measurement.

Super Mario World 2: Yoshi's Island (USA) (Rev 1), SHA-256
`bd763c1a56365c244be92e6cffefd318780a2a19eda7d5baf1c6d5bd6c1b3e06` (GSU-2, 32 KiB battery
RAM), first stopped cold with `AOT_MISS cpu=cpu pc=0x7ede44` at frame 70. A routine at
`$00:8288`, called by JSL with its arguments in direct page, DMAs `$00:C000-FFFF` to
`$7E:C000` through WMDATA. The static analysis now models ROM-to-WRAM DMA and follows JSR/JSL
into DMA routines (see the architecture); it placed that 16 KiB copy with no capture.

| Cold preparation and native execution | Result |
| --- | --- |
| Yoshi's Island, 1,800 frames, no input | Original intro story; 21,513,841 65C816, 7,628,111 SPC700 and 35,935,322 GSU operations; 1,115,851 nonzero of 1,437,569 sample frames; no miss |
| Same machine, 10,800 frames, recorded Start/A then Right/B | File menu, new-game cutscene, then level 1-1 under player control (Yoshi carrying Baby Mario, the star countdown, tutorial boxes); 115,512,713 65C816, 45,410,761 SPC700 and 269,748,981 GSU operations; 8,238,118 nonzero of 8,625,726 sample frames; 6,783 pressed polls; no miss |
| Zelda: A Link to the Past (USA), 6,000 frames, recorded input | Title, name registration, the opening message, then Link walking around his house under input; 77,138,022 65C816 and 25,649,207 SPC700 operations; no miss |
| New Zelda process with that SRAM | *Player Select* shows the registered file with three hearts: the game's own save path, at file-creation level |

Battery RAM was written only after a normal exit; a killed process or an AOT stop lost all
progress of the session. The supervisor now writes changed battery memories about every two
seconds and also after an AOT stop. `tests/preparation_smoke.py` kills a running owned-fixture
session and stops another on unprepared WRAM code; both kept the byte the cartridge wrote.

Regressions after these changes, fresh caches, 600 frames: Super Mario World and Donkey Kong
Country Rev 2 reproduced their recorded counters exactly; Donkey Kong Country 2 reproduced its
65C816/SPC700 counts, with 343,291 instead of 343,298 nonzero sample frames (power-on entropy,
no `--deterministic-entropy` in that test). Fourteen static-analysis contracts pass.

Ten-minute runs (36,000 frames, seeded random input after the menus) finished without a miss:
Yoshi's Island with 1,064,362,468 GSU operations, further into level 1-1; Zelda reaching the
item screen, the Mode 7 world map and the rainy overworld. A console Reset in Link's house
returned to *Nintendo Presents* and the Triforce intro in the same process.

Speed: 3,600 Yoshi's Island frames took 79.6 s with 79.1 s of process CPU (45 fps, about 75% of
NTSC), at high priority while other projects kept about 8 logical processors busy. A sampling
profile of that run put about 45% of the time in the pixel-accurate PPU, about 10% in
`CPU::step` synchronization and about 10% in the GSU path; the native dispatch functions took
about 6%, including 2.6% in the sorted-key search. Zelda ran 36,000 frames at 67 fps under the
same load.

On the same Ryzen 7 5700X3D with the other projects stopped, the same 3,600 Yoshi's Island frames
ran at 61.5–71.0 fps over seven runs (headless, no frame pacing) and Zelda's 6,000 scripted
frames at 101–105 fps: both above NTSC speed, Yoshi's Island with little margin. Measurement-only
builds, not kept, compared alternatives on Yoshi's Island with identical counters and twelve
identical captured frames: ThinLTO with `/GS-` (ares' own release settings) ran 65.9–72.5 fps, no
measurable gain; ares' default performance PPU ran 101–109 fps, so the pixel-accurate PPU costs
about half of the frame time. It stays selected.

ares compiles itself with `-fwrapv` and `-fno-strict-aliasing` on every platform; this build used
neither, so ares code relying on wrapping signed arithmetic was undefined behavior here, and on
Clang/GCC outside Windows also exposed to strict aliasing. Both are now passed to the hardware
and the AOT code. With them, Yoshi's Island (3,600 frames) and Zelda (6,000 frames) reproduced
their 65C816, SPC700 and GSU counts, nonzero audio, final SRAM and every captured frame exactly,
at the same speed.

The CI-built Windows x64 package of commit `cba2e37` (`snes-native-0.3.0-ci.24-windows-x64.zip`,
SHA-256 `4cdd262e…a86e`) found two distribution defects on this real machine:

- Extracted in UTC−3, its files were dated three hours ahead (ZIP stores zone-less local time
  and the runner wrote UTC), and preparation failed with `build.ninja still dirty after 100
  tries`. Entries now carry a fixed 2020-01-01 time; the same files re-archived that way passed
  `tests/package_smoke.py --launcher`.
- Yoshi's Island failed to prepare: packages did not export `ares/System/Super Famicom/boards.bml`,
  which every coprocessor board reads. With that pinned blob added to the export and its
  manifest, the package prepared Yoshi's Island (55 s with the hardware already built) and ran
  7,200 frames with 193,720,581 GSU operations, not blocked. Zelda from the same package ran
  6,000 frames with the same 65C816 count (77,138,022) and final SRAM as the development build.
  The clean-install smoke now also prepares the owned Super FX cartridge.

Frame rate by region: the owned test cartridge, built once with the NTSC and once with the PAL
country code, ran 3,000 headless frames each. The host receives 48 kHz audio, so samples per frame
give the emulated frame rate: NTSC 2,395,990 samples (60.100 Hz; the console's 60.099 Hz), PAL
2,879,380 samples (50.011 Hz; 50.007 Hz). With a window and the Windows audio device, which paces
the session, 1,200 frames took 19.95 s on NTSC (60.16 fps) and 23.97 s on PAL (50.07 fps); the
small excess is the audio queue filling at start. No PAL cartridge was available.

The Beta candidate `snes-native-0.3.3-ci.27-windows-x64.zip` (commit `34124fa`, SHA-256
`6fce1ebb…4502`) passed `tests/package_smoke.py --launcher` on this machine in 172 s. From the same
extraction, Yoshi's Island prepared in 177 s (hardware included) and ran 7,200 scripted frames,
not blocked, with 193,720,581 GSU operations, as the earlier package did; Zelda prepared in 22 s
and ran 6,000 frames with 77,138,022 native 65C816 operations and the same final SRAM.

Not established: Yoshi's Island beyond the first level's tutorial, its save at a level's end,
Zelda beyond the opening, full speed of Super FX games while other programs load the computer, and
any PAL cartridge.

## Windows x64 follow-up to v0.3.3-beta.1

Local baseline `67d5a59` differs from the tagged `34124fa` only in this document.
The historical CI candidate above and the local developer builds below are separate
evidence. No other platform was tested here. The six commercial games with gameplay
leave 14 to reach 20. Seven commercial payloads are present, leaving at least 13
more to source even if the Game Boy case becomes runnable. No campaign was tested.
The README tables give cumulative stages and durations, including older runs.

| Local payload (SHA-256 prefix) | Region, revision | Profile and hardware | Best in-game evidence across runs |
| --- | --- | --- | --- |
| Yoshi's Island `bd763c1a56365c24` | NTSC-U 1 | superfx, LoROM GSU-RAM, GSU-2, 32 KiB | Earlier 1-1 report at 36,000 frames. Welcome tutorial here, 7,200 frames. Three NEW slots on reload |
| A Link to the Past `66871d66be19ad2c` | NTSC-U 0 | cartridge, LoROM, 8 KiB | Lamp, outdoor rain and guard dialogue. Registration reloaded |
| Super Mario World `0838e531fe22c077` | NTSC-U 0 | cartridge, LoROM, 2 KiB | Yoshi's House historically. Intro and three empty slots on local reload |
| Donkey Kong Country `628147468c353928` | NTSC-U 2 | cartridge, HiROM, 2 KiB | First level, 9,000 frames. No progress saved |
| Donkey Kong Country 2 `b79c2bb86f6fc76e` | NTSC-U 1 | cartridge, HiROM, 2 KiB | Pirate Panic, 9,000 frames. Empty files on reload |
| Sailor Moon S Fuwa Fuwa Panic 2 `f73bda08743565e0` | Japan, revision unverified | sufami-turbo, STBIOS `edacb453da14f825`, slot A | Match, 3,600 frames. No battery |
| Donkey Kong `b490c89efe718633` | World 1 | SGB enhanced, MBC1, 8 KiB | Secondary media inspected only. Original SGB cartridge and GB boot ROM unavailable |

The original Japanese BS-X Rev 1 town (6,200 frames and a second visit) and
Gothicvania v1.0.0 (600 frames) remain separate system and homebrew results.
No PAL, SA-1 or DSP commercial game was available. A DSP board alone cannot
identify the DSP-1 variant. Verification needs the matching 8 KiB program and data
dump. The synthetic HiROM battery case uses SHVC-1K1B-01 and an owned program.

### Local cold runs

Windows x64 Release, source fingerprint `539ce086b4` (runtime and scripts at
`e0e602a`), version `0.3.5-dev`. Run `python tests/preparation_smoke.py ROM --frames N`
serially in the developer shell with the authorized SPC700 IPL. Each began with
empty discovery and state. All returned 0, the expected ROM identity and no miss.
These are headless runs without input under load. Durations include preparation
and execution and do not measure maximum speed.

| Cartridge | Executable SHA-256 prefix | Frames | Nonzero stereo frames | Wall seconds |
| --- | --- | ---: | ---: | ---: |
| Yoshi | `5ff90ac9a213` | 1,800 | 1,115,851 | 230.74 |
| Mario | `d29733ffd24a` | 600 | 238,284 | 247.71 |
| Zelda | `2bf43b5ae93f` | 600 | 173,398 | 197.39 |
| DKC2 | `706e01db6400` | 600 | 343,300 | 234.37 |
| DKC | `7e451355d53c` | 600 | 277,203 | 181.46 |

### Isolated replay and storage checks

Older local machines, checked against their manifests, had no captured variants.
For both games start with private empty state, hold Start for five frames every
45 frames from 90 and A for five every 50 from 280 (start indices below 1,200).
Stop at 1,500. Copy only save.ram to another private root and launch a new process.

* Zelda executable `6f3e9369701c019b`, 220 pressed polls, 891,172 nonzero sample
  frames, 40,182 ms. The opening message was visible. Start at [1060,1065) and
  stop at 1,250 (29,494 ms). The loaded hash matched `f9dff82cc8cbbfe3`,
  the source copy remained unchanged and Player Select showed **1. G** with
  three hearts and two empty slots. This proves registration, not later progress.
* Mario executable `126087ae2cef7807`, 193 pressed polls, 727,245 nonzero sample
  frames, 45,881 ms. The introduction appeared, but the initial and final SRAM
  hashes both began `d0ff1b29`. Reloading those bytes proves no progression.

Repeated on the current machines with `--deterministic-entropy`. Zelda reproduced
the same registration, loaded hash, player selection and three hearts (35,046 +
45,012 ms). Mario reached the introduction at 2,700 frames (56,593 ms), still
with unchanged SRAM. Start at [505,510) in the second process showed **EMPTY**
in all three slots at frame 600 (11,364 ms). The earlier hash check cannot
establish file creation. Both source saves were unchanged after the copied runs.
Mario also passed `tests/native_smoke.py --require-sound`, including invalid
ROM, IPL, board and SRAM length controls.

Zelda USA, machine 6f3e9369701c019b above, empty state and deterministic entropy:
the chest was open and the Lamp was visible in the HUD at frame 5,760, with 2,221
pressed polls, 4,293,086 nonzero stereo frames and no miss. After the registration
inputs above, append these half-open intervals (frame numbers from power-on):

* A for 5 frames every 16 from 1200 through 2384, then for 10 at 2400, 2430,
  2460, 2490, 2530, 2570, 2610, 2670, 2730, 2780, 2850, 2910, 2980, 3050, 3150, 3200.
* Down 3220–3969, Right 3970–4037, Up 4040–4054, A 4057–4065.
* A for 10 frames every 60 from 4110 through 4650, then at 4720 and 4780.
* Down 4800–4860, Left 4870–4918, Down 4920–5120, Up 5200–5270,
  Left 5290–5340 and Up 5360–5440.

Outdoor branch: replace all inputs from frame 4920 with Down [4920,5300)
and 5-frame A taps every 16 frames from 5010 through 5298. At frame 5,320,
Link held the Lamp outside in the rain and a guard told him to go home.
No miss, 2,296 pressed polls, 3,942,143 nonzero stereo frames.

Only registration persisted. Copying just the 8 KiB save into fresh state and
repeating the 1,250-frame reload above showed 1. G with three hearts. The loaded hash
matched the pre-Lamp registration (f9dff82cc8cbbfe3). The new process wrote
e0009e6d2da7b124 only to its private copy. The [opening game state](https://www.zsr.gg/alttp/general-knowledge/game-state)
prevents saving progress before meeting the uncle. Do not count this route as a
successful inventory reload.

The 10,500-frame Yoshi attempt timed out after 480 seconds. A separate 7,200-frame
run (244,950 ms) reached *Welcome To Yoshi's Island*, lost Baby Mario and repeated
the tutorial. It retired 180,100,691 GSU operations with 9,583 pressed polls and
4,888,222 nonzero stereo frames. The new process loaded the same `06e96174` SRAM
prefix and showed three **NEW** slots at frame 600. The tutorial title alone
does not establish entry into numbered stage 1-1.

To reproduce that route with deterministic entropy, use five-frame presses
(first frame, exclusive stop for start indices, stride) of Start (90,5000,42),
A (110,5000,47) and B (900,10500,95). Hold Right from 2500 to 10500 and add
56-frame B presses (2500,10500,71). On reload use only Start (90,610,42)
and A (110,760,47). Inspect the game's own file screen with `--capture-frame 600`.

The owned WRAM regression now checks complete old/new snapshots around a periodic
replacement, kills only its child after the checkpoint, verifies the loaded hash
in a new process and blocks temporary-file creation to check preservation on error.
The deliberate jump to unpopulated WRAM at `$7E:3000` returned 3 and retained SRAM.
The owned routine at `$7E:173D` is assembled by constant stores. No code is produced
for the negative control's destination.

Local owned 30-frame fixtures passed `sa1_smoke.py` (763,680 / 904,955 native
operations), `necdsp_smoke.py` (3,783,616 base and 3,783,615 / 4,524,778 extended)
and `superfx_smoke.py` (87 / 87). The pairs use NTSC-U and PAL headers. On both
GSU cases enabling `--timing` preserved deterministic counters, final pixels,
captured PCM and SRAM byte for byte. A bounded run reports intervals between
completed host video callbacks, excluding startup. Windows windowed runs also
count previous waveOut buffers already finished at the next submission. This
cannot measure lost samples at the physical output.

For Yoshi, run the first 600 frames of the route above with fresh state,
`--timing --deterministic-entropy --frames 600`, once windowed and once with
`--headless`. No project build ran during the pair. Under the prevailing host
load these are observed rates, not a hardware ceiling or a PAL result.

| Mode | Elapsed | Observed fps | Frame interval p50 / p95 / max (ms) | Queue drains |
| --- | ---: | ---: | --- | ---: |
| Win32, waveOut, scripted input | 31.687 s | 18.94 | 42.855 / 110.982 / 248.252 | 331 |
| Unpaced headless | 21.283 s | 28.19 | 31.248 / 60.384 / 126.640 | n/a |

Both reported 22,219,106 GSU operations, 117 pressed polls, 210,457 nonzero
stereo frames of 479,144 and identical final pixels, PCM and SRAM. The emulated
NTSC cadence from the samples is about 60.11 Hz. The historical region-code
comparison above remains fixture-only. No physical input or output was measured.

Windows x64, 2026-12-30, same 600-frame route, isolated Win32 desktop with
waveOut, no controller. Against `ea7b3a7`, retrying a disconnected XInput slot
once per second reduced the median time for a 12-button read from 332 to 0.8 µs
(600 sets in the host adapter). Connected pads still sample every read.
A newly attached pad may take up to one second to be detected. The reconnect
test uses a simulated controller.

With the original then the change, the route took 11.423 then 11.636 s
(22 queue drains each). In reverse order it took 12.111 then 12.062 s
(31 then 33 drains). The change was 1.9% and 0.4% slower in these pairs,
within the larger run-to-run variation. No demonstrated game speedup or
audio fix. All four runs matched the counters above, frames 300 and 600,
captured PCM and SRAM. Profile the remaining cost separately from input.

The isolated BS-X fixture stopped at `AOT_MISS cpu=cpu pc=0x700100`. Its
65C816 stores construct a routine in MCC download RAM before JSL. Static analysis
had only recognized the battery window. The offline candidates now cover the
power-on PSRAM windows 70–77 and 20–3F:6000–7FFF using the pinned MCC offsets.
Live address resolution and byte guards are unchanged. With the fix in
`8ef1012`, pass the BS-X outputs from `tests/family_smoke.py::fixtures` to
`tests/preparation_smoke.py ROM --ipl IPL --bs-memory PACK --frames 90`.
The first clean run completed 1,417,793 CPU operations, with no captured inputs
or retry. Save bytes 16–17 were 35 63 hex, from download RAM and pack code.

The complete isolated family run finished 90 frames each for Sufami Turbo,
SGB1, SGB2 and BS-X. Saves from earlier media remained byte-identical.
The initial full rebuild timed out, so the fixtures now share the incremental
hardware build while keeping private state. The test also uses extended paths on
Windows for capture enumeration and cleanup. The old enumeration could miss
an existing 375-character capture path. Sufami reported 0.3.5-dev and the other
three 0.3.6-dev as local fixes advanced the computed development version.

### Preparation and installation

Overlapping CMake configurations in the same build tree caused Ninja recompaction
failures and a module rejected by the ROM hash guard before boot. This was a build
race, not a missing instruction. The preparation lock covers cache verification,
generation, configuration, compilation and publication. The regression checks
exclusion from a second process and reacquisition after close.

Only the older Windows x64 Alpha 1 ZIP was locally available. Extracted under
`Instalação SNES`, it failed the current package smoke check before execution
because the exported Super Famicom boards.bml was missing. The Beta export list
already includes it. The verifier now rejects an internally consistent manifest
that omits this dependency. This negative control does not qualify a Beta install.

### Stable blockers in order of impact

1. Reproduce the Super FX pacing and audio problem on an idle machine, then
   profile the limiting path with matched pictures, sound and input.
2. Complete a numbered Yoshi stage and verify progression on the file screen.
   Later routes crossed the bridge with Baby Mario but stalled at the climb.
   No native fault was observed there. Reach a save point in Mario and both
   DKC games. For Zelda, reach the uncle in the passage, save after getting
   the sword and check the inventory after reopening the file.
3. Close the 14-game gameplay gap with authorized media, including real PAL,
   SA-1 and DSP variants, then extend coverage through endings.
4. Repeat the extracted Beta install on a Unicode path, test physical controls
   and validate each target separately. No CI or release action ran here.

## 2027-01-02 Windows x64 cold SPC uploads

Use private empty state, no discovery images and deterministic entropy. Press
Start for five frames every 45 from 90 until 1450 and A for five every 50 from
280 until 2260. Hold Right on [1480,3220) and tap B for 25 frames every 60
from 1500 until 3000. Stops below are frame counts, excluding preparation.

| Cartridge | Previous SPC stop | Completed | Observed |
| --- | ---: | ---: | --- |
| Super Baseball Simulator 1.000 | 41 | 2,400 | Field and pitch |
| SimCity 2000 | 48 | 2,450 | Map selection |
| Super Mario Kart | 83 | 3,000 | Race underway, 379,365,066 native DSP operations |
| Super Mario All-Stars + Super Mario World | 45 | 2,700 | World 1-1 |

The last two streams crossed ROM windows. Their 50,247 and 29,949 payload
bytes matched APURAM at the original stops. Those captures served only as
comparison data. All four runs produced audio and accepted input. Concurrent
builds preclude a speed claim. The map menu alone does not count as gameplay.

A second cold check with the same inputs through frame 1,750 reached the
opening scene in Captain America and the Avengers, tower selection in Mortal
Kombat 3 and the maze in Ms. Pac-Man. The first two originally stopped at
frames 210 and 267. The latter stopped at 32. In the paired loader, all 97
bytes copied to direct page zero matched the original stop. The Mask passed
its audio stop at 26 but stopped on unprepared CPU code at 27. These checks
do not establish later progress.

The Windows x64 beta 0.6.1-beta.1 and CI 0.9.1-ci.52 launchers imported and
reopened the fixture library on Unicode paths. The latter also reopened 20
cartridges plus the IPL. Import counts do not establish gameplay or save
coverage. Physical controls and a commercial PAL run remain unverified.

### Windows x64 offline recovery checks

With the input schedule above and private saves, the following runs completed
2,400 frames with audio. The table lists previously captured, hash-checked
RAM pages used during preparation. Each miss stops execution before the
unknown operation. Preparation always occurs in a separate offline step.

| Cartridge | Extra input pages | Result |
| --- | --- | --- |
| Chrono Trigger | WRAM + APURAM | Passed the WRAM stop at 359, reached the opening dialogue |
| Super Mario RPG | APURAM | Passed the changing SPC instruction at 495, reached the opening with 92,954,993 SA-1 operations |
| The Mask | WRAM | Cold execution reached 1,173, the next preparation reached the level |
| Doom | Two APURAM images | The first passed the relocated loader, the second reached the level with 131,379,045 GSU operations |

For a longer Super Mario RPG check, extend that schedule with five-frame
A presses every 38 frames from 3,250 and B every 97 from 3,280. Hold Down on
[5000,5400), Left on [5100,6400) and Right on [6700,8300). With the same
APURAM image and deterministic entropy, the earlier build stopped after
2,613 frames at SA-1 PC `$0460`. Repreparing with the captured 2 KiB I-RAM
page repeated the stop because that page went to the Game Boy table.

Routing it to the WDC65816 table reached 8,000 frames. Preparing the low
SA-1 window statically then reached the same point without that I-RAM page.
Both runs retired 363,810,922 SA-1 operations. Frames 4,500, 6,000 and 8,000,
the captured audio and the final SRAM matched byte for byte. Mario moved
left and right in the opening castle. Both runs still used the prior APURAM
image. This verifies the recovery path and movement, not a cold start.

The initial ROM-only analysis over 20 supplied SNES cartridges retained all
22,549,486 CPU and SPC address/byte candidates from 201b91f and added 87,129.
This checks static coverage only. Cold boot, gameplay, persistence and sustained
speed require separate checks. The sample still lacks a commercial PAL cartridge.

## Reproduction and remaining qualification

Reproduce contract checks with `ctest --test-dir build --output-on-failure`.
From the existing C++ developer environment, run `python tests/preparation_smoke.py`
for the owned cold-WRAM fixture. To check a supplied cartridge, pass its path, an
optional `--input-script`, and a bounded `--frames` value. Adapter media options
match `scripts/snes.py`. A miss fails the check immediately, without another build.
Pass `--deterministic-entropy` to `snn-machine` when comparing the counters of two
runs: it removes the randomized power-on state, but not host-time inputs.
For an already prepared machine and matching authorized inputs, run:

```powershell
python tests/native_smoke.py path/to/snn-machine.exe path/to/game.sfc content/firmware/spc700/ipl.rom path/to/prepared --require-sound
```

This regression uses private temporary state, and checks battery-backed SRAM
loading/writeback/reload and invalid save lengths when the cartridge has it.
It never replaces the user's save. It does not verify a game's own save UI.

`python tests/family_smoke.py all` runs owned SGB1, SGB2, BS-X and Sufami Turbo
fixtures through the same offline preparation and native machine; its dated result
is recorded above. Only the Sufami Turbo and BS-X rows use original adapter software.

No full campaign, physical controller, physical-console pixel/audio/timing
conformance, enhancement-chip model, original SGB boot or BS-X broadcast is certified.
