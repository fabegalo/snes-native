"""Adapter identity, original media bounds and offline secondary-code guards."""
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from content import inspect, sha
from family import ares_board, board_text, game_boy, necdsp_board, sufami, media_for
from codegen import generate
from contracts import cartridge


class FamilyContracts(unittest.TestCase):
    def test_bs_x_uses_actual_mcc_wiring(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'bsx.sfc'
            b = cartridge(kind=0xe5)
            b[0x7fb2:0x7fb6] = b'ZBSJ'
            b[0x7fda] = 0x33
            p.write_bytes(b)
            info, _ = inspect(p)
            self.assertEqual(info['profile'], 'bsx')
            self.assertEqual(info['sram_bytes'], 32768)
            self.assertTrue(info['battery_backed'])
            self.assertIn('processor identifier=MCC', board_text(info))
            self.assertIn('10-17:5000-5fff mask=0xf000', board_text(info))

    def test_dsp_boards_come_from_pinned_ares_and_need_firmware(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'dsp.sfc'
            for mapping, kind, expected in [('HiROM', 5, '00-1f,80-9f:6000-7fff mask=0xfff'),
                                            ('LoROM', 3, '30-3f,b0-bf:8000-ffff mask=0x3fff')]:
                b = cartridge(mapping, kind)
                b[(0xffd8 if mapping == 'HiROM' else 0x7fd8)] = 1 if kind == 5 else 0
                p.write_bytes(b)
                info, _ = inspect(p)
                self.assertEqual((info['profile'], info['executable_profile']), ('necdsp', True))
                self.assertEqual(info['battery_backed'], kind == 5)
                self.assertIn(expected, board_text(info))
                self.assertIn('processor architecture=uPD7725', board_text(info))
                with self.assertRaisesRegex(ValueError, 'dsp-firmware'):
                    media_for(info, SimpleNamespace())
                firmware = Path(d) / 'short.rom'
                firmware.write_bytes(bytes(6144))
                with self.assertRaisesRegex(ValueError, '8192'):
                    media_for(info, SimpleNamespace(dsp_firmware=firmware))

    def test_every_dsp_board_choice_wires_the_upd7725_in_pinned_ares(self):
        chosen = {necdsp_board(dict(mapping=m, sram_bytes=r, bytes=n))
                  for m in ('HiROM', 'LoROM') for r in (0, 2048) for n in (0x80000, 0x100000, 0x200000)}
        self.assertEqual(chosen, {'SHVC-1K0N-01', 'SHVC-1K1B-01', 'SHVC-1B0N-(02,03,10)', 'SHVC-1B5B-02',
                                  'SHVC-2B3B-01', None})
        for name in chosen - {None}:
            board = ares_board(name)
            self.assertIn('processor architecture=uPD7725', board)
            self.assertEqual(board.count('architecture=uPD7725'), 4, name)  # processor, program, data ROM, data RAM

    def test_super_fx_uses_pinned_gsu_board_and_work_ram(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'gsu.sfc'
            for kind, ext, ram, battery in [(0x13, None, 32768, False), (0x15, 6, 65536, True)]:
                b = cartridge(kind=kind)
                if ext:
                    b[0x7fda], b[0x7fbd] = 0x33, ext
                p.write_bytes(b)
                info, _ = inspect(p)
                self.assertEqual((info['profile'], info['executable_profile']), ('superfx', True))
                self.assertEqual((info['sram_bytes'], info['battery_backed']), (ram, battery))
                text = board_text(info)
                self.assertTrue(text.startswith('board: SUPERFX\n  processor architecture=GSU'))
                self.assertIn('70-71,f0-f1:0000-ffff', text)
                with self.assertRaisesRegex(ValueError, 'does not belong'):
                    media_for(info, SimpleNamespace(dsp_firmware=p))

    def test_sa1_uses_pinned_board_and_bw_ram(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'sa1.sfc'
            for kind, header_ram, board, battery in [(0x33, 0, 'board: SA1\n', False), (0x35, 3, 'memory type=RAM content=Save', True)]:
                b = cartridge(kind=kind)
                b[0x7fd5], b[0x7fd8] = 0x23, header_ram
                p.write_bytes(b)
                info, _ = inspect(p)
                self.assertEqual((info['profile'], info['executable_profile']), ('sa1', True))
                self.assertEqual((info['sram_bytes'], info['battery_backed']), (8192 if header_ram else 0, battery))
                text = board_text(info)
                self.assertIn(board, text)
                self.assertIn('processor architecture=W65C816S', text)
                self.assertIn('memory type=RAM content=Internal', text)

    def test_sgb1_and_sgb2_are_distinct(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'sgb.sfc'
            b = cartridge(kind=0xe3)
            p.write_bytes(b)
            first, _ = inspect(p)
            b[0x7fb2:0x7fb6] = b'042J'
            b[0x7fda] = 0x33
            p.write_bytes(b)
            second, _ = inspect(p)
            self.assertEqual((first['profile'], second['profile']), ('sgb1', 'sgb2'))
            with self.assertRaisesRegex(ValueError, 'SGB needs'):
                media_for(second, SimpleNamespace())

    def test_game_boy_color_only_and_unknown_mappers_are_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'gb.gb'
            b = bytearray(32768)
            b[0x143] = 0xc0
            p.write_bytes(b)
            with self.assertRaisesRegex(ValueError, 'CGB-only'):
                game_boy(p)
            b[0x143] = 0
            b[0x147] = 0xff
            b[0x14d] = (-sum(b[0x134:0x14d])-25)&255
            p.write_bytes(b)
            with self.assertRaisesRegex(ValueError, 'mapper'):
                game_boy(p)

    def test_combined_sufami_backup_is_normalized_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'backup.fig'
            base = bytearray(262144)
            base[:14] = b'BANDAI SFC-ADX'
            base[0x10:0x1e] = b'SFC-ADX BACKUP'
            game = bytearray(131072)
            game[:14] = b'BANDAI SFC-ADX'
            game[0x36] = 1
            game[0x37] = 1
            original = bytes(512) + bytes(base) * 4 + game
            p.write_bytes(original)
            meta, data = sufami(p)
            self.assertEqual(meta['payload_offset'], 1049088)
            self.assertEqual(meta['sha256'], sha(game))
            self.assertEqual(meta['source_sha256'], sha(original))
            self.assertEqual(meta['embedded_base_sha256'], sha(base))
            self.assertEqual(meta['ram_bytes'], 2048)
            self.assertEqual(data, game)
            self.assertEqual(p.read_bytes(), original)
            args = SimpleNamespace(slot_a=p)
            with self.assertRaisesRegex(ValueError, 'different adapter'):
                media_for({'profile': 'sufami-turbo', 'sha256': '0' * 64}, args)
            # Saves are keyed by media identity; one battery image in both slots would share a file.
            info = {'profile': 'sufami-turbo', 'sha256': sha(base)}
            with self.assertRaisesRegex(ValueError, 'both Sufami Turbo slots'):
                media_for(info, SimpleNamespace(slot_a=p, slot_b=p))
            self.assertEqual(set(media_for(info, SimpleNamespace(slot_a=p))), {'slot-a'})

    def test_secondary_rom_and_cb_are_bound_offline(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            p = root / 'cart.sfc'
            p.write_bytes(cartridge())
            info, rom = inspect(p)
            gb = bytes([0xcb, 0x7c]) * 16384
            meta = dict(sha256=sha(gb), source_sha256=sha(gb), bytes=len(gb), payload_offset=0, mapper='Linear', ram_bytes=0, battery=False)
            boot = bytes(256)
            boot_meta = dict(sha256=sha(boot), source_sha256=sha(boot), bytes=256, payload_offset=0)
            generate(info, rom, bytes(64), root / 'captures', root / 'out', {'gb-rom': (meta, gb), 'gb-boot': (boot_meta, boot)})
            code = (root / 'out/gb-guest.cpp').read_text()
            self.assertIn('SM83::native_cb_7c', code)
            self.assertIn('snn::gb_address(pc)', code)
            self.assertIn('sm83-fetch-guard', code)
            self.assertNotIn('instructionCB()', code)
            self.assertNotIn('switch(', code)

    def test_flash_requires_real_explicit_identity(self):
        with tempfile.TemporaryDirectory() as d:
            pack, metadata = Path(d) / 'pack.bs', Path(d) / 'flash.bml'
            pack.write_bytes(bytes(1048576))
            info = dict(profile='bsx')
            with self.assertRaisesRegex(ValueError, 'original chip identity'):
                media_for(info, SimpleNamespace(bs_flash=pack))
            metadata.write_text('flash\n  vendor: 0xb0\n  device: 0x66a8\n  serial: 0x123456\n')
            media = media_for(info, SimpleNamespace(bs_flash=pack, bs_flash_info=metadata))
            self.assertIn('bs-flash-info', media)
            metadata.write_text('wrong-root\n  vendor: 0xb0\n  device: 0x66a8\n  serial: 0x123456\n')
            with self.assertRaisesRegex(ValueError, 'single flash root'):
                media_for(info, SimpleNamespace(bs_flash=pack, bs_flash_info=metadata))


if __name__ == '__main__':
    unittest.main()
