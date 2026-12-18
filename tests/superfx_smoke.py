"""Owned Super FX cartridge through offline AOT and the shared hardware; no commercial software.

The 65C816 copies its GSU wait loop to WRAM (prepared statically from the MVN), configures the
GSU and starts an owned GSU program in ROM. That program runs from ROM and from cache lines
filled from ROM: CACHE, IBT/IWT, WITH/MULT, a LOOP with its delay slot, STW to GSU RAM, a delayed
ROM-buffer GETB, COLOR/PLOT through both pixel caches with a read-merge flush, RPIX and STOP
with its CPU IRQ flag. The CPU then reads GSU RAM and registers. The battery-backed GSU RAM is
the observable result. NTSC and PAL hardware are prepared and run separately.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import snes
from content import inspect, sha

WAIT = bytes.fromhex(
    'a900 8f1e3000'   # R15 low = $00
    'a981 8f1f3000'   # R15 high = $81: GO, GSU starts at $00:8100
    'af303000 2920 d0f8'  # wait while SFR.G
    'a900 8f3a3000'   # SCMR: return ROM/RAM to the CPU
    '6b'.replace(' ', ''))
CPU = bytes.fromhex((
    '78 18fb c230'
    'a28080 a00002 a9' + f'{len(WAIT) - 1:02x}' + '00 547e00'  # MVN $00:8080 -> $7E:0200
    'e230 4bab'
    'a900 8d3430'     # PBR = 0
    'a904 8d3830'     # SCBR = 4: screen at GSU RAM $1000
    'a900 8d3730'     # CFGR: STOP raises the CPU IRQ flag
    'a900 8d3930'     # CLSR = 0
    'a918 8d3a30'     # SCMR: RON | RAN, 2 bpp, 128 lines
    '2200027e'        # JSL $7E:0200
    'af020070 8f100070'  # GSU RAM $0002 -> $0010
    'ad0830 8f110070'    # R4 low through the GSU registers -> $0011
    'ad3130 8f120070'    # SFR high (IRQ flag, acknowledged) -> $0012
    'c230 a28081 a00031 a90f00 540000 e230'  # MVN 16 bytes of GSU code into the cache window
    'a908 8d3a30'     # SCMR: RAN only; the CPU keeps the ROM
    'a900 8d1e30 a982 8d1f30'  # R15 = $8200: cache offset $100, since STOP left CBR = $8100; GO
    'ad3030 2920 d0f9'   # wait in ROM while SFR.G
    'a90f 8d0021 80fe').replace(' ', ''))
GSU = bytes.fromhex((
    '02'              # CACHE: CBR = $8100, later bytes come from cache lines
    'a005 a107 2081'  # R0 = 5 * 7
    'f30000 33'       # STW (R3=0)
    'a400 ac0a fd1281 245c 3c 01'  # R4 = 10+9+..+1, LOOP with delay-slot NOP
    'f30200 b4 33'    # STW R4 -> (2)
    'fe0082 15 ef'    # R14 = $8200; R5 = GETB
    'f30400 b5 33'    # STW R5 -> (4)
    'a002 4e a100 a200' + '4c' * 8 +  # color 2, plot (0..7, 0): a full pixel-cache line
    'a109 a001 4e 4c'  # color 1, plot (9, 0): a partial line, flushed with read-merge
    'a102 3d4c'       # R0 = RPIX (2, 0)
    'f30600 33'       # STW R0 -> (6)
    '0001').replace(' ', ''))
CACHED = bytes.fromhex('f30800 a077 33 0001' + '01' * 8)  # CPU-written cache line: STW #$77 -> (8)


def fixture(directory, country):
    rom = bytearray(65536)
    rom[:len(CPU)] = CPU
    rom[0x80:0x80 + len(WAIT)] = WAIT
    rom[0x100:0x100 + len(GSU)] = GSU
    rom[0x180:0x190] = CACHED
    rom[0x200] = 0xa5
    h = 0x7fc0
    rom[h - 3] = 0x05  # extended header: 32 KiB expansion (GSU) RAM
    rom[h:h + 21] = b'NATIVE SUPER FX TEST'.ljust(21)
    rom[h + 0x15:h + 0x1b] = bytes([0x20, 0x15, 0x06, 0x00, country, 0x33])  # LoROM, ROM+GSU+RAM+battery
    rom[h + 0x1c:h + 0x20] = bytes.fromhex('cbed3412')
    rom[h + 0x3c:h + 0x3e] = bytes.fromhex('0080')
    path = directory / f'superfx-test-{country}.sfc'
    path.write_bytes(rom)
    return path


def expected():
    ram = bytearray([0xff]) * 32768
    ram[0:10] = bytes([0x23, 0, 0x37, 0, 0xa5, 0, 0x02, 0, 0x77, 0])
    ram[0x10:0x13] = bytes([0x37, 0x37, 0x80])
    ram[0x1000:0x1002] = bytes([0x00, 0xff])  # 2 bpp planes of color 2 across x = 0..7
    ram[0x1100:0x1102] = bytes([0xff, 0xbf])  # color 1 at x = 9 merged into erased RAM
    return bytes(ram)


def main():
    parent = ROOT / '.local/preparation-validation'
    parent.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix='superfx-', dir=parent))
    ipl = directory / 'test-ipl.rom'
    ipl.write_bytes(bytes([0x2f, 0xfe]) + bytes(60) + bytes([0xc0, 0xff]))  # owned SPC700 loop
    results = {}
    for country, region in ((0x01, 'NTSC-U'), (0x02, 'PAL')):
        rom_path = fixture(directory, country)
        info, rom = inspect(rom_path)
        assert info['profile'] == 'superfx' and info['executable_profile'] and info['region'] == region, info
        assert info['sram_bytes'] == 32768 and info['battery_backed'], info
        args = type('Args', (), dict(ipl=ipl, compiler=None))()
        snes.LOCAL = directory / 'cache'
        out, exe, discovery, media = snes.prepare(info, rom, args)
        guest = (out / 'gsu-guest.cpp').read_text(encoding='utf-8')
        assert '&GSU::native_4c' in guest and 'switch' not in guest and 'instruction(' not in guest
        report = json.loads((out / 'preparation.json').read_text(encoding='utf-8'))
        assert report['constant_write_variants'] >= len(WAIT) + len(CACHED), report
        assert f'{(16 << 32) | 0xf3}ull' in guest  # cache index 0 holds IWT, prepared statically
        state = directory / ('state-' + region)
        command = [str(exe), str(rom_path), str(ipl), str(out), str(discovery), str(state), '--headless', '--frames', '30', '--timing']
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=180)
        (directory / f'result-{region}.log').write_text(result.stdout + result.stderr, encoding='utf-8')
        assert result.returncode == 0, result.stderr
        counters = json.loads(next(line for line in result.stdout.splitlines() if line.startswith('{"contract"')))
        assert not counters['blocked'] and counters['gsu_native'] > 0 and counters['profile'] == 'superfx', counters
        assert counters['frame_intervals'] == 29 and 'waveout_queue_drains' not in counters
        assert 0 <= counters['frame_p50_us'] <= counters['frame_p95_us'] <= counters['frame_max_us']
        save = (state / 'save.ram').read_bytes()
        want = expected()
        diff = [n for n in range(len(want)) if save[n] != want[n]]
        assert not diff, [(hex(n), save[n], want[n]) for n in diff[:16]]
        assert sha(rom_path.read_bytes()) == info['source_sha256']
        results[region] = counters
    print(json.dumps(dict(validation=str(directory), counters=results), indent=2))


if __name__ == '__main__':
    main()
