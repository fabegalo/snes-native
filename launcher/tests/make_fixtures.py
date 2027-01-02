"""Synthetic launcher test content: header-only cartridges and a 64-byte IPL
stand-in. None of it is console software; it only exercises identification."""
import json
import locale
import shutil
import sys
from pathlib import Path


def cartridge(title, kind, size=32768, region=0x01, prefix=b'', serial=b''):
    rom = bytearray(size)
    rom[:len(prefix)] = prefix
    if serial:  # extended header: maker 0x33 and a four-character game code
        rom[0x7fb2:0x7fb6] = serial
    header = 0x7fc0
    rom[header:header + 21] = title.ljust(21).encode('ascii')
    rom[header + 0x15] = 0x20        # LoROM
    rom[header + 0x16] = kind        # 0x00 ROM only, 0xf3 CX4 (no native profile)
    rom[header + 0x17] = 0x08        # 256 KiB declared (header metadata only)
    rom[header + 0x19] = region      # 0x01 NTSC-U, 0x00 NTSC-J
    if serial:
        rom[header + 0x1a] = 0x33
    rom[header + 0x3c:header + 0x3e] = (0x8000).to_bytes(2, 'little')
    checksum = sum(rom) & 0xffff
    rom[header + 0x1c:header + 0x1e] = (checksum ^ 0xffff).to_bytes(2, 'little')
    rom[header + 0x1e:header + 0x20] = checksum.to_bytes(2, 'little')
    return bytes(rom)


# A saved language other than the system's shows whether the window applies it at start.
def settings(root):
    language = 'en' if (locale.getlocale()[0] or '').lower().startswith(('pt', 'portuguese')) else 'pt-BR'
    (root / 'data').mkdir(parents=True)
    (root / 'data/settings.json').write_text(json.dumps({'schema': 1, 'language': language}), encoding='utf-8')


if __name__ == '__main__':
    root = Path(sys.argv[1])
    shutil.rmtree(root, ignore_errors=True)
    settings(root)
    content = root / 'content'
    (content / 'roms').mkdir(parents=True)
    (content / 'firmware').mkdir()
    (content / 'roms' / 'Launcher Test (USA).sfc').write_bytes(cartridge('LAUNCHER TEST', 0x00))
    (content / 'roms' / 'Launcher Coprocessor Test (USA).sfc').write_bytes(cartridge('COPROCESSOR TEST', 0xf3))
    # Adapter profiles: the launcher offers their media slots; nothing here is adapter firmware.
    (content / 'roms' / 'Launcher SGB Test (Japan).sfc').write_bytes(
        cartridge('SGB TEST', 0xe3, 262144, 0x00, serial=b'TSTJ'))
    (content / 'roms' / 'Launcher Sufami Test (Japan).sfc').write_bytes(
        cartridge('SUFAMI TEST', 0x00, 262144, 0x00, prefix=b'BANDAI SFC-ADX'))
    (content / 'roms' / 'notes.txt').write_text('ignored by folder scans\n')
    (content / 'firmware' / 'ipl.rom').write_bytes(bytes(range(64)))
    print('fixtures:', content)
