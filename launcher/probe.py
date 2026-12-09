"""Read-only identification for the desktop launcher.

Each path goes through the project's own cartridge importer (scripts/content.py);
one JSON object is printed per line. Nothing is written and nothing is executed:
metadata describes the file, it is not compatibility evidence.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from content import inspect  # noqa: E402  (the importer snes.py uses)

IPL_BYTES = 64


def size_text(n):
    if n >= 1024 * 1024 and n % (1024 * 1024) == 0:
        return f'{n // (1024 * 1024)} MiB'
    if n >= 1024:
        return f'{n / 1024:g} KiB'
    return f'{n} bytes'


def display_title(path):
    """File name without dump tags: 'Game (USA) [!]' -> 'Game'."""
    title = re.sub(r'\s*[\(\[][^\)\]]*[\)\]]', '', path.stem).strip()
    return title or path.stem


def firmware(path, data):
    return dict(kind='firmware', role='spc700-ipl', system='snes', title='SPC700 IPL',
                status='ready', sha256=hashlib.sha256(data).hexdigest(),
                details=[dict(label='Size', value=size_text(len(data))),
                         dict(label='SHA-256', value=hashlib.sha256(data).hexdigest(), mono=True)])


def cartridge(path):
    info, _ = inspect(path)
    profile = info.get('profile', 'cartridge')
    status, reason = 'ready', None
    if profile != 'cartridge' and not info['executable_profile']:
        status, reason = 'unsupported', dict(code='adapter', arg=info['coprocessor'])
    elif not info['executable_profile']:
        if info['coprocessor'] != 'none':
            status, reason = 'unsupported', dict(code='coprocessor', arg=info['coprocessor'])
        else:
            status, reason = 'unsupported', dict(code='region', arg=info['region'])
    badges = [info['mapping']]
    if info['coprocessor'] != 'none':
        badges.append(info['coprocessor'])
    if info['sram_bytes']:
        badges.append('SRAM ' + size_text(info['sram_bytes']))
    details = [
        dict(label='Header title', value=info['title'] or '—'),
        dict(label='Region', value=f"{info['region']} (country code {info['country_code']})"),
        dict(label='Revision', value=f"1.{info['revision']}"),
        dict(label='Memory map', value=f"{info['mapping']} (mode ${info['map_mode']:02X})"),
        dict(label='Cartridge hardware', value=info['coprocessor'] if info['coprocessor'] != 'none'
             else 'Standard (no enhancement chip)'),
        dict(label='ROM size', value=size_text(info['bytes'])),
        dict(label='Save RAM', value=size_text(info['sram_bytes']) + (' · battery' if info.get('battery_backed') else '')
             if info['sram_bytes'] else 'None'),
        dict(label='Copier header', value=f"{info['copier_header_bytes']} bytes (file left unchanged)"
             if info['copier_header_bytes'] else 'None'),
        dict(label='RESET vector', value=f"${info['reset_vector']:04X}", mono=True),
        dict(label='Header checksum', value=f"${info['header_checksum']:04X}", mono=True),
        dict(label='ROM SHA-256', value=info['sha256'], mono=True),
    ]
    if info['source_sha256'] != info['sha256']:
        details.append(dict(label='File SHA-256', value=info['source_sha256'], mono=True))
    if profile != 'cartridge':
        details.insert(4, dict(label='Profile', value=profile))
    # role carries the adapter profile; the launcher offers that profile's media slots.
    return dict(kind='game', role=profile, system='snes', title=display_title(path), headerTitle=info['title'],
                region=info['region'], status=status, reason=reason, sha256=info['sha256'],
                badges=badges, details=details)


def probe(name):
    path = Path(name)
    record = dict(path=name)
    try:
        path = path.resolve(strict=True)
        if not path.is_file():
            raise ValueError('not a file')
        if path.stat().st_size == IPL_BYTES:
            record.update(firmware(path, path.read_bytes()))
        else:
            record.update(cartridge(path))
        record['ok'] = True
    except (OSError, ValueError, KeyError, UnicodeDecodeError) as error:
        record.update(ok=False, error=str(error))
    return record


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    for argument in sys.argv[1:]:
        print(json.dumps(probe(argument), ensure_ascii=False), flush=True)
