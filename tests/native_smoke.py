"""Real software regression. Requires an authorized ROM and its prepared machine."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from content import inspect


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('machine', type=Path)
    p.add_argument('rom', type=Path)
    p.add_argument('ipl', type=Path)
    p.add_argument('prepared', type=Path)
    p.add_argument('--frames', type=int, default=600)
    p.add_argument('--require-sound', action='store_true')
    args = p.parse_args()
    info, _ = inspect(args.rom)
    original_hash = hashlib.sha256(args.rom.read_bytes()).hexdigest()
    base = ROOT / '.local/validation'
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='native-', dir=base) as tmp:
        tmp = Path(tmp)
        assert tmp.resolve().is_relative_to(base.resolve())
        prepared = tmp / 'prepared'
        prepared.mkdir()
        wiring = (args.prepared / 'boards.bml').read_bytes()
        (prepared / 'boards.bml').write_bytes(wiring)
        recording = tmp / 'input.txt'
        recording.write_text('60 65 Start\n80 280 Right\n120 130 B\n150 155 Y\n', encoding='utf-8')
        seed_hash = None
        if info['sram_bytes'] and info['battery_backed']:
            state = tmp / 'state'
            state.mkdir()
            seed = bytes(i % 251 for i in range(info['sram_bytes']))
            seed_hash = hashlib.sha256(seed).hexdigest()
            (state / 'save.ram').write_bytes(seed)
        def run(rom=args.rom, ipl=args.ipl, extra=(), state_dir=tmp / 'state'):
            command = [str(args.machine.resolve()), str(rom.resolve()), str(ipl.resolve()),
                       str(prepared.resolve()), str(tmp / 'discovery'), str(state_dir),
                       '--headless', '--frames', str(args.frames), *extra]
            return subprocess.run(command, capture_output=True, text=True, timeout=120)
        result = run(extra=['--input-script', str(recording)])
        print(result.stdout, end='')
        if result.returncode:
            print(result.stderr, file=sys.stderr)
            raise AssertionError('Native software session did not complete: ' + str(result.returncode))
        counters = json.loads((prepared / 'session-result.json').read_text())
        assert not counters['blocked'] and counters['frames'] >= args.frames
        assert counters['cpu_native'] > 0 and counters['spc_native'] > 0
        assert counters['audio_samples'] > 0 and counters['pressed_polls'] > 0
        if args.require_sound:
            assert counters['nonzero_audio'] > 0
        assert (prepared / 'last-frame.ppm').stat().st_size > 1024
        assert (prepared / 'last-audio.wav').stat().st_size > 44
        if info['sram_bytes'] and info['battery_backed']:
            assert counters['sram_loaded_sha256'] == seed_hash
            # Prove that the cartridge bytes alone suffice across sessions. Never
            # infer in-game progress from an unchanged save or a self-reported hash.
            saved = (state / 'save.ram').read_bytes()
            assert len(saved) == info['sram_bytes']
            digest = hashlib.sha256(saved).hexdigest()
            assert counters['sram_sha256'] == digest
            restored = tmp / 'restored'
            restored.mkdir()
            (restored / 'save.ram').write_bytes(saved)
            report = prepared / 'session-result.json'
            report.unlink()
            reloaded = run(state_dir=restored)
            assert reloaded.returncode == 0, reloaded.stderr
            loaded = json.loads(report.read_text())
            assert not loaded['blocked'] and loaded['frames'] >= args.frames
            assert loaded['sram_loaded_sha256'] == digest
            assert loaded['sram_sha256'] == hashlib.sha256((restored / 'save.ram').read_bytes()).hexdigest()
        badrom = tmp / 'changed.sfc'
        data = bytearray(args.rom.read_bytes())
        data[-1] ^= 1
        badrom.write_bytes(data)
        rejection = run(rom=badrom)
        assert rejection.returncode == 1 and 'ROM hash differs' in rejection.stderr
        badipl = tmp / 'changed.rom'
        data = bytearray(args.ipl.read_bytes())
        data[0] ^= 1
        badipl.write_bytes(data)
        rejection = run(ipl=badipl)
        assert rejection.returncode == 1 and 'IPL hash differs' in rejection.stderr
        (prepared / 'boards.bml').write_bytes(wiring + b'\n')
        rejection = run()
        assert rejection.returncode == 1 and 'Board contract hash differs' in rejection.stderr
        if info['sram_bytes'] and info['battery_backed']:
            (prepared / 'boards.bml').write_bytes(wiring)
            assert (state / 'save.ram').read_bytes() == saved
            invalid = restored / 'save.ram'
            invalid.write_bytes(b'bad')
            rejection = run(state_dir=restored)
            assert rejection.returncode == 1 and 'SRAM length differs' in rejection.stderr
            assert invalid.read_bytes() == b'bad'
            assert (state / 'save.ram').read_bytes() == saved
        assert hashlib.sha256(args.rom.read_bytes()).hexdigest() == original_hash
        print('PASS: native retirement, video, PCM, recorded controller input, identities and read-only original')


if __name__ == '__main__':
    main()
