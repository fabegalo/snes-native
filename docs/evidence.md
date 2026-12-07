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

Reproduce contract checks with `ctest --test-dir build --output-on-failure`.
For an already prepared machine and matching authorized inputs, run:

```powershell
python tests/native_smoke.py path/to/snn-machine.exe path/to/game.sfc content/firmware/spc700/ipl.rom path/to/prepared --require-sound
```

This regression uses private temporary state, and checks battery-backed SRAM
loading/writeback/reload and invalid save lengths when the cartridge has it.
It never replaces the user's save. It does not verify a game's own save UI.

No full campaign, physical controller, physical-console pixel/audio/timing
conformance, enhancement-chip model or original BS-X/SGB boot is certified.
