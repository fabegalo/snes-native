"""Static writable-code preparation, including guarded variants never executed before."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from ram_aot import constant_writes, upload_blocks, discover, game_boy_writes, ram_offset


class WritableCodeContracts(unittest.TestCase):
    def test_capture_routing_for_writable_code(self):
        from codegen import captures_from
        from content import sha
        from ram_aot import GSU_CACHE, SA1_IRAM

        # Both the S-CPU and SA-1 execute through the WDC65816 operation table.
        groups = ((2, 3, 4, 5, 8, 9, SA1_IRAM), (13, 14, 15), (GSU_CACHE,))
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for group in groups:
                for kind in group:
                    data = bytes([kind])
                    (root / f'memory-{kind}-00000000-{sha(data)}.bin').write_bytes(data)
            cpu, spc, gb, gsu, _ = captures_from(root)
            self.assertEqual(spc, [])
            for images, expected in zip((cpu, gb, gsu), groups):
                self.assertCountEqual(images, [(kind, 0, bytes([kind])) for kind in expected])

    def test_mcc_power_on_download_ram_candidates(self):
        info = {'profile': 'bsx'}
        writes, _ = constant_writes(info, {'rom': bytes.fromhex('e220a96b8f000170')})
        self.assertIn((4, 0x100, 0x6b), writes)
        self.assertEqual(ram_offset(info, 0x77, 0xffff), (4, 0x7ffff))
        self.assertEqual(ram_offset(info, 0x20, 0x6000), ram_offset(info, 0x74, 0))
        self.assertEqual(ram_offset(info, 0x3f, 0x7fff), (4, 0x7ffff))
        for bank, address in [(0x78, 0), (0xf0, 0), (0x20, 0x8000)]:
            self.assertIsNone(ram_offset(info, bank, address))

    def test_constructed_call_and_return_are_known_before_execution(self):
        program = bytes.fromhex('e230a9228d3d17a9608d4117')
        writes, _ = constant_writes({'profile': 'cartridge', 'mapping': 'LoROM'}, {'rom': program})
        self.assertIn((2, 0x173d, 0x22), writes)
        self.assertIn((2, 0x1741, 0x60), writes)
        # A load from mutable memory must not be treated as a constant producer.
        writes, _ = constant_writes({}, {'rom': bytes.fromhex('e220a922ad00018d3d17')})
        self.assertNotIn((2, 0x173d, 0x22), writes)

    def test_long_writes_distinguish_banks_and_widths(self):
        program = bytes.fromhex('c230a9606b8f00207f')
        writes, _ = constant_writes({}, {'rom': program})
        self.assertIn((2, 0x12000, 0x60), writes)
        self.assertIn((2, 0x12001, 0x6b), writes)
        self.assertNotIn((2, 0x2000, 0x60), writes)

    def test_generated_routine_loop_is_unrolled_offline(self):
        # Constant code writes with indexed destinations and a computed operand.
        code = bytes.fromhex('c238a20600a01000a98d009f00207f9838e90400a8cacaca10eee220a96b8f09207f')
        writes, _ = constant_writes({}, {'rom': code})
        for offset in (0x12000, 0x12003, 0x12006):
            self.assertIn((2, offset, 0x8d), writes)
        self.assertIn((2, 0x12009, 0x6b), writes)

    def test_reset_direct_page_and_data_bank_stores(self):
        info = {'profile': 'cartridge', 'mapping': 'HiROM'}
        # SEP; LDA #imm; STA dp. A later TCD must still relocate direct stores.
        code = bytes.fromhex('e220a95c854ac220a900125be220a96b854b')
        writes, _ = constant_writes(info, {'rom': code})
        self.assertIn((2, 0x4a, 0x5c), writes)
        self.assertIn((2, 0x124b, 0x6b), writes)
        # Unequal high/low bytes catch reversed PEA order. DBR never affects direct stores.
        code = bytes.fromhex('f42a7f ab ab c230 a2446b 8e20a3 8622')
        writes, _ = constant_writes(info, {'rom': code})
        self.assertIn((2, 0x1a320, 0x44), writes)
        self.assertIn((2, 0x1a321, 0x6b), writes)
        self.assertIn((2, 0x22, 0x44), writes)
        self.assertNotIn((2, 0x10022, 0x44), writes)
        for prefix in ('f42a7fab', 'f42a7fababab'):
            writes, _ = constant_writes(info, {'rom': bytes.fromhex(prefix)+code[5:]})
            self.assertNotIn((2, 0x1a320, 0x44), writes)

        # A pull without a known stack value preserves prior low WRAM candidates.
        writes, _ = constant_writes(info, {'rom': bytes.fromhex('a9a3ab8d1d08')})
        self.assertIn((2, 0x81d, 0xa3), writes)

    def test_constant_block_move_uses_original_rom_mapping(self):
        rom = bytearray(32768)
        code = bytes.fromhex('c230a20281a00020a90300547e80')
        rom[:len(code)] = code
        rom[0x102:0x106] = bytes.fromhex('a955606b')
        writes, copies = constant_writes({'profile': 'cartridge', 'mapping': 'LoROM'}, {'rom': bytes(rom)})
        self.assertTrue(copies)
        for n, byte in enumerate(bytes.fromhex('a955606b')):
            self.assertIn((2, 0x2000+n, byte), writes)

    def test_wram_dma_through_a_called_routine_places_rom_bytes(self):
        # Caller: REP #$20; SEP #$10; direct-page arguments (WMADD $7E:C100, source $00:9000),
        # size $0100 in A, then JSL to a routine that programs channel 0 and writes $420B.
        caller = bytes.fromhex('c220e210a900c18520a07e8422a9009085' '23a0008425a90001' '22008100db')
        routine = bytes.fromhex('8d0543a5208d8121a4228c8321a900808d0043a5238d0243a4258c0443a0018c0b426b')
        rom = bytearray(65536)
        rom[:len(caller)] = caller
        rom[0x100:0x100+len(routine)] = routine
        payload = bytes((n*7+3) & 255 for n in range(256))
        rom[0x1000:0x1100] = payload
        info = {'profile': 'cartridge', 'mapping': 'LoROM'}
        writes, copies = constant_writes(info, {'rom': bytes(rom)})
        for n, byte in enumerate(payload):
            self.assertIn((2, 0xc100+n, byte), writes)
        self.assertIn(dict(source='rom', instruction_offset=0x100+len(routine)-4, bytes=256, via='dma'), copies)
        # Mode 1 alternates $2180/$2181, so it rewrites WMADD: no destination is known.
        rom[0x100+14] = 0x01  # LDA #$8001 -> DMAP 1, BBAD $80
        writes, copies = constant_writes(info, {'rom': bytes(rom)})
        self.assertNotIn((2, 0xc100, payload[0]), writes)
        self.assertFalse([c for c in copies if c.get('via') == 'dma'])

    def test_indexed_rom_copy_and_absolute_load_reach_adapter_and_cartridge_ram(self):
        # PHP; REP #$30; LDX #$0006; LDA $80C010,X; STA $105004,X; DEX; DEX; BPL; PLP
        rom = bytearray(32768)
        copy = bytes.fromhex('08c230a20600bf10c0809f045010caca10f428')
        stub = bytes.fromhex('c220ad20c08f005010')  # LDA $C020 (DBR=PBR); STA $105000
        rom[:len(copy)] = copy
        rom[0x100:0x100+len(stub)] = stub
        rom[0x4010:0x4018] = bytes.fromhex('5c00c2805c10c280')
        rom[0x4020:0x4022] = bytes.fromhex('6b08')
        writes, _ = constant_writes({'profile': 'bsx'}, {'rom': bytes(rom)})
        for n, byte in enumerate(bytes.fromhex('5c00c2805c10c280')):
            self.assertIn((3, 0x4+n, byte), writes)
        self.assertIn((3, 0, 0x6b), writes)
        # Bank $11 is the second 4 KiB SRAM page; ordinary cartridges have no such RAM.
        self.assertEqual(ram_offset({'profile': 'bsx'}, 0x11, 0x5001), (3, 0x1001))
        self.assertIsNone(ram_offset({'profile': 'cartridge', 'mapping': 'LoROM', 'sram_bytes': 0}, 0x70, 0))
        info = {'profile': 'cartridge', 'mapping': 'LoROM', 'sram_bytes': 2048, 'bytes': 0x80000}
        self.assertEqual(ram_offset(info, 0x70, 0x0801), (3, 1))
        self.assertEqual(ram_offset({**info, 'mapping': 'HiROM'}, 0x30, 0x6002), (3, 2))
        # Mutable-RAM sources stay unknown.
        writes, _ = constant_writes({'profile': 'bsx'}, {'rom': bytes.fromhex('c230a20600bd00109f045010')})
        self.assertFalse(any(kind == 3 for kind, _, _ in writes))

    def test_super_fx_ram_and_cpu_written_cache_are_prepared(self):
        info = {'profile': 'superfx', 'mapping': 'LoROM', 'sram_bytes': 32768, 'bytes': 65536}
        self.assertEqual(ram_offset(info, 0x71, 0x0002), (3, 2))
        self.assertEqual(ram_offset(info, 0x00, 0x6001), (3, 1))
        self.assertIsNone(ram_offset(info, 0x72, 0))
        # REP #$30; LDX #$8100; LDY #$3100; LDA #$0001; MVN $00,$00 -> two cache window bytes.
        rom = bytearray(65536)
        code = bytes.fromhex('c230a20081a00031a90100540000')
        rom[:len(code)] = code
        rom[0x100:0x102] = bytes.fromhex('a077')
        cpu, _, _ = discover(info, bytes(rom), {})
        cache = {(offset, data) for kind, offset, data in cpu if kind == 16}
        # Every CBR alignment holds the guarded bytes; holes are not filled.
        for cbr in range(0, 512, 16):
            self.assertIn((cbr, bytes.fromhex('a077')), cache)
        self.assertEqual(len(cache), 32)

    def test_sa1_low_window_is_a_candidate_for_both_processors(self):
        info = {'profile': 'sa1', 'mapping': 'LoROM', 'sram_bytes': 8192}
        # A 16-bit long store crosses the end of the SA-1 low I-RAM window.
        code = bytes.fromhex('c220a912348fff0780')
        writes, _ = constant_writes(info, {'rom': code})
        self.assertTrue({(2, 0x7ff, 0x12), (2, 0x800, 0x34), (18, 0x7ff, 0x12)} <= writes)
        self.assertNotIn((18, 0x800, 0x34), writes)
        for profile, bank in [('sa1', 0x7e), ('cartridge', 0x80)]:
            writes, _ = constant_writes(dict(info, profile=profile), {'rom': code[:-1] + bytes([bank])})
            self.assertIn((2, 0x7ff, 0x12), writes)
            self.assertFalse(any(kind == 18 for kind, _, _ in writes))

        # MVN from ROM to low memory must retain both physical destinations.
        rom = bytearray(0x102)
        code = bytes.fromhex('c230a20081a02001a90100540000')
        rom[:len(code)] = code
        rom[0x100:] = bytes.fromhex('ea6b')
        writes, _ = constant_writes(info, {'rom': bytes(rom)})
        for kind in (2, 18):
            self.assertTrue({(kind, 0x120, 0xea), (kind, 0x121, 0x6b)} <= writes)

    def test_sa1_iram_and_bw_ram_follow_the_power_on_mmc(self):
        info = {'profile': 'sa1', 'mapping': 'LoROM', 'sram_bytes': 8192, 'bytes': 0x400000}
        self.assertEqual(ram_offset(info, 0x00, 0x3005), (18, 5))
        self.assertEqual(ram_offset(info, 0x41, 0x0003), (3, 3))
        self.assertEqual(ram_offset(info, 0x80, 0x6004), (3, 4))
        self.assertEqual(ram_offset(info, 0x00, 0x0005), (2, 5))  # S-CPU view: WRAM, not SA-1 I-RAM
        # S-CPU MVN from bank $80 (MMC EB = 2: the third MiB) into I-RAM.
        rom = bytearray(0x400000)
        code = bytes.fromhex('c230a20080a00030a90100540080')
        rom[:len(code)] = code
        rom[0x200000:0x200002] = bytes.fromhex('a95a')
        cpu, _, _ = discover(info, bytes(rom), {})
        self.assertIn((18, 0, bytes.fromhex('a95a')), cpu)

    def test_split_spc_upload_requires_a_unique_complete_continuation(self):
        code = bytes.fromhex('20cd7fbd') + bytes(range(28))
        blocks = [(0x412, code), (0x830, b'\xf1'*23), (0x923, b'\xfa'*90)]
        stream = b''.join(len(b).to_bytes(2, 'little') + addr.to_bytes(2, 'little') + b
                          for addr, b in blocks) + bytes.fromhex('00001204')
        for split in (18, 85):
            start = 0x8000-split
            head = b'\xff'*start + stream[:split]
            tail = stream[split:]
            rom = head + b'\xff'*0x8000 + tail
            self.assertEqual(upload_blocks(rom), [(start, 0x412, blocks)])
            self.assertEqual(upload_blocks(rom[:-1]), [])
            self.assertEqual(upload_blocks(rom[:-2]+b'\x13\x04'), [])
            self.assertEqual(upload_blocks(rom.ljust(0x18000, b'\xff') + tail), [])
            self.assertEqual(upload_blocks(head+tail), [(start, 0x412, blocks)])

    def test_single_spc_block_needs_stack_setup_and_exact_terminator(self):
        for base, lead in ((0x320, b''), (0x4191, bytes.fromhex('8f00f48f00f520'))):
            code = lead + bytes.fromhex('cd82bd') + bytes(range(32))
            entry = base.to_bytes(2, 'little')
            header = len(code).to_bytes(2, 'little') + entry
            stream = header + code + b'\0\0' + entry
            self.assertEqual(upload_blocks(b'\xff' + stream), [(1, base, [(base, code)])])
            self.assertEqual(upload_blocks(stream[:-1]), [])
            self.assertEqual(upload_blocks(stream[:-2] + (base+1).to_bytes(2, 'little')), [])
            self.assertEqual(upload_blocks(stream.replace(b'\xbd', b'\0')), [])
            self.assertEqual(upload_blocks(stream.replace(entry, b'\xf8\xff')), [])
            self.assertEqual(upload_blocks(stream.replace(entry, b'\xf0\0')), [])
            self.assertEqual(upload_blocks(header + bytes(len(code)) + b'\0\0' + entry + code), [])

    def test_bootstrap_must_be_followed_by_complete_driver_at_same_base(self):
        header = bytes.fromhex('20000003')
        end = bytes.fromhex('00000003')
        loader = header + bytes(range(32)) + end
        driver = header + bytes.fromhex('cdffbd') + bytes(29) + end
        self.assertEqual([off for off, _, _ in upload_blocks(loader+driver)], [0, len(loader)])
        self.assertEqual(upload_blocks(loader+driver[:-1]), [])
        self.assertEqual(upload_blocks(loader+driver.replace(b'\xbd', b'\0')), [])
        relocated = driver.replace(b'\0\x03', b'\0\x04')
        self.assertEqual([off for off, _, _ in upload_blocks(loader+relocated)], [len(loader)])

    def test_captured_indexed_copy_requires_known_source_and_reachable_store(self):
        from ram_aot import captured_bootstraps, spc_loader_writes
        copy = bytes.fromhex('cd00f51004afc80490f85f0000') + bytes(3) + bytes.fromhex('6f010203')
        def relocated(code):
            entries = captured_bootstraps([bytes(0x400) + code])
            return spc_loader_writes(entries, (), bootstrap=True)[0]

        self.assertEqual(relocated(copy),
                         {(base+i, b) for base in (0, 0x100) for i, b in enumerate(copy[-4:])})
        self.assertFalse(relocated(copy[:16]))
        self.assertFalse(relocated(copy[:5]+bytes.fromhex('6faf')+copy[7:]))
        self.assertFalse(relocated(copy[:5]))

    def test_masked_local_spc_stores_only_emit_narrow_guarded_variants(self):
        from ram_aot import spc_local_patches
        def image(code):
            return bytes(0x340) + bytes.fromhex(code)

        code = '2803 c401 1c 0810 c54b03 00 12'
        self.assertEqual(spc_local_patches([image(code)]),
                         [(0x34b, 0x10), (0x34b, 0x14), (0x34b, 0x16)])
        self.assertEqual(spc_local_patches([image('2804 5c 4801 c54803 01')]), [(0x348, 3)])
        for bad in (code.replace('2803', '28ff'), code.replace('c401', 'e401'),
                    code.replace('c54b03', 'c54b01'), code.replace('12', '7f'),
                    code.replace('4b03', '4003'), code[:-2], '28', '2801c504'):
            self.assertFalse(spc_local_patches([image(bad)]))

    def test_paired_bootstrap_relocates_known_bytes_before_any_handshake(self):
        from ram_aot import spc_loader_writes
        # X=0, copy four bytes via indexed reads and post-increment stores.
        copy = bytes.fromhex('cd00f51003afc80490f85f0000') + bytes(3) + bytes.fromhex('6f010203')
        header = len(copy).to_bytes(2, 'little') + bytes.fromhex('0003')
        end = bytes.fromhex('00000003')
        driver = header + bytes.fromhex('cdffbd') + bytes(len(copy)-3) + end
        _, spc, report = discover({'profile': 'cartridge'}, header+copy+end+driver, {})
        prepared = {(base+n, value) for base, data in spc for n, value in enumerate(data)}
        self.assertEqual(report['spc_bootstrap_analysis']['entries'], 1)
        self.assertEqual({(n, v) for n, v in prepared if n < 0x200},
                         {(base+i, b) for base in (0, 0x100) for i, b in enumerate(copy[-4:])})
        # Unknown loads and writes into the I/O page cannot introduce code.
        for code in ('cd00e50005af', '20cdffe872af', '20e8ffaf'):
            found, _ = spc_loader_writes([(0x300, bytes.fromhex(code))], (), bootstrap=True)
            self.assertFalse(found)
        _, complete = spc_loader_writes([(0x300, copy)], (), step_budget=2, bootstrap=True)
        self.assertFalse(complete)

    def test_sparse_pair_needs_internal_jump_to_stack_setup(self):
        head = bytes.fromhex('300000045f2804') + bytes(37) + bytes.fromhex('20cd91bd') + bytes(4)
        tail = bytes.fromhex('10000009') + bytes(16) + bytes.fromhex('00000004')
        self.assertEqual(upload_blocks(head+tail), [(0, 0x400, [(0x400, head[4:]), (0x900, bytes(16))])])
        self.assertEqual(upload_blocks(head+tail[:-1]), [])
        self.assertEqual(upload_blocks(head+tail[:-2]+b'\x01\x04'), [])
        self.assertEqual(upload_blocks(head.replace(b'\x28', b'\x30')+tail), [])
        self.assertEqual(upload_blocks(head.replace(b'\xbd', b'\0')+tail), [])

    def test_jump_to_later_code_chunk_rejects_gaps_and_data(self):
        def block(base, size):
            return size.to_bytes(2, 'little') + base.to_bytes(2, 'little') + bytes([0x6f])*size

        code = block(0x298, 32) + block(0x2b8, 32) + block(0x2d8, 14)
        stream = code + block(0x580, 28) + block(0x2e6, 16)
        self.assertEqual(upload_blocks(stream+block(0x2e5, 0))[0][1], 0x2e5)
        for target in (0x297, 0x2e6, 0x400, 0x580):
            self.assertEqual(upload_blocks(stream+block(target, 0)), [])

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

    def test_uploaded_spc_loader_receives_later_handshakes_offline(self):
        # The IPL receives a small driver loader; that loader, not the IPL, then
        # places two-byte handshakes at a destination taken from the ports.
        loader = bytes.fromhex('203ef4d0fcbaf5da008d003ef4d0fce4f5d700fce4f6d700fc2ff0')
        cpu = bytes.fromhex('c220e210a900028d4221a9cc018d4021a200'
                            'bf008100a88c41218e4021e8e0' + f'{len(loader):02x}' + 'd0f0'
                            'e88a8d4021'
                            'a900038d4121a2018e4021'
                            'a9aabb8d4121a2028e4021'
                            'a9ccdd8d4121a2038e402180fe')
        rom = bytearray(32768)
        rom[:len(cpu)] = cpu
        rom[0x100:0x100+len(loader)] = loader
        info = {'profile': 'cartridge', 'mapping': 'LoROM'}
        _, spc, report = discover(info, bytes(rom), {})
        prepared = {(base+n, byte) for base, block in spc for n, byte in enumerate(block)}
        for n, byte in enumerate(bytes.fromhex('aabbccdd')):
            self.assertIn((0x300+n, byte), prepared)
        self.assertEqual(report['spc_loader_analysis']['entries'], 1)
        # Without the uploaded loader nothing determines where those bytes go.
        rom[0x100:0x100+len(loader)] = bytes(len(loader))
        _, spc, _ = discover(info, bytes(rom), {})
        prepared = {(base+n, byte) for base, block in spc for n, byte in enumerate(block)}
        self.assertNotIn((0x300, 0xaa), prepared)


if __name__ == '__main__':
    unittest.main()
