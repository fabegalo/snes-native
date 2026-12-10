"""Owned SA-1 cartridge through offline AOT and the shared hardware; no commercial software.

The S-CPU enables its I-RAM and BW-RAM writes, copies an SA-1 routine into I-RAM with MVN
(prepared statically), sets the SA-1 reset vector and releases it. The SA-1 runs its own
program from ROM through the MMC, multiplies and divides with its arithmetic unit, stores
the results in BW-RAM through the linear view, calls the I-RAM routine with its stack in
I-RAM and posts a message. The S-CPU waits for that message, then reads BW-RAM and I-RAM
through its own maps. The battery-backed BW-RAM is the observable result. NTSC and PAL
are prepared and run separately.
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

IRAM = bytes.fromhex('a95a 8f040040 60'.replace(' ', ''))  # LDA #$5A; STA $40:0004; RTS
CPU = bytes.fromhex((
    '78 18fb'
    'a9ff 8d2922'     # SIWP: S-CPU I-RAM writes
    'a980 8d2622'     # SBWE: S-CPU BW-RAM writes
    'c230 a20081 a00030 a9' + f'{len(IRAM) - 1:02x}' + '00 540000 e230'  # MVN $00:8100 -> I-RAM $3000
    'a900 8d0322 a990 8d0422'  # CRV = $9000
    'a900 8d0022'     # CCNT: release the SA-1 reset
    'ad0023 290f c905 d0f7'  # wait for SA-1 message 5 in SFR
    'ad0060 8d1060'   # BW-RAM $0000 -> $0010 through the S-CPU $6000 view
    'ad0030 8d1160'   # I-RAM $0000 -> BW-RAM $0011
    'a90f 8d0021 80fe').replace(' ', ''))
SA1 = bytes.fromhex((
    '78 18fb'
    'a9ff 8d2a22'     # CIWP: SA-1 I-RAM writes (its stack lives there)
    'a980 8d2722'     # CWEN: SA-1 BW-RAM writes
    'a900 8d5022 c220 a93412 8d5122 a97856 8d5322'  # signed $1234 * $5678
    'ea ea ea ea ea'
    'ad0623 8f000040 ad0823 8f020040'  # MR -> BW-RAM $0000..$0003
    'e220 a901 8d5022 c220 a9e803 8d5122 a90700 8d5322'  # unsigned 1000 / 7
    'ea ea ea ea ea'
    'ad0623 8f060040 ad0823 8f080040'  # quotient, remainder -> $0006..$0009
    'e220 200030'     # JSR $3000 (I-RAM)
    'a905 8d0922'     # SCNT: message 5 to the S-CPU
    '80fe').replace(' ', ''))


def fixture(directory, country):
    rom = bytearray(65536)
    rom[:len(CPU)] = CPU
    rom[0x100:0x100 + len(IRAM)] = IRAM
    rom[0x1000:0x1000 + len(SA1)] = SA1
    h = 0x7fc0
    rom[h:h + 21] = b'NATIVE SA-1 TEST'.ljust(21)
    rom[h + 0x15:h + 0x1a] = bytes([0x23, 0x35, 0x06, 0x03, country])  # SA-1, ROM+RAM+battery, 8 KiB BW-RAM
    rom[h + 0x1c:h + 0x20] = bytes.fromhex('cbed3412')
    rom[h + 0x3c:h + 0x3e] = bytes.fromhex('0080')
    path = directory / f'sa1-test-{country}.sfc'
    path.write_bytes(rom)
    return path


def expected():
    ram = bytearray([0xff]) * 8192
    product = (0x1234 * 0x5678).to_bytes(4, 'little')
    ram[0:5] = product + b'\x5a'
    ram[6:10] = (1000 // 7).to_bytes(2, 'little') + (1000 % 7).to_bytes(2, 'little')
    ram[0x10:0x12] = bytes([product[0], IRAM[0]])
    return bytes(ram)


def main():
    parent = ROOT / '.local/preparation-validation'
    parent.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix='sa1-', dir=parent))
    ipl = directory / 'test-ipl.rom'
    ipl.write_bytes(bytes([0x2f, 0xfe]) + bytes(60) + bytes([0xc0, 0xff]))  # owned SPC700 loop
    results = {}
    for country, region in ((0x01, 'NTSC-U'), (0x02, 'PAL')):
        rom_path = fixture(directory, country)
        info, rom = inspect(rom_path)
        assert info['profile'] == 'sa1' and info['executable_profile'] and info['region'] == region, info
        assert info['sram_bytes'] == 8192 and info['battery_backed'], info
        args = type('Args', (), dict(ipl=ipl, compiler=None))()
        snes.LOCAL = directory / 'cache'
        out, exe, discovery, media = snes.prepare(info, rom, args)
        report = json.loads((out / 'preparation.json').read_text(encoding='utf-8'))
        assert report['constant_write_variants'] >= len(IRAM), report
        state = directory / ('state-' + region)
        command = [str(exe), str(rom_path), str(ipl), str(out), str(discovery), str(state), '--headless', '--frames', '30']
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=180)
        (directory / f'result-{region}.log').write_text(result.stdout + result.stderr, encoding='utf-8')
        assert result.returncode == 0, result.stderr
        counters = json.loads(next(line for line in result.stdout.splitlines() if line.startswith('{"contract"')))
        assert not counters['blocked'] and counters['sa1_native'] > 0 and counters['profile'] == 'sa1', counters
        save = (state / 'save.ram').read_bytes()
        want = expected()
        diff = [n for n in range(len(want)) if save[n] != want[n]]
        assert not diff, [(hex(n), save[n], want[n]) for n in diff[:16]]
        assert sha(rom_path.read_bytes()) == info['source_sha256']
        results[region] = counters
    print(json.dumps(dict(validation=str(directory), counters=results), indent=2))


if __name__ == '__main__':
    main()
