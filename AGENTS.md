# Maintainer instructions

Use Ponytail full. Read the affected code and current README before editing.
Use English identifiers and Conventional Commits; communicate in the user's language.
Preserve concurrent changes. Work on main unless instructed otherwise.

## Approved architecture

Seven logical boundaries: management launcher; content/catalog; offline AOT and
native execution; shared hardware runtime; Original and future Native/Enhanced
rendering over the same state; original software/firmware; supervisor/host adapters.
C++20/CMake, Windows x64 first, BSD-3-Clause own code and verified permissive dependencies.
The initial implementation uses pinned ISC ares hardware with address-bound offline
65C816/SPC700 operations. Its instruction interpreters are removed from these CPUs.
Preserve bus accesses, clocks, interrupts, DMA, PPU and S-DSP semantics in one machine.
No per-title ports, logic hacks, fake interfaces, invented dashboard, JIT or interpreter
fallback. RAM code needs prepared address-bound native variants; a miss stops and may
record bounded inputs for a later offline build. Never compile from a running session.

New architectural changes require a concrete proposal (current behavior, alternatives,
tradeoffs, shared-state impact) and maintainer validation before implementation.
Routine fixes within these boundaries need no renewed approval.

## Evidence and data

Continue through related blockers to a real vertical result; empty interfaces and
synthetic tests alone do not fulfill functional acceptance. Report boot, pixels,
nonzero PCM, host playback, input, progression and physical accuracy separately.
No model, region or coprocessor inherits support merely from sharing hardware.
Keep README translations, docs/architecture.md and docs/evidence.md authoritative.
Keep originals read-only; caches, RAM captures, saves and generated code local/ignored.
Do not distribute proprietary games, firmware or their translations.
Verify pinned source and every build-local adaptation; never edit the submodule silently.
Bound diagnostics to 1 GiB/200 files; use one incremental build and focused regressions.
No blanket deletion, unsolicited installations, force-push, tags or releases.
