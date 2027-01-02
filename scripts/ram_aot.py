"""Discover input-derived writable-code variants before starting the hardware.

These are conservative static candidates, not a proof of whole-game coverage.
Unknown code still stops; no opcode-indexed RAM dispatcher is generated.
"""
import struct
from content import sha


WRAM, CART_RAM, DOWNLOAD_RAM, GSU_CACHE, SA1_IRAM = 2, 3, 4, 16, 18
# Boards whose ROM and save RAM follow the standard LoROM/HiROM wiring (DSP boards add I/O only).
STANDARD = {'cartridge': 'cartridge', 'necdsp': 'cartridge'}
# Distinct (memory, offset, byte) CPU candidates; discover() also bounds their total bytes.
WRITE_BUDGET = 1 << 20


def ram_offset(info, bank, address):
    """(memory kind, offset) of a writable CPU address, following the declared board wiring."""
    bank &= 255
    if bank in (0x7e, 0x7f):
        return WRAM, ((bank - 0x7e) << 16) | address
    system = bank < 0x40 or 0x80 <= bank < 0xc0
    if system and address < 0x2000:
        return WRAM, address
    profile, size = STANDARD.get(info.get('profile', 'cartridge'), info.get('profile')), info.get('sram_bytes', 0)
    if profile == 'bsx' and 0x10 <= bank < 0x18 and 0x5000 <= address < 0x6000:
        return CART_RAM, ((bank - 0x10) << 12) | (address & 0xfff)
    if profile == 'bsx':
        # MCC::power selects mapping 1, low PSRAM enabled, selector 3.
        # Only propose variants here. The live MCC still resolves every fetch.
        if 0x70 <= bank <= 0x77:
            return DOWNLOAD_RAM, ((bank & 7) << 16) | address
        if 0x20 <= bank <= 0x3f and 0x6000 <= address < 0x8000:
            return DOWNLOAD_RAM, (bank << 13) | (address & 0x1fff)
    if profile == 'superfx' and size:
        # GSU-RAM board: 70-71,f0-f1:0000-ffff and the first 8 KiB at 00-3f,80-bf:6000-7fff.
        if bank & 0x7f in (0x70, 0x71):
            return CART_RAM, (((bank & 1) << 16) | address) % size
        if system and 0x6000 <= address < 0x8000:
            return CART_RAM, (address - 0x6000) % size
        if system and 0x3100 <= address < 0x3300:
            # CPU cache window offset; discover() places it at every CBR alignment.
            return GSU_CACHE, address - 0x3100
    if profile == 'sa1':
        # S-CPU view: I-RAM at 00-3f,80-bf:3000-37ff; BW-RAM at 40-4f and the power-on $6000 page.
        if system and 0x3000 <= address < 0x3800:
            return SA1_IRAM, address - 0x3000
        if size and 0x40 <= bank < 0x50:
            return CART_RAM, (((bank & 15) << 16) | address) % size
        if size and system and 0x6000 <= address < 0x8000:
            return CART_RAM, (address - 0x6000) % size
    if profile != 'cartridge' or not size:
        return None
    # Mirrors match the BML masks in content.boards(); save sizes are powers of two.
    if info.get('mapping') == 'LoROM' and (0x70 <= bank < 0x7e or bank >= 0xf0):
        if address < 0x8000 or info.get('bytes', 0) <= 0x200000:
            return CART_RAM, ((bank << 15) | (address & 0x7fff)) % size
    elif info.get('mapping') == 'HiROM' and (0x20 <= bank & 0x7f < 0x40) and 0x6000 <= address < 0x8000:
        return CART_RAM, ((bank << 13) | (address & 0x1fff)) % size
    return None


def write_targets(info, bank, address):
    """An offline WDC65816 path may be executed by either processor on an SA-1 board."""
    place = ram_offset(info, bank, address)
    if place is None:
        return ()
    # The same system-bank store lands in WRAM on the S-CPU and I-RAM on
    # the SA-1. The hardware resolves the actual chip and byte at fetch.
    if address < 0x800 and not (bank & 0x40) and info.get('profile') == 'sa1':
        return place, (SA1_IRAM, address)
    return (place,)


def code_bank(info, role, offset):
    """A CPU bank that maps this source offset; absolute ROM data reads assume DBR = PBR."""
    if info.get('profile', 'cartridge') in STANDARD and info.get('mapping') == 'HiROM':
        return 0x80 | (offset >> 16) & 0x3f
    if info.get('profile') == 'sa1':
        # Power-on MMC: 00-3f map the first 2 MiB, 80-bf the next 2 MiB.
        bank = offset >> 15
        return None if role != 'rom' or bank >= 0x80 else bank if bank < 0x40 else 0x80 | (bank & 0x3f)
    base = {'rom': 0x80, 'slot-a': 0x20, 'slot-b': 0x40}.get(role)
    return None if base is None else base | (offset >> 15)


def rom_location(info, sources, bank, address):
    """(source role, offset) of a CPU ROM address under the power-on board view."""
    profile = STANDARD.get(info.get('profile', 'cartridge'), info.get('profile'))
    if profile == 'sufami-turbo':
        if address < 0x8000:
            return None
        bank &= 0x7f
        role = 'rom' if bank < 0x20 else 'slot-a' if bank < 0x40 else 'slot-b' if bank < 0x60 else None
        if role not in sources:
            return None
        data = sources[role]
        offset = ((bank & 31) << 15) | (address & 0x7fff)
    elif (profile == 'cartridge' and info.get('mapping') == 'LoROM') or profile == 'bsx':
        # BS-X: the MCC's power-on LoROM view of 00-3f,80-bf; other MCC layouts are not assumed.
        if address < 0x8000 or bank in (0x7e, 0x7f) or (profile == 'bsx' and 0x40 <= bank & 0x7f):
            return None
        role = 'rom'
        data = sources[role]
        offset = ((bank & 0x7f) << 15) | (address & 0x7fff)
    elif profile == 'superfx':
        # GSU-RAM board: 00-3f,80-bf:8000-ffff (LoROM view) and 40-5f,c0-df:0000-ffff (linear).
        if (bank & 0x7f) < 0x40 and address >= 0x8000:
            offset = ((bank & 0x3f) << 15) | (address & 0x7fff)
        elif 0x40 <= (bank & 0x7f) < 0x60:
            offset = ((bank & 0x1f) << 16) | address
        else:
            return None
        role = 'rom'
        data = sources[role]
    elif profile == 'sa1':
        # Power-on MMC banks (CB..FB = 0..3, LoROM mode): the SA-1 and S-CPU see the same ROM view.
        if bank < 0xc0 and (bank & 0x7f) < 0x40 and address >= 0x8000:
            offset = (((bank & 0x80) >> 1 | (bank & 0x3f)) << 15) | (address & 0x7fff)
        elif bank >= 0xc0:
            offset = ((bank & 0x3f) << 16) | address
        else:
            return None
        role = 'rom'
        data = sources[role]
    elif profile == 'cartridge' and info.get('mapping') == 'HiROM':
        if bank in (0x7e, 0x7f) or (bank & 0x7f) < 0x40 and address < 0x8000:
            return None
        role = 'rom'
        data = sources[role]
        offset = ((bank & 0x3f) << 16) | address
    else:
        return None
    # Only use unambiguous physical offsets; unusual ROM mirroring needs analysis.
    return (role, offset) if offset < len(data) else None


