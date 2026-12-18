"""One cold offline preparation, then one native run; never retry on AOT_MISS."""
import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import snes
from content import inspect, sha


def fixture(directory, tail='80 fe'):
    rom = bytearray(32768)
    code = bytearray.fromhex('78 18 fb c2 30 a9 ff 1f 1b e2 20')
    # Build code which does not occur as a contiguous executable ROM block.
    routine = bytes.fromhex('a9 5a 8f 10 00 70 6b')
    for n, byte in enumerate(routine):
        address = 0x7e173d+n
        code += bytes([0xa9, byte, 0x8f, address & 255, address >> 8 & 255, address >> 16])
    code += bytes.fromhex('22 3d 17 7e a9 0f 8d 00 21 ' + tail)
    rom[:len(code)] = code
    rom[0x7fc0:0x7fd5] = b'STATIC RAM AOT TEST'.ljust(21)
    rom[0x7fd5:0x7fda] = bytes([0x20, 2, 5, 1, 1])
    rom[0x7fdc:0x7fe0] = bytes.fromhex('cb ed 34 12')
    rom[0x7ffc:0x7ffe] = bytes.fromhex('00 80')
    path = directory / ('static-ram.sfc' if tail == '80 fe' else 'static-ram-miss.sfc'); path.write_bytes(rom)
    ipl = bytearray(64); ipl[:10] = bytes.fromhex('e8 aa c4 f4 e8 bb c4 f5 2f fe')
    ipl[62:] = bytes.fromhex('c0 ff')
    firmware = directory / 'owned-test-ipl.rom'; firmware.write_bytes(ipl)
    return path, firmware


def battery_persistence(directory, args, command):
    """Battery RAM written by the cartridge survives a killed host process and an AOT stop."""
    state = directory / 'state-killed'
    state.mkdir()
    save = state / 'save.ram'
    seed = bytes(i % 251 for i in range(2048))
    save.write_bytes(seed)
    expected = seed[:16] + b'\x5a' + seed[17:]
    killed = command[:5] + [str(state)] + ['--headless', '--frames', '36000']
    process = subprocess.Popen(killed, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and process.poll() is None:
            try:
                snapshot = save.read_bytes()
            except PermissionError:
                continue
            assert snapshot in (seed, expected), 'partial battery image became visible'
            if snapshot == expected:
                break
            time.sleep(0.05)
        else:
            raise AssertionError('no complete periodic checkpoint before interruption')
        assert process.poll() is None, 'the session ended before it could be killed'
    finally:
        process.kill(); process.wait()
    assert save.read_bytes() == expected and not (state / 'save.ram.tmp').exists()
    restart = command[:5] + [str(state), '--headless', '--frames', '120']
    resumed = subprocess.run(restart, cwd=ROOT, capture_output=True, text=True, timeout=180, check=True)
    counters = json.loads(next(line for line in resumed.stdout.splitlines() if line.startswith('{"contract"')))
    assert counters['sram_loaded_sha256'] == sha(expected) and save.read_bytes() == expected
    # Block staging a replacement. The old image must survive the failed flush.
    save.write_bytes(seed)
    (state / 'save.ram.tmp').mkdir()
    failed = subprocess.run(restart, cwd=ROOT, capture_output=True, text=True, timeout=180)
    assert failed.returncode == 1 and 'Persistent media write failed' in failed.stderr, failed.stderr
    assert save.read_bytes() == seed
    # Same cartridge, but control then jumps into WRAM that nothing prepared: the session stops.
    rom, _ = fixture(directory, tail='5c 00 30 7e')
    info, data = inspect(rom)
    out, exe, discovery, _ = snes.prepare(info, data, args)
    state, misses = directory / 'state-miss', directory / 'discovery-miss'
    result = subprocess.run([str(exe), str(rom), command[2], str(out), str(misses), str(state), '--headless', '--frames', '120'],
                            cwd=ROOT, capture_output=True, text=True, timeout=180)
    assert result.returncode == 3 and 'AOT_MISS cpu=cpu pc=0x7e3000' in result.stderr, result.stderr
    assert (state / 'save.ram').read_bytes()[16] == 0x5a, 'an AOT stop discarded the battery RAM the cartridge wrote'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rom', type=Path, nargs='?')
    parser.add_argument('--ipl', type=Path, default=ROOT / 'content/firmware/spc700/ipl.rom')
    parser.add_argument('--frames', type=int, default=120)
    parser.add_argument('--input-script', type=Path)
    for role in ('gb-rom', 'gb-boot', 'slot-a', 'slot-b', 'bs-memory', 'bs-flash', 'bs-flash-info'):
        parser.add_argument('--' + role, type=Path)
    args = parser.parse_args()
    parent = ROOT / '.local/preparation-validation'; parent.mkdir(parents=True, exist_ok=True)
    # Retain the bounded result and cache for diagnosis; never touch user session state.
    directory = Path(tempfile.mkdtemp(prefix='cold-', dir=parent))
    owned = args.rom is None
    if owned:
        args.rom, args.ipl = fixture(directory)
    args.compiler = None
    info, rom = inspect(args.rom)
    sources = [args.rom, args.ipl] + [getattr(args, r.replace('-', '_')) for r in
        ('gb-rom', 'gb-boot', 'slot-a', 'slot-b', 'bs-memory', 'bs-flash', 'bs-flash-info') if getattr(args, r.replace('-', '_'))]
    original = {p: sha(p.read_bytes()) for p in sources}
    snes.LOCAL = directory / 'cache'
    out, exe, discovery, media = snes.prepare(info, rom, args)
    assert not list(discovery.glob('*.bin')), 'cold preparation used an execution capture'
    state = directory / 'state'
    command = [str(exe), str(args.rom.resolve()), str(args.ipl.resolve()), str(out), str(discovery), str(state), '--headless', '--frames', str(args.frames)]
    for role, (meta, _) in media.items():
        command += ['--media', role, meta['path']]
    if args.input_script:
        command += ['--input-script', str(args.input_script.resolve())]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=180)
    (directory / 'result.log').write_text(result.stdout+result.stderr, encoding='utf-8')
    assert result.returncode == 0, 'Cold preparation failed without any retry: ' + result.stderr
    counter = json.loads(next(line for line in result.stdout.splitlines() if line.startswith('{"contract"')))
    assert not counter['blocked'] and counter['frames'] == args.frames
    assert not list(discovery.glob('*.bin')), 'the native session requested another preparation'
    if owned:
        assert (state / 'save.ram').read_bytes()[16] == 0x5a, 'the constructed RAM routine did not execute'
        battery_persistence(directory, args, command)
    for path, digest in original.items():
        assert sha(path.read_bytes()) == digest, path
    print(json.dumps(dict(validation=str(directory), counters=counter), indent=2))


if __name__ == '__main__':
    main()
