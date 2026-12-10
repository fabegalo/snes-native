"""Original adapter profiles and bounded, read-only secondary media imports."""
from pathlib import Path
import re
from content import sha, boards

ARES_BOARDS = Path(__file__).resolve().parents[1] / 'external/ares/ares/System/Super Famicom/boards.bml'


def identify(info):
    chip = info['coprocessor']
    profile = {'Super Game Boy': 'sgb1', 'Super Game Boy 2': 'sgb2',
               'Satellaview MCC / BS-X': 'bsx', 'Sufami Turbo': 'sufami-turbo'}.get(chip, 'cartridge')
    if chip.startswith('DSP'):
        # uPD7725 boards; which DSP program (DSP-1/1B/2/3/4) runs is the supplied firmware's identity.
        profile = 'necdsp'
        info['executable_profile'] = info['region'] in ('NTSC-J', 'NTSC-U', 'PAL') and necdsp_board(info) is not None
        info['battery_backed'] = info['cartridge_type'] == 0x05
    if chip == 'Super FX':
        # GSU work RAM: the pinned ares importer assumes 32 KiB when no extended header gives it.
        profile = 'superfx'
        ram = max(info['sram_bytes'], info.get('expansion_ram_bytes') or 0x8000)
        info.update(sram_bytes=ram, battery_backed=info['cartridge_type'] & 15 in (2, 5, 6))
        info['executable_profile'] = (info['region'] in ('NTSC-J', 'NTSC-U', 'PAL') and info['mapping'] == 'LoROM'
                                      and info['bytes'] <= 0x200000 and ram <= 0x20000 and not ram & (ram - 1))
    if chip == 'SA-1':
        # BW-RAM from the header; battery as the pinned ares importer decides; MMC reaches 8 MiB.
        profile = 'sa1'
        ram = info['sram_bytes']
        info['battery_backed'] = bool(ram) and info['cartridge_type'] & 15 in (2, 5, 6)
        info['executable_profile'] = (info['region'] in ('NTSC-J', 'NTSC-U', 'PAL') and info['mapping'] == 'LoROM'
                                      and info['bytes'] <= 0x800000 and ram <= 0x40000 and not ram & (ram - 1))
    info['profile'] = profile
    if profile not in ('cartridge', 'necdsp', 'superfx', 'sa1'):
        sizes = {'sgb1': 262144, 'sgb2': 524288, 'bsx': 1048576, 'sufami-turbo': 262144}
        info['executable_profile'] = info['region'] in ('NTSC-J', 'NTSC-U', 'PAL') and info['bytes'] == sizes[profile]
        info['sram_bytes'] = 32768 if profile == 'bsx' else 0
        info['battery_backed'] = profile == 'bsx'
    return info


def necdsp_board(info):
    """The pinned ares board for a uPD7725 cartridge's mapping, size and RAM; None if undocumented."""
    ram, size = bool(info['sram_bytes']), info['bytes']
    if info['mapping'] == 'HiROM':
        return 'SHVC-1K1B-01' if ram else 'SHVC-1K0N-01'
    if info['mapping'] == 'LoROM' and size <= 0x100000:
        return 'SHVC-1B5B-02' if ram else 'SHVC-1B0N-(02,03,10)'
    if info['mapping'] == 'LoROM' and size == 0x200000 and ram:
        return 'SHVC-2B3B-01'
    return None


def ares_board(name):
    """One board block copied from the pinned ares database, renamed for this profile."""
    blocks = ARES_BOARDS.read_text(encoding='utf-8').replace('\r\n', '\n').split('\n\n')
    found = [b for b in blocks if b.startswith('board: ' + name + '\n')]
    if len(found) != 1:
        raise ValueError('pinned ares board definition missing: ' + name)
    return found[0].split('\n', 1)[1].rstrip('\n') + '\n'


