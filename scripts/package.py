"""Stage a release package from a Release build; never publishes anything.

The package holds the Qt launcher, the CLI and its offline AOT/preparation sources,
the pinned ares subset (exported from Git with its blob identities), and pinned Python, CMake and Ninja.
Windows includes the Microsoft runtime. Linux and macOS include SDL 3. Games, firmware,
saves, caches and generated translations are never included.
"""
import argparse
import configparser
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import compute_version  # noqa: E402
from verify_package import ACHIEVEMENT_FILES, verify  # noqa: E402

# Timestamp of every ZIP entry: before any build, in every time zone (see archive()).
ZIP_TIME = (2020, 1, 1, 0, 0, 0)
PLATFORMS = [f'{system}-{arch}' for system in ('windows', 'linux', 'macos') for arch in ('x64', 'arm64')]
# Platforms whose packaged sessions ran with original software on real hardware (docs/evidence.md).
EXECUTION_VALIDATED = {'windows-x64'}
# The pinned ares subset the build and preparation read (all of ares/ares, ares/sfc, ares/gb,
# ares/component, nall and libco; the thirdparty headers they include).
# Everything preparation reads from the pin: build sources and the board database (family.py).
ARES_PATHS = ['LICENSE', 'ares/ares', 'ares/sfc', 'ares/gb', 'ares/component', 'ares/System/Super Famicom/boards.bml', 'nall', 'libco',
              'thirdparty/qon', 'thirdparty/sljit.h', 'thirdparty/sljitConfigPre.h', 'thirdparty/sljitConfigPost.h',
              'thirdparty/sljit/LICENSE', 'thirdparty/sljit/sljit_src', 'thirdparty/xxhash.h', 'thirdparty/sse2neon.h']
SOURCES = ['CMakeLists.txt', 'deps.lock.json', 'LICENSE', 'README.md', 'README.pt-BR.md',
           'THIRD_PARTY_NOTICES.md', 'launcher/probe.py']
SOURCE_DIRS = ['src', 'scripts', 'docs', 'licenses']


