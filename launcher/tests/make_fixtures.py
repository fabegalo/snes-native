"""Synthetic launcher test content: two header-only cartridges and a 64-byte IPL
stand-in. None of it is console software; it only exercises identification."""
import shutil
import sys
from pathlib import Path


def cartridge(title, kind):
    rom = bytearray(32768)
    header = 0x7fc0
    rom[header:header + 21] = title.ljust(21).encode('ascii')
    rom[header + 0x15] = 0x20        # LoROM
    rom[header + 0x16] = kind        # 0x00 ROM only, 0x13 Super FX
    rom[header + 0x17] = 0x08        # 256 KiB declared (header metadata only)
    rom[header + 0x19] = 0x01        # NTSC-U
    rom[header + 0x3c:header + 0x3e] = (0x8000).to_bytes(2, 'little')
    checksum = sum(rom) & 0xffff
    rom[header + 0x1c:header + 0x1e] = (checksum ^ 0xffff).to_bytes(2, 'little')
    rom[header + 0x1e:header + 0x20] = checksum.to_bytes(2, 'little')
    return bytes(rom)


if __name__ == '__main__':
    root = Path(sys.argv[1])
    shutil.rmtree(root, ignore_errors=True)
    content = root / 'content'
    (content / 'roms').mkdir(parents=True)
    (content / 'firmware').mkdir()
    (content / 'roms' / 'Launcher Test (USA).sfc').write_bytes(cartridge('LAUNCHER TEST', 0x00))
    (content / 'roms' / 'Launcher Coprocessor Test (USA).sfc').write_bytes(cartridge('COPROCESSOR TEST', 0x13))
    (content / 'roms' / 'notes.txt').write_text('ignored by folder scans\n')
    (content / 'firmware' / 'ipl.rom').write_bytes(bytes(range(64)))
    print('fixtures:', content)
