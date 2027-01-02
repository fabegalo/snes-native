#!/usr/bin/env python3
"""Use the packaged CMake for AOT or provision the same Kitware pin in a checkout."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tarfile
import tempfile
import zipfile

from archive_cache import cached, sha

ROOT = Path(__file__).resolve().parents[1]


def host():
    system = {'win32': 'windows', 'linux': 'linux', 'darwin': 'macos'}.get(sys.platform)
    machine = platform.machine().lower()
    if not system or machine not in ('arm64', 'aarch64', 'x86_64', 'amd64'):
        raise ValueError(f'Unsupported CMake host: {sys.platform} {machine}')
    return system + ('-arm64' if machine in ('arm64', 'aarch64') else '-x64')


def module_dir(version):
    return 'cmake-' + version.rsplit('.', 1)[0]


def check(binary, version):
    module = binary.parents[1] / 'share' / module_dir(version) / 'Modules/CMake.cmake'
    if not module.is_file():
        raise ValueError(f'Missing CMake module: {module}')
    output = subprocess.check_output([binary, '--version'], text=True, timeout=15)
    if not output.startswith(f'cmake version {version}\n'):
        raise ValueError(f'Unexpected CMake version at {binary}')
    return binary


def ensure_cmake(cache=None):
    pin = json.loads((ROOT / 'deps.lock.json').read_bytes())['release_tools'][host()]['cmake']
    binary = Path('bin') / ('cmake.exe' if os.name == 'nt' else 'cmake')
    manifest = ROOT / 'package-manifest.json'
    if manifest.is_file():
        # Never download a replacement or use a developer shell's CMake in an installation.
        exe = ROOT / 'tools/cmake' / binary
        files = json.loads(manifest.read_bytes())['files']
        if files.get(exe.relative_to(ROOT).as_posix()) != sha(exe):
            raise ValueError(f'Invalid packaged CMake: {exe}')
        return check(exe, pin['version'])

    filename = pin['url'].rsplit('/', 1)[1]
    prefix = filename.removesuffix('.zip').removesuffix('.tar.gz')
    dest = ROOT / '.local/toolchains' / prefix
    if sys.platform == 'darwin':
        binary = Path('CMake.app/Contents') / binary
    receipt = '.kitware-sha256'
    if not dest.exists():
        archive = cached(pin, cache or ROOT / '.local/release-cache')
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
            if filename.endswith('.zip'):
                with zipfile.ZipFile(archive) as bundle:
                    bundle.extractall(temp)
            else:
                with tarfile.open(archive, 'r:gz') as bundle:
                    bundle.extractall(temp, filter='data')
            staged = Path(temp) / prefix
            (staged / receipt).write_text(pin['sha256'] + ' ' + sha(staged / binary), encoding='ascii')
            try:
                staged.rename(dest)
            except OSError:
                if not dest.is_dir():
                    raise
    exe = dest / binary
    if (dest / receipt).read_text(encoding='ascii') != pin['sha256'] + ' ' + sha(exe):
        raise ValueError(f'Invalid CMake installation at {dest}')
    return check(exe, pin['version'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, help='verified download cache shared with packaging')
    parser.add_argument('--github-path', action='store_true', help='add tools to later Actions steps')
    args = parser.parse_args()
    directory = ensure_cmake(args.cache).parent
    if args.github_path:
        with open(os.environ['GITHUB_PATH'], 'a', encoding='utf-8') as f:
            print(directory, file=f)
    print(directory)
