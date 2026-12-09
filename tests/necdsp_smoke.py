"""Owned uPD7725 program through offline AOT and the shared hardware; not DSP-1 firmware.

The 65C816 hands 0xABCD to the DSP through its data register; the owned DSP program
adds 0x1234 and returns the sum, which the CPU stores in battery SRAM. One cold
preparation and one run; a changed firmware must be refused by the native machine.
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

# uPD7725 words: OP DR->none (RQM=1); JRQM $1; OP DR->A; LD #$1234->TR; ADD A,TR; OP A->DR (RQM=1); JRQM $6; LJMP $0
DSP_PROGRAM = [0x000080, 0x97c004, 0x000091, 0xc48d03, 0x150030, 0x000016, 0x97c018, 0xa00000]
CPU_PROGRAM = bytes.fromhex(
    '78'                    # SEI
    'ad0070 10fb'           # wait until SR.RQM (bit 7 of $7000)
    'a9cd 8d0060 a9ab 8d0060'  # DR <- $ABCD, low byte first
    'ad0070 10fb'           # wait for the result
    'ad0060 8f006020 ad0060 8f016020'  # SRAM $20:6000.. <- DR low, high
    'a90f 8d0021 80fe'.replace(' ', ''))


def fixtures(directory):
    rom = bytearray(65536)
    rom[0x8000:0x8000 + len(CPU_PROGRAM)] = CPU_PROGRAM
    h = 0xffc0
    rom[h:h + 21] = b'NATIVE UPD7725 TEST'.ljust(21)
    rom[h + 0x15:h + 0x1a] = bytes([0x21, 0x05, 0x06, 0x01, 0x01])  # HiROM, ROM+DSP+RAM+battery, 2 KiB SRAM, NTSC-U
    rom[h + 0x1c:h + 0x20] = bytes.fromhex('cbed3412')
    rom[h + 0x3c:h + 0x3e] = bytes.fromhex('0080')
    firmware = bytearray(8192)
    for n, word in enumerate(DSP_PROGRAM):
        firmware[n * 3:n * 3 + 3] = word.to_bytes(3, 'little')
    ipl = bytearray(64)
    ipl[:2] = bytes([0x2f, 0xfe])  # owned SPC700 loop, not Nintendo's IPL
    ipl[62:] = bytes([0xc0, 0xff])
    paths = directory / 'upd7725-test.sfc', directory / 'owned-upd7725.rom', directory / 'test-ipl.rom'
    for path, data in zip(paths, (rom, firmware, ipl)):
        path.write_bytes(data)
    return paths


def main():
    parent = ROOT / '.local/preparation-validation'
    parent.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix='necdsp-', dir=parent))
    rom_path, firmware, ipl = fixtures(directory)
    info, rom = inspect(rom_path)
    assert info['profile'] == 'necdsp' and info['executable_profile'] and info['battery_backed'], info
    args = type('Args', (), dict(ipl=ipl, compiler=None, dsp_firmware=firmware))()
    snes.LOCAL = directory / 'cache'
    out, exe, discovery, media = snes.prepare(info, rom, args)
    guest = (out / 'dsp-guest.cpp').read_text(encoding='utf-8')
    assert 'nativeStep<0x150030>' in guest and 'dsp-fetch-guard' in guest and 'exec()' not in guest
    state = directory / 'state'
    command = [str(exe), str(rom_path), str(ipl), str(out), str(discovery), str(state), '--headless', '--frames', '30',
               '--media', 'dsp-firmware', str(firmware)]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=180)
    (directory / 'result.log').write_text(result.stdout + result.stderr, encoding='utf-8')
    assert result.returncode == 0, result.stderr
    counters = json.loads(next(line for line in result.stdout.splitlines() if line.startswith('{"contract"')))
    assert not counters['blocked'] and counters['dsp_native'] > 0, counters
    save = (state / 'save.ram').read_bytes()
    assert save[:2] == bytes([0x01, 0xbe]), save[:2].hex()  # 0xABCD + 0x1234 = 0xBE01
    changed = directory / 'changed-upd7725.rom'
    changed.write_bytes(firmware.read_bytes()[:-1] + b'\x01')
    refused = subprocess.run(command[:-1] + [str(changed)], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert refused.returncode == 1 and 'hash differs' in refused.stderr, refused.stderr
    assert sha(rom_path.read_bytes()) == info['source_sha256']
    print(json.dumps(dict(validation=str(directory), counters=counters), indent=2))


if __name__ == '__main__':
    main()