def board_text(info):
    profile = info.get('profile', 'cartridge')
    if profile == 'cartridge':
        return boards(info['mapping'], info['sram_bytes'], info['bytes'])
    if profile == 'necdsp':
        return 'board: NECDSP\n' + ares_board(necdsp_board(info))
    if profile == 'superfx':
        return 'board: SUPERFX\n' + ares_board('GSU-RAM')
    if profile == 'sa1':
        return 'board: SA1\n' + ares_board('SA1-RAM' if info['sram_bytes'] else 'SA1')
    if profile in ('sgb1', 'sgb2'):
        return f'''board: {profile.upper()}
  memory type=ROM content=Program
    map address=00-7d,80-ff:8000-ffff mask=0x8000
    map address=40-7d,c0-ff:0000-7fff mask=0x8000
  processor identifier=ICD revision=2
    map address=00-3f,80-bf:6000-67ff,7000-7fff
    memory type=ROM content=Boot architecture=SM83
    slot type=GameBoy
'''
    if profile == 'bsx':
        return '''board: BSX
  memory type=RAM content=Save
    map address=10-17:5000-5fff mask=0xf000
  processor identifier=MCC
    map address=00-0f:5000-5fff
    mcu
      map address=00-3f,80-bf:8000-ffff
      map address=40-7d,c0-ff:0000-ffff
      map address=20-3f,a0-bf:6000-7fff
      memory type=ROM content=Program
      memory type=RAM content=Download
      slot type=BSMemory
'''
    if profile == 'sufami-turbo':
        return '''board: SUFAMI-TURBO
  memory type=ROM content=Program
    map address=00-1f,80-9f:8000-ffff mask=0x8000
  slot type=SufamiTurbo
    rom
      map address=20-3f,a0-bf:8000-ffff mask=0x8000
    ram
      map address=60-6f,e0-ef:0000-ffff
  slot type=SufamiTurbo
    rom
      map address=40-5f,c0-df:0000-ffff mask=0x8000
    ram
      map address=70-7d,f0-ff:0000-ffff
'''
    raise ValueError('unsupported adapter profile')


def read_media(path, minimum, maximum):
    path = Path(path).resolve(strict=True)
    if not path.is_file() or not minimum <= path.stat().st_size <= maximum:
        raise ValueError(f'media must contain {minimum}..{maximum} bytes: {path}')
    data = path.read_bytes()
    return dict(path=str(path), sha256=sha(data), source_sha256=sha(data), bytes=len(data), payload_offset=0), data


def game_boy(path):
    meta, data = read_media(path, 32768, 8 * 1024 * 1024)
    if len(data) % 16384 or (data[0x143] & 0xc0) == 0xc0:
        raise ValueError('SGB requires an original Game Boy-compatible cartridge, not CGB-only software')
    checksum = 0
    for byte in data[0x134:0x14d]:
        checksum = (checksum - byte - 1) & 255
    if checksum != data[0x14d]:
        raise ValueError('invalid Game Boy header checksum')
    kind = data[0x147]
    mapper = {0: 'Linear', 8: 'Linear', 9: 'Linear', 1: 'MBC1', 2: 'MBC1', 3: 'MBC1',
              0x11: 'MBC3', 0x12: 'MBC3', 0x13: 'MBC3',
              0x19: 'MBC5', 0x1a: 'MBC5', 0x1b: 'MBC5'}.get(kind)
    if mapper is None:
        raise ValueError(f'Game Boy mapper 0x{kind:02x} needs its own native mapping and persistence qualification')
    ram_sizes = {0: 0, 1: 2048, 2: 8192, 3: 32768, 4: 131072, 5: 65536}
    if data[0x149] not in ram_sizes:
        raise ValueError('invalid Game Boy RAM size')
    rom_sizes = {**{n: 32768 << n for n in range(9)}, 0x52: 72 * 16384, 0x53: 80 * 16384, 0x54: 96 * 16384}
    if rom_sizes.get(data[0x148]) != len(data):
        raise ValueError('Game Boy ROM length differs from header')
    ram = ram_sizes[data[0x149]] if kind not in (0, 1, 0x11, 0x19) else 0
    if len(data) > {'Linear': 32768, 'MBC1': 2097152, 'MBC3': 2097152, 'MBC5': 8388608}[mapper]:
        raise ValueError('ROM size exceeds the supported Game Boy mapper wiring')
    if ram > {'Linear': 8192, 'MBC1': 32768, 'MBC3': 32768, 'MBC5': 131072}[mapper]:
        raise ValueError('RAM size exceeds the supported Game Boy mapper wiring')
    meta.update(mapper=mapper, ram_bytes=ram, battery=kind in (3, 9, 0x13, 0x1b), sgb_enhanced=data[0x146] == 3)
    return meta, data


