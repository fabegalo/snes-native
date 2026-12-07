"""Management launcher: import -> offline preparation -> native session."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from content import inspect, boards, sha
from codegen import generate

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / '.local'
CONTRACT = 1


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(tmp, path)


def fingerprint(compiler):
    h = hashlib.sha256()
    for p in sorted([ROOT / 'CMakeLists.txt', ROOT / 'deps.lock.json'] + list((ROOT / 'src').glob('*')) + list((ROOT / 'scripts').glob('*.py'))):
        h.update(p.relative_to(ROOT).as_posix().encode() + b'\0' + p.read_bytes())
    resolved = shutil.which(compiler)
    if not resolved:
        raise ValueError('C++ compiler not found; use an x64 C++ developer shell')
    version = subprocess.check_output([resolved, '--version'], text=True)
    return dict(contract=CONTRACT, sources=h.hexdigest(), compiler=resolved, compiler_version=version,
                cmake_version=subprocess.check_output(['cmake', '--version'], text=True),
                ninja_version=subprocess.check_output(['ninja', '--version'], text=True),
                host=platform.system(), architecture=platform.machine())


def prepare(info, rom, args):
    if not info['executable_profile']:
        raise ValueError('unsupported execution profile: ' + info['coprocessor'] + ' / ' + info['region'])
    if args.ipl is None:
        raise ValueError('SPC700 IPL is required: --ipl <your authorized 64-byte firmware>')
    ipl = args.ipl.resolve(strict=True).read_bytes()
    if len(ipl) != 64:
        raise ValueError('SPC700 IPL must contain exactly 64 bytes')
    compiler = args.compiler or ('clang-cl' if os.name == 'nt' else 'clang++')
    identity = dict(rom=info['sha256'], revision=info['revision'], region=info['region'],
                    ipl=sha(ipl), tool=fingerprint(compiler))
    discovery = LOCAL / 'discovery' / info['sha256'] / sha(ipl)
    # Include every captured variant before selecting the cache key.
    images = sorted(discovery.glob('*.bin')) if discovery.exists() else []
    if len(images) > 200 or sum(p.stat().st_size for p in images) > 1024**3:
        raise ValueError('discovery budget exceeded')
    identity['variants'] = [(p.name, sha(p.read_bytes())) for p in images]
    key = sha(json.dumps(identity, sort_keys=True).encode())
    out = LOCAL / 'aot' / key
    exe = out / ('snn-machine.exe' if os.name == 'nt' else 'snn-machine')
    stamp = out / 'manifest.json'
    if exe.exists() and stamp.exists():
        cached = json.loads(stamp.read_text(encoding='utf-8'))
        if (cached.get('executable_sha256') == sha(exe.read_bytes())
                and cached.get('boards_sha256') == sha((out / 'boards.bml').read_bytes())
                and cached.get('identity') == json.loads(json.dumps(identity))):
            return out, exe, discovery
    generate(info, rom, ipl, discovery, out)
    (out / 'boards.bml').write_text(boards(info['mapping'], info['sram_bytes'], info['bytes']), encoding='utf-8', newline='\n')
    build = ROOT / 'build'
    ccompiler = 'clang-cl' if os.name == 'nt' and Path(compiler).stem == 'clang-cl' else 'clang'
    subprocess.run(['cmake', '-S', str(ROOT), '-B', str(build), '-G', 'Ninja',
                    '-DCMAKE_BUILD_TYPE=Release', '-DCMAKE_C_COMPILER=' + ccompiler,
                    '-DCMAKE_CXX_COMPILER=' + compiler, '-DSNN_PREPARED=' + str(out)], check=True)
    subprocess.run(['cmake', '--build', str(build), '--target', 'snn-machine', '--parallel', '3'], check=True)
    shutil.copyfile(build / exe.name, exe)
    write_json(stamp, dict(identity=identity, executable_sha256=sha(exe.read_bytes()),
                          boards_sha256=sha((out / 'boards.bml').read_bytes()),
                          status='compiled; software execution unqualified'))
    return out, exe, discovery


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('command', choices=['inspect', 'import', 'prepare', 'play'])
    p.add_argument('rom', type=Path)
    p.add_argument('--ipl', type=Path, default=ROOT / 'content/firmware/spc700/ipl.rom')
    p.add_argument('--compiler')
    p.add_argument('--headless', action='store_true')
    p.add_argument('--frames', type=int)
    p.add_argument('--input-script', type=Path)
    args = p.parse_args()
    if args.frames is not None and not 1 <= args.frames <= 36000:
        p.error('--frames must be 1..36000')
    if args.headless and args.command == 'play' and args.frames is None:
        p.error('headless sessions require --frames')
    info, rom = inspect(args.rom)
    if args.command in ('inspect', 'import'):
        if args.command == 'import':
            write_json(LOCAL / 'catalog' / (info['source_sha256'] + '.json'), info)
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0
    out, exe, discovery = prepare(info, rom, args)
    if args.command == 'prepare':
        print(exe)
        return 0
    state = LOCAL / 'state' / info['sha256']
    state.mkdir(parents=True, exist_ok=True)
    lock = state / 'session.lock'
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise ValueError('session state is locked; close its session, or remove a stale session.lock after verifying no session is running')
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        command = [str(exe), str(args.rom.resolve()), str(args.ipl.resolve()), str(out), str(discovery), str(state)]
        if args.headless:
            command.append('--headless')
        if args.frames:
            command += ['--frames', str(args.frames)]
        if args.input_script:
            command += ['--input-script', str(args.input_script.resolve(strict=True))]
        return subprocess.run(command, cwd=ROOT).returncode
    finally:
        lock.unlink(missing_ok=True)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        print('snes-native: ' + str(e), file=sys.stderr)
        sys.exit(1)
