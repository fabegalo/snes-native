"""Management launcher: import -> offline preparation -> native session."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from bootstrap_cmake import ensure_cmake
from content import inspect, boards, sha
from codegen import generate
from family import board_text, media_for
from compute_version import current as current_version  # VERSION in packages and CI, else computed -dev

ROOT = Path(__file__).resolve().parents[1]
VERSION = current_version()
# A release package keeps user data outside its own folder (the launcher sets
# SNN_DATA_DIR), so replacing the package preserves saves, caches and settings.
LOCAL = Path(os.environ['SNN_DATA_DIR']) if os.environ.get('SNN_DATA_DIR') else ROOT / '.local'
BUILD = LOCAL / 'build' if os.environ.get('SNN_DATA_DIR') else ROOT / 'build'
CONTENT = LOCAL / 'content' if os.environ.get('SNN_DATA_DIR') else ROOT / 'content'
CONTRACT = 4
# Release packages for Linux/macOS carry SDL 3 (headers and library) for the session window.
SDL3 = ROOT / 'sdl3'


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(tmp, path)


@contextmanager
def build_lock(build):
    """One CMake cache and generated guest directory serve all cartridges."""
    build.mkdir(parents=True, exist_ok=True)
    with (build / 'preparation.lock').open('a+b') as lock:
        try:
            if os.name == 'nt':
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ValueError(f'Cannot lock {build} for preparation: {error}') from error
        # Closing the descriptor releases the OS lock, including on process exit.
        yield


def packaged_sdk():
    if (ROOT / 'package-manifest.json').is_file():
        return ROOT / 'tools/achievements'
    return None


def package_options(build):
    sdk = packaged_sdk()
    if sdk is None:
        return []
    options = ['-DNativeAchievements_DIR:PATH=' + sdk.as_posix()]
    cache = build / 'CMakeCache.txt'
    if cache.is_file():
        # A replacement package can be extracted elsewhere while saves and the
        # build folder survive. Never configure against the old installation.
        lines = cache.read_text(encoding='utf-8').splitlines()
        if 'CMAKE_PROJECT_NAME:STATIC=snes-native' not in lines:
            raise ValueError('Select a separate build directory for this package')
        for line in lines:
            if line.startswith('CMAKE_HOME_DIRECTORY:') and Path(line.partition('=')[2]) != ROOT:
                options.append('--fresh')
    return options


def achievement_inputs(build):
    # The installed SDK wins over stale developer cache settings, including
    # before the first CMake configure and after moving an installation.
    sdk = packaged_sdk()
    if sdk is None:
        cache = build / 'CMakeCache.txt'
        if not cache.is_file():
            return {}
        for line in cache.read_text(encoding='utf-8').splitlines():
            if line.startswith('NativeAchievements_DIR:'):
                folder = line.partition('=')[2]
                if folder and not folder.endswith('-NOTFOUND'):
                    sdk = Path(folder)
                break
    if sdk is None:
        return {}
    archive = 'lib/NativeAchievements.lib' if os.name == 'nt' else 'lib/libNativeAchievements.a'
    return {name: sha((sdk / name).read_bytes()) for name in ('native_achievements.hpp', archive)}


def fingerprint(compiler, cmake):
    h = hashlib.sha256()
    # VERSION exists in packages and CI; a checkout's computed version follows from the hashed sources.
    for p in sorted(q for q in [ROOT / 'CMakeLists.txt', ROOT / 'deps.lock.json', ROOT / 'VERSION'] + list((ROOT / 'src').glob('*')) + list((ROOT / 'scripts').glob('*.py')) if q.is_file()):
        h.update(p.relative_to(ROOT).as_posix().encode() + b'\0' + p.read_bytes())
    resolved = shutil.which(compiler)
    if not resolved:
        raise ValueError('C++ compiler not found; use an x64 C++ developer shell')
    version = subprocess.check_output([resolved, '--version'], text=True)
    return dict(contract=CONTRACT, sources=h.hexdigest(), compiler=resolved, compiler_version=version,
                cmake_version=subprocess.check_output([cmake, '--version'], text=True),
                ninja_version=subprocess.check_output(['ninja', '--version'], text=True),
                host=platform.system(), architecture=platform.machine())


def cache_matches(stamp, exe, identity):
    """Treat missing artifacts and damaged JSON as a miss. Surface other I/O errors."""
    try:
        cached = json.loads(stamp.read_text(encoding='utf-8'))
        return (isinstance(cached, dict)
                and cached.get('identity') == json.loads(json.dumps(identity))
                and cached.get('boards_sha256') == sha((stamp.parent / 'boards.bml').read_bytes())
                and cached.get('executable_sha256') == sha(exe.read_bytes()))
    except (FileNotFoundError, UnicodeDecodeError, json.JSONDecodeError):
        return False


def prepare(info, rom, args):
    if not info['executable_profile']:
        raise ValueError('unsupported execution profile: ' + info['coprocessor'] + ' / ' + info['region'])
    if args.ipl is None:
        raise ValueError('SPC700 IPL is required: --ipl <your authorized 64-byte firmware>')
    ipl = args.ipl.resolve(strict=True).read_bytes()
    if len(ipl) != 64:
        raise ValueError('SPC700 IPL must contain exactly 64 bytes')
    if os.name == 'nt':
        import bootstrap_llvm
        compiler = bootstrap_llvm.compiler()
        if args.compiler and args.compiler != 'clang-cl' and Path(args.compiler) != Path(compiler):
            raise ValueError('Windows preparation uses the pinned LLVM compiler')
    else:
        compiler = args.compiler or 'clang++'
    media = media_for(info, args)
    cmake = str(ensure_cmake())
    media_identity = {role: {k: v for k, v in meta.items() if k != 'path'}
                      for role, (meta, _) in media.items()}
    identity = dict(rom=info['sha256'], revision=info['revision'], region=info['region'],
                    profile=info['profile'], media=media_identity, ipl=sha(ipl), tool=fingerprint(compiler, cmake))
    identity["achievements"] = achievement_inputs(BUILD)
    discovery = LOCAL / 'discovery' / info['sha256'] / sha(ipl)
    if media_identity:
        discovery = discovery / sha(json.dumps(media_identity, sort_keys=True).encode())
    if os.name == 'nt':
        discovery = Path('\\\\?\\' + str(discovery))
    # Include every captured variant before selecting the cache key.
    images = sorted(discovery.glob('*.bin')) if discovery.exists() else []
    if len(images) > 200 or sum(p.stat().st_size for p in images) > 1024**3:
        raise ValueError('discovery budget exceeded')
    identity['variants'] = [(p.name, sha(p.read_bytes())) for p in images]
    key = sha(json.dumps(identity, sort_keys=True).encode())
    out = LOCAL / 'aot' / key
    exe = out / ('snn-machine.exe' if os.name == 'nt' else 'snn-machine')
    stamp = out / 'manifest.json'
    with build_lock(BUILD):
        if cache_matches(stamp, exe, identity):
            return out, exe, discovery, media
        generate(info, rom, ipl, discovery, out, media)
        (out / 'boards.bml').write_text(board_text(info), encoding='utf-8', newline='\n')
        build = BUILD
        ccompiler = compiler if os.name == 'nt' else 'clang'
        options = package_options(build)
        if os.name == 'nt' and '--fresh' not in options:
            options += bootstrap_llvm.cache_options(build, 'snes-native')
        subprocess.run([cmake, '-S', str(ROOT), '-B', str(build), '-G', 'Ninja',
                        '-DCMAKE_BUILD_TYPE=Release', '-DCMAKE_C_COMPILER=' + ccompiler,
                        '-DPython3_EXECUTABLE=' + sys.executable,
                        '-DCMAKE_CXX_COMPILER=' + compiler, '-DSNN_PREPARED=' + str(out), *options,
                        *(['-DSNN_SDL3=ON', '-DSDL3_DIR=' + str(SDL3 / 'lib/cmake/SDL3')] if SDL3.is_dir() else [])], check=True)
        subprocess.run([cmake, '--build', str(build), '--target', 'snn-machine', '--parallel', '3'], check=True)
        shutil.copy(build / exe.name, exe)  # keeps the execute permission on POSIX
        write_json(stamp, dict(identity=identity, executable_sha256=sha(exe.read_bytes()),
                              boards_sha256=sha((out / 'boards.bml').read_bytes()),
                              preparation=json.loads((out / 'preparation.json').read_text(encoding='utf-8')),
                              status='compiled; software execution unqualified'))
    return out, exe, discovery, media


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('command', choices=['inspect', 'import', 'prepare', 'play'])
    p.add_argument('rom', type=Path)
    p.add_argument('--version', action='version', version='snes-native ' + VERSION)
    p.add_argument('--ipl', type=Path, default=CONTENT / 'firmware/spc700/ipl.rom')
    p.add_argument('--compiler')
    p.add_argument('--headless', action='store_true')
    p.add_argument('--frames', type=int)
    p.add_argument('--input-script', type=Path)
    p.add_argument('--controls', type=Path, help='keyboard bindings: one "Button Key" pair per line')
    for role in ('gb-rom', 'gb-boot', 'slot-a', 'slot-b', 'bs-memory', 'bs-flash', 'bs-flash-info', 'dsp-firmware'):
        p.add_argument('--' + role, type=Path)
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
    out, exe, discovery, media = prepare(info, rom, args)
    if args.command == 'prepare':
        print(exe)
        return 0
    state = LOCAL / 'state' / info['sha256']
    if info['profile'] != 'cartridge':
        state = LOCAL / 'state' / info['profile'] / info['sha256']
    state.mkdir(parents=True, exist_ok=True)
    locks = []
    lock_dirs = [state]
    for role, (meta, _) in media.items():
        if meta.get('battery'):
            identity = meta['sha256'] + ('-' + media['bs-flash-info'][0]['sha256'] if role == 'bs-flash' else '')
            lock_dirs.append(LOCAL / 'state/media' / identity)
    try:
        for directory in sorted(set(lock_dirs)):
            directory.mkdir(parents=True, exist_ok=True)
            lock = directory / 'session.lock'
            try:
                fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                raise ValueError('session state is locked; close its session, or remove a stale session.lock after verifying no session is running')
            locks.append(lock)
            with os.fdopen(fd, 'w') as stream:
                stream.write(str(os.getpid()))
        command = [str(exe), str(args.rom.resolve()), str(args.ipl.resolve()), str(out), str(discovery), str(state)]
        command += ['--media-state-dir', str(LOCAL / 'state/media')]
        for role, (meta, _) in media.items():
            command += ['--media', role, meta['path']]
        if args.headless:
            command.append('--headless')
        if args.frames:
            command += ['--frames', str(args.frames)]
        if args.input_script:
            command += ['--input-script', str(args.input_script.resolve(strict=True))]
        if args.controls:
            command += ['--controls', str(args.controls.resolve(strict=True))]
        env = dict(os.environ)
        if (ROOT / 'vcruntime140.dll').exists():
            # Packaged Microsoft C++ runtime, used only when the system has none.
            env['PATH'] = str(ROOT) + os.pathsep + env.get('PATH', '')
        if SDL3.is_dir():
            name = 'DYLD_LIBRARY_PATH' if sys.platform == 'darwin' else 'LD_LIBRARY_PATH'
            env[name] = str(SDL3 / 'lib') + (os.pathsep + env[name] if env.get(name) else '')
        print('snes-native: session started', flush=True)
        return subprocess.run(command, cwd=ROOT, env=env).returncode
    finally:
        for lock in reversed(locks):
            lock.unlink(missing_ok=True)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        print('snes-native: ' + str(e), file=sys.stderr)
        sys.exit(1)
