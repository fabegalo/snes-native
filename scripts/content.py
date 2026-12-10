"""Read-only raw cartridge identification; metadata is not compatibility evidence."""
import hashlib
from pathlib import Path


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inspect(path):
    path = Path(path).resolve(strict=True)
    if not path.is_file() or not 32768 <= path.stat().st_size <= 8 * 1024 * 1024 + 512:
        raise ValueError('expected a raw 32 KiB..8 MiB SNES cartridge')
    original = path.read_bytes()
    skip = 512 if len(original) % 32768 == 512 else 0
    rom = original[skip:]
    if len(rom) % 1024:
        raise ValueError('ROM length must be a multiple of 1 KiB after a possible copier header')
    candidates = []
    for offset, mapping, modes in [(0x7fc0, 'LoROM', (0x20, 0x30, 0x23, 0x33)),
                                    (0xffc0, 'HiROM', (0x21, 0x31)),
                                    (0x40ffc0, 'ExHiROM', (0x25, 0x35))]:
        if offset + 64 > len(rom):
            continue
        h = rom[offset:offset + 64]
        reset = int.from_bytes(h[0x3c:0x3e], 'little')
        checksum = int.from_bytes(h[0x1e:0x20], 'little')
        complement = int.from_bytes(h[0x1c:0x1e], 'little')
        if h[0x15] not in modes or reset < 0x8000:
            continue
        score = 8 + (8 if checksum ^ complement == 0xffff and checksum else 0)
        score += int(all(32 <= c < 127 for c in h[:21]))
        candidates.append((score, offset, mapping, h, reset))
    if not candidates:
        raise ValueError('no valid, documented cartridge header and RESET vector found')
    candidates.sort(key=lambda v: v[0], reverse=True)
    if len(candidates) > 1 and candidates[0][0] == candidates[1][0]:
        raise ValueError('ambiguous cartridge headers; supply a verified raw dump')
    _, offset, mapping, h, reset = candidates[0]
    checksum = int.from_bytes(h[0x1e:0x20], 'little')
    kind, mode = h[0x16], h[0x15]
    chip = 'none' if kind in (0, 1, 2) else {
        0x03: 'DSP (revision requires verification)', 0x04: 'DSP (revision requires verification)',
        0x05: 'DSP (revision requires verification)', 0x13: 'Super FX', 0x14: 'Super FX',
        0x15: 'Super FX', 0x1a: 'Super FX', 0x25: 'OBC1', 0x32: 'SA-1', 0x34: 'SA-1',
        0x35: 'SA-1', 0x43: 'S-DD1', 0x45: 'S-DD1', 0x55: 'S-RTC', 0xe3: 'Super Game Boy',
        0xf3: 'CX4', 0xf5: 'SPC7110 / ST01x (board verification required)',
        0xf6: 'ST01x (board verification required)', 0xf9: 'SPC7110 + RTC',
    }.get(kind, f'unknown cartridge hardware 0x{kind:02x}')
    if mode in (0x23, 0x33):
        chip = 'SA-1'
    serial = rom[offset - 14:offset - 10].decode('ascii', errors='replace') if h[0x1a] == 0x33 else ''
    if rom.startswith(b'BANDAI SFC-ADX'):
        chip = 'Sufami Turbo'
    if serial == '042J':
        chip = 'Super Game Boy 2'
    if serial == 'ZBSJ':
        chip = 'Satellaview MCC / BS-X'
    region = {0: 'NTSC-J', 1: 'NTSC-U', 11: 'NTSC-ROC', 13: 'NTSC-KR', 15: 'NTSC-U', 16: 'NTSC-BR'}.get(h[0x19])
    if h[0x19] in (*range(2, 11), 12, 17):
        region = 'PAL'
    ram_shift = h[0x18]
    if ram_shift > 9:
        raise ValueError('invalid or unsupported SRAM size exponent')
    ram = (1024 << ram_shift) if ram_shift and kind not in (0, 3, 0x13) else 0
    # Extended header (developer $33): expansion RAM size, as the pinned ares importer reads it.
    expansion = 1024 << (rom[offset - 3] & 7) if h[0x1a] == 0x33 and rom[offset - 3] & 7 else 0
    info = dict(path=str(path), source_sha256=sha(original), sha256=sha(rom),
                copier_header_bytes=skip, bytes=len(rom), header_offset=offset,
                title=h[:21].decode('ascii', errors='replace').rstrip(' \0'),
                revision=h[0x1b], region=region or 'unknown', country_code=h[0x19],
                mapping=mapping, map_mode=mode, cartridge_type=kind, coprocessor=chip,
                sram_bytes=ram, expansion_ram_bytes=expansion, battery_backed=(kind == 2 if kind in (0, 1, 2) else None), reset_vector=reset, header_checksum=checksum,
                executable_profile=chip == 'none' and region in ('NTSC-J', 'NTSC-U', 'PAL'),
                compatibility='identified; execution unqualified')
    from family import identify
    return identify(info), rom


def boards(mapping, ram, rom_size):
    """Standard cartridge wiring, consumed by the same hardware bus as CPU/DMA."""
    name = mapping.upper()
    maps = {
        'LoROM': ['00-7d,80-ff:8000-ffff mask=0x8000'],
        'HiROM': ['00-3f,80-bf:8000-ffff', '40-7d,c0-ff:0000-ffff'],
        'ExHiROM': ['00-3f:8000-ffff base=0x400000', '40-7d:0000-ffff base=0x400000',
                    '80-bf:8000-ffff mask=0xc00000', 'c0-ff:0000-ffff mask=0xc00000'],
    }[mapping]
    small_lorom_ram = mapping == 'LoROM' and ram and rom_size <= 0x200000
    if small_lorom_ram:
        maps = ['00-3f,80-bf:8000-ffff mask=0x8000']
    text = f'board: {name}\n  memory type=ROM content=Program\n'
    text += ''.join('    map address=' + m + '\n' for m in maps)
    if ram:
        text += '  memory type=RAM content=Save\n'
        if mapping == 'LoROM':
            address = '0000-ffff' if small_lorom_ram else '0000-7fff'
            text += f'    map address=70-7d,f0-ff:{address} mask=0x8000\n'
        else:
            text += '    map address=20-3f,a0-bf:6000-7fff mask=0xe000\n'
    return text
