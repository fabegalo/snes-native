"""Execute owned SNES/GB cartridge fixtures through real offline AOT and hardware.

These fixtures test device wiring, not original adapter firmware compatibility.
Run from the same C++ developer shell as scripts/snes.py.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from content import inspect, sha
from family import game_boy, sufami


def snes_rom(profile, program):
    size = 1048576 if profile == 'bsx' else 524288 if profile == 'sgb2' else 262144
    data = bytearray(size)
    data[0x20:0x20 + len(program)] = program
    h = 0x7fc0
    data[h:h + 21] = ('NATIVE ' + profile.upper()).encode().ljust(21)
    data[h + 0x15] = 0x20
    data[h + 0x16] = 0xe5 if profile == 'bsx' else 0xe3 if profile.startswith('sgb') else 0
    data[h + 0x19] = 0
    data[h + 0x1c:h + 0x20] = bytes([0xcb, 0xed, 0x34, 0x12])
    data[h + 0x3c:h + 0x3e] = bytes([0x20, 0x80])
    if profile == 'sufami-turbo':
        data[:14] = b'BANDAI SFC-ADX'
        data[0x10:0x1e] = b'SFC-ADX BACKUP'
    else:
        data[0x7fda] = 0x33
        data[0x7fb2:0x7fb6] = b'ZBSJ' if profile == 'bsx' else b'042J' if profile == 'sgb2' else b'TSTJ'
    return data


def store(address, value):
    return bytes([0xa9, value, 0x8f, address & 255, address >> 8 & 255, address >> 16])


def jsl(address):
    return bytes([0x22, address & 255, address >> 8 & 255, address >> 16])


def fixtures(case, directory):
    directory.mkdir(parents=True, exist_ok=True)
    ipl = bytearray(64)
    ipl[:2] = bytes([0x2f, 0xfe])  # owned SPC700 test loop, not Nintendo's IPL
    ipl[62:] = bytes([0xc0, 0xff])
    (directory / 'test-ipl.rom').write_bytes(ipl)
    program = bytearray([0x78])
    program += store(0x2100, 0x80)
    media = {}
    expected = {}
    if case == 'sufami-turbo':
        for role, address, index, value in [('slot-a', 0x600010, 16, 0x52), ('slot-b', 0x700011, 17, 0xa7)]:
            cart = bytearray(131072)
            cart[:14] = b'BANDAI SFC-ADX'
            cart[0x36:0x38] = bytes([1, 1])
            routine = store(address, value) + bytes([0x6b])
            cart[0x40:0x40 + len(routine)] = routine
            file = directory / (role + '.st')
            file.write_bytes(cart)
            media[role] = file
            expected[role] = (sha(cart), index, value)
        program += jsl(0x208040) + jsl(0x408040)
    elif case.startswith('sgb'):
        gb = bytearray(65536)
        # A real GB square-wave voice, LCD/PPU transfer, MBC1 bank switch and CB operation.
        setup = bytes.fromhex('3e 80 e0 26 3e 77 e0 24 3e 11 e0 25 3e 80 e0 11 3e f0 e0 12 3e 00 e0 13 3e 87 e0 14 3e e4 e0 47 3e 91 e0 40')
        loop = 0x100 + len(setup) + 10
        code = setup + bytes.fromhex('3e 0a ea 00 00 3e 02 ea 00 20 cd 00 40') + bytes([0xc3, loop & 255, loop >> 8])
        assert len(code) == 52
        gb[0x100:0x134] = code
        routine = bytearray.fromhex('06 80 cb 00 78 ea 00 a0 3e 42 ea 01 a0')
        for address, byte in enumerate(bytes.fromhex('3e 55 ea 03 a0 c9'), 0x80):
            routine += bytes([0x3e, byte, 0xe0, address])
        routine += bytes.fromhex('cd 80 ff 3e 30 e0 00 3e 10 e0 00 f0 00 ea 02 a0 c9')
        gb[0x8000:0x8000 + len(routine)] = routine
        gb[0x134:0x143] = ('NATIVE ' + case.upper()).encode().ljust(15, b'\0')
        gb[0x146:0x14a] = bytes([3, 3, 1, 2])  # SGB, MBC1+battery, 64 KiB ROM, 8 KiB RAM
        gb[0x14d] = (-sum(gb[0x134:0x14d])-25)&255
        media['gb-rom'] = directory / 'game.gb'
        media['gb-rom'].write_bytes(gb)
        boot = bytearray(256)
        boot[0xfc:] = bytes.fromhex('3e 01 e0 50')
        media['gb-boot'] = directory / 'test-sm83.rom'
        media['gb-boot'].write_bytes(boot)
        expected['gb-rom'] = (sha(gb), 0, 1)
        program += store(0x6003, 0x81) + store(0x6001, 0)
        # Initial ICD pixels are $FF; wait for a real black GB tile from the PPU.
        program += bytes.fromhex('af 00 78 00 c9 00 d0 f8')
        program += store(0x6004, 0xef)
    elif case == 'bsx':
        routine = store(0x105010, 0x35) + bytes([0x6b])
        for n, byte in enumerate(routine):
            program += store(0x700100 + n, byte)
        program += jsl(0x700100)
        address = 0x808020 + len(program) + 4
        program += bytes([0x5c, address & 255, address >> 8 & 255, address >> 16])
        program += store(0x075000, 0) + store(0x0e5000, 0x80)
        pack = bytearray(524288)
        routine = store(0x105011, 0x63) + bytes([0x6b])
        pack[0xa040:0xa040 + len(routine)] = routine
        media['bs-memory'] = directory / 'test-pack.bs'
        media['bs-memory'].write_bytes(pack)
        program += jsl(0x00a040)
    program += store(0x2121, 0) + store(0x2122, 0xe0) + store(0x2122, 3) + store(0x2100, 15)
    program += bytes([0x80, 0xfe])
    primary = directory / 'adapter-test.sfc'
    primary.write_bytes(snes_rom(case, program))
    return primary, directory / 'test-ipl.rom', media, expected


def execute(case, data):
    directory = data / case
    primary, ipl, media, expected = fixtures(case, directory)
    info, _ = inspect(primary)
    assert info['profile'] == case
    original = {path: sha(path.read_bytes()) for path in [primary, ipl, *media.values()]}
    command = [sys.executable, str(Path(__file__).resolve()), 'play', str(primary), '--ipl', str(ipl), '--headless', '--frames', '90']
    for role, path in media.items():
        command += ['--' + role, str(path)]
    for attempt in range(8):
        discovery = long_path(data / 'discovery' / info['sha256'])
        before = {p.name for p in discovery.rglob('*.bin')} if discovery.exists() else set()
        result = subprocess.run(command, cwd=ROOT, env=dict(os.environ, SNN_DATA_DIR=str(data)),
                                capture_output=True, text=True, timeout=300)
        output = result.stdout + result.stderr
        (directory / 'last-run.log').write_text(output, encoding='utf-8')
        if result.returncode == 0:
            break
        if case == 'bsx' or result.returncode != 3 or 'AOT_MISS' not in output:
            raise AssertionError(output[-12000:])
        after = {p.name for p in discovery.rglob('*.bin')} if discovery.exists() else set()
        if after == before:
            raise AssertionError('offline preparation made no progress: ' + output[-3000:])
    else:
        raise AssertionError('fixture native discovery did not converge')
    counters = json.loads(next(line for line in result.stdout.splitlines() if line.startswith('{"contract"')))
    assert counters['frames'] == 90 and not counters['blocked'] and counters['cpu_native'] > 0
    if case.startswith('sgb'):
        assert counters['gb_native'] > 0 and counters['nonzero_audio'] > 0
    for role, (digest, index, value) in expected.items():
        save = data / 'state/media' / digest / 'save.ram'
        assert save.read_bytes()[index] == value, (case, role, save)
        if role == 'gb-rom':
            assert save.read_bytes()[1] == 0x42 and save.read_bytes()[2] & 1 == 0 and save.read_bytes()[3] == 0x55
    if case == 'bsx':
        save = data / 'state/bsx' / info['sha256'] / 'save.ram'
        assert save.read_bytes()[16:18] == bytes([0x35, 0x63])
    for path, digest in original.items():
        assert sha(path.read_bytes()) == digest
    print(case, json.dumps(counters))


def long_path(path):
    return Path('\\\\?\\' + str(path)) if os.name == 'nt' else path


if __name__ == '__main__':
    if sys.argv[1:2] == ['play']:
        # Keep the same incremental hardware build as the other smoke tests.
        # SNN_DATA_DIR isolates state, discovery, catalog and prepared machines.
        import snes
        snes.BUILD = ROOT / 'build'
        sys.exit(snes.main())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=['all', 'sufami-turbo', 'sgb1', 'sgb2', 'bsx'])
    args = parser.parse_args()
    parent = ROOT / '.local/family-validation'
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='snn-family-', dir=long_path(parent)) as tmp:
        data = parent / Path(tmp).name
        for case in ('sufami-turbo', 'sgb1', 'sgb2', 'bsx') if args.case == 'all' else (args.case,):
            previous = {p: sha(p.read_bytes()) for p in (data / 'state').rglob('save.ram')}
            execute(case, data)
            for path, digest in previous.items():
                assert sha(path.read_bytes()) == digest, path
