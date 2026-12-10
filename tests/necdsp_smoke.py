"""Owned uPD7725 programs through offline AOT and the shared hardware; not DSP-1 firmware.

Basic: the 65C816 hands 0xABCD to the DSP through its data register; the owned DSP program
adds 0x1234 and returns the sum, which the CPU stores in battery SRAM. A changed firmware
must be refused by the native machine.

Extended (NTSC and PAL): one input word, then ten results returned through eleven DR/RQM
handshakes. The DSP program covers immediate loads, ADD/SUB/SBB/XOR/SHR1/XCHG/INC/DEC,
the zero, carry and cross-accumulator carry flags, a DEC/JNZB loop, data RAM with DPINC,
the K*L multiplier through M, a data ROM read through RP and LCALL/RT.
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


def ld(value, dst):
    return 0xc00000 | value << 6 | dst


def op(alu=0, pselect=0, asl=0, dpinc=False, src=0, dst=0, rt=False):
    return (0x400000 if rt else 0) | pselect << 20 | alu << 16 | asl << 15 | (0x2000 if dpinc else 0) | src << 4 | dst


def jp(branch, target):
    return 0x800000 | branch << 13 | target << 2


A, B, TR, DP, RP, DR, K, L, RAM = 1, 2, 3, 4, 5, 6, 10, 13, 15  # LD/OP destinations
STORE_A, STORE_B = op(src=1, dst=RAM, dpinc=True), op(src=2, dst=RAM, dpinc=True)
ADD, SUB, SBB, XOR, DEC, INC, SHR1, XCHG = 5, 4, 6, 3, 8, 9, 11, 15
JZA, JNZB, JRQM, LJMP, LCALL = 0x08a, 0x08c, 0x0be, 0x100, 0x140


def extended_program():
    words = [op(src=8), jp(JRQM, 1), op(src=9, dst=A),          # request, wait, A = input
             ld(0x0f0f, TR), op(ADD, 1, src=3), STORE_A,         # [0] A + $0F0F
             ld(0xffff, TR), op(XOR, 1, src=3), STORE_A,         # [1] XOR
             op(SHR1), STORE_A, op(XCHG), STORE_A,               # [2] SHR1, [3] XCHG
             ld(3, TR), ld(5, B)]
    loop = len(words)
    words += [op(ADD, 1, src=3), op(DEC, asl=1), jp(JNZB, loop), STORE_A,  # [4] five ADDs
              ld(0x4000, K), ld(0x2000, L), ld(0, B), op(ADD, 2, asl=1), STORE_B,  # [5] B + M
              ld(5, RP), op(src=6, dst=RAM, dpinc=True),          # [6] data ROM[5]
              jp(LCALL, 0x100),                                    # [7] subroutine
              ld(0x10, A), ld(0x10, TR), op(SUB, 1, src=3)]       # A = 0, Z
    skip = len(words) + 2
    words += [jp(JZA, skip), ld(0xbad0, A), op(INC), STORE_A,    # [8] 1 only if the branch was taken
              ld(1, A), ld(2, TR), op(SUB, 1, src=3),             # borrow sets flags.a.c
              ld(0, TR), op(SBB, 1, asl=1, src=3), STORE_B,      # [9] B - 0 - flags.a.c
              ld(0, DP)]
    for _ in range(10):
        words += [op(src=15, dst=DR, dpinc=True), jp(JRQM, len(words) + 1)]
    words.append(jp(LJMP, len(words)))
    program = words + [0] * (0x100 - len(words)) + [ld(0xcafe, A), op(src=1, dst=RAM, dpinc=True, rt=True)]
    return program, {5: 0xbeef}


EXTENDED_RESULTS = [0x2143, 0xdebc, 0xef5e, 0x5eef, 0x5efe, 0x1000, 0xbeef, 0xcafe, 0x0001, 0x0fff]
EXTENDED_CPU = bytes.fromhex(
    '78 ad0070 10fb a934 8d0060 a912 8d0060'.replace(' ', '') +  # DR <- $1234
    ''.join(f'ad007010fb ad00608f{2*n:02x}6020 ad00608f{2*n+1:02x}6020' for n in range(10)).replace(' ', '') +
    'a90f8d002180fe')


def fixtures(directory, name, cpu, dsp, data_rom=None, country=0x01):
    rom = bytearray(65536)
    rom[0x8000:0x8000 + len(cpu)] = cpu
    h = 0xffc0
    rom[h:h + 21] = b'NATIVE UPD7725 TEST'.ljust(21)
    rom[h + 0x15:h + 0x1a] = bytes([0x21, 0x05, 0x06, 0x01, country])  # HiROM, ROM+DSP+RAM+battery, 2 KiB SRAM
    rom[h + 0x1c:h + 0x20] = bytes.fromhex('cbed3412')
    rom[h + 0x3c:h + 0x3e] = bytes.fromhex('0080')
    firmware = bytearray(8192)
    for n, word in enumerate(dsp):
        firmware[n * 3:n * 3 + 3] = word.to_bytes(3, 'little')
    for n, word in (data_rom or {}).items():
        firmware[6144 + n * 2:6144 + n * 2 + 2] = word.to_bytes(2, 'little')
    ipl = bytearray(64)
    ipl[:2] = bytes([0x2f, 0xfe])  # owned SPC700 loop, not Nintendo's IPL
    ipl[62:] = bytes([0xc0, 0xff])
    paths = directory / f'{name}.sfc', directory / f'{name}-upd7725.rom', directory / 'test-ipl.rom'
    for path, data in zip(paths, (rom, firmware, ipl)):
        path.write_bytes(data)
    return paths


def run(directory, rom_path, firmware, ipl, region):
    info, rom = inspect(rom_path)
    assert info['profile'] == 'necdsp' and info['executable_profile'] and info['battery_backed'], info
    assert info['region'] == region, info
    args = type('Args', (), dict(ipl=ipl, compiler=None, dsp_firmware=firmware))()
    snes.LOCAL = directory / 'cache'
    out, exe, discovery, media = snes.prepare(info, rom, args)
    guest = (out / 'dsp-guest.cpp').read_text(encoding='utf-8')
    assert 'dsp-fetch-guard' in guest and 'exec()' not in guest
    state = directory / ('state-' + rom_path.stem)
    command = [str(exe), str(rom_path), str(ipl), str(out), str(discovery), str(state), '--headless', '--frames', '30',
               '--media', 'dsp-firmware', str(firmware)]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=180)
    (directory / f'result-{rom_path.stem}.log').write_text(result.stdout + result.stderr, encoding='utf-8')
    assert result.returncode == 0, result.stderr
    counters = json.loads(next(line for line in result.stdout.splitlines() if line.startswith('{"contract"')))
    assert not counters['blocked'] and counters['dsp_native'] > 0, counters
    assert sha(rom_path.read_bytes()) == info['source_sha256']
    return command, counters, (state / 'save.ram').read_bytes(), guest


def main():
    parent = ROOT / '.local/preparation-validation'
    parent.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix='necdsp-', dir=parent))
    rom_path, firmware, ipl = fixtures(directory, 'upd7725-test', CPU_PROGRAM, DSP_PROGRAM)
    command, counters, save, guest = run(directory, rom_path, firmware, ipl, 'NTSC-U')
    assert 'nativeStep<0x150030>' in guest
    assert save[:2] == bytes([0x01, 0xbe]), save[:2].hex()  # 0xABCD + 0x1234 = 0xBE01
    changed = directory / 'changed-upd7725.rom'
    changed.write_bytes(firmware.read_bytes()[:-1] + b'\x01')
    refused = subprocess.run(command[:-1] + [str(changed)], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert refused.returncode == 1 and 'hash differs' in refused.stderr, refused.stderr
    results = dict(basic=counters)
    program, data_rom = extended_program()
    for country, region in ((0x01, 'NTSC-U'), (0x02, 'PAL')):
        paths = fixtures(directory, f'upd7725-extended-{country}', EXTENDED_CPU, program, data_rom, country)
        _, counters, save, _ = run(directory, *paths, region)
        got = [int.from_bytes(save[n * 2:n * 2 + 2], 'little') for n in range(10)]
        assert got == EXTENDED_RESULTS, [hex(v) for v in got]
        assert save[20:] == b'\xff' * (len(save) - 20)
        results['extended-' + region] = counters
    print(json.dumps(dict(validation=str(directory), counters=results), indent=2))


if __name__ == '__main__':
    main()