def rom_byte(info, sources, bank, address):
    location = rom_location(info, sources, bank, address)
    return None if location is None else sources[location[0]][location[1]]


def constant_writes(info, sources, spc_writes=None, transfers=None):
    """transfers, when given, receives IPL jump entries with the bytes that path
    uploaded, and the port snapshots each later handshake offers to that code."""
    writes = set()
    copies = []
    analysis_steps = 0
    for role, data in sources.items():
        for start, opcode in enumerate(data):
            if opcode not in (0xa9, 0xa2, 0xa0, 0xc2, 0xe2, 0xad, 0xaf, 0xf4):
                continue
            if opcode == 0xf4 and data[start+3:start+5] != b'\xab\xab':
                continue
            # Enumerate both operand widths offline, including possible alignments.
            for initial in range(4):
                m8, x8 = bool(initial & 2), bool(initial & 1)
                values = [0, 0, 0]
                masks = [0, 0, 0]
                # Reset D and DBR are candidates only. Each store is still
                # guarded by the physical address and byte at execution.
                direct = 0
                data_bank = 0
                # Binary arithmetic is one candidate mode, not a proof for decimal-mode paths.
                carry, decimal, zero, negative = None, False, None, None
                cells, ports = {}, [None]*4
                cursor, pending = None, False
                snapshots, image, last0 = [], {}, None
                calls, saved_flags = [], []
                regs = {}  # DMA channel registers $43x0-$43x6 and WMADD $2181-$2183; None = unknown
                window = start
                visited = set()
                p = start
                def flags(value, mask, size):
                    width_mask = (1 << (size*8))-1
                    if mask & width_mask != width_mask:
                        return None, None
                    return value & width_mask == 0, bool(value & (1 << (size*8-1)))
                def dma(enable):
                    """General DMA started by a $420B write, in channel order. Only A->B transfers of
                    ROM bytes through WMDATA ($2180, modes 0/2/6) place candidates; every channel
                    that may touch WMADD or its own address/size leaves them unknown afterwards."""
                    for channel in range(8):
                        if enable is not None and not enable >> channel & 1:
                            continue
                        base = 0x4300 | channel << 4
                        if enable is None:
                            for n in range(7):
                                regs[base+n] = None
                            for at in (0x2181, 0x2182, 0x2183):
                                regs[at] = None
                            continue
                        control, target = regs.get(base), regs.get(base+1)
                        low, high, bank = regs.get(base+2), regs.get(base+3), regs.get(base+4)
                        size = [regs.get(base+5), regs.get(base+6)]
                        address = [regs.get(a) for a in (0x2181, 0x2182, 0x2183)]
                        regs[base+5] = regs[base+6] = 0  # DAS counts down to zero
                        if None in (control, target) or None in size:
                            regs[base+2] = regs[base+3] = None
                            if target in (None, 0x80, 0x81, 0x82, 0x83):
                                for at in (0x2181, 0x2182, 0x2183):
                                    regs[at] = None
                            continue
                        count = (size[0] | size[1] << 8) or 65536
                        step = 0 if control & 8 else -1 if control & 16 else 1
                        if None in (low, high):
                            regs[base+2] = regs[base+3] = None
                        else:
                            regs[base+2], regs[base+3] = (((high << 8 | low) + step*count) & 65535).to_bytes(2, 'little')
                        if not 0x80 <= target <= 0x83:
                            continue
                        if target != 0x80 or control & 0x80 or control & 7 not in (0, 2, 6) or None in address:
                            for at in (0x2181, 0x2182, 0x2183):
                                regs[at] = None
                            continue
                        destination = (address[0] | address[1] << 8 | (address[2] & 1) << 16)
                        regs[0x2181], regs[0x2182], regs[0x2183] = ((destination + count) & 0x1ffff).to_bytes(3, 'little')
                        if None in (low, high, bank):
                            continue
                        source = high << 8 | low
                        candidate = []
                        for n in range(count):
                            byte = rom_byte(info, sources, bank, (source + step*n) & 65535)
                            if byte is None:
                                candidate = []; break
                            candidate.append((WRAM, (destination + n) & 0x1ffff, byte))
                        if candidate:
                            writes.update(candidate)
                            if len(writes) > WRITE_BUDGET:
                                raise ValueError('static writable-code variant budget exceeded')
                            receipt = dict(source=role, instruction_offset=p-3, bytes=count, via='dma')
                            if receipt not in copies:
                                copies.append(receipt)

                def emit(bank, target, value, mask, width, linear=False):
                    nonlocal cursor, pending, last0
                    io = bank < 0x40 or 0x80 <= bank < 0xc0
                    if io:
                        for n in range(width):
                            at = (target+n) & 65535
                            byte = (value >> (8*n)) & 255 if (mask >> (8*n)) & 255 == 255 else None
                            if 0x4300 <= at < 0x4380 and at & 15 < 7 or 0x2181 <= at <= 0x2183:
                                regs[at] = byte
                            elif at == 0x420b:
                                dma(byte)
                    if io and 0x2140 <= target < 0x2144 and spc_writes is not None:
                        for n in range(width):
                            at = target+n-0x2140
                            if at < 4:
                                ports[at] = (value >> (8*n)) & 255 if (mask >> (8*n)) & 255 == 255 else None
                        if target in (0x2142, 0x2143):
                            cursor = ports[2] | ports[3] << 8 if ports[2] is not None and ports[3] is not None else None
                            pending = True
                        if target == 0x2140:
                            # IPL jump: port1 zero with a known port-0 counter step of two or more.
                            # Uploaders that rewrite the address per byte make pending alone ambiguous.
                            jump = (cursor is not None and ports[1] == 0 and None not in ports[2:]
                                    and None not in (last0, ports[0]) and (ports[0]-last0) & 255 >= 2)
                            if jump:
                                if transfers is not None and image:
                                    transfers['entries'].add((ports[2] | ports[3] << 8, tuple(sorted(image.items()))))
                                cursor, pending = None, False
                                snapshots.clear()
                            elif cursor is not None:
                                if ports[0] == 0xcc and pending:
                                    pending = False  # IPL command starts the stream; it is not a payload byte.
                                    image.clear()
                                    ports[0] = None  # The first payload counter is zero, not a step from $CC.
                                elif ports[1] is not None:
                                    spc_writes.add((cursor, ports[1])); image[cursor] = ports[1]
                                    cursor = (cursor+1) & 65535; pending = False
                                    if len(spc_writes) > 262144:
                                        raise ValueError('static SPC transfer variant budget exceeded')
                                snapshots.clear()
                            elif len(snapshots) < 65536:
                                snapshots.append(tuple(ports))  # A handshake offered to already uploaded code.
                            last0 = ports[0]
                    for n in range(width):
                        if (mask >> (8*n)) & 255 == 255:
                            dest = bank + ((target+n) >> 16) if linear else bank
                            for place in write_targets(info, dest, (target+n) & 65535):
                                writes.add((*place, (value >> (8*n)) & 255))
                                if len(writes) > WRITE_BUDGET:
                                    raise ValueError('static writable-code variant budget exceeded')
                for step in range(65536):
                    analysis_steps += 1
                    if analysis_steps > 20_000_000:
                        raise ValueError('static writable-code analysis step budget exceeded')
                    if p >= len(data) or p-window > 192 or (step >= 4096 and cursor is None and not snapshots):
                        break
                    snapshot = p, window, m8, x8, tuple(values), tuple(masks), direct, data_bank, carry, decimal, zero, negative, tuple(sorted(cells.items())), tuple(ports), cursor, pending, tuple(calls), tuple(saved_flags), tuple(sorted(regs.items()))
                    if snapshot in visited:
                        break
                    visited.add(snapshot)
                    op = data[p]
                    p += 1
                    if op == 0xf4 and data[p+2:p+4] == b'\xab\xab':
                        # PEA pushes high then low. PLB twice leaves the high byte in DBR.
                        data_bank = data[p+1]
                        zero, negative = data_bank == 0, bool(data_bank & 0x80)
                        p += 4
                    elif op == 0xab:
                        # With no tracked stack value, retain the original bank-zero
                        # candidate. Never carry a previously inferred bank across PLB.
                        data_bank = 0
                    elif op in (0xc2, 0xe2):
                        if p >= len(data):
                            break
                        bits = data[p]; p += 1
                        if bits & 32:
                            m8 = op == 0xe2
                        if bits & 16:
                            x8 = op == 0xe2
                            if x8:
                                for r in (1, 2):
                                    values[r] &= 255; masks[r] |= 0xff00
                        if bits & 8:
                            decimal = op == 0xe2
                        if bits & 1:
                            carry = op == 0xe2
                    elif op in (0xa9, 0xa2, 0xa0, 0xa5, 0xa6, 0xa4, 0xbf, 0xb7, 0xaf, 0xae, 0xac, 0xbd, 0xb9) or (
                            op == 0xad and data[p:p+2] != b'\x40\x21'):
                        r = 1 if op in (0xa2, 0xa6, 0xae) else 2 if op in (0xa0, 0xa4, 0xac) else 0
                        size = 1 if (m8 if r == 0 else x8) else 2
                        operands = 3 if op in (0xbf, 0xaf) else 1 if op in (0xa5, 0xa6, 0xa4, 0xb7) else 2 if op in (0xad, 0xae, 0xac, 0xbd, 0xb9) else size
                        if p+operands > len(data):
                            break
                        source = int.from_bytes(data[p:p+operands], 'little'); p += operands
                        loaded = []
                        if op in (0xa9, 0xa2, 0xa0):
                            loaded = list(source.to_bytes(size, 'little'))
                        elif op in (0xa5, 0xa6, 0xa4):
                            loaded = [cells.get(source+n) for n in range(size)]
                        elif op in (0xad, 0xae, 0xac, 0xaf) or (op in (0xbd, 0xb9) and masks[1 if op == 0xbd else 2] == 65535):
                            bank = source >> 16 if op == 0xaf else code_bank(info, role, window)
                            index = values[1] if op == 0xbd else values[2] if op == 0xb9 else 0
                            address = (((bank or 0) << 16 | source & 65535) + index) & 0xffffff
                            loaded = [None if bank is None else rom_byte(info, sources, (address+n) >> 16, (address+n) & 65535) for n in range(size)]
                        elif op in (0xbd, 0xb9):
                            loaded = [None]*size
                        else:
                            index = 1 if op == 0xbf else 2
                            pointer = [cells.get(source+n) for n in range(3)] if op == 0xb7 else list(source.to_bytes(3, 'little'))
                            if all(b is not None for b in pointer) and masks[index] == 65535:
                                address = (int.from_bytes(bytes(pointer), 'little')+values[index]) & 0xffffff
                                loaded = [rom_byte(info, sources, (address+n) >> 16, (address+n) & 65535) for n in range(size)]
                            else:
                                loaded = [None]*size
                        v = sum((b or 0) << (8*n) for n, b in enumerate(loaded))
                        known = sum(255 << (8*n) for n, b in enumerate(loaded) if b is not None)
                        if size == 2 or r != 0:
                            values[r], masks[r] = v, known | (0xff00 if size == 1 else 0)
                        else:
                            values[r] = (values[r] & 0xff00) | v; masks[r] = (masks[r] & 0xff00) | known
                        zero, negative = flags(values[r], masks[r], size)
                    elif op in (0x8d, 0x8e, 0x8c, 0x8f, 0x9f, 0x9d, 0x99, 0x85, 0x86, 0x84, 0x9c, 0x64):
                        size = 3 if op in (0x8f, 0x9f) else 1 if op in (0x85, 0x86, 0x84, 0x64) else 2
                        if p+size > len(data):
                            break
                        target = int.from_bytes(data[p:p+size], 'little'); p += size
                        relative = target if size == 1 else None
                        if size == 1:
                            target = (target + (direct or 0)) & 65535
                        if op in (0x9f, 0x9d, 0x99):
                            index = 2 if op == 0x99 else 1
                            if masks[index] != 65535:
                                continue
                            target = (target + values[index]) & (0xffffff if size == 3 else 65535)
                        r = 1 if op in (0x8e, 0x86) else 2 if op in (0x8c, 0x84) else 0
                        width = 1 if (m8 if r == 0 else x8) else 2
                        value, mask = (0, 65535) if op in (0x9c, 0x64) else (values[r], masks[r])
                        if relative is not None:
                            for n in range(width):
                                cells[relative+n] = (value >> (8*n)) & 255 if (mask >> (8*n)) & 255 == 255 else None
                        bank = target >> 16 if size == 3 else data_bank if size == 2 else 0
                        if size != 1 or direct is not None:
                            emit(bank, target & 65535, value, mask, width, size == 3)
                    elif op in (0xe6, 0xc6):  # INC/DEC dp updates a tracked cell
                        if p >= len(data):
                            break
                        d = data[p]; p += 1
                        size = 1 if m8 else 2
                        mask = (1 << (8*size))-1
                        current = [cells.get(d+n) for n in range(size)]
                        if None in current:
                            for n in range(size):
                                cells[d+n] = None
                            zero, negative = None, None
                        else:
                            value = (int.from_bytes(bytes(current), 'little')+(1 if op == 0xe6 else -1)) & mask
                            for n in range(size):
                                cells[d+n] = (value >> (8*n)) & 255
                            zero, negative = flags(value, mask, size)
                    elif op == 0x5b:  # TCD, a full 16-bit accumulator transfer
                        updated = values[0] if masks[0] == 65535 else None
                        if updated != direct:
                            cells.clear()
                        direct = updated
                    elif op in (0xaa, 0xa8, 0x8a, 0x98):
                        src, dst = {0xaa: (0, 1), 0xa8: (0, 2), 0x8a: (1, 0), 0x98: (2, 0)}[op]
                        size = 1 if (m8 if dst == 0 else x8) else 2
                        if size == 2:
                            values[dst], masks[dst] = values[src], masks[src]
                        elif dst:
                            values[dst], masks[dst] = values[src] & 255, (masks[src] & 255) | 0xff00
                        else:
                            values[dst] = (values[dst] & 0xff00) | (values[src] & 255)
                            masks[dst] = (masks[dst] & 0xff00) | (masks[src] & 255)
                        zero, negative = flags(values[dst], masks[dst], size)
                    elif op == 0xeb:  # XBA
                        values[0] = ((values[0] & 255) << 8) | (values[0] >> 8)
                        masks[0] = ((masks[0] & 255) << 8) | (masks[0] >> 8)
                        zero, negative = flags(values[0], masks[0], 1)
                    elif op in (0xcd, 0xec, 0xcc, 0xad) and p+2 <= len(data) and data[p:p+2] == b'\x40\x21':
                        p += 2
                        # Summarize an I/O acknowledgement wait; no input or hardware is fabricated.
                        # Only the statically known fall-through can yield preparation candidates.
                        if data[p:p+2] == b'\xd0\xfb' and op in (0xcd, 0xec, 0xcc):
                            p += 2; zero, negative, carry = True, False, True
                        elif op == 0xad and p+4 <= len(data) and data[p] == 0x45 and data[p+2:p+4] == b'\xd0\xf9':
                            p += 4
                            mask = 255 if m8 else 65535
                            values[0] &= ~mask; masks[0] |= mask
                            zero, negative = True, False
                        else:
                            break
                    elif op in (0x09, 0x29, 0x49, 0x69, 0xe9, 0xc9, 0xe0, 0xc0, 0x65, 0x45, 0xc5, 0xe4, 0xc4):
                        indirect = op in (0x65, 0x45, 0xc5, 0xe4, 0xc4)
                        op = {0x65: 0x69, 0x45: 0x49, 0xc5: 0xc9, 0xe4: 0xe0, 0xc4: 0xc0}.get(op, op)
                        r = 1 if op == 0xe0 else 2 if op == 0xc0 else 0
                        size = 1 if (m8 if r == 0 else x8) else 2
                        operands = 1 if indirect else size
                        if p+operands > len(data):
                            break
                        source = int.from_bytes(data[p:p+operands], 'little'); p += operands
                        memory = [cells.get(source+n) for n in range(size)] if indirect else list(source.to_bytes(size, 'little'))
                        v = sum((b or 0) << (8*n) for n, b in enumerate(memory))
                        mask = (1 << (size*8))-1
                        known = masks[r] & mask == mask and all(b is not None for b in memory)
                        if op in (0x69, 0xe9) and (decimal is not False or carry is None):
                            known = False
                        if not known:
                            if op not in (0xc9, 0xe0, 0xc0):
                                masks[r] &= ~mask
                            zero, negative = None, None
                            if op in (0x69, 0xe9, 0xc9, 0xe0, 0xc0):
                                carry = None
                            continue
                        old = values[r] & mask
                        if op == 0x09: result = old | v
                        elif op == 0x29: result = old & v
                        elif op == 0x49: result = old ^ v
                        elif op == 0x69: result = old + v + int(carry)
                        else: result = old-v-(int(not carry) if op == 0xe9 else 0)
                        if op in (0x69, 0xe9, 0xc9, 0xe0, 0xc0):
                            carry = result > mask if op == 0x69 else result >= 0
                        zero, negative = flags(result & mask, mask, size)
                        if op not in (0xc9, 0xe0, 0xc0):
                            values[r] = (values[r] & ~mask) | (result & mask)
                    elif op in (0x1a, 0x3a, 0xe8, 0xca, 0xc8, 0x88):
                        r = 1 if op in (0xe8, 0xca) else 2 if op in (0xc8, 0x88) else 0
                        size = 1 if (m8 if r == 0 else x8) else 2
                        mask = (1 << (size*8))-1
                        if masks[r] & mask != mask:
                            zero, negative = None, None
                        else:
                            value = (values[r]+(1 if op in (0x1a, 0xe8, 0xc8) else -1)) & mask
                            values[r] = (values[r] & ~mask) | value
                            zero, negative = flags(value, mask, size)
                    elif op in (0x10, 0x30, 0xd0, 0xf0, 0x90, 0xb0, 0x80):
                        if p >= len(data):
                            break
                        jump = int.from_bytes(data[p:p+1], 'little', signed=True); p += 1
                        condition = True if op == 0x80 else negative if op in (0x10, 0x30) else zero if op in (0xd0, 0xf0) else carry
                        if condition is None:
                            break
                        take = not condition if op in (0x10, 0xd0, 0x90) else condition
                        if take:
                            target = p+jump
                            if not window <= target <= window+192:
                                break
                            p = target
                    elif op in (0x20, 0x22) and p+(2 if op == 0x20 else 3) <= len(data):
                        # Follow small routines that run audio-port uploads or start DMA, carrying
                        # the caller's registers and direct-page cells; other calls end the path.
                        if op == 0x22:
                            target = int.from_bytes(data[p:p+3], 'little'); p += 3
                            location = rom_location(info, sources, target >> 16, target & 65535)
                            if location is None or location[0] != role:
                                break
                            at = location[1]
                        else:
                            target = int.from_bytes(data[p:p+2], 'little'); p += 2
                            if info.get('mapping') == 'HiROM' and info.get('profile', 'cartridge') in STANDARD:
                                at = (window & ~65535) | target
                            elif (info.get('mapping') == 'LoROM' or info.get('profile') in ('sufami-turbo', 'superfx')) and target >= 0x8000:
                                at = (window & ~32767) | (target & 32767)
                            else:
                                break
                        body = data[at:at+192]
                        uploader = b'\x40\x21' in body and (b'\x41\x21' in body or b'\x42\x21' in body)
                        if len(calls) >= 4 or not (uploader or b'\x0b\x42' in body):
                            break
                        calls.append((p, window, op)); p, window = at, at
                    elif op in (0x60, 0x6b) and calls and calls[-1][2] == (0x20 if op == 0x60 else 0x22):
                        p, window, _ = calls.pop()
                    elif op == 0x08:
                        if len(saved_flags) >= 8:
                            break
                        saved_flags.append((m8, x8, carry, decimal, zero, negative))
                    elif op == 0x28 and saved_flags:
                        m8, x8, carry, decimal, zero, negative = saved_flags.pop()
                        if x8:
                            for r in (1, 2):
                                values[r] &= 255; masks[r] |= 0xff00
                    elif op in (0x54, 0x44):  # MVN/MVP: registers and both banks must be constant
                        if p+2 > len(data) or masks != [65535]*3:
                            break
                        destination, source = data[p:p+2]; p += 2
                        count, x, y = values
                        step = 1 if op == 0x54 else -1
                        candidate = []
                        for n in range(count+1):
                            sx = (x & 0xff00) | ((x+n*step) & 255) if x8 else (x+n*step) & 65535
                            dy = (y & 0xff00) | ((y+n*step) & 255) if x8 else (y+n*step) & 65535
                            places = write_targets(info, destination, dy)
                            byte = rom_byte(info, sources, source, sx)
                            if not places or byte is None:
                                candidate = []; break
                            candidate.extend((*place, byte) for place in places)
                        if candidate:
                            writes.update(candidate)
                            if len(writes) > WRITE_BUDGET:
                                raise ValueError('static writable-code variant budget exceeded')
                            receipt = dict(source=role, instruction_offset=p-3, bytes=count+1)
                            if receipt not in copies:
                                copies.append(receipt)
                        break
                    elif op in (0x18, 0x38):
                        carry = op == 0x38
                    elif op in (0xd8, 0xf8):
                        decimal = op == 0xf8
                    elif op in (0xea, 0x78, 0x58, 0x48, 0x8b, 0xda, 0x5a, 0x0b, 0x4b):
                        pass
                    else:
                        # Unknown instructions end this path; never assume a register survived.
                        break
                if transfers is not None and len(snapshots) >= 2 and len(transfers['sequences']) < 4096:
                    transfers['sequences'].add(tuple(snapshots))
    return writes, copies


