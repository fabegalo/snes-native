"""Release contracts without games, firmware or network: the version computed from Conventional
Commits, version/channel ordering, the exported ares pin check and the package verifier's refusals."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import adapt  # noqa: E402
import update  # noqa: E402
from verify_package import achievement_files, verify  # noqa: E402


def expect_error(function, text):
    try:
        function()
    except ValueError as error:
        assert text in str(error), error
    else:
        raise AssertionError('expected refusal: ' + text)


def versions():
    # Every consumer computes the version or reads the VERSION that CI or a package wrote; none keeps a number.
    tracked = subprocess.run(['git', '-C', str(ROOT), 'ls-files', 'VERSION'], capture_output=True, text=True, check=True)
    assert not tracked.stdout, 'VERSION is written by CI and packages, never tracked'
    for cmake in ('CMakeLists.txt', 'launcher/CMakeLists.txt'):
        assert 'scripts/compute_version.py" --current' in (ROOT / cmake).read_text(encoding='utf-8'), cmake
    assert 'VERSION = current_version()' in (ROOT / 'scripts/snes.py').read_text(encoding='utf-8')
    order = ['0.1.0-alpha.1', '0.1.0-alpha.2', '0.1.0-beta.1', '0.1.0-rc.1', '0.1.0', '0.1.1-alpha.1', '0.2.0']
    assert sorted(order, key=update.parse) == order
    assert [update.channel(v) for v in ('1.0.0-alpha.3', '1.0.0-beta.1', '1.0.0-rc.2', '1.0.0')] == ['alpha', 'beta', 'beta', 'stable']
    assert update.parse('v1.2') is None and update.parse('1.0.0-dev.1') is None
    assert update.parse('0.2.0-ci.7') < update.parse('0.2.0-alpha.1') and update.parse('0.2.0-dev') < update.parse('0.2.0')
    assert update.channel('0.2.0-dev') == update.channel('0.2.0-ci.7') == 'alpha'
    releases = [dict(tag_name='v0.1.0-alpha.3', html_url='a'), dict(tag_name='v0.1.0-beta.1', html_url='b'),
                dict(tag_name='v0.2.0', draft=True), dict(tag_name='nightly'), dict(tag_name='v0.0.9', html_url='s')]
    assert update.newest(releases, '0.1.0-alpha.1', 'alpha')[0]['version'] == '0.1.0-beta.1'
    assert update.newest(releases, '0.1.0-alpha.1', 'beta') == (dict(version='0.1.0-beta.1', channel='beta', url='b', published_at=''), True)
    latest, available = update.newest(releases, '0.1.0-alpha.1', 'stable')
    assert latest['version'] == '0.0.9' and not available, 'an older stable is not an update'
    assert update.newest([], '0.1.0', 'stable') == (None, False)


def computed_version():
    """x360-native's rules on a synthetic history, the baseline that continues the published
    numbering, and the version a checkout or a package builds."""
    import compute_version
    with tempfile.TemporaryDirectory() as directory:
        repo = Path(directory)

        def git(*args):
            return subprocess.run(['git', '-C', str(repo), '-c', 'user.name=test', '-c', 'user.email=test@example.invalid',
                                   '-c', 'commit.gpgsign=false', *args], check=True, capture_output=True, text=True).stdout.strip()

        def commit(message, expected, baseline=None):
            git('commit', '-q', '--allow-empty', '-m', message)
            version = compute_version.compute(repo, baseline=baseline)
            assert version == expected, f'after {message.splitlines()[0]!r}: expected {expected}, got {version}'

        git('init', '-q')
        for message, expected in [
                ('chore: initial layout', '0.0.0'), ('feat(core): first feature', '0.1.0'), ('fix: repair', '0.1.1'),
                ('perf(launch): faster', '0.1.2'), ('docs: notes', '0.1.2'), ('Update readme', '0.1.2'),
                ('fix:missing space is not conventional', '0.1.2'), ('Feat: wrong case is not conventional', '0.1.2'),
                ('feat: second feature', '0.2.0'), ('fix(ui): after feature', '0.2.1'),
                ('feat(api)!: breaking while major is zero', '0.3.0'),
                ('refactor: footer breaking\n\nBREAKING CHANGE: changed contract', '0.4.0'),
                ('chore: stabilize\n\nRelease-As: 1.0.0', '1.0.0'), ('fix: after stable', '1.0.1'),
                ('feat!: breaking after stable', '2.0.0'), ('test: footer mention\n\nmentions BREAKING CHANGE: inline only', '2.0.0')]:
            commit(message, expected)
        git('checkout', '-q', '-b', 'side')
        commit('feat: on side branch', '2.1.0')
        git('checkout', '-q', '-')
        commit('fix: on main', '2.0.1')
        git('merge', '-q', '--no-ff', 'side', '-m', "Merge branch 'side'")
        assert compute_version.compute(repo, baseline=None) in ('2.1.1', '2.1.0'), 'a merge replays both parents once'
        # A release published before the computation is the baseline: its commit keeps that version.
        baseline = (git('rev-parse', 'HEAD'), (0, 1, 0))
        assert compute_version.compute(repo, baseline=baseline) == '0.1.0'
        commit('fix: after the published release', '0.1.1', baseline)
        commit('feat: next feature', '0.2.0', baseline)
        expect_error(lambda: compute_version.compute(repo, 'HEAD~3', baseline), 'does not descend from the baseline')
        git('commit', '-q', '--allow-empty', '-m', 'chore: go back\n\nRelease-As: 0.1.5')
        expect_error(lambda: compute_version.compute(repo, baseline=baseline), 'does not advance')
        # A checkout builds the computed version marked -dev (0.0.0-dev without this project's history,
        # as x360-native does); CI and packages build the VERSION they wrote.
        assert compute_version.current(repo) == '0.0.0-dev'
        (repo / 'VERSION').write_text('9.9.9-ci.1\n', encoding='utf-8')
        assert compute_version.current(repo) == '9.9.9-ci.1'
    # The baseline is the published v0.1.0-alpha.2, which thus reads as the computed 0.1.0 plus its channel.
    published, version = compute_version.BASELINE
    tag = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', '--verify', '-q', 'v0.1.0-alpha.2^{commit}'], capture_output=True, text=True)
    assert tag.stdout.strip() == published and version == (0, 1, 0), 'the baseline must be the published v0.1.0-alpha.2'
    assert compute_version.compute(ROOT, published) == '0.1.0' and update.parse(compute_version.compute(ROOT))


def ares_pin():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        ares = root / 'external/ares'
        (ares / 'nall').mkdir(parents=True)
        (ares / 'nall/a.hpp').write_bytes(b'int a;\n')
        lock = dict(revision='0' * 40)
        manifest = dict(revision=lock['revision'], files={'nall/a.hpp': adapt.blob(b'int a;\n')})
        (root / 'external/ares-source.json').write_text(json.dumps(manifest))
        saved = adapt.ROOT, adapt.ARES
        adapt.ROOT, adapt.ARES = root, ares
        try:
            assert hashlib.sha1(b'blob 7\0int a;\n').hexdigest() == manifest['files']['nall/a.hpp']
            adapt.verify_pin(lock)
            expect_error(lambda: adapt.verify_pin(dict(revision='1' * 40)), 'revision mismatch')
            (ares / 'nall/a.hpp').write_bytes(b'int b;\n')
            expect_error(lambda: adapt.verify_pin(lock), 'differs from the pinned revision')
            (ares / 'nall/a.hpp').write_bytes(b'int a;\n')
            (ares / 'nall/b.hpp').write_bytes(b'')
            expect_error(lambda: adapt.verify_pin(lock), 'added or missing')
        finally:
            adapt.ROOT, adapt.ARES = saved


def cmake_tools():
    from archive_cache import cached
    from package import PLATFORMS, cmake_destination

    tools = json.loads((ROOT / 'deps.lock.json').read_bytes())['release_tools']
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for platform in PLATFORMS:
            pin = tools[platform]['cmake']
            assert pin['version'] == '4.5.2'
            assert '/v4.5.2/cmake-4.5.2-' in pin['url']
            filename = pin['url'].rsplit('/', 1)[1]
            (root / filename).write_bytes(b'incomplete download')
            expect_error(lambda: cached(pin, root), 'cached archive hash mismatch')
            prefix = ('CMake.app', 'Contents') if platform.startswith('macos-') else ()
            module = ('share', 'cmake-4.5', 'Modules', 'CMake.cmake')
            assert cmake_destination(root, prefix + module, pin['version']) == root / 'tools/cmake' / Path(*module)
            assert cmake_destination(root, prefix + ('share', 'cmake-3.31', 'Modules', 'unused'), pin['version']) is None
            notice = ('doc', 'cmake', 'cmcppdap', 'NOTICE')
            assert cmake_destination(root, prefix + notice, pin['version']) == root / 'licenses/CMake/cmcppdap/NOTICE'


def qt_bootstrap():
    with tempfile.TemporaryDirectory() as directory:
        cache = Path(directory)
        kit = json.loads((ROOT / 'scripts/qt.lock.json').read_bytes())['kits']['windows-x64']
        # Keep the negative control offline on every host, including those with no extractor.
        archive = cache / next(iter(kit.values()))['url'].rsplit('/', 1)[1]
        archive.write_bytes(b'invalid')
        run = subprocess.run([sys.executable, str(ROOT / 'scripts/bootstrap_qt.py'), 'windows-x64',
                              '--root', str(cache / 'qt'), '--cache', str(cache), '--offline'],
                             capture_output=True, text=True)
        assert run.returncode and 'SHA-256 mismatch' in run.stderr, run
        assert not (cache / 'qt/windows-x64').exists()


def package_verifier():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        version = '0.1.0-alpha.2'
        files = {'VERSION': version + '\n', 'LICENSE': 'BSD', 'THIRD_PARTY_NOTICES.md': '', 'README.md': '',
                 'README.pt-BR.md': '', 'scripts/snes.py': '', 'deps.lock.json': (ROOT / 'deps.lock.json').read_text(encoding='utf-8'),
                 'scripts/update.py': '', 'scripts/archive_cache.py': '', 'scripts/bootstrap_cmake.py': '',
                 'scripts/bootstrap_llvm.py': '', 'scripts/windows_llvm.cmake': '', 'scripts/prepare_windows.py': '',
                 'launcher/probe.py': '',
                 'CMakeLists.txt': '', 'external/ares/LICENSE': 'ISC', 'external/ares-source.json': '{}'}
        files['scripts/qt.lock.json'] = (ROOT / 'scripts/qt.lock.json').read_text()
        qt_version = json.loads(files['scripts/qt.lock.json'])['version']
        sources = json.loads(files['deps.lock.json'])['release_tools']['qt_sources']
        files['licenses/Qt/SOURCES.txt'] = ''.join(f"{p['url']}\n  sha256 {p['sha256']}\n" for p in sources.values())
        for module in sources:
            files[f'licenses/Qt/{module}/LGPL-3.0-only.txt'] = 'license'
        for name, text in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, encoding='utf-8', newline='\n')

        def seal(qt=qt_version):
            manifest = dict(format=1, version=version, qt_version=qt, platform='linux-x64', bundled_tools={'cmake': '4.5.2'},
                            files={p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                                   for p in root.rglob('*') if p.is_file() and p.name != 'package-manifest.json'
                                   and '__pycache__' not in p.parts})
            (root / 'package-manifest.json').write_text(json.dumps(manifest))
        seal()
        # A self-consistent manifest can still omit the coprocessor database.
        expect_error(lambda: verify(root), 'Super Famicom/boards.bml')
        boards = root / 'external/ares/ares/System/Super Famicom/boards.bml'
        boards.parent.mkdir(parents=True)
        boards.write_bytes(b'board test\n')
        seal()
        expect_error(lambda: verify(root), 'tools/python/bin/python3')
        for name in ('tools/python/bin/python3', 'tools/cmake/bin/cmake', 'tools/ninja', 'snes-native', 'snes-native-ui'):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes(b'tool')
        seal()
        expect_error(lambda: verify(root), 'cmake-4.5/Modules/CMake.cmake')
        seal('0.0.0')
        expect_error(lambda: verify(root), 'Qt version differs from the lock')
        notice = root / 'licenses/Qt/SOURCES.txt'
        notice.write_text('incorrect source hashes')
        seal()
        expect_error(lambda: verify(root), 'mismatched Qt source')
        notice.write_text(files['licenses/Qt/SOURCES.txt'], encoding='utf-8')
        module = root / 'tools/cmake/share/cmake-4.5/Modules/CMake.cmake'
        module.parent.mkdir(parents=True)
        module.write_bytes(b'module')
        seal()
        # An internally consistent package still needs the target SDK and a linked launcher.
        expect_error(lambda: verify(root), 'tools/achievements/LICENSE-native-achievements.txt')
        assert 'lib/NativeAchievements.lib' in achievement_files('windows-arm64')
        assert 'lib/libNativeAchievements.a' in achievement_files('macos-x64')
        for name in achievement_files('linux-x64'):
            path = root / 'tools/achievements' / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'sdk')
        launcher = root / 'snes-native-ui'
        launcher.write_bytes(b'no adapter')
        seal()
        expect_error(lambda: verify(root), 'RetroAchievements adapter missing')
        launcher.write_bytes(b'RetroAchievements - sync failed')
        seal()
        verify(root)
        (root / 'scripts/__pycache__').mkdir()
        (root / 'scripts/__pycache__/snes.pyc').write_bytes(b'')
        verify(root)  # bytecode caches are not package content
        (root / 'LICENSE').write_text('changed')
        expect_error(lambda: verify(root), 'package file changed')
        (root / 'LICENSE').write_text('BSD')
        (root / 'Game (USA).sfc').write_bytes(b'')
        seal()
        expect_error(lambda: verify(root), 'user content')
        (root / 'Game (USA).sfc').unlink()
        (root / 'content/firmware').mkdir(parents=True)
        (root / 'content/firmware/ipl.txt').write_bytes(b'')
        seal()
        expect_error(lambda: verify(root), 'user content')
        (root / 'content/firmware/ipl.txt').unlink()
        seal()
        (root / 'extra.txt').write_text('')
        expect_error(lambda: verify(root), 'differ from the manifest')


def ares_export_covers_preparation():
    """Packages export only ARES_PATHS; every pinned file preparation reads must be among them,
    or coprocessor boards fail to prepare in an installed package."""
    import family, package
    ares = (ROOT / 'external/ares').resolve()
    for read in (family.ARES_BOARDS,):
        name = read.resolve().relative_to(ares).as_posix()
        assert any(name == p or name.startswith(p + '/') for p in package.ARES_PATHS), name


def ares_compile_semantics():
    """ares relies on wrapping signed arithmetic and no strict aliasing (its own build passes
    both everywhere); every compiler branch of the build must keep them."""
    text = (ROOT / 'CMakeLists.txt').read_text(encoding='utf-8')
    assert 'add_compile_options(/clang:-fwrapv /clang:-fno-strict-aliasing)' in text
    assert 'add_compile_options(-fwrapv -fno-strict-aliasing)' in text


def zip_archive():
    """Every ZIP entry has the fixed past timestamp; file bytes and Unix modes are kept."""
    import os, zipfile
    from package import archive, ZIP_TIME
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory) / 'package'
        (root / 'scripts').mkdir(parents=True)
        (root / 'CMakeLists.txt').write_bytes(b'project(x)\n')
        tool = root / 'scripts/tool.sh'
        tool.write_bytes(b'#!/bin/sh\n' * 1000)
        os.chmod(tool, 0o755)
        destination = Path(directory) / 'snes-native-0.0.0-test-linux-x64.zip'
        archive(root, destination)
        with zipfile.ZipFile(destination) as files:
            items = {i.filename: i for i in files.infolist()}
            assert set(items) == {'snes-native-0.0.0-test-linux-x64/CMakeLists.txt',
                                  'snes-native-0.0.0-test-linux-x64/scripts/tool.sh'}, items
            for name, item in items.items():
                assert item.date_time == ZIP_TIME, (name, item.date_time)
                assert files.read(name) == (root / name.split('/', 1)[1]).read_bytes()
            if os.name != 'nt':
                assert items['snes-native-0.0.0-test-linux-x64/scripts/tool.sh'].external_attr >> 16 & 0o777 == 0o755


if __name__ == '__main__':
    versions()
    computed_version()
    ares_pin()
    cmake_tools()
    qt_bootstrap()
    package_verifier()
    zip_archive()
    ares_export_covers_preparation()
    ares_compile_semantics()
    print('PASS: computed version, version channels, exported ares pin, pinned Qt and package verification')
