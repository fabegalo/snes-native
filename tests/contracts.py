"""Small negative controls for content parsing, wiring and offline codegen."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from content import inspect, boards, sha
from codegen import generate


def cartridge(mapping='LoROM', kind=2):
    offset, size, mode = {'LoROM': (0x7fc0, 32768, 0x20), 'HiROM': (0xffc0, 65536, 0x21),
                          'ExHiROM': (0x40ffc0, 8 * 1024 * 1024, 0x25)}[mapping]
    b = bytearray(size)
    b[offset:offset + 21] = b'SNN CONTRACT FIXTURE'.ljust(21)
    b[offset + 0x15] = mode
    b[offset + 0x16] = kind
    b[offset + 0x18] = 1
    b[offset + 0x19] = 1
    b[offset + 0x1c:offset + 0x20] = bytes([0xcb, 0xed, 0x34, 0x12])
    b[offset + 0x3c:offset + 0x3e] = bytes([0, 0x80])
    return b


class Contracts(unittest.TestCase):
    def test_read_only_identity_and_copier_header(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'Unicode ç cart.smc'
            original = b'\0' * 512 + cartridge()
            p.write_bytes(original)
            meta, rom = inspect(p)
            self.assertEqual(p.read_bytes(), original)
            self.assertEqual(meta['copier_header_bytes'], 512)
            self.assertEqual(meta['sha256'], sha(rom))
            self.assertEqual(meta['header_checksum'], 0x1234)
            self.assertEqual(meta['reset_vector'], 0x8000)
            self.assertEqual(meta['sram_bytes'], 2048)

    def test_supported_mappings_and_unsupported_chips(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'cart.sfc'
            for mapping in ('LoROM', 'HiROM', 'ExHiROM'):
                p.write_bytes(cartridge(mapping))
                self.assertEqual(inspect(p)[0]['mapping'], mapping)
            p.write_bytes(cartridge(kind=0xf3))
            meta, _ = inspect(p)
            self.assertEqual(meta['coprocessor'], 'CX4')
            self.assertFalse(meta['executable_profile'])
            p.write_bytes(b'\0' * 32768)
            with self.assertRaises(ValueError):
                inspect(p)
            p.write_bytes(b'archive')
            with self.assertRaises(ValueError):
                inspect(p)

    def test_spc_patch_is_bound_to_the_captured_address(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            cart = root / 'cart.sfc'
            cart.write_bytes(cartridge())
            meta, rom = inspect(cart)
            image = bytearray(65536)
            image[0x300:0x308] = bytes.fromhex('28020801c5070301')
            (root / ('spc-' + sha(image) + '.bin')).write_bytes(image)
            out = root / 'out'
            generate(meta, rom, bytes(64), root, out)
            code = (out / 'spc-guest.cpp').read_text(encoding='utf-8')
            self.assertIn(f'{(0x307 << 8) | 3}ull,', code)
            self.assertNotIn(f'{(0x308 << 8) | 3}ull,', code)
            self.assertIn('snn::missing("spc",pc)', code)
            self.assertIn('smp.nativeFetch()!=e->byte', code)

    def test_aot_is_bound_to_address_and_input(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'cart.sfc'
            p.write_bytes(cartridge())
            meta, rom = inspect(p)
            out = Path(d) / 'out'
            capture = Path(d) / 'captures'
            capture.mkdir()
            generate(meta, rom, bytes(64), capture, out)
            code = (out / 'cpu-guest.cpp').read_text()
            self.assertIn(meta['sha256'], code)
            self.assertIn('snn::cpu_address(pc)', code)
            self.assertIn('cpu.nativeFetch()!=e->byte', code)
            self.assertNotIn('switch(', code)
            self.assertNotIn('instruction();', code)
            self.assertIn('snn::missing("cpu",pc)', code)
            bad = capture / ('spc-' + '0' * 64 + '.bin')
            bad.write_bytes(bytes(65536))
            with self.assertRaisesRegex(ValueError, 'capture hash mismatch'):
                generate(meta, rom, bytes(64), capture, out)

    def test_standard_wiring(self):
        self.assertIn('70-7d,f0-ff:0000-ffff', boards('LoROM', 2048, 524288))
        self.assertIn('70-7d,f0-ff:0000-7fff', boards('LoROM', 2048, 4194304))
        self.assertIn('6000-7fff mask=0xe000', boards('HiROM', 8192, 4194304))
        self.assertIn('base=0x400000', boards('ExHiROM', 8192, 8388608))
        self.assertIn('80-bf:8000-ffff mask=0xc00000', boards('ExHiROM', 8192, 8388608))

    def test_region_and_distinct_hardware_do_not_inherit_support(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'cart.sfc'
            b = cartridge(kind=1)
            b[0x7fc0 + 0x19] = 11
            p.write_bytes(b)
            meta, _ = inspect(p)
            self.assertEqual(meta['region'], 'NTSC-ROC')
            self.assertFalse(meta['executable_profile'])
            self.assertFalse(meta['battery_backed'])
            b = cartridge() + bytes(262144 - 32768)
            b[:len(b'BANDAI SFC-ADX')] = b'BANDAI SFC-ADX'
            p.write_bytes(b)
            meta, _ = inspect(p)
            self.assertEqual(meta['coprocessor'], 'Sufami Turbo')
            self.assertTrue(meta['executable_profile'])


class PreparationTests(unittest.TestCase):
    def test_partial_or_corrupt_preparation_is_a_cache_miss(self):
        import snes
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stamp, exe, board = (root / name for name in ('manifest.json', 'machine', 'boards.bml'))
            identity = {'variants': [('ram.bin', 'hash')]}
            def matches():
                return snes.cache_matches(stamp, exe, identity)

            self.assertFalse(matches())
            for invalid in (b'{', b'\xff', b'[]', b'null'):
                stamp.write_bytes(invalid)
                self.assertFalse(matches())
            snes.write_json(stamp, dict(identity=identity, executable_sha256=sha(b'bin'),
                                        boards_sha256=sha(b'board')))
            exe.write_bytes(b'bin')
            self.assertFalse(matches())
            board.write_bytes(b'board')
            self.assertTrue(matches())
            self.assertFalse(snes.cache_matches(stamp, exe, {'variants': []}))
            board.write_bytes(b'bad')
            self.assertFalse(matches())
            board.write_bytes(b'board')
            exe.write_bytes(b'bad')
            self.assertFalse(matches())
            exe.unlink()
            self.assertFalse(matches())

    def test_optional_achievement_sdk_changes_native_identity(self):
        from unittest.mock import patch
        from pathlib import Path
        import snes as pipeline
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp)
            cache = build / 'CMakeCache.txt'
            self.assertEqual(pipeline.achievement_inputs(build), {})
            cache.write_text('NativeAchievements_DIR:PATH=NativeAchievements_DIR-NOTFOUND\n')
            with patch.object(pipeline, 'os') as platform:
                platform.name = 'nt'
                self.assertEqual(pipeline.achievement_inputs(build), {})
                sdk = build / 'local SDK'
                (sdk / 'lib').mkdir(parents=True)
                cache.write_text(f'NativeAchievements_DIR:UNINITIALIZED={sdk}\n', encoding='utf-8')
                (sdk / 'native_achievements.hpp').write_bytes(b'header')
                with self.assertRaises(FileNotFoundError):
                    pipeline.achievement_inputs(build)
                library = sdk / 'lib/NativeAchievements.lib'
                library.write_bytes(b'first')
                original = pipeline.achievement_inputs(build)
                library.write_bytes(b'updated')
                self.assertNotEqual(original, pipeline.achievement_inputs(build))
                install = build / 'New install'
                install.mkdir()
                (install / 'package-manifest.json').write_text('{}')
                with patch.object(pipeline, 'ROOT', install):
                    # An incomplete install may never silently use the developer SDK.
                    with self.assertRaises(FileNotFoundError):
                        pipeline.achievement_inputs(build)
                    bundled = install / 'tools/achievements'
                    bundled.parent.mkdir()
                    sdk.rename(bundled)
                    cache.unlink()
                    self.assertNotEqual(original, pipeline.achievement_inputs(build))
                    self.assertEqual(pipeline.package_options(build),
                                     ['-DNativeAchievements_DIR:PATH=' + bundled.as_posix()])
                    cache.write_text('CMAKE_PROJECT_NAME:STATIC=another-project\n')
                    with self.assertRaises(ValueError):
                        pipeline.package_options(build)
                    cache.write_text('CMAKE_PROJECT_NAME:STATIC=snes-native\n'
                                     f'CMAKE_HOME_DIRECTORY:INTERNAL={build}\nNativeAchievements_DIR:PATH={sdk}\n',
                                     encoding='utf-8')
                    self.assertIn('--fresh', pipeline.package_options(build))
                    self.assertNotEqual(original, pipeline.achievement_inputs(build))
                platform.name = 'posix'
                with patch.object(pipeline, 'ROOT', install):
                    with self.assertRaises(FileNotFoundError):
                        pipeline.achievement_inputs(build)
                    archive = bundled / 'lib/libNativeAchievements.a'
                    archive.write_bytes(b'posix')
                    identity = pipeline.achievement_inputs(build)
                    self.assertIn('lib/libNativeAchievements.a', identity)
                    archive.write_bytes(b'changed')
                    self.assertNotEqual(identity, pipeline.achievement_inputs(build))

    def test_competing_builder_cannot_reconfigure_the_same_tree(self):
        from snes import build_lock

        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp) / 'build'
            command = [sys.executable, '-c',
                       'from snes import build_lock; from pathlib import Path; import sys\n'
                       'with build_lock(Path(sys.argv[1])): pass', str(build)]
            with build_lock(build):
                result = subprocess.run(command, cwd=sys.path[0], capture_output=True, text=True, timeout=60)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('Cannot lock', result.stderr)
            with build_lock(build):
                pass


if __name__ == '__main__':
    unittest.main()