def sha(path):
    with open(path, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def git(*args, cwd=ROOT, binary=False):
    return subprocess.check_output(['git', *args], cwd=cwd, text=not binary)


def copy(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def cached(entry, cache):
    """A pinned archive from the cache, downloaded once and always SHA-256 verified."""
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / entry.get('filename', entry['url'].rsplit('/', 1)[1])
    if not path.exists():
        pending = path.with_suffix(path.suffix + '.pending')
        with urllib.request.urlopen(entry['url'], timeout=120) as source, pending.open('wb') as output:
            shutil.copyfileobj(source, output, 1024 * 1024)
        if sha(pending) != entry['sha256']:
            pending.unlink()
            raise ValueError('download hash mismatch: ' + entry['url'])
        pending.replace(path)
    if sha(path) != entry['sha256']:
        raise ValueError('cached archive hash mismatch: ' + str(path))
    return path


def safe_member(name, prefix=''):
    relative = PurePosixPath(name)
    if relative.is_absolute() or '..' in relative.parts or '\\' in name:
        raise ValueError('unsafe archive member: ' + name)
    return relative.relative_to(prefix) if prefix else relative


def export_ares(output):
    """Pinned files exactly as committed (git archive), with their Git blob ids for adapt.py."""
    ares = ROOT / 'external/ares'
    revision = json.loads((ROOT / 'deps.lock.json').read_text())['ares']['revision']
    if git('rev-parse', 'HEAD', cwd=ares).strip() != revision:
        raise ValueError('ares submodule is not at the pinned revision')
    files = {}
    for line in git('ls-tree', '-r', revision, '--', *ARES_PATHS, cwd=ares).splitlines():
        meta, name = line.split('\t', 1)
        mode, kind, identity = meta.split()
        if kind != 'blob' or mode not in {'100644', '100755'}:
            raise ValueError('ares export contains a link or submodule: ' + name)
        files[name] = identity
    # Raw blobs: no end-of-line or attribute conversion, byte-identical to the pinned tree.
    batch = subprocess.run(['git', 'cat-file', '--batch'], cwd=ares, check=True, capture_output=True,
                           input=''.join(i + '\n' for i in files.values()).encode()).stdout
    offset = 0
    for name, identity in files.items():
        header_end = batch.index(b'\n', offset)
        found, kind, size = batch[offset:header_end].decode().split()
        if found != identity or kind != 'blob':
            raise ValueError('unexpected Git object for ' + name)
        data = batch[header_end + 1:header_end + 1 + int(size)]
        offset = header_end + 2 + int(size)
        target = output / 'external/ares' / safe_member(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    exported = {p.relative_to(output / 'external/ares').as_posix() for p in (output / 'external/ares').rglob('*') if p.is_file()}
    if exported != set(files):
        raise ValueError('ares export differs from its tree listing')
    manifest = dict(revision=revision, paths=ARES_PATHS, files=dict(sorted(files.items())))
    (output / 'external/ares-source.json').write_text(json.dumps(manifest, indent=1) + '\n', encoding='utf-8', newline='\n')


def project_sources(output):
    tracked = set(git('ls-files', '--cached', '--others', '--exclude-standard', '--', *SOURCES, *SOURCE_DIRS).splitlines())
    for name in sorted(tracked):
        copy(ROOT / name, output / name)


# x64 exception-handling runtime that the ARM64 Python and CRT folders also carry for emulated
# code; no ARM64 binary loads it and the package verifier rejects foreign binaries.
X64_ONLY = {'vcruntime140_1.dll'}


def bundle_achievements(output, values):
    sdk = values.get('NativeAchievements_DIR')
    if not sdk or not Path(sdk).is_absolute():
        raise ValueError('configure the Windows launcher with the Release NativeAchievements SDK')
    for file in ACHIEVEMENT_FILES:
        copy(Path(sdk) / file, output / 'tools/achievements' / file)


def windows_runtime(output, architecture, cache):
    """Pinned Python/CMake/Ninja under tools/, and the Microsoft C++ runtime next to the launcher."""
    pins = json.loads((ROOT / 'deps.lock.json').read_text())['release_tools']['windows-' + architecture]
    tools, licenses = output / 'tools', output / 'licenses'
    with zipfile.ZipFile(cached(pins['python'], cache)) as archive:
        for item in archive.infolist():
            safe_member(item.filename)
        archive.extractall(tools / 'python')
    if architecture == 'arm64':
        (tools / 'python/vcruntime140_1.dll').unlink(missing_ok=True)  # see X64_ONLY
    # The embeddable Python ignores the script's folder; let it import the CLI's modules.
    pth = next((tools / 'python').glob('python3*._pth'))
    pth.write_text(pth.read_text(encoding='utf-8').rstrip('\n') + '\n../../scripts\n', encoding='utf-8')
    copy(tools / 'python/LICENSE.txt', licenses / 'Python/LICENSE.txt')
    with zipfile.ZipFile(cached(pins['cmake'], cache)) as archive:
        for item in archive.infolist():
            relative = PurePosixPath(*safe_member(item.filename).parts[1:])
            if item.is_dir() or not relative.parts:
                continue
            # cmake.exe and its modules; the HTML/manual documentation is not needed to build.
            if relative.as_posix() == 'bin/cmake.exe' or (relative.parts[:2] == ('share', 'cmake-3.31') and relative.parts[2:3] != ('Help',)):
                target = tools / 'cmake' / relative
            elif relative.parts[0] == 'doc' and 'html' not in relative.parts and relative.name.lower().startswith(('copying', 'copyright', 'license')):
                target = licenses / 'CMake' / PurePosixPath(*relative.parts[2:])
            else:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(item))
    with zipfile.ZipFile(cached(pins['ninja'], cache)) as archive:
        (tools / 'ninja.exe').write_bytes(archive.read('ninja.exe'))
    vswhere = Path(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')) / 'Microsoft Visual Studio/Installer/vswhere.exe'
    install = Path(subprocess.check_output([str(vswhere), '-latest', '-products', '*', '-property', 'installationPath'],
                                           text=True).splitlines()[0].strip())
    crts = sorted((install / 'VC/Redist/MSVC').glob('*/' + architecture + '/Microsoft.VC*.CRT'))
    if not crts:
        raise ValueError('Microsoft C++ redistributable runtime not found')
    for dll in crts[-1].glob('*.dll'):
        if architecture != 'arm64' or dll.name not in X64_ONLY:
            copy(dll, output / dll.name)
    installs = subprocess.check_output([str(vswhere), '-products', '*', '-property', 'installationPath'], text=True).splitlines()
    redist = sorted(r for path in installs for r in Path(path).glob('Licenses/*/Redist.txt'))
    if redist:
        copy(redist[0], licenses / 'Microsoft/Redist.txt')
    return {name: pins[name]['version'] for name in ('python', 'cmake', 'ninja')}


def posix_runtime(output, target, cache):
    """Stage only the required runtimes, modules and notices from verified archives."""
    pins = json.loads((ROOT / 'deps.lock.json').read_text())['release_tools'][target]
    tools, licenses = output / 'tools', output / 'licenses'
    library = 'python' + pins['python']['version'].rsplit('.', 1)[0]
    omit = {'test', 'idlelib', 'tkinter', 'turtledemo', 'turtle.py', 'ensurepip',
            'site-packages', '__pycache__'}
    for tool in ('python', 'cmake'):
        with tarfile.open(cached(pins[tool], cache)) as archive:
            for member in archive:
                if not member.isfile():
                    continue
                parts = safe_member(member.name).parts[1:]
                if not parts:
                    continue
                if tool == 'python':
                    # The pinned standalone interpreters embed CPython. The runtime
                    # import check below guards this assumption on each target.
                    if parts == ('bin', library):
                        parts = ('bin', 'python3')
                    elif not (len(parts) > 2 and parts[:2] == ('lib', library) and not omit.intersection(parts)
                              and not parts[2].startswith('config-') and '_tkinter' not in parts[-1]):
                        continue
                    dest = tools / tool / Path(*parts)
                else:
                    if parts[:2] == ('CMake.app', 'Contents'):
                        parts = parts[2:]
                    if parts == ('bin', 'cmake') or (parts[:2] == ('share', 'cmake-3.31') and parts[2:3] != ('Help',)):
                        dest = tools / tool / Path(*parts)
                    elif parts[:1] == ('doc',) and 'html' not in parts and parts[-1].lower().startswith(('copying', 'copyright', 'license')):
                        dest = licenses / 'CMake' / Path(*parts[2:])
                    else:
                        continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(member) as source, dest.open('xb') as stream:
                    shutil.copyfileobj(source, stream)
                dest.chmod(0o755 if member.mode & 0o111 else 0o644)
    python = tools / 'python/bin/python3'
    copy(tools / 'python/lib' / library / 'LICENSE.txt', licenses / 'Python/LICENSE.txt')
    copy(cached(pins['python']['license_text'], cache), licenses / 'Python/incorporated-software.rst')
    copy(cached({'url': 'https://raw.githubusercontent.com/ninja-build/ninja/v1.13.2/COPYING',
                 'filename': 'ninja-1.13.2-COPYING',
                 'sha256': 'eb7e9ab9690124c5c9f42bdc81383d886a3dede26345b6ed15bbad7caf81f7ea'}, cache),
         licenses / 'Ninja/LICENSE.txt')
    with zipfile.ZipFile(cached(pins['ninja'], cache)) as z:
        ninja = tools / 'ninja'
        ninja.write_bytes(z.read('ninja'))
        ninja.chmod(0o755)
    subprocess.run([python, '-I', '-B', '-c', 'import json, hashlib, ssl, tarfile, zipfile, lzma, ctypes'], check=True)
    for binary in (tools / 'cmake/bin/cmake', ninja):
        subprocess.run([binary, '--version'], check=True)
    return {name: pins[name]['version'] for name in ('python', 'cmake', 'ninja')}


def qt_licenses(output, cache):
    pins = json.loads((ROOT / 'deps.lock.json').read_text())['release_tools']['qt_sources']
    lines = ['Qt 6.8.3 is used under the LGPL-3.0 (dynamically linked, replaceable).',
             'Complete corresponding sources (SHA-256 verified when this package was built):', '']
    for module, entry in pins.items():
        attributions = []
        with tarfile.open(cached(entry, cache)) as archive:
            for member in archive:
                relative = PurePosixPath(*safe_member(member.name).parts[1:])
                if member.isfile() and len(relative.parts) == 2 and relative.parts[0] == 'LICENSES':
                    target = output / 'licenses/Qt' / module / relative.parts[1]
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(archive.extractfile(member).read())
                elif member.isfile() and relative.name == 'qt_attribution.json':
                    # Copyright lines of the third-party code inside Qt, which its licenses require.
                    attributions.append(f'== {relative} ==\n' + archive.extractfile(member).read().decode('utf-8'))
        (output / 'licenses/Qt' / module).mkdir(parents=True, exist_ok=True)
        (output / 'licenses/Qt' / module / 'ATTRIBUTIONS.txt').write_text(
            '\n'.join(sorted(attributions)), encoding='utf-8', newline='\n')
        lines.append(f"{entry['url']}\n  sha256 {entry['sha256']}")
    (output / 'licenses/Qt/SOURCES.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    # Ninja ships without its license text; the Apache-2.0 text is identical in Qt's set.
    copy(output / 'licenses/Qt/qtbase/Apache-2.0.txt', output / 'licenses/Ninja/LICENSE.txt')


def deploy_qt(build, output, cache_values, target):
    qt = Path(cache_values['Qt6_DIR']).parents[2]
    if target.startswith('windows-'):
        copy(build / 'launcher/snes-native.exe', output / 'snes-native.exe')
        host = Path(cache_values.get('QT_HOST_PATH') or qt)
        arguments = []
        with tempfile.TemporaryDirectory() as directory:
            if cache_values.get('QT_HOST_PATH'):
                # Cross-compiled Qt (ARM64): ask the x64 host tool about the target prefix.
                conf = configparser.ConfigParser()
                conf.optionxform = str
                conf.read(qt / 'bin/target_qt.conf')
                if not conf.has_section('Paths'):
                    conf.add_section('Paths')
                conf['Paths']['Prefix'] = qt.as_posix()
                conf['Paths']['HostPrefix'] = host.as_posix()
                with (Path(directory) / 'target_qt.conf').open('w', encoding='utf-8') as stream:
                    conf.write(stream, space_around_delimiters=False)
                wrapper = Path(directory) / 'qtpaths.cmd'
                wrapper.write_text(f'@echo off\n"{host / "bin/qtpaths.exe"}" -qtconf "{Path(directory) / "target_qt.conf"}" %*\n')
                arguments = ['--qtpaths', str(wrapper)]
            subprocess.run([str(host / 'bin/windeployqt.exe'), *arguments, '--release', '--no-translations',
                            '--no-system-d3d-compiler', '--no-system-dxc-compiler', '--no-opengl-sw', '--no-compiler-runtime',
                            '--include-plugins', 'qoffscreen', '--qmldir', str(ROOT / 'launcher/qml'),
                            '--dir', str(output), str(output / 'snes-native.exe')], check=True, stdout=subprocess.DEVNULL)
    elif target.startswith('macos-'):
        app = output / 'snes-native.app'
        shutil.copytree(build / 'launcher/snes-native.app', app, symlinks=True)
        subprocess.run([str(qt / 'bin/macdeployqt'), str(app), '-qmldir=' + str(ROOT / 'launcher/qml'), '-codesign=-'], check=True)
        offscreen = qt / 'plugins/platforms/libqoffscreen.dylib'
        if offscreen.is_file():
            copy(offscreen, app / 'Contents/PlugIns/platforms/libqoffscreen.dylib')
            subprocess.run(['codesign', '--force', '--deep', '--sign', '-', str(app)], check=True)
    else:
        deploy_qt_linux(build / 'launcher/snes-native', output, qt)
    found = re.findall(r'set\(PACKAGE_VERSION "([^"]+)"\)', ''.join(
        p.read_text(encoding='utf-8') for p in Path(cache_values['Qt6_DIR']).glob('Qt6ConfigVersion*.cmake')))
    return found[0] if found else ''


def deploy_qt_linux(binary, output, qt):
    """Bundle the Qt libraries, plugins and QML modules the launcher loads, beside it."""
    # The modules the launcher's QML imports, without nested duplicates.
    scan = json.loads(subprocess.check_output([str(qt / 'libexec/qmlimportscanner'), '-rootPath', str(ROOT / 'launcher/qml'),
                                               '-importPath', str(qt / 'qml')], text=True))
    modules = sorted({Path(entry['path']).resolve() for entry in scan
                      if entry.get('path') and Path(entry['path']).resolve().is_relative_to((qt / 'qml').resolve())})
    modules = [m for m in modules if not any(m != other and m.is_relative_to(other) for other in modules)]
    plugins = [d for d in (qt / 'plugins').iterdir() if d.name in
               {'platforms', 'xcbglintegrations', 'imageformats', 'iconengines', 'platforminputcontexts', 'platformthemes', 'tls'}]
    sources = [binary]
    for module in modules:
        shutil.copytree(module, output / 'qml' / module.relative_to((qt / 'qml').resolve()), symlinks=True)
        sources += list(module.rglob('*.so'))
    for folder in plugins:
        for library in folder.glob('*.so'):
            # Only the X11 and offscreen platforms: the others need a display stack Qt does not ship.
            if folder.name != 'platforms' or library.name in {'libqxcb.so', 'libqoffscreen.so'}:
                copy(library, output / 'plugins' / folder.name / library.name)
                sources.append(library)
    # Every Qt library (and Qt's ICU) these binaries resolve; system libraries stay with the system.
    qt_lib = (qt / 'lib').resolve()
    for source in sources:
        for name, resolved in re.findall(r'^\s*(\S+) => (/\S+)', subprocess.check_output(['ldd', str(source)], text=True), re.M):
            if Path(resolved).resolve().is_relative_to(qt_lib) and not (output / 'lib' / name).exists():
                copy(Path(resolved).resolve(), output / 'lib' / name)
    copy(binary, output / 'snes-native-ui')
    subprocess.run(['patchelf', '--set-rpath', '$ORIGIN/lib', str(output / 'snes-native-ui')], check=True)
    copy(ROOT / 'scripts/launch-linux.sh', output / 'snes-native')
    (output / 'snes-native').chmod(0o755)
    (output / 'qt.conf').write_text('[Paths]\nPrefix=.\nLibraries=lib\nPlugins=plugins\nQmlImports=qml\n', encoding='utf-8')


def bundle_sdl3(prefix, output):
    """SDL 3 headers, shared library and CMake package, for preparing and running sessions."""
    target = output / 'sdl3'
    shutil.copytree(prefix / 'include/SDL3', target / 'include/SDL3')
    shutil.copytree(prefix / 'lib/cmake/SDL3', target / 'lib/cmake/SDL3')
    for library in (prefix / 'lib').glob('libSDL3*'):
        if library.is_symlink():
            (target / 'lib' / library.name).symlink_to(os.readlink(library))
        elif library.suffix != '.a':
            copy(library, target / 'lib' / library.name)
    license_file = next(prefix.glob('share/licenses/SDL3/LICENSE.txt'), None)
    if license_file is None:
        raise ValueError('SDL 3 license text not found in ' + str(prefix))
    copy(license_file, output / 'licenses/SDL3/LICENSE.txt')


def archive(output, destination):
    destination = destination.resolve()
    checksum = destination.with_name(destination.name + '.sha256')
    if destination.exists() or checksum.exists():
        raise ValueError('archive already exists; keep the previous candidate')
    top = destination.name.removesuffix('.zip').removesuffix('.tar.gz')
    pending = destination.with_name(destination.name + '.pending')
    try:
        if destination.name.endswith('.tar.gz'):
            with tarfile.open(pending, 'w:gz') as files:
                files.add(output, arcname=top)
        else:
            with zipfile.ZipFile(pending, 'x', zipfile.ZIP_DEFLATED, compresslevel=6) as files:
                for path in sorted(output.rglob('*')):
                    if path.is_symlink():
                        item = zipfile.ZipInfo(top + '/' + path.relative_to(output).as_posix())
                        item.create_system = 3
                        item.external_attr = (0o120777) << 16
                        files.writestr(item, os.readlink(path))
                    elif path.is_file():
                        # ZIP stores local time without a zone, and Windows and macOS extract it as
                        # the user's local time. The runner's UTC build time then lies in the future
                        # west of UTC and CMake/Ninja regenerate forever; a fixed past time cannot.
                        item = zipfile.ZipInfo.from_file(path, top + '/' + path.relative_to(output).as_posix())
                        item.date_time = ZIP_TIME
                        item.compress_type = zipfile.ZIP_DEFLATED
                        with path.open('rb') as stream, files.open(item, 'w') as entry:
                            shutil.copyfileobj(stream, entry, 1024 * 1024)
            with zipfile.ZipFile(pending) as files:
                if files.testzip() is not None:
                    raise ValueError('ZIP verification failed')
        pending.replace(destination)
        checksum.write_text(sha(destination) + '  ' + destination.name + '\n', encoding='ascii', newline='\n')
    finally:
        pending.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', type=Path, required=True, help='Release build with the launcher')
    parser.add_argument('--output', type=Path, required=True, help='new package directory')
    parser.add_argument('--platform', choices=PLATFORMS)
    parser.add_argument('--archive', type=Path, help='also write this .zip/.tar.gz and its .sha256')
    parser.add_argument('--cache', type=Path, default=ROOT / '.local/release-cache', help='pinned download cache')
    parser.add_argument('--sdl3', type=Path, help='installed SDL 3 prefix (Linux/macOS session window)')
    args = parser.parse_args()
    host = {'Windows': 'windows', 'Linux': 'linux', 'Darwin': 'macos'}[platform.system()]
    target = args.platform or host + '-' + ('arm64' if platform.machine().lower() in {'arm64', 'aarch64'} else 'x64')
    if not target.startswith(host + '-'):
        parser.error('packages are built on their own operating system')
    build, output = args.build.resolve(), args.output.resolve()
    values = dict(re.findall(r'^([A-Za-z_0-9]+):[^=]*=(.*)$', (build / 'CMakeCache.txt').read_text(encoding='utf-8'), re.M))
    if values.get('CMAKE_BUILD_TYPE') != 'Release':
        parser.error('a Release build is required')
    if output.is_relative_to(ROOT) and not output.is_relative_to(ROOT / '.local'):
        parser.error('stage the package outside the source tree (or under .local)')
    version = compute_version.current()
    output.mkdir(parents=True, exist_ok=False)
    project_sources(output)
    (output / 'VERSION').write_text(version + '\n', encoding='utf-8', newline='\n')
    export_ares(output)
    qt_version = deploy_qt(build, output, values, target)
    if host == 'windows':
        bundle_achievements(output, values)
    tools = windows_runtime(output, target.split('-')[1], args.cache) if host == 'windows' else posix_runtime(output, target, args.cache)
    if args.sdl3 and host != 'windows':
        bundle_sdl3(args.sdl3.resolve(), output)
    qt_licenses(output, args.cache)
    files = {p.relative_to(output).as_posix(): sha(p) for p in sorted(output.rglob('*')) if p.is_file() and not p.is_symlink()}
    manifest = dict(format=1, name='snes-native', version=version, platform=target,
                    source_commit=git('rev-parse', 'HEAD').strip(),
                    source_dirty=bool(git('status', '--porcelain', '--', *SOURCES, *SOURCE_DIRS).strip()),
                    ares_revision=json.loads((ROOT / 'deps.lock.json').read_text())['ares']['revision'],
                    qt_version=qt_version, bundled_tools=tools,
                    interactive_host=host == 'windows' or (output / 'sdl3').is_dir(), execution_validated=target in EXECUTION_VALIDATED,
                    files=files,
                    links={p.relative_to(output).as_posix(): os.readlink(p) for p in sorted(output.rglob('*')) if p.is_symlink()})
    (output / 'package-manifest.json').write_text(json.dumps(manifest, indent=1) + '\n', encoding='utf-8', newline='\n')
    verify(output)
    if args.archive:
        archive(output, args.archive)
    print(json.dumps(dict(package=str(output), version=version, platform=target, files=len(files),
                          bytes=sum(p.stat().st_size for p in output.rglob('*') if p.is_file()))))


if __name__ == '__main__':
    main()