def sufami(path):
    meta, data = read_media(path, 131072, 3 * 1024 * 1024 + 512)
    skip = 512 if len(data) % 131072 == 512 else 0
    data = data[skip:]
    if data[0x10:0x1e] == b'SFC-ADX BACKUP':
        base = data[:262144]
        if len(data) <= 1048576 or any(data[n:n + 262144] != base for n in range(0, 1048576, 262144)):
            raise ValueError('invalid combined Sufami Turbo backup layout')
        meta['embedded_base_sha256'] = sha(base)
        data = data[1048576:]
        skip += 1048576
    meta.update(sha256=sha(data), bytes=len(data), payload_offset=skip)
    if not data.startswith(b'BANDAI SFC-ADX') or data[0x36] * 131072 != len(data):
        raise ValueError('invalid Sufami Turbo cartridge signature or ROM size')
    if len(data) & (len(data) - 1):
        raise ValueError('Sufami Turbo cartridge ROM size must be a power of two')
    ram = data[0x37] * 2048
    if ram > 131072 or (ram and ram & (ram - 1)):
        raise ValueError('invalid Sufami Turbo RAM size')
    meta.update(ram_bytes=ram, battery=bool(ram))
    return meta, data


def media_for(info, args):
    profile = info.get('profile', 'cartridge')
    media = {}
    requested = {name: getattr(args, name.replace('-', '_'), None)
                 for name in ('gb-rom', 'gb-boot', 'slot-a', 'slot-b', 'bs-memory', 'bs-flash', 'bs-flash-info', 'dsp-firmware')}
    allowed = {'cartridge': set(), 'sgb1': {'gb-rom', 'gb-boot'}, 'sgb2': {'gb-rom', 'gb-boot'},
               'bsx': {'bs-memory', 'bs-flash', 'bs-flash-info'}, 'sufami-turbo': {'slot-a', 'slot-b'},
               'necdsp': {'dsp-firmware'}, 'superfx': set(), 'sa1': set()}[profile]
    if any(path and name not in allowed for name, path in requested.items()):
        raise ValueError('secondary media does not belong to this adapter profile')
    if profile in ('sgb1', 'sgb2') and not (requested['gb-rom'] and requested['gb-boot']):
        raise ValueError('SGB needs --gb-rom <Game Boy cartridge> and --gb-boot <matching 256-byte SGB boot ROM>')
    if profile == 'necdsp' and not requested['dsp-firmware']:
        raise ValueError('DSP cartridges need --dsp-firmware <your 8 KiB uPD7725 program and data ROM dump>')
    if requested['bs-memory'] and requested['bs-flash']:
        raise ValueError('select one BS Memory cartridge: --bs-memory (mask ROM) or --bs-flash (flash pack)')
    if bool(requested['bs-flash']) != bool(requested['bs-flash-info']):
        raise ValueError('a BS flash pack needs --bs-flash-info with its original chip identity and state; no serial is invented')
    for role, path in requested.items():
        if path is None:
            continue
        if role == 'gb-rom':
            meta, data = game_boy(path)
        elif role == 'gb-boot':
            meta, data = read_media(path, 256, 256)
        elif role == 'dsp-firmware':
            meta, data = read_media(path, 8192, 8192)
        elif role in ('slot-a', 'slot-b'):
            meta, data = sufami(path)
            if meta.get('embedded_base_sha256', info['sha256']) != info['sha256']:
                raise ValueError('combined Sufami backup contains a different adapter revision')
        elif role == 'bs-flash-info':
            meta, data = read_media(path, 1, 65536)
            text = data.decode('utf-8')
            roots = [line for line in text.splitlines() if line and not line[0].isspace()]
            if roots != ['flash']:
                raise ValueError('BS flash metadata requires a single flash root')
            values = {}
            for field in ('vendor', 'device', 'serial'):
                matches = re.findall(r'^  ' + field + r':\s*(0x[0-9a-fA-F]+|[0-9]+)[ \t\r]*$', text, re.M)
                if len(matches) != 1:
                    raise ValueError('BS flash metadata requires one ' + field)
                values[field] = int(matches[0], 16 if matches[0].startswith('0x') else 10)
            if values['vendor'] != 0xb0 or values['device'] != 0x66a8 or not 0 < values['serial'] < 2**48:
                raise ValueError('only the documented Sharp 1 MiB BS flash chip with explicit 48-bit serial is exposed')
        else:
            size = 524288 if role == 'bs-memory' else 1048576
            meta, data = read_media(path, size, size)
            meta.update(ram_bytes=len(data) if role == 'bs-flash' else 0, battery=role == 'bs-flash')
        media[role] = (meta, data)
    a, b = media.get('slot-a', ({},))[0], media.get('slot-b', ({},))[0]
    if a.get('battery') and a.get('sha256') == b.get('sha256'):
        raise ValueError('the same battery-backed cartridge image in both Sufami Turbo slots would share one save file')
    return media
