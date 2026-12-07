"""Static writable-code preparation, including guarded variants never executed before."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from ram_aot import constant_writes, upload_blocks, discover, game_boy_writes


class WritableCodeContracts(unittest.TestCase):
    def test_constructed_call_and_return_are_known_before_execution(self):
        program = bytes.fromhex('e230a9228d3d17a9608d4117')
        writes, _ = constant_writes({'profile': 'cartridge', 'mapping': 'LoROM'}, {'rom': program})
        self.assertIn((0x173d, 0x22), writes)
        self.assertIn((0x1741, 0x60), writes)
        # A load from mutable memory must not be treated as a constant producer.
        writes, _ = constant_writes({}, {'rom': bytes.fromhex('e220a922ad00018d3d17')})
        self.assertNotIn((0x173d, 0x22), writes)

    def test_long_writes_distinguish_banks_and_widths(self):
        program = bytes.fromhex('c230a9606b8f00207f')
        writes, _ = constant_writes({}, {'rom': program})
        self.assertIn((0x12000, 0x60), writes)
        self.assertIn((0x12001, 0x6b), writes)
        self.assertNotIn((0x2000, 0x60), writes)

    def test_generated_routine_loop_is_unrolled_offline(self):
        # Constant code writes with indexed destinations and a computed operand.
        code = bytes.fromhex('c238a20600a01000a98d009f00207f9838e90400a8cacaca10eee220a96b8f09207f')
        writes, _ = constant_writes({}, {'rom': code})
        for offset in (0x12000, 0x12003, 0x12006):
            self.assertIn((offset, 0x8d), writes)
        self.assertIn((0x12009, 0x6b), writes)

    def test_constant_block_move_uses_original_rom_mapping(self):
        rom = bytearray(32768)
        code = bytes.fromhex('c230a20281a00020a90300547e80')
        rom[:len(code)] = code
        rom[0x102:0x106] = bytes.fromhex('a955606b')
        writes, copies = constant_writes({'profile': 'cartridge', 'mapping': 'LoROM'}, {'rom': bytes(rom)})
        self.assertTrue(copies)
        for n, byte in enumerate(bytes.fromhex('a955606b')):
            self.assertIn((0x2000+n, byte), writes)

    def test_complete_upload_stream_preserves_destinations_and_rejects_truncation(self):
        code, next_code = bytes(range(32)), bytes(range(32, 64))
        stream = b'\x20\x00\x00\x02' + code + b'\x20\x00\x20\x02' + next_code + b'\x00\x00\x01\x02'
        found = upload_blocks(stream)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][1], 0x201)
        self.assertEqual(found[0][2], [(0x200, code), (0x220, next_code)])
        self.assertEqual(upload_blocks(stream[:-1]), [])
        self.assertEqual(upload_blocks(stream[:-2] + b'\xff\xff'), [])

    def test_analysis_does_not_claim_unknown_programs_are_complete(self):
        _, _, report = discover({'profile': 'cartridge'}, bytes(128), {})
        self.assertFalse(report['complete'])
        self.assertEqual(report['spc_uploads'], [])

    def test_sm83_literal_hram_code_is_prepared_from_original_bytes(self):
        data = bytes.fromhex('3e55e0803ec9e081')
        images = game_boy_writes({'gb-rom': ({}, data)})
        self.assertIn((14, 0, b'\x55'), images)
        self.assertIn((14, 1, b'\xc9'), images)
        self.assertEqual(game_boy_writes({'gb-rom': ({}, bytes.fromhex('3e557ee080'))}), [])

    def test_upload_blocks_can_have_gaps_without_preparing_the_holes(self):
        stream = b''.join(size.to_bytes(2, 'little') + base.to_bytes(2, 'little') + b'\x60'*size
                          for size, base in [(32, 0x500), (32, 0x5570), (32, 0x1360)])
        stream += bytes.fromhex('00000005')
        found = upload_blocks(stream)
        self.assertEqual(len(found), 1)
        self.assertEqual([base for base, _ in found[0][2]], [0x500, 0x5570, 0x1360])

    def test_port_uploader_is_followed_with_constant_pointer_and_length(self):
        rom = bytearray(65536)
        main = bytes.fromhex('e220c210a20080864ca9c0854ea20300864fa940eba905200020')
        rom[0x1000:0x1000+len(main)] = main
        prefix = bytes.fromhex('08e220ebaaa90418654c854c9002e64da00000')
        loop = bytes.fromhex('ad40214500d0f9b74c8d41218e4221a9008d4021e8c8c44f')
        branch = bytes([0xd0, (-len(loop)-2) & 255])
        body = prefix + loop + branch + bytes.fromhex('2860')
        rom[0x2000:0x2000+len(body)] = body
        rom[0x8004:0x8007] = bytes.fromhex('cd006f')
        transferred = set()
        constant_writes({'profile': 'cartridge', 'mapping': 'HiROM'}, {'rom': bytes(rom)}, transferred)
        for n, byte in enumerate(bytes.fromhex('cd006f')):
            self.assertIn((0x540+n, byte), transferred)


if __name__ == '__main__':
    unittest.main()