def split_blocks(stream, boundary, entry):
    spans, crossed, p = [], False, 0
    for _ in range(1024):
        if p+4 > len(stream):
            return
        size, target = struct.unpack_from('<HH', stream, p)
        p += 4
        if not size:
            if crossed and len(spans) >= 3 and target == entry:
                return [(base, stream[lo:hi]) for base, lo, hi in spans]
            return
        if p+size > len(stream) or target+size > 65536:
            return
        crossed |= p < boundary < p+size
        spans.append((target, p, p+size))
        p += size


def split_uploads(data, known):
    """Bounded candidates spanning two nonconsecutive 32 KiB ROM windows.

    Require a stack prologue, a block crossing the window boundary, at least
    three complete blocks and a jump to the first destination. Only accept a
    unique continuation. Never infer bytes between windows or alter mapper state.
    """
    window = 0x8000
    budget = 128 * 1024 * 1024
    cursor = 4
    while True:
        # CLRP, MOV X,#imm, MOV SP,X.
        pos = data.find(b'\x20\xcd', cursor)
        if pos < 0 or pos+4 > len(data):
            return
        cursor = pos+1
        start = pos-4
        if start in known or data[pos+3] != 0xbd:
            continue
        length, entry = struct.unpack_from('<HH', data, start)
        if length < 16 or entry < 0x100 or entry+length > 65536:
            continue
        boundary = (start//window+1)*window
        if boundary >= len(data):
            continue
        head = data[start:boundary]
        match = None
        for bank in range(0, len(data), window):
            if bank == boundary-window:
                continue
            budget -= len(head)+window
            if budget < 0:
                return
            stream = head + data[bank:bank+window]
            blocks = split_blocks(stream, len(head), entry)
            if blocks is None:
                continue
            if match is not None or bank == boundary:
                break  # Ambiguous, or already contiguous.
            match = blocks
        else:
            if match is not None:
                yield start, entry, match


def stack_setup(data, start, length):
    """Look for MOV X,#imm / MOV SP,X near entry, allowing port setup first."""
    prefix = data[start:start+min(length, 32)]
    return any(prefix[i] == 0xcd and prefix[i+2] == 0xbd for i in range(len(prefix)-2))


def paired_upload(data, start, address):
    """A bootstrap may be immediately followed by a driver at the same address."""
    if start+4 > len(data):
        return False
    length, base = struct.unpack_from('<HH', data, start)
    end = start+4+length
    return (base == address and length >= 16 and base+length <= 65536 and end+4 <= len(data)
            and struct.unpack_from('<HH', data, end) == (0, address)
            and stack_setup(data, start+4, length))


def upload_blocks(data):
    """IPL block streams: (length16, destination16, payload)*, (0, entry16).

    Single blocks require a return to their start and a local or paired stack signature.
    Otherwise require two adjacent or three non-adjacent blocks, a terminator
    returning to the leading contiguous run, and bounded writes. An internal jump to
    stack setup also qualifies two sparse blocks. Never fill holes.
    """
    used = set()
    results = []
    prepared_bytes = 0
    for start in range(len(data)-8):
        if start in used:
            continue
        length, address = struct.unpack_from('<HH', data, start)
        end = start+4+length
        if length < 16 or address < 0x100 or address+length > 65536 or end+4 > len(data):
            continue
        next_length, next_address = struct.unpack_from('<HH', data, end)
        if next_address+next_length > 65536:
            continue
        adjacent = bool(next_length) and next_address == address+length
        if not next_length:
            # A repeated destination alone also matches ordinary graphics data.
            if next_address != address:
                continue
            if not stack_setup(data, start+4, length) and not paired_upload(data, end+4, address):
                continue
            minimum = 1
        elif adjacent:
            minimum = 2
        else:
            minimum = 3
            # JMP abs can skip an embedded header before stack initialization.
            if data[start+4] == 0x5f:
                offset = struct.unpack_from('<H', data, start+5)[0] - address
                if 3 <= offset < length and stack_setup(data, start+4+offset, length-offset):
                    minimum = 2
        p, spans, headers, total = start, [], [], 0
        code_end = address
        for _ in range(1024):
            if p+4 > len(data):
                break
            length, target = struct.unpack_from('<HH', data, p)
            headers.append(p); p += 4
            if not length:
                entry_ok = address <= target < code_end if adjacent else target == address
                if len(spans) >= minimum and entry_ok:
                    prepared_bytes += total
                    if prepared_bytes > 16*1024*1024:
                        raise ValueError('static SPC upload budget exceeded')
                    results.append((start, target, [(base, data[offset:offset+size]) for base, offset, size in spans]))
                    used.update(headers)
                break
            total += length
            if total > 262144 or target+length > 65536 or p+length > len(data):
                break
            # An entry can be in a later chunk of the same contiguous code.
            # Once a gap opens, subsequent data must not extend that range.
            if target == address+total-length and code_end == target:
                code_end += length
            spans.append((target, p, length)); p += length
    for start, entry, blocks in split_uploads(data, used):
        prepared_bytes += sum(len(block) for _, block in blocks)
        if prepared_bytes > 16*1024*1024:
            raise ValueError('static SPC upload budget exceeded')
        results.append((start, entry, blocks))
    return results


SPC_BRANCHES = {0x2f: None, 0xd0: ('z', False), 0xf0: ('z', True), 0x10: ('n', False),
                0x30: ('n', True), 0x90: ('c', False), 0xb0: ('c', True)}


def captured_bootstraps(images):
    """Find bounded indexed copy loops in prior, verified memory snapshots."""
    entries = set()
    for image in images:
        start = 0x200
        while (pc := image.find(b'\xcd', start)) != -1:
            start = pc+1
            # MOV X,#imm followed by MOV A,!abs+X and a postincrement store.
            # The symbolic pass decides which stores are actually reachable.
            if image[pc+2:pc+3] != b'\xf5' or 0xaf not in image[pc+5:pc+32]:
                continue
            entries.add((pc, image[pc:pc+1024]))
            if len(entries) >= 256:
                return entries
    return entries


def spc_local_patches(images):
    """Bounded masked stores to following code in hash-verified APURAM images."""
    variants = set()
    for image in images:
        # Only consider code above both direct pages. A direct store below
        # cannot change the instruction sequence being analyzed here.
        start = 0x200
        while (start := image.find(b'\x28', start)) != -1 and start+1 < len(image):
            mask = image[start+1]  # AND A,#imm
            p = start+2
            start += 1
            if not 1 <= mask.bit_count() <= 4:
                continue
            values = {0}
            for bit in range(8):
                if mask & (1 << bit):
                    values |= {v | (1 << bit) for v in values}
            for _ in range(8):
                if p+2 >= len(image):
                    break
                op, arg = image[p], image[p+1]
                if op == 0xc5:  # MOV !abs,A
                    target = arg | image[p+2] << 8
                    if p+3 <= target < min(p+35, len(image)) and image[target] in values:
                        variants.update((target, v) for v in values if v != image[target])
                        if len(variants) > 65536:
                            raise ValueError('static SPC patch budget exceeded')
                    break
                if op == 0x1c:  # ASL A
                    values = {(v << 1) & 255 for v in values}
                elif op == 0x5c:  # LSR A
                    values = {v >> 1 for v in values}
                elif op == 0x08:  # OR A,#imm
                    values = {v | arg for v in values}
                elif op == 0x48:  # EOR A,#imm
                    values = {v ^ arg for v in values}
                elif op != 0xc4:  # MOV dp,A leaves A unchanged
                    break
                p += 1 if op in (0x1c, 0x5c) else 2
    return sorted(variants)


def spc_loader_writes(entries, sequences, step_budget=8_000_000, *, bootstrap=False):
    """Offline co-analysis of statically uploaded SPC700 code with CPU handshakes.

    Each entry is IPL-uploaded code whose bytes the same CPU path supplied. It runs
    symbolically until its first port-0 wait, then once per recorded snapshot
    sequence; every wait (a $F4 read branching to itself) consumes one snapshot,
    the analysis counterpart of the CPU acknowledgement summary. Known stores made
    after the first handshake become guarded candidates. A paired bootstrap
    instead supplies its own complete image. Track its initial copies up to
    the first wait, without synthesizing handshakes. Unknown values, opcodes or
    control flow end a run. This never runs in, or alters, the native machine.
    """
    found, total = set(), [0]

    def run(state, sequence):
        pc, a, x, y, sp, flag, ram, k = state
        flag = dict(flag)
        budget = 65536 + 64*len(sequence or ())
        def rd(address):
            address &= 65535
            if 0xf4 <= address <= 0xf7:
                return sequence[k][address-0xf4] if sequence and 0 <= k < len(sequence) else None
            return None if 0xf0 <= address <= 0xff else ram.get(address)
        def wr(address, value):
            address &= 65535
            if 0xf0 <= address <= 0xff:
                return
            ram[address] = value
            if value is not None and (bootstrap or (sequence is not None and k >= 0)):
                found.add((address, value))
                if len(found) > 262144:
                    raise ValueError('static SPC loader variant budget exceeded')
        def dp(d):
            return None if flag['p'] is None else (0x100 if flag['p'] else 0) | d
        def nz(value):
            flag['z'], flag['n'] = (None, None) if value is None else (value == 0, bool(value & 0x80))
            return value
        def word(lo, hi):
            return None if lo is None or hi is None else lo | hi << 8
        for _ in range(budget):
            total[0] += 1
            if total[0] > step_budget:
                return None
            code = [ram.get((pc+n) & 65535) for n in range(4)]
            op = code[0]
            if op is None:
                return None
            # A port-0 wait: read $F4 and branch back to the read until the CPU writes.
            reads, at = None, None
            if op in (0x3e, 0x7e, 0x64, 0xe4, 0xf8, 0xeb) and code[1] is not None and dp(code[1]) == 0xf4:
                reads, at = op, 2
            elif op == 0x78 and code[2] is not None and dp(code[2]) == 0xf4:
                reads, at = op, 3
            if reads is not None:
                branch = ram.get((pc+at) & 65535)
                rel = ram.get((pc+at+1) & 65535)
                if branch in SPC_BRANCHES and branch != 0x2f and rel is not None and (pc+at+2+rel-(rel & 128)*2) & 65535 == pc:
                    if sequence is None:
                        return pc, a, x, y, sp, flag, ram, k
                    k += 1
                    if k >= len(sequence):
                        return None
                    name, taken = SPC_BRANCHES[branch]
                    flag.update(z=None, n=None, c=None)
                    flag[name] = not taken
                    if reads in (0xe4, 0xf8, 0xeb):
                        value = sequence[k][0]
                        if reads == 0xe4: a = value
                        elif reads == 0xf8: x = value
                        else: y = value
                    pc = (pc+at+2) & 65535
                    continue
            b1, b2 = code[1], code[2]
            abs16 = word(b1, b2)
            if op in (0x00, 0x20, 0x40, 0x60, 0x80):
                if op == 0x20: flag['p'] = False
                elif op == 0x40: flag['p'] = True
                elif op == 0x60: flag['c'] = False
                elif op == 0x80: flag['c'] = True
                pc += 1
            elif op in (0xe8, 0xcd, 0x8d):  # MOV reg,#imm
                if op == 0xe8: a = nz(b1)
                elif op == 0xcd: x = nz(b1)
                else: y = nz(b1)
                pc += 2
            elif op == 0xaf:  # MOV (X)+,A. The increment leaves flags unchanged.
                if x is None or dp(x) is None:
                    return None
                wr(dp(x), a)
                x = (x+1) & 255
                pc += 1
            elif op in (0x5d, 0x7d, 0xfd, 0xdd, 0xbd, 0x9d):  # register transfers
                if op == 0x5d: x = nz(a)
                elif op == 0x7d: a = nz(x)
                elif op == 0xfd: y = nz(a)
                elif op == 0xdd: a = nz(y)
                elif op == 0xbd: sp = x
                else: x = nz(sp)
                pc += 1
            elif op in (0xbc, 0x9c, 0x3d, 0x1d, 0xfc, 0xdc):  # INC/DEC register
                step = 1 if op in (0xbc, 0x3d, 0xfc) else -1
                if op in (0xbc, 0x9c): a = nz(None if a is None else (a+step) & 255)
                elif op in (0x3d, 0x1d): x = nz(None if x is None else (x+step) & 255)
                else: y = nz(None if y is None else (y+step) & 255)
                pc += 1
            elif op in (0xc4, 0xd8, 0xcb, 0xe4, 0xf8, 0xeb, 0x8f, 0xab, 0x8b, 0xba, 0xda, 0x3a, 0x1a, 0xd7, 0xf7):
                address = dp(b2 if op == 0x8f else b1) if (b2 if op == 0x8f else b1) is not None else None
                if address is None:
                    return None
                if op == 0xc4: wr(address, a)
                elif op == 0xd8: wr(address, x)
                elif op == 0xcb: wr(address, y)
                elif op == 0xe4: a = nz(rd(address))
                elif op == 0xf8: x = nz(rd(address))
                elif op == 0xeb: y = nz(rd(address))
                elif op == 0x8f: wr(address, b1)
                elif op in (0xab, 0x8b):
                    value = rd(address)
                    wr(address, nz(None if value is None else (value+(1 if op == 0xab else -1)) & 255))
                elif op == 0xba:
                    a, y = rd(address), rd(address+1)
                    value = word(a, y); flag['z'] = None if value is None else value == 0
                    flag['n'] = None if y is None else bool(y & 0x80)
                elif op == 0xda:
                    wr(address, a); wr(address+1, y)
                elif op in (0x3a, 0x1a):
                    value = word(rd(address), rd(address+1))
                    value = None if value is None else (value+(1 if op == 0x3a else -1)) & 65535
                    wr(address, None if value is None else value & 255)
                    wr(address+1, None if value is None else value >> 8)
                    flag['z'] = None if value is None else value == 0
                    flag['n'] = None if value is None else bool(value & 0x8000)
                else:  # (dp)+Y indirect store/load
                    pointer = word(rd(address), rd(address+1))
                    if pointer is None or y is None:
                        return None
                    if op == 0xd7: wr(pointer+y, a)
                    else: a = nz(rd(pointer+y))
                pc += 3 if op == 0x8f else 2
            elif op in (0xc5, 0xc9, 0xcc, 0xe5, 0xe9, 0xec, 0xd5, 0xd6, 0xf5, 0xf6, 0xac, 0x8c):
                if abs16 is None:
                    return None
                index = x if op in (0xd5, 0xf5) else y if op in (0xd6, 0xf6) else 0
                if index is None:
                    return None
                address = abs16+index
                if op in (0xc5, 0xd5, 0xd6): wr(address, a)
                elif op == 0xc9: wr(address, x)
                elif op == 0xcc: wr(address, y)
                elif op in (0xe5, 0xf5, 0xf6): a = nz(rd(address))
                elif op == 0xe9: x = nz(rd(address))
                elif op == 0xec: y = nz(rd(address))
                else:
                    value = rd(address)
                    wr(address, nz(None if value is None else (value+(1 if op == 0xac else -1)) & 255))
                pc += 3
            elif op in (0x68, 0xc8, 0xad, 0x64, 0x3e, 0x7e):  # CMP
                register = a if op in (0x68, 0x64) else x if op in (0xc8, 0x3e) else y
                operand = b1 if op in (0x68, 0xc8, 0xad) else (rd(dp(b1)) if b1 is not None and dp(b1) is not None else None)
                if register is None or operand is None:
                    flag.update(z=None, n=None, c=None)
                else:
                    nz((register-operand) & 255); flag['c'] = register >= operand
                pc += 2
            elif op in SPC_BRANCHES:
                if b1 is None:
                    return None
                condition = SPC_BRANCHES[op]
                taken = True if condition is None else flag[condition[0]]
                if taken is None:
                    return None
                if condition is not None and taken != condition[1]:
                    pc += 2
                else:
                    pc = (pc+2+b1-(b1 & 128)*2) & 65535
            elif op == 0x5f:
                if abs16 is None:
                    return None
                pc = abs16
            elif op == 0x1f:  # JMP [!abs+X]
                target = None if abs16 is None or x is None else word(rd(abs16+x), rd(abs16+x+1))
                if target is None:
                    return None
                pc = target
            else:
                return None  # Unsupported instruction: never guess its effect.
            pc &= 65535
        return None

    for entry, image in sorted(entries):
        if bootstrap:
            # Unknown direct-page selection: analyze each legal value separately.
            for page in (False, True):
                ram = dict(enumerate(image, entry))
                run((entry, None, None, None, None, dict(p=page, z=None, n=None, c=None), ram, -1), None)
                if total[0] > step_budget:
                    return found, False
            continue
        paused = run((entry, None, None, None, None, dict(p=None, z=None, n=None, c=None), dict(image), -1), None)
        if paused is None:
            continue
        for sequence in sorted(sequences, key=repr):
            pc, a, x, y, sp, flag, ram, k = paused
            run((pc, a, x, y, sp, flag, dict(ram), k), sequence)
            if total[0] > step_budget:
                return found, False
    return found, total[0] <= step_budget


def discover(info, rom, media):
    sources = {'rom': rom, **{role: data for role, (_, data) in media.items()
                             if role in ('slot-a', 'slot-b', 'bs-memory', 'bs-flash')}}
    spc_literals, transfers = set(), dict(entries=set(), sequences=set())
    writes, copies = constant_writes(info, sources, spc_literals, transfers)
    # The cache index of a CPU window write is (offset + CBR) & 511; CBR is unknown offline.
    writes |= {(kind, (offset + cbr) & 511, byte) for kind, offset, byte in writes if kind == GSU_CACHE
               for cbr in range(0, 512, 16)}
    loader, loader_complete = spc_loader_writes(transfers['entries'], transfers['sequences'])
    # Pack adjacent known bytes without inventing values for holes or merging variants.
    runs = []
    for kind, offset, byte in sorted(writes):
        if runs and runs[-1][0] == kind and runs[-1][1]+len(runs[-1][2]) == offset:
            runs[-1][2].append(byte)
        else:
            runs.append((kind, offset, bytearray([byte])))
    cpu = [(kind, base, bytes(b)) for kind, base, b in runs]
    spc, streams, seen, bootstraps = [], [], set(), set()
    for role, data in sources.items():
        for offset, entry, blocks in upload_blocks(data):
            if len(blocks) == 1 and paired_upload(data, offset+8+len(blocks[0][1]), entry):
                bootstraps.add((entry, blocks[0][1]))
            streams.append(dict(source=role, offset=offset, entry=entry, blocks=len(blocks), bytes=sum(len(b) for _, b in blocks)))
            for base, block in blocks:
                key = base, sha(block)
                if key in seen:
                    continue
                seen.add(key)
                if spc and spc[-1][0]+len(spc[-1][1]) == base:
                    spc[-1] = spc[-1][0], spc[-1][1]+block
                else:
                    spc.append((base, block))
    relocated, relocation_complete = spc_loader_writes(bootstraps, (), bootstrap=True)
    for offset, byte in sorted(spc_literals | loader | relocated):
        if spc and spc[-1][0]+len(spc[-1][1]) == offset:
            spc[-1] = spc[-1][0], spc[-1][1]+bytes([byte])
        else:
            spc.append((offset, bytes([byte])))
    # Each byte becomes one sparse key; runs are only a grouping of those bytes.
    if sum(len(b) for _, _, b in cpu)+sum(len(b) for _, b in spc) > 16*1024*1024:
        raise ValueError('static writable-code preparation budget exceeded')
    report = dict(method='static-input-analysis', complete=False, constant_write_variants=len(writes),
                  block_copies=copies, spc_uploads=streams,
                  spc_port_write_variants=len(spc_literals),
                  spc_bootstrap_analysis=dict(entries=len(bootstraps), variants=len(relocated),
                                              within_budget=relocation_complete),
                  spc_loader_analysis=dict(entries=len(transfers['entries']), handshake_sequences=len(transfers['sequences']),
                                           variants=len(loader - spc_literals), within_budget=loader_complete),
                  limitation='Unknown computed writes, decompression and indirect code sources are not proven complete.')
    return cpu, spc, report


def game_boy_writes(media):
    """Literal SM83 writes to original GB WRAM/HRAM, prepared from cartridge bytes."""
    writes = set()
    for role in ('gb-rom', 'gb-boot'):
        if role not in media:
            continue
        data = media[role][1]
        for start, first in enumerate(data):
            if first not in (0x3e, 0x21):
                continue
            p, a, hl = start, None, None
            for _ in range(48):
                if p >= len(data):
                    break
                op = data[p]; p += 1
                if op in (0x3e, 0x36, 0xe0):
                    if p >= len(data):
                        break
                    v = data[p]; p += 1
                    if op == 0x3e:
                        a = v; continue
                    target = 0xff00+v if op == 0xe0 else hl
                    byte = a if op == 0xe0 else v
                elif op in (0xea, 0x21):
                    if p+2 > len(data):
                        break
                    target = int.from_bytes(data[p:p+2], 'little'); p += 2
                    if op == 0x21:
                        hl = target; continue
                    byte = a
                elif op in (0x77, 0x22, 0x32):
                    target, byte = hl, a
                    if hl is not None:
                        hl = (hl+(1 if op == 0x22 else -1 if op == 0x32 else 0)) & 65535
                elif op == 0xaf:  # XOR A always produces zero.
                    a = 0; continue
                else:
                    break
                if target is None or byte is None:
                    continue
                if 0xff80 <= target < 0xffff:
                    writes.add((14, target & 127, byte))
                elif 0xc000 <= target < 0xe000:
                    writes.add((13, target-0xc000, byte))
    return [(kind, offset, bytes([byte])) for kind, offset, byte in sorted(writes)]
