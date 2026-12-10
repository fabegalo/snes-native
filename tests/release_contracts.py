"""Release contracts without games, firmware or network: version/channel ordering, the
exported ares pin check and the package verifier's refusals."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import adapt  # noqa: E402
import update  # noqa: E402
from verify_package import verify  # noqa: E402


def expect_error(function, text):
    try:
        function()
    except ValueError as error:
        assert text in str(error), error
    else:
        raise AssertionError('expected refusal: ' + text)


def versions():
    version = (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
    assert update.parse(version), 'VERSION must be MAJOR.MINOR.PATCH[-alpha|beta|rc.N]'
    order = ['0.1.0-alpha.1', '0.1.0-alpha.2', '0.1.0-beta.1', '0.1.0-rc.1', '0.1.0', '0.1.1-alpha.1', '0.2.0']
    assert sorted(order, key=update.parse) == order
    assert [update.channel(v) for v in ('1.0.0-alpha.3', '1.0.0-beta.1', '1.0.0-rc.2', '1.0.0')] == ['alpha', 'beta', 'beta', 'stable']
    assert update.parse('v1.2') is None and update.parse('1.0.0-dev.1') is None
    releases = [dict(tag_name='v0.1.0-alpha.3', html_url='a'), dict(tag_name='v0.1.0-beta.1', html_url='b'),
                dict(tag_name='v0.2.0', draft=True), dict(tag_name='nightly'), dict(tag_name='v0.0.9', html_url='s')]
    assert update.newest(releases, '0.1.0-alpha.1', 'alpha')[0]['version'] == '0.1.0-beta.1'
    assert update.newest(releases, '0.1.0-alpha.1', 'beta') == (dict(version='0.1.0-beta.1', channel='beta', url='b', published_at=''), True)
    latest, available = update.newest(releases, '0.1.0-alpha.1', 'stable')
    assert latest['version'] == '0.0.9' and not available, 'an older stable is not an update'
    assert update.newest([], '0.1.0', 'stable') == (None, False)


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


def package_verifier():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        version = (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
        files = {'VERSION': version + '\n', 'LICENSE': 'BSD', 'THIRD_PARTY_NOTICES.md': '', 'README.md': '',
                 'README.pt-BR.md': '', 'scripts/snes.py': '', 'scripts/update.py': '', 'launcher/probe.py': '',
                 'CMakeLists.txt': '', 'external/ares/LICENSE': 'ISC', 'external/ares-source.json': '{}'}
        for name, text in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, encoding='utf-8', newline='\n')

        def seal():
            manifest = dict(format=1, version=version, platform='linux-x64',
                            files={p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                                   for p in root.rglob('*') if p.is_file() and p.name != 'package-manifest.json'
                                   and '__pycache__' not in p.parts})
            (root / 'package-manifest.json').write_text(json.dumps(manifest))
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


if __name__ == '__main__':
    versions()
    ares_pin()
    package_verifier()
    print('PASS: version channels, exported ares pin and package verification')
