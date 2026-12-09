"""probe.py reports the importer's view of each file and never modifies it."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

content = Path(sys.argv[1])
probe = Path(__file__).resolve().parents[1] / 'probe.py'
files = sorted(p for p in content.rglob('*') if p.is_file())
before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
output = subprocess.run([sys.executable, str(probe)] + [str(p) for p in files] + [str(content / 'missing.sfc')],
                        check=True, capture_output=True, text=True, encoding='utf-8').stdout
records = {Path(r['path']).name: r for r in map(json.loads, output.splitlines())}

ready = records['Launcher Test (USA).sfc']
assert ready['ok'] and ready['kind'] == 'game' and ready['status'] == 'ready', ready
assert ready['title'] == 'Launcher Test' and ready['headerTitle'] == 'LAUNCHER TEST', ready
assert ready['region'] == 'NTSC-U' and 'LoROM' in ready['badges'], ready
chip = records['Launcher Coprocessor Test (USA).sfc']
assert chip['ok'] and chip['status'] == 'unsupported', chip
assert chip['reason'] == {'code': 'coprocessor', 'arg': 'Super FX'}, chip
for name, profile in [('Launcher SGB Test (Japan).sfc', 'sgb1'), ('Launcher Sufami Test (Japan).sfc', 'sufami-turbo')]:
    adapter = records[name]
    assert adapter['ok'] and adapter['status'] == 'ready' and adapter['role'] == profile, adapter
assert ready['role'] == 'cartridge', ready
ipl = records['ipl.rom']
assert ipl['ok'] and ipl['kind'] == 'firmware' and ipl['role'] == 'spc700-ipl', ipl
assert not records['notes.txt']['ok'] and not records['missing.sfc']['ok']
assert before == {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}, 'probe modified its input'
print('probe: passed')
