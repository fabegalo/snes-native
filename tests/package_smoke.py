"""A release package used as a clean installation: outside the source tree, with its own
tools, a private data folder and only owned test inputs (no game or firmware).

Verifies the package, prepares an owned cartridge with the packaged CLI (offline AOT and
native compilation), runs two headless sessions to check the battery save survives, checks
the offline update logic, optionally drives the packaged launcher offscreen, and verifies
the package again to prove nothing was written inside it.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
from verify_package import check_achievements, verify  # noqa: E402
from preparation_smoke import fixture  # noqa: E402
import superfx_smoke  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package', type=Path)
    parser.add_argument('--work', type=Path, help='work folder (default: a new temporary folder)')
    parser.add_argument('--launcher', action='store_true', help='also drive the packaged launcher offscreen')
    args = parser.parse_args()
    package = args.package.resolve()
    manifest = verify(package)
    work = Path(tempfile.mkdtemp(prefix='snn-package-', dir=args.work))
    data = work / 'data'
    python = [str(package / 'tools/python' / ('python.exe' if os.name == 'nt' else 'bin/python3'))]
    env = dict(os.environ, SNN_DATA_DIR=str(data), PYTHONDONTWRITEBYTECODE='1', PYTHONUTF8='1')
    env.pop('PYTHONHOME', None)
    env.pop('PYTHONPATH', None)
    env['PATH'] = os.pathsep.join([str(package / 'tools/python/bin'), str(package / 'tools/cmake/bin'), str(package / 'tools'), env.get('PATH', '')])
    cli = [*python, str(package / 'scripts/snes.py')]

    def run(*arguments, timeout=3600):
        result = subprocess.run([*cli, *arguments], cwd=work, env=env, capture_output=True, text=True, timeout=timeout)
        (work / 'log.txt').open('a', encoding='utf-8').write(result.stdout + result.stderr)
        if result.returncode:
            raise AssertionError(f'{arguments[0]} failed ({result.returncode}): {result.stderr[-2000:]}')
        return result.stdout

    assert run('--version').strip() == 'snes-native ' + manifest['version']
    content = work / 'content'
    content.mkdir()
    rom, ipl = fixture(content)
    run('prepare', str(rom), '--ipl', str(ipl))
    if os.name == 'nt':
        import bootstrap_llvm
        assert not bootstrap_llvm.cache_options(data / 'build', 'snes-native'), 'AOT used a different compiler'
    check_achievements(data / 'build' / ('snn-machine.exe' if os.name == 'nt' else 'snn-machine'))
    sessions = []
    for _ in range(2):
        out = run('play', str(rom), '--ipl', str(ipl), '--headless', '--frames', '120', timeout=600)
        sessions.append(json.loads(next(line for line in out.splitlines() if line.startswith('{"contract"'))))
    first, second = sessions
    assert first['version'] == manifest['version'] and not first['blocked'] and first['frames'] == 120
    assert first['cpu_native'] > 0 and first['spc_native'] > 0
    saves = list((data / 'state').glob('*/save.ram'))
    assert len(saves) == 1 and saves[0].read_bytes()[16] == 0x5a, 'the owned RAM routine did not write its save'
    assert second['sram_loaded_sha256'] == first['sram_sha256'], 'the save did not survive a second session'
    assert not (data / 'state' / saves[0].parent.name / 'session.lock').exists()
    # A coprocessor board needs the pinned board database from the exported ares subset.
    gsu = superfx_smoke.fixture(content, 0x01)
    run('prepare', str(gsu), '--ipl', str(ipl))
    out = run('play', str(gsu), '--ipl', str(ipl), '--headless', '--frames', '30', timeout=600)
    coprocessor = json.loads(next(line for line in out.splitlines() if line.startswith('{"contract"')))
    assert not coprocessor['blocked'] and coprocessor['gsu_native'] > 0 and coprocessor['profile'] == 'superfx', coprocessor
    gsu_saves = list((data / 'state/superfx').glob('*/save.ram'))
    assert len(gsu_saves) == 1 and gsu_saves[0].read_bytes() == superfx_smoke.expected(), 'the owned GSU program results differ'
    sessions.append(coprocessor)
    if (package / 'sdl3').is_dir():
        # The SDL 3 window/audio/input adapter, on SDL's dummy drivers (CI has no display or sound).
        env.update(SDL_VIDEO_DRIVER='dummy', SDL_AUDIO_DRIVER='dummy')
        out = run('play', str(rom), '--ipl', str(ipl), '--frames', '120', timeout=600)
        window = json.loads(next(line for line in out.splitlines() if line.startswith('{"contract"')))
        assert not window['blocked'] and window['frames'] == 120 and window['audio_samples'] > 0, window
        assert window['sram_loaded_sha256'] == second['sram_sha256'], 'the interactive session did not load the save'
        assert not (data / 'state' / saves[0].parent.name / 'session.lock').exists()
        sessions.append(window)
        for name in ('SDL_VIDEO_DRIVER', 'SDL_AUDIO_DRIVER'):
            env.pop(name)
    assert manifest['interactive_host'] == (manifest['platform'].startswith('windows') or (package / 'sdl3').is_dir())
    releases = work / 'releases.json'
    releases.write_text(json.dumps([{'tag_name': 'v9.0.0', 'html_url': 'https://example.invalid/v9'},
                                    {'tag_name': 'v9.1.0-alpha.1'}]), encoding='utf-8')
    for channel, expected in [('stable', '9.0.0'), ('alpha', '9.1.0-alpha.1')]:
        result = subprocess.run([*python, str(package / 'scripts/update.py'), '--channel', channel, '--releases-json', str(releases)],
                                env=env, capture_output=True, text=True, check=True)
        answer = json.loads(result.stdout)
        assert answer['latest']['version'] == expected and answer['update_available'], answer
    if args.launcher:
        executable = next(p for p in [package / 'snes-native.exe', package / 'snes-native',
                                      package / 'snes-native.app/Contents/MacOS/snes-native'] if p.exists())
        subprocess.run([sys.executable, str(ROOT / 'launcher/tests/make_fixtures.py'), str(work / 'launcher-test')], check=True)
        gui = dict(env, QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software')
        if sys.platform == 'win32':
            gui['QT_QPA_FONTDIR'] = os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts')
        for expected in ('--import', None):
            command = [str(executable), '--automate', '--data-dir', str(work / 'launcher'), '--expect-entries', '5', '--expect-ready', '4']
            if expected:
                command += ['--import', str(work / 'launcher-test/content')]
            result = subprocess.run(command, env=gui, capture_output=True, text=True, timeout=300)
            output = result.stdout + result.stderr
            (work / 'log.txt').open('a', encoding='utf-8').write(output)
            assert result.returncode == 0 and 'automation: passed' in output and 'automation: FAIL' not in output, output[-3000:]
    verify(package)  # the package folder stayed read-only in use
    print(json.dumps(dict(package=str(package), version=manifest['version'], platform=manifest['platform'],
                          work=str(work), sessions=sessions), indent=1))
    shutil.rmtree(data / 'build', ignore_errors=True)  # keep the bounded logs, not the large build


if __name__ == '__main__':
    main()
