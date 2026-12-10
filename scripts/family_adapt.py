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
    put('coprocessor.cpp', '#include "aot.hpp"\n' + source, origin)
    origin = 'ares/sfc/slot/bsmemory/bsmemory.hpp'
    put('sfc/slot/bsmemory/bsmemory.hpp', includes(replace_once(read(origin), 'struct BSMemoryCartridge : Thread {',
        'struct BSMemoryCartridge : Thread {\n  bool nativeReadable() const { return ROM || mode == Mode::Flash; }'),
        'ares/sfc/slot/bsmemory'), origin)
    for header, before, after in [
        ('sfc/coprocessor/coprocessor.hpp', 'sfc/coprocessor/mcc/mcc.hpp', 'sfc/coprocessor/mcc/mcc.hpp'),
        ('sfc/slot/slot.hpp', 'sfc/slot/bsmemory/bsmemory.hpp', 'sfc/slot/bsmemory/bsmemory.hpp')]:
        origin = 'ares/' + header
        source = includes(read(origin), str(('ares/' + header).rsplit('/', 1)[0]))
        source = source.replace((ares / ('ares/' + before)).as_posix(), (out / after).as_posix())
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
