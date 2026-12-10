"""Audited build-local overlays. The pinned submodule is never edited."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ARES = ROOT / 'external/ares'


def blob(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def verify_pin(lock):
    """A checkout is checked with Git; a release package against its exported Git blob ids."""
    manifest = ROOT / 'external/ares-source.json'
    if (ARES / '.git').exists() or not manifest.exists():
        revision = subprocess.check_output(['git', '-C', str(ARES), 'rev-parse', 'HEAD'], text=True).strip()
        if revision != lock['revision']:
            raise ValueError('ares revision mismatch')
        dirty = subprocess.check_output(['git', '-C', str(ARES), 'status', '--porcelain', '--untracked-files=all'], text=True)
        if dirty:
            raise ValueError('ares contains unrecorded modifications')
        return
    exported = json.loads(manifest.read_text(encoding='utf-8'))
    if exported['revision'] != lock['revision']:
        raise ValueError('ares revision mismatch')
    present = {p.relative_to(ARES).as_posix() for p in ARES.rglob('*') if p.is_file()}
    if present != set(exported['files']):
        raise ValueError('ares export contains added or missing files')
    for name, identity in exported['files'].items():
        if blob((ARES / name).read_bytes()) != identity:
            raise ValueError('ares file differs from the pinned revision: ' + name)


def adapt(out):
    lock = json.loads((ROOT / 'deps.lock.json').read_text())['ares']
    verify_pin(lock)
    out.mkdir(parents=True, exist_ok=True)
    receipts = {}

    def read(p):
        return (ARES / p).read_text(encoding='utf-8')

    def put(name, source, origin):
        dest = out / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists() or dest.read_text(encoding='utf-8') != source:
            dest.write_text(source, encoding='utf-8', newline='\n')
        receipts[name] = dict(input=origin, input_sha256=hashlib.sha256((ARES / origin).read_bytes()).hexdigest(),
                              output_sha256=hashlib.sha256(source.encode()).hexdigest())

    def includes(source, folder):
        return re.sub(r'#include "([^\"]+)"', lambda m: '#include "' + (ARES / folder / m[1]).as_posix() + '"', source)

    def replace_once(s, old, new):
        if s.count(old) != 1:
            raise ValueError('upstream adaptation anchor changed: ' + old[:80])
        return s.replace(old, new)

    cpu_defs, cpu_decls = [], []
    table = read('ares/component/processor/wdc65816/instruction.hpp')
    rows = re.findall(r'^\s*op([AMX])\(0x([0-9a-f]{2}),\s*(\w+)(.*?)\)\s*(?://.*)?$', table, re.M)
    if len(rows) != 256 or len({r[1] for r in rows}) != 256:
        raise ValueError('incomplete WDC65816 opcode table')
    for mode in range(4):
        for kind, op, name, args in rows:
            width = (8 if mode & (2 if kind == 'M' else 1) else 16)
            if kind != 'A':
                name += str(width)
            args = args.removeprefix(',').strip()
            args = re.sub(r'([mx])\((\w+)\)', lambda m: '&WDC65816::algorithm' + m[2] + str(8 if mode & (2 if m[1] == 'm' else 1) else 16), args)
            method = f'native_{op}_{mode}'
            cpu_decls.append(f'  auto {method}() -> void;')
            cpu_defs.append(f'auto WDC65816::{method}() -> void {{ instruction{name}({args}); }}')
    origin = 'ares/component/processor/wdc65816/wdc65816.hpp'
    put('component/processor/wdc65816/wdc65816.hpp', replace_once(read(origin), 'struct WDC65816 {',
        'struct WDC65816 {\n  auto nativeFetch() -> n8;\n' + '\n'.join(cpu_decls)), origin)
    origin = 'ares/component/processor/wdc65816/wdc65816.cpp'
    intr = read('ares/component/processor/wdc65816/instruction.cpp').split('auto WDC65816::instruction()')[0]
    source = replace_once(read(origin), '#include "instruction.cpp"', intr + '\nauto WDC65816::nativeFetch() -> n8 { return fetch(); }\n' + '\n'.join(cpu_defs) +
                          '\nauto WDC65816::instruction() -> void { snn::missing("forbidden-65c816-interpreter", r.pc.d); }')
    source = includes(source, 'ares/component/processor/wdc65816')
    source = source.replace((ARES / 'ares/component/processor/wdc65816/wdc65816.hpp').as_posix(),
                            (out / 'component/processor/wdc65816/wdc65816.hpp').as_posix())
    put('wdc65816.cpp', '#include "aot.hpp"\n' + source, origin)

    table = read('ares/component/processor/spc700/instruction.cpp')
    rows = re.findall(r'^\s*op\(0x([0-9a-f]{2}),\s*(\w+)(.*?)\)\s*$', table, re.M)
    if len(rows) != 256 or len({r[0] for r in rows}) != 256:
        raise ValueError('incomplete SPC700 opcode table')
    spc_decls, spc_defs = [], []
    for op, name, args in rows:
        args = args.removeprefix(',').strip()
        args = re.sub(r'fp\((\w+)\)', r'&SPC700::algorithm\1', args)
        spc_decls.append(f'  auto native_{op}() -> void;')
        spc_defs.append(f'auto SPC700::native_{op}() -> void {{ instruction{name}({args}); }}')
    origin = 'ares/component/processor/spc700/spc700.hpp'
    put('component/processor/spc700/spc700.hpp', replace_once(read(origin), 'struct SPC700 {',
        'struct SPC700 {\n  auto nativeFetch() -> n8;\n' + '\n'.join(spc_decls)), origin)
    origin = 'ares/component/processor/spc700/spc700.cpp'
    source = replace_once(read(origin), '#include "instruction.cpp"', 'auto SPC700::nativeFetch() -> n8 { return fetch(); }\n' + '\n'.join(spc_defs) +
                          '\nauto SPC700::instruction() -> void { snn::missing("forbidden-spc700-interpreter", r.pc.w); }')
    source = includes(source, 'ares/component/processor/spc700')
    source = source.replace((ARES / 'ares/component/processor/spc700/spc700.hpp').as_posix(),
                            (out / 'component/processor/spc700/spc700.hpp').as_posix())
    put('spc700.cpp', '#include "aot.hpp"\n' + source, origin)

    # uPD7725/uPD96050: the opcode dispatcher is removed. Each instruction word becomes a
    # template argument, so offline-generated code binds a program address to compiled semantics.
    origin = 'ares/component/processor/upd96050/instructions.cpp'
    semantics = read(origin)
    native = semantics.split('auto uPD96050::execOP(n24 opcode) -> void {')[1]
    native = 'template<u32 Word> inline auto uPD96050::nativeOP() -> void {\n  const n24 opcode = Word;' + native
    native = replace_once(native, 'auto uPD96050::execRT(n24 opcode) -> void {\n  execOP(opcode);',
                          'template<u32 Word> inline auto uPD96050::nativeRT() -> void {\n  nativeOP<Word>();')
    native = replace_once(native, 'auto uPD96050::execJP(n24 opcode) -> void {',
                          'template<u32 Word> inline auto uPD96050::nativeJP() -> void {\n  const n24 opcode = Word;')
    native = native.split('auto uPD96050::execLD(n24 opcode) -> void {')[0]
    step = ('template<u32 Word> inline auto uPD96050::nativeStep() -> void {\n  regs.pc++;\n'
            '  if constexpr((Word >> 22) == 0) nativeOP<Word>();\n  else if constexpr((Word >> 22) == 1) nativeRT<Word>();\n'
            '  else if constexpr((Word >> 22) == 2) nativeJP<Word>();\n  else execLD(Word);\n'
            '  i32 result = (i32)regs.k * regs.l;\n  regs.m = result >> 15;\n  regs.n = result <<  1;\n}\n')
    if 'auto uPD96050::exec() -> void {\n  n24 opcode = programROM[regs.pc++];' not in semantics or 'regs.n = result <<  1;' not in semantics:
        raise ValueError('upstream adaptation anchor changed: uPD96050::exec')
    origin = 'ares/component/processor/upd96050/upd96050.hpp'
    header = replace_once(read(origin), 'struct uPD96050 {',
        'struct uPD96050 {\n  template<u32 Word> auto nativeOP() -> void;\n  template<u32 Word> auto nativeRT() -> void;\n'
        '  template<u32 Word> auto nativeJP() -> void;\n  template<u32 Word> auto nativeStep() -> void;')
    header = replace_once(header, '\n}\n', '\n' + native + step + '}\n')
    put('component/processor/upd96050/upd96050.hpp', header, origin)
    origin = 'ares/component/processor/upd96050/upd96050.cpp'
    interpreter = semantics.split('auto uPD96050::execOP(n24 opcode) -> void {')[0]
    source = replace_once(read(origin), '#include "instructions.cpp"',
        'auto uPD96050::exec() -> void { snn::missing("forbidden-upd7725-interpreter", u32(regs.pc)); }\n'
        'auto uPD96050::execOP(n24 opcode) -> void {' + semantics.split('auto uPD96050::execOP(n24 opcode) -> void {')[1])
    if 'switch(opcode >> 22)' not in interpreter:
        raise ValueError('upstream adaptation anchor changed: uPD96050 dispatcher')
    source = includes(source, 'ares/component/processor/upd96050')
    source = source.replace((ARES / 'ares/component/processor/upd96050/upd96050.hpp').as_posix(),
                            (out / 'component/processor/upd96050/upd96050.hpp').as_posix())
    put('upd96050.cpp', '#include "aot.hpp"\n' + source, origin)

    # GSU (Super FX): the opcode switch is removed; each opcode byte becomes a member whose
    # register operand is a constant. The pipeline byte keeps its physical origin for binding.
    table = read('ares/component/processor/gsu/instruction.cpp')
    widths = {'op': 1, 'op4': 4, 'op6': 6, 'op12': 12, 'op15': 15, 'op16': 16}
    gsu_rows = {}
    for macro, op, name, args in re.findall(r'^\s*(op\d*)\s*\((0x[0-9a-f]{2}),\s*(\w+)(.*?)\)\s*(?://.*)?$', table, re.M):
        for n in range(widths[macro]):
            code = int(op, 16) + n
            gsu_rows[code] = (name, args.removeprefix(',').strip() if macro == 'op' else f'{code & 15}')
    if sorted(gsu_rows) != list(range(256)):
        raise ValueError('incomplete GSU opcode table')
    origin = 'ares/component/processor/gsu/gsu.hpp'
    header = replace_once(read(origin), 'struct GSU {',
        'struct GSU {\n  snn::CodeAddress nativePipe{snn::GSUFixed, 0, 1}, nativeFetched;\n'
        '  snn::CodeAddress nativeCacheOrigin[512];\n' + ''.join(f'  auto native_{op:02x}() -> void;\n' for op in range(256)))
    put('component/processor/gsu/gsu.hpp', includes(header, 'ares/component/processor/gsu'), origin)
    origin = 'ares/component/processor/gsu/instructions.cpp'
    put('gsu-instructions.inc', replace_once(read(origin), '  regs.pipeline = 0x01;  //nop\n',
        '  regs.pipeline = 0x01;  //nop\n  nativePipe = {snn::GSUFixed, 0, 1};\n'), origin)
    origin = 'ares/component/processor/gsu/gsu.cpp'
    source = replace_once(read(origin), '#include "instruction.cpp"',
        ''.join(f'auto GSU::native_{op:02x}() -> void {{ instruction{name}({args}); }}\n' for op, (name, args) in sorted(gsu_rows.items())) +
        'auto GSU::instruction(n8) -> void { snn::missing("forbidden-gsu-interpreter", u32(regs.r[15])); }')
    source = replace_once(source, '  regs.pipeline = 0x01;  //nop\n', '  regs.pipeline = 0x01;  //nop\n  nativePipe = {snn::GSUFixed, 0, 1};\n')
    source = includes(source, 'ares/component/processor/gsu')
    for name, local in [('gsu.hpp', 'component/processor/gsu/gsu.hpp'), ('instructions.cpp', 'gsu-instructions.inc')]:
        source = replace_once(source, (ARES / 'ares/component/processor/gsu' / name).as_posix(), (out / local).as_posix())
    put('gsu.cpp', '#include "aot.hpp"\n' + source, origin)

    for part, old, new in [('cpu', 'return instruction();', 'return snn::step_cpu();'),
                            ('smp', '  instruction();', '  snn::step_spc();')]:
        origin = f'ares/sfc/{part}/{part}.cpp'
        source = replace_once(read(origin), old, new)
        if part == 'smp':
            source = replace_once(source, '#include "memory.cpp"', '#include "memory.cpp"\nauto SMP::nativePeek(n16 a) -> n8 { return readRAM(a); }')
        else:
            for mapping in ('"00-3f,80-bf:0000-1fff", 0x2000', '"7e-7f:0000-ffff", 0x20000'):
                source = replace_once(source, f'  bus.map(reader, writer, {mapping});',
                    f'  bus.nativeKind[bus.map(reader, writer, {mapping})] = snn::WRAM;')
        put(part + '.cpp', '#include "aot.hpp"\n' + includes(source, f'ares/sfc/{part}'), origin)
    origin = 'ares/sfc/smp/smp.hpp'
    put('sfc/smp/smp.hpp', replace_once(read(origin), 'struct SMP : SPC700, Thread {',
        'struct SMP : SPC700, Thread {\n  bool nativeIPL() const { return io.iplromEnable; }\n'
        '  auto nativePeek(n16 address) -> n8;'), origin)
    origin = 'ares/sfc/memory/memory.hpp'
    put('sfc/memory/memory.hpp', includes(replace_once(read(origin), 'struct Bus {',
        'struct Bus {\n  unsigned nativeKind[256] = {};\n'
        '  snn::CodeAddress nativeCode(n24 a) const { return {nativeKind[lookup[a]], unsigned(target[a])}; }'), 'ares/sfc/memory'), origin)
    origin = 'ares/sfc/memory/memory.cpp'
    source = replace_once(read(origin), '    counter[id] = 0;', '    counter[id] = 0;\n    nativeKind[id] = snn::Unknown;')
    source = replace_once(source, '  reader[id] = read;', '  nativeKind[id] = snn::Unknown;\n  reader[id] = read;')
    put('memory.cpp', includes(source, 'ares/sfc/memory'), origin)
    origin = 'ares/sfc/cartridge/load.cpp'
    source = replace_once(read(origin), 'for(auto leaf : node.find("map")) loadMap(leaf, rom);',
        'for(auto leaf : node.find("map")) bus.nativeKind[loadMap(leaf, rom)] = snn::CartROM;')
    source = replace_once(source, 'for(auto leaf : node.find("map")) loadMap(leaf, ram);',
        'for(auto leaf : node.find("map")) bus.nativeKind[loadMap(leaf, ram)] = snn::CartRAM;')
    source = replace_once(source, 'loadMap(map, std::bind_front(&MCC::mcuRead, &mcc), std::bind_front(&MCC::mcuWrite, &mcc));',
        'bus.nativeKind[loadMap(map, std::bind_front(&MCC::mcuRead, &mcc), std::bind_front(&MCC::mcuWrite, &mcc))] = snn::MCC;')
    for slot, kind in [('A', 'SlotA'), ('B', 'SlotB')]:
        # The pinned upstream accidentally routes slot B's RAM through its ROM callbacks.
        if slot == 'B':
            bad = 'for(auto map : node.find("ram/map")) {\n    loadMap(map, std::bind_front(&SufamiTurboCartridge::readROM, &sufamiturboB), std::bind_front(&SufamiTurboCartridge::writeROM, &sufamiturboB));'
            good = bad.replace('readROM', 'readRAM').replace('writeROM', 'writeRAM')
            source = replace_once(source, bad, good)
        for memory in ('ROM', 'RAM'):
            old = f'loadMap(map, std::bind_front(&SufamiTurboCartridge::read{memory}, &sufamiturbo{slot}), std::bind_front(&SufamiTurboCartridge::write{memory}, &sufamiturbo{slot}));'
            source = replace_once(source, old, 'bus.nativeKind[' + old[:-1] + f'] = snn::{kind}{memory};')
    for memory, kind in [('cpurom', 'CartROM'), ('cpuram', 'CartRAM')]:
        source = replace_once(source, f'      loadMap(map, superfx.{memory});', f'      bus.nativeKind[loadMap(map, superfx.{memory})] = snn::{kind};')
    for memory, name, kind in [('ROM', 'rom', 'SA1MMC'), ('BWRAM', 'bwram', 'SA1BWRAM'), ('IRAM', 'iram', 'SA1IRAM')]:
        old = f'      loadMap(map, std::bind_front(&SA1::{memory}::readCPU, &sa1.{name}), std::bind_front(&SA1::{memory}::writeCPU, &sa1.{name}));'
        source = replace_once(source, old, '      bus.nativeKind[' + old.strip()[:-1] + f'] = snn::{kind};')
    put('cartridge-load.inc', source, origin)
    origin = 'ares/sfc/cartridge/cartridge.cpp'
    source = includes(read(origin), 'ares/sfc/cartridge')
    source = source.replace((ARES / 'ares/sfc/cartridge/load.cpp').as_posix(), (out / 'cartridge-load.inc').as_posix())
    put('cartridge.cpp', source, origin)
    origin = 'ares/ares/ares.hpp'
    put('ares/ares.hpp', '#include "native.hpp"\n' + replace_once(read(origin), 'static constexpr bool Threaded = true',
                                    'static constexpr bool Threaded = false'), origin)
    origin = 'ares/ares/ares.cpp.in'
    source = replace_once(read(origin), '#include <ares/resource/resource.cpp>', '')
    for key, value in [('ARES_NAME', 'snes-native'), ('ARES_VERSION', 'research'),
                       ('ARES_LEGAL_COPYRIGHT_SHORT', 'ares team, Near et al'),
                       ('ARES_WEBSITE', 'github.com/fabegalo/snes-native')]:
        source = source.replace('@' + key + '@', value)
    put('ares.cpp', source, origin)
    # Retain real upstream pointer sprites; the normal ares build embeds these too.
    resources = 'namespace Resource::Sprite::SuperFamicom {\n'
    for color in ('Blue', 'Green', 'Red'):
        path = f'ares/ares/resource/sprite/sfc/crosshair-{color.lower()}.png'
        data = (ARES / path).read_bytes()
        resources += f'inline const unsigned char Crosshair{color}[]={{' + ','.join(map(str, data)) + '};\n'
        receipts[path] = dict(input=path, input_sha256=hashlib.sha256(data).hexdigest())
    put('ares/resource/resource.hpp', resources + '}\n', 'ares/ares/resource/resource.bml')
    from family_adapt import adapt_family
    adapt_family(read, put, includes, replace_once, out, ARES)
    (out / 'adaptation.json').write_text(json.dumps(receipts, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    adapt(Path(sys.argv[1]).resolve())
