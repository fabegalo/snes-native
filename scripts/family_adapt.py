"""Native CPU and physical-memory queries derived from the pinned device code."""
import re


def body(source, signature):
    start = source.index(signature)
    brace = source.index('{', start)
    depth = 1
    end = brace + 1
    while depth:
        if source[end] == '{':
            depth += 1
        elif source[end] == '}':
            depth -= 1
        end += 1
    return start, brace, end


def adapt_family(read, put, includes, replace_once, out, ares):
    origin = 'ares/sfc/coprocessor/mcc/mcc.hpp'
    put('sfc/coprocessor/mcc/mcc.hpp', replace_once(read(origin), 'struct MCC {',
        'struct MCC {\n  auto nativeAddress(n24 address) -> snn::CodeAddress;'), origin)
    origin = 'ares/sfc/coprocessor/mcc/mcc.cpp'
    source = read(origin)
    _, begin, end = body(source, 'auto MCC::mcuAccess(')
    query = source[begin + 1:end - 1]
    kinds = {'rom': 'CartROM', 'psram': 'DownloadRAM', 'bs': 'BSMemory'}
    def access(m):
        kind, expr = m[1], m[2]
        if kind == 'ex':
            return 'return {};'
        size = {'rom': 'rom.size()', 'psram': 'psram.size()', 'bs': 'bsmemory.size()'}[kind]
        check = 'if(!bsmemory.nativeReadable()) return {}; ' if kind == 'bs' else ''
        return check + f'return {{snn::{kinds[kind]}, bus.mirror({expr}, {size})}};'
    query = re.sub(r'return (rom|psram|bs|ex)Access\(mode, (.*?), data\);', access, query)
    query = query.replace('return data;', 'return {};')
    if 'Access(' in query or re.search(r'\bmode\b|\bdata\b', query):
        raise ValueError('MCC native mapping adaptation incomplete')
    source += '\nauto MCC::nativeAddress(n24 address) -> snn::CodeAddress {' + query + '}\n'
    put('mcc-native.inc', includes(source, 'ares/sfc/coprocessor/mcc'), origin)
    origin = 'ares/sfc/coprocessor/coprocessor.cpp'
    source = includes(read(origin), 'ares/sfc/coprocessor')
    source = source.replace((ares / 'ares/sfc/coprocessor/mcc/mcc.cpp').as_posix(), (out / 'mcc-native.inc').as_posix())
    # NECDSP keeps its thread, clock and CPU synchronization; only the step is offline-bound.
    necdsp = 'ares/sfc/coprocessor/necdsp/necdsp.cpp'
    put('necdsp-native.inc', includes(replace_once(read(necdsp), '  exec();\n', '  snn::step_dsp();\n'),
                                      'ares/sfc/coprocessor/necdsp'), necdsp)
    source = replace_once(source, (ares / necdsp).as_posix(), (out / 'necdsp-native.inc').as_posix())
    # Super FX keeps its thread, clocks, buffers and bus arbitration; only the executed pipeline
    # byte is offline-bound. Each fetched byte records the physical memory it came from.
    origin = 'ares/sfc/coprocessor/superfx/memory.cpp'
    memory = read(origin)
    for anchor in ('if((address & 0xc00000) == 0x000000) {', 'return rom.read((((address & 0x3f0000) >> 1) | (address & 0x7fff)) & romMask);',
                   'if((address & 0xe00000) == 0x400000) {', 'return rom.read(address & romMask);',
                   'if((address & 0xfe0000) == 0x700000) {', 'return ram.read(address & ramMask);'):
        if anchor not in memory.split('auto SuperFX::write(')[0]:
            raise ValueError('upstream adaptation anchor changed: SuperFX::read ' + anchor)
    where = ('  auto nativeOrigin = [&](n24 address) -> snn::CodeAddress {\n'
             '    if((address & 0xc00000) == 0x000000) return {snn::CartROM, u32((((address & 0x3f0000) >> 1) | (address & 0x7fff)) & romMask)};\n'
             '    if((address & 0xe00000) == 0x400000) return {snn::CartROM, u32(address & romMask)};\n'
             '    if((address & 0xfe0000) == 0x700000) return {snn::CartRAM, u32(address & ramMask)};\n'
             '    return {};\n  };\n')
    memory = replace_once(memory, 'auto SuperFX::readOpcode(n16 address) -> n8 {\n', 'auto SuperFX::readOpcode(n16 address) -> n8 {\n' + where)
    memory = replace_once(memory, '        cache.buffer[dp++] = read(sp++);',
                          '        nativeCacheOrigin[dp] = nativeOrigin(sp);\n        cache.buffer[dp++] = read(sp++);')
    memory = replace_once(memory, '    return cache.buffer[offset];\n  }',
                          '    nativeFetched = nativeCacheOrigin[offset];\n    return cache.buffer[offset];\n  }')
    memory = replace_once(memory, '  if(regs.pbr <= 0x5f) {', '  nativeFetched = nativeOrigin(regs.pbr << 16 | address);\n  if(regs.pbr <= 0x5f) {')
    memory = replace_once(memory, '  regs.pipeline = readOpcode(regs.r[15]);', '  regs.pipeline = readOpcode(regs.r[15]);\n  nativePipe = nativeFetched;')
    memory = replace_once(memory, '  regs.pipeline = readOpcode(++regs.r[15]);', '  regs.pipeline = readOpcode(++regs.r[15]);\n  nativePipe = nativeFetched;')
    memory = replace_once(memory, '  cache.buffer[address] = data;', '  cache.buffer[address] = data;\n  nativeCacheOrigin[address] = {snn::GSUCache, u32(address)};')
    put('superfx-memory.inc', memory, origin)
    origin = 'ares/sfc/coprocessor/superfx/superfx.cpp'
    superfx = replace_once(read(origin), '  auto opcode = peekpipe();\n  debugger.instruction();\n  instruction(opcode);',
                           '  auto origin = nativePipe;\n  auto opcode = peekpipe();\n  debugger.instruction();\n  snn::step_gsu(origin, opcode);')
    superfx = replace_once(includes(superfx, 'ares/sfc/coprocessor/superfx'), (ares / 'ares/sfc/coprocessor/superfx/memory.cpp').as_posix(),
                           (out / 'superfx-memory.inc').as_posix())
    put('superfx-native.inc', superfx, origin)
    source = replace_once(source, (ares / origin).as_posix(), (out / 'superfx-native.inc').as_posix())
    # SA-1 is a WDC65816 in ares: the generated mode variants serve it; only its instruction
    # step is offline-bound. Its address queries follow SA1::read, the MMC and the S-CPU maps.
    sa1 = {name: read('ares/sfc/coprocessor/sa1/' + name) for name in ('memory.cpp', 'rom.cpp', 'bwram.cpp')}
    for name, anchor in [('memory.cpp', 'if((address & 0x40fe00) == 0x002200'),
                         ('memory.cpp', 'if(address.bit(22) && address.bit(21)) return r.mdr = bwram.readBitmap(address, data);'),
                         ('memory.cpp', 'if(address.bit(22)) return r.mdr = bwram.readLinear(address, data);'),
                         ('memory.cpp', '|| (address & 0x40f800) == 0x003000  //00-3f,80-bf:3000-37ff'),
                         ('rom.cpp', 'address = (address & 0x800000) >> 2 | (address & 0x3f0000) >> 1 | address & 0x007fff;'),
                         ('rom.cpp', 'if((address & 0x400000) && bsmemory.size()) return bsmemory.read(address, 0x00);'),
                         ('rom.cpp', 'if(lo && sa1.io.cbmode == 0) return read(address);\n    return read(sa1.io.cb << 20 | address & 0x0fffff);'),
                         ('rom.cpp', 'if(lo && sa1.io.fbmode == 0) return read(address);\n    return read(sa1.io.fb << 20 | address & 0x0fffff);'),
                         ('bwram.cpp', 'address = sa1.io.sbm * 0x2000 + (address & 0x1fff);'),
                         ('bwram.cpp', 'if(sa1.io.sw46 == 0) {\n    //$40-43:0000-ffff x  32 projection\n    address = (sa1.io.cbm & 0x1f) * 0x2000 + (address & 0x1fff);')]:
        if anchor not in sa1[name]:
            raise ValueError('upstream adaptation anchor changed: SA-1 ' + name)
    origin = 'ares/sfc/coprocessor/sa1/sa1.cpp'
    query = '''
auto SA1::nativeAddress(n24 address) -> snn::CodeAddress {
  if((address & 0x40fe00) == 0x002200) return {};
  if((address & 0x408000) == 0x008000 || (address & 0xc00000) == 0xc00000) {
    if((address & 0x408000) == 0x008000) address = (address & 0x800000) >> 2 | (address & 0x3f0000) >> 1 | address & 0x007fff;
    return nativeCPU(snn::SA1MMC, address);
  }
  if((address & 0x40e000) == 0x006000 || (address & 0xe00000) == 0x400000 || (address & 0xf00000) == 0x600000) {
    if(address.bit(22) && address.bit(21)) return {};  //bitmap view: not executable
    if(!address.bit(22)) {
      if(io.sw46) return {};
      address = (io.cbm & 0x1f) * 0x2000 + (address & 0x1fff);
    }
    if(!bwram.size()) return {};
    return {snn::CartRAM, bus.mirror(address, bwram.size())};
  }
  if((address & 0x40f800) == 0x000000 || (address & 0x40f800) == 0x003000) return nativeCPU(snn::SA1IRAM, address);
  return {};
}

auto SA1::nativeCPU(u32 kind, n24 address) -> snn::CodeAddress {
  if(kind == snn::SA1IRAM) {
    if(!iram.size()) return {};
    return {snn::SA1IRAM, bus.mirror(address, iram.size())};
  }
  if(kind == snn::SA1BWRAM) {
    if(address < 0x2000) address = io.sbm * 0x2000 + (address & 0x1fff);
    if(bwram.dma || !bwram.size()) return {};
    return {snn::CartRAM, bus.mirror(address, bwram.size())};
  }
  if((address & 0xffffe0) == 0x007fe0) return {};  //vector override window
  bool lo = address < 0x400000;
  address &= 0x3fffff;
  bool mode = false;
  u32 bank = 0;
  switch(address >> 20) {
  case 0: mode = io.cbmode; bank = io.cb; break;
  case 1: mode = io.dbmode; bank = io.db; break;
  case 2: mode = io.ebmode; bank = io.eb; break;
  default: mode = io.fbmode; bank = io.fb; break;
  }
  if(!lo || mode) address = bank << 20 | address & 0x0fffff;
  if((address & 0x400000) && bsmemory.size()) return {};
  if(!rom.size()) return {};
  return {snn::CartROM, bus.mirror(address, rom.size())};
}
'''
    step = replace_once(read(origin), '  debugger.instruction();\n  instruction();\n}', '  debugger.instruction();\n  snn::step_sa1();\n}')
    put('sa1-native.inc', includes(step, 'ares/sfc/coprocessor/sa1') + query, origin)
    source = replace_once(source, (ares / origin).as_posix(), (out / 'sa1-native.inc').as_posix())
    origin = 'ares/sfc/coprocessor/sa1/sa1.hpp'
    put('sfc/coprocessor/sa1/sa1.hpp', includes(replace_once(read(origin), 'struct SA1 : WDC65816, Thread {',
        'struct SA1 : WDC65816, Thread {\n  auto nativeAddress(n24 address) -> snn::CodeAddress;\n'
        '  auto nativeCPU(u32 kind, n24 address) -> snn::CodeAddress;'), 'ares/sfc/coprocessor/sa1'), origin)
    put('coprocessor.cpp', '#include "aot.hpp"\n' + source, 'ares/sfc/coprocessor/coprocessor.cpp')
    origin = 'ares/sfc/slot/bsmemory/bsmemory.hpp'
    put('sfc/slot/bsmemory/bsmemory.hpp', includes(replace_once(read(origin), 'struct BSMemoryCartridge : Thread {',
        'struct BSMemoryCartridge : Thread {\n  bool nativeReadable() const { return ROM || mode == Mode::Flash; }'),
        'ares/sfc/slot/bsmemory'), origin)
    for header, overlays in [
        ('sfc/coprocessor/coprocessor.hpp', ('sfc/coprocessor/mcc/mcc.hpp', 'sfc/coprocessor/sa1/sa1.hpp')),
        ('sfc/slot/slot.hpp', ('sfc/slot/bsmemory/bsmemory.hpp',))]:
        origin = 'ares/' + header
        source = includes(read(origin), str(('ares/' + header).rsplit('/', 1)[0]))
        for overlay in overlays:
            source = replace_once(source, (ares / ('ares/' + overlay)).as_posix(), (out / overlay).as_posix())
        put(header, source, origin)
    origin = 'ares/sfc/slot/bsmemory/bsmemory.cpp'
    source = replace_once(read(origin), '      fp->writes(manifest);', '      fp->resize(manifest.size());\n      fp->writes(manifest);')
    put('bsmemory-native.inc', includes(source, 'ares/sfc/slot/bsmemory'), origin)
    origin = 'ares/sfc/slot/slot.cpp'
    source = includes(read(origin), 'ares/sfc/slot')
    source = source.replace((ares / 'ares/sfc/slot/bsmemory/bsmemory.cpp').as_posix(), (out / 'bsmemory-native.inc').as_posix())
    put('slot.cpp', source, origin)

    # Generate every legal SM83 operation; CB's second byte is also address-bound.
    table = read('ares/component/processor/sm83/instruction.cpp')
    main, cb = table.split('auto SM83::instructionCB() -> void {')
    pattern = r'^\s*op\(0x([0-9a-f]{2}),\s*(\w+)(.*?)\)\s*$'
    main_rows = {int(op, 16): (name, args.removeprefix(',').strip())
                 for op, name, args in re.findall(pattern, main, re.M)}
    cb_rows = {int(op, 16): (name, args.removeprefix(',').strip())
               for op, name, args in re.findall(pattern, cb.split('//opcodes')[0], re.M)}
    if len(main_rows) != 245 or len(cb_rows) != 64:
        raise ValueError('SM83 instruction table changed')
    decls, defs = [], []
    registers = ('B', 'C', 'D', 'E', 'H', 'L', 'HL', 'A')
    for op in range(256):
        for prefix in ('', 'cb_'):
            method = f'native_{prefix}{op:02x}'
            decls.append(f'  auto {method}() -> void;')
            if not prefix:
                row = main_rows.get(op)
                statement = f'instruction{row[0]}({row[1]});' if row and op != 0xcb else 'snn::missing("sm83-unprepared-or-illegal", r.pc.word);'
            else:
                if op < 64:
                    name, args = cb_rows[op]
                else:
                    name = ('BIT', 'RES', 'SET')[(op >> 6) - 1] + ('_Index_Indirect' if op & 7 == 6 else '_Index_Direct')
                    args = f'{(op >> 3) & 7}, {registers[op & 7]}'
                statement = f'instruction{name}({args});'
            defs.append(f'auto SM83::{method}() -> void {{ {statement} }}')
    origin = 'ares/component/processor/sm83/sm83.hpp'
    put('component/processor/sm83/sm83.hpp', replace_once(read(origin), 'struct SM83 {',
        'struct SM83 {\n  auto nativeFetch() -> n8;\n' + '\n'.join(decls)), origin)
    origin = 'ares/component/processor/sm83/sm83.cpp'
    native = ('auto SM83::nativeFetch() -> n8 { return operand(); }\n' + '\n'.join(defs) +
              '\nauto SM83::instruction() -> void { snn::missing("forbidden-sm83-interpreter", r.pc.word); }\n'
              'auto SM83::instructionCB() -> void { snn::missing("forbidden-sm83-cb-interpreter", r.pc.word); }\n')
    source = includes(replace_once(read(origin), '#include "instruction.cpp"', native), 'ares/component/processor/sm83')
    source = source.replace((ares / 'ares/component/processor/sm83/sm83.hpp').as_posix(),
                            (out / 'component/processor/sm83/sm83.hpp').as_posix())
    put('sm83.cpp', '#include "aot.hpp"\n' + source, origin)
    origin = 'ares/gb/cpu/cpu.cpp'
    source = replace_once(read(origin), '  instruction();', '  snn::step_gb();')
    put('gb-cpu.cpp', '#include "aot.hpp"\n' + includes(source, 'ares/gb/cpu'), origin)

    origin = 'ares/gb/cartridge/board/board.hpp'
    source = replace_once(read(origin), '  VFS::Pak pak;',
        '  VFS::Pak pak;\n  virtual auto nativeAddress(n16) -> snn::CodeAddress { return {}; }\n'
        '  virtual auto nativeRAM() -> std::span<const n8> { return {}; }')
    put('gb/cartridge/board/board.hpp', source, origin)
    origin = 'ares/gb/cartridge/cartridge.hpp'
    source = includes(read(origin), 'ares/gb/cartridge')
    source = source.replace((ares / 'ares/gb/cartridge/board/board.hpp').as_posix(),
                            (out / 'gb/cartridge/board/board.hpp').as_posix())
    put('gb/cartridge/cartridge.hpp', source, origin)
    for board in ('linear', 'mbc1', 'mbc3', 'mbc5'):
        origin = f'ares/gb/cartridge/board/{board}.cpp'
        source = read(origin)
        _, begin, end = body(source, 'auto read(n16 address, n8 data) -> n8 override')
        query = source[begin + 1:end - 1]
        def board_return(m):
            expr = m[1]
            match = re.fullmatch(r'(rom|ram)\.read\((.*)\)', expr)
            if not match:
                return 'return {};'
            mem, address = match.groups()
            kind = 'GBROM' if mem == 'rom' else 'GBCartRAM'
            return ('{ if(!' + mem + ')return {}; return {snn::' + kind + ', '
                    'Memory::mirror((' + address + ') & ' + mem + '.mask(), ' + mem + '.size()), '
                    'unsigned(' + mem + '.read(' + address + '))}; }')
        query = re.sub(r'return ([^;]+);', board_return, query)
        source = replace_once(source, '  auto load() -> void override {',
            '  auto nativeAddress(n16 address) -> snn::CodeAddress override {' + query + '}\n'
            '  auto nativeRAM() -> std::span<const n8> override { return {ram.data(), ram.size()}; }\n'
            '  auto load() -> void override {')
        put(f'gb/cartridge/board/{board}.cpp', source, origin)
    origin = 'ares/gb/cartridge/board/board.cpp'
    source = includes(read(origin), 'ares/gb/cartridge/board')
    for board in ('linear', 'mbc1', 'mbc3', 'mbc5'):
        source = source.replace((ares / f'ares/gb/cartridge/board/{board}.cpp').as_posix(),
                                (out / f'gb/cartridge/board/{board}.cpp').as_posix())
    put('gb-board.inc', source, origin)
    origin = 'ares/gb/cartridge/cartridge.cpp'
    source = includes(read(origin), 'ares/gb/cartridge')
    source = source.replace((ares / 'ares/gb/cartridge/board/board.cpp').as_posix(), (out / 'gb-board.inc').as_posix())
    put('gb-cartridge.cpp', source, origin)
