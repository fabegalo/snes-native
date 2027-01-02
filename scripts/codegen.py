"""Address-bound native operations over the physical memories selected by hardware."""
import json
import re
from content import sha
from family import board_text
from ram_aot import (GSU_CACHE, SA1_IRAM, captured_bootstraps, discover, game_boy_writes,
                     spc_loader_writes, spc_local_patches)


def captures_from(directory):
    files = sorted(directory.glob('*.bin')) if directory.exists() else []
    if len(files) > 200 or sum(p.stat().st_size for p in files) > 1024**3:
        raise ValueError('discovery budget exceeded')
    cpu, spc, gb, gsu = [], [], [], []
    for p in files:
        data = p.read_bytes()
        if p.name == 'cpu-' + sha(data) + '.bin' and len(data) == 131072:
            cpu.append((2, 0, data))
        elif p.name == 'spc-' + sha(data) + '.bin' and len(data) == 65536:
            spc.append(data)
        else:
            m = re.fullmatch(r'memory-(\d+)-([0-9a-f]{8})-([0-9a-f]{64})\.bin', p.name)
            if not m or m[3] != sha(data):
                raise ValueError('capture hash mismatch: ' + p.name)
            kind, base = int(m[1]), int(m[2], 16)
            if kind not in (2, 3, 4, 5, 8, 9, 13, 14, 15, GSU_CACHE, SA1_IRAM) or base % 65536 or base >= 8 * 1024 * 1024 or not 0 < len(data) <= 65536:
                raise ValueError('invalid native discovery image: ' + p.name)
            # SA-1 IRAM uses the same WDC65816 table as the S-CPU.
            target = gsu if kind == GSU_CACHE else gb if kind in (13, 14, 15) else cpu
            target.append((kind, base, data))
    return cpu, spc, gb, gsu, files


def arrays(f, images):
    for n, (_, _, data) in enumerate(images):
        f.write(f'static const Op* const image{n}[]={{\n')
        for start in range(0, len(data), 32):
            f.write(','.join('&op' + str(v) for v in data[start:start + 32]) + ',\n')
        f.write('};\n')


def sparse_table(f, sparse):
    """Sorted (kind, offset, byte) keys for sparse static variants; same address and byte guard."""
    keys = sorted({kind << 32 | (base+n) << 8 | byte for kind, base, data in sparse for n, byte in enumerate(data)})
    present = {key & 255 for key in keys}
    f.write('static const Op* const sparse_ops[256]={' + ','.join(
        f'&op{b}' if b in present else 'nullptr' for b in range(256)) + '};\n')
    # A sentinel keeps the array non-empty; it is excluded from the search range.
    f.write('static const std::uint64_t sparse_keys[]={' + ''.join(f'{k}ull,' for k in keys) + '0xffffffffffffffffull};\n'
            'static const Op* sparse(std::uint64_t kind,std::uint64_t offset,unsigned byte){\n'
            'return std::binary_search(std::begin(sparse_keys),std::end(sparse_keys)-1,kind<<32|offset<<8|byte)?sparse_ops[byte]:nullptr;}\n')


def lookup(f, images, sparse_images=()):
    """Dense images keep O(1) arrays; sparse static variants use a binary search."""
    sparse_table(f, sparse_images)
    f.write('static const Op* lookup(snn::CodeAddress a){\n')
    for n, (kind, base, _) in enumerate(images):
        f.write(f'if(a.kind=={kind} && a.offset>={base} && a.offset-{base}<std::size(image{n})){{'
                f'auto e=image{n}[a.offset-{base}];if(e->byte==a.byte)return e;}}\n')
    f.write('return sparse(a.kind,a.offset,a.byte);}\n')


def metadata(f, info, ipl, media):
    profile = info.get('profile', 'cartridge')
    for name, value in [('rom_sha256', info['sha256']), ('ipl_sha256', sha(ipl)),
                        ('boards_sha256', sha(board_text(info).encode())), ('profile', profile),
                        ('board', info['mapping'].upper() if profile == 'cartridge' else profile.upper()),
                        ('region', info['region']), ('gb_mapper', media.get('gb-rom', ({}, b''))[0].get('mapper', ''))]:
        f.write('const char* snn::' + name + '(){return ' + json.dumps(value) + ';}\n')
    f.write(f'unsigned snn::save_size(){{return {info["sram_bytes"]};}}\n')
    f.write(f'bool snn::persistent_save(){{return {str(bool(info["battery_backed"])).lower()};}}\n')
    fields = [('media_sha256', 'sha256', 'const char*', '""'),
              ('media_source_sha256', 'source_sha256', 'const char*', '""'),
              ('media_size', 'bytes', 'unsigned', '0'), ('media_offset', 'payload_offset', 'unsigned', '0'),
              ('media_ram_size', 'ram_bytes', 'unsigned', '0'), ('media_battery', 'battery', 'bool', 'false')]
    for function, key, result, default in fields:
        f.write(f'{result} snn::{function}(const char* role){{\n')
        for role, (meta, _) in sorted(media.items()):
            value = meta.get(key, meta['sha256'] if key == 'source_sha256' else (False if key == 'battery' else 0))
            f.write('if(!std::strcmp(role,' + json.dumps(role) + '))return ' + json.dumps(value) + ';\n')
        f.write('return ' + default + ';}\n')


def generate(info, rom, ipl, captures, out, media=None):
    media = media or {}
    out.mkdir(parents=True, exist_ok=True)
    cpu_images, spc_images, gb_images, gsu_images, files = captures_from(captures)
    static_cpu, static_spc, report = discover(info, rom, media)
    relocated, complete = spc_loader_writes(captured_bootstraps(spc_images), (), bootstrap=True)
    report['spc_captured_relocation'] = dict(variants=len(relocated), within_budget=complete)
    static_spc.extend((target, bytes([value])) for target, value in sorted(relocated))
    patches = spc_local_patches(spc_images)
    report['spc_local_patch_variants'] = len(patches)
    static_spc.extend((target, bytes([value])) for target, value in patches)
    static_gb = game_boy_writes(media)
    report['gb_constant_write_variants'] = len(static_gb)
    (out / 'preparation.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    extra = [(kind, 0, media[role][1]) for role, kind in
             [('slot-a', 6), ('slot-b', 7), ('bs-memory', 5), ('bs-flash', 5)] if role in media]
    cpu_images = [(1, 0, rom)] + extra + cpu_images
    if 'gb-rom' in media:
        gb_images = [(11, 0, media['gb-rom'][1]), (12, 0, media['gb-boot'][1])] + gb_images
    prefix = ('// Local translation of input software; do not distribute.\n'
              '#include <sfc/sfc.hpp>\n#include "aot.hpp"\n#include <algorithm>\n#include <cstring>\n'
              'using namespace ares;\nusing namespace ares::SuperFamicom;\n')
    with (out / 'cpu-guest.cpp').open('w', encoding='utf-8', newline='\n') as f:
        f.write(prefix + 'struct Op { unsigned byte; void(WDC65816::*run[4])(); };\n')
        for op in sorted(set().union(*(set(data) for _, _, data in cpu_images + static_cpu))):
            f.write(f'static const Op op{op}={{{op},{{' + ','.join(f'&WDC65816::native_{op:02x}_{m}' for m in range(4)) + '}};\n')
        arrays(f, cpu_images)
        lookup(f, cpu_images, static_cpu)
        f.write('void snn::step_cpu(){unsigned pc=cpu.r.pc.d;auto e=lookup(snn::cpu_address(pc));\n'
                'if(!e)snn::missing("cpu",pc);unsigned mode=(cpu.r.p.m?2:0)|(cpu.r.p.x?1:0);\n'
                'if(cpu.nativeFetch()!=e->byte)snn::missing("cpu-fetch-guard",pc);\n'
                '(cpu.*e->run[mode])();++snn::cpu_retired;}\n')
        # The SA-1 is a second 65C816 with its own context and bus; it shares the prepared tables.
        f.write('void snn::step_sa1(){unsigned pc=sa1.r.pc.d;auto e=lookup(snn::sa1_address(pc));\n'
                'if(!e)snn::missing("sa1",pc);unsigned mode=(sa1.r.p.m?2:0)|(sa1.r.p.x?1:0);\n'
                'if(sa1.nativeFetch()!=e->byte)snn::missing("sa1-fetch-guard",pc);\n'
                '(sa1.*e->run[mode])();++snn::sa1_retired;}\n')
        metadata(f, info, ipl, media)
    with (out / 'spc-guest.cpp').open('w', encoding='utf-8', newline='\n') as f:
        f.write(prefix + 'struct Op { unsigned byte; void(SPC700::*run)(); };\n')
        for op in sorted(set(ipl).union(*(set(data) for data in spc_images), *(set(data) for _, data in static_spc))):
            f.write(f'static const Op op{op}={{{op},&SPC700::native_{op:02x}}};\n')
        arrays(f, [(0, 0, ipl)] + [(0, 0, data) for data in spc_images])
        sparse_table(f, [(0, base, data) for base, data in static_spc])
        f.write('void snn::step_spc(){unsigned pc=smp.r.pc.w;const Op* e=nullptr;\n'
                'if(pc>=0xffc0 && smp.nativeIPL())e=image0[pc-0xffc0];\n'
                'else if((pc&0xfff0)!=0xf0){[[maybe_unused]] unsigned v=smp.nativePeek(pc);\n')
        for n in range(1, len(spc_images)+1):
            f.write(f'if(!e && image{n}[pc]->byte==v)e=image{n}[pc];\n')
        f.write('if(!e)e=sparse(0,pc,v);\n}\nif(!e)snn::missing("spc",pc);\n'
                'if(smp.nativeFetch()!=e->byte)snn::missing("spc-fetch-guard",pc);\n'
                '(smp.*e->run)();++snn::spc_retired;}\n')
    with (out / 'gb-guest.cpp').open('w', encoding='utf-8', newline='\n') as f:
        f.write(prefix + 'struct Op {unsigned byte;void(SM83::*run)();void(SM83::*cb)();bool prefix;};\n')
        for op in sorted(set().union(*(set(data) for _, _, data in gb_images + static_gb))):
            f.write(f'static const Op op{op}={{{op},&SM83::native_{op:02x},&SM83::native_cb_{op:02x},{str(op == 0xcb).lower()}}};\n')
        arrays(f, gb_images)
        lookup(f, gb_images, static_gb)
        f.write('void snn::step_gb(){auto& gb=ares::GameBoy::cpu;unsigned pc=gb.r.pc.word;\n'
                'auto e=lookup(snn::gb_address(pc));if(!e)snn::missing("sm83",pc);\n'
                'if(gb.nativeFetch()!=e->byte)snn::missing("sm83-fetch-guard",pc);\n'
                'if(e->prefix){pc=gb.r.pc.word;auto cb=lookup(snn::gb_address(pc));\n'
                'if(!cb)snn::missing("sm83",pc);\n'
                'if(gb.nativeFetch()!=cb->byte)snn::missing("sm83-fetch-guard",pc);(gb.*cb->cb)();}\n'
                'else (gb.*e->run)();++snn::gb_retired;}\n')
    with (out / 'dsp-guest.cpp').open('w', encoding='utf-8', newline='\n') as f:
        f.write(dsp_program(media))
    with (out / 'gsu-guest.cpp').open('w', encoding='utf-8', newline='\n') as f:
        f.write(prefix)
        if info.get('profile') != 'superfx':
            f.write('void snn::step_gsu(snn::CodeAddress,unsigned){snn::missing("gsu",0);}\n')
        else:
            # GSU RAM shares the CPU's cartridge-RAM variants; CPU-written cache bytes are their own kind.
            images = [i for i in cpu_images if i[0] in (1, 3)] + gsu_images
            sparse = [i for i in static_cpu if i[0] in (3, 16)] + [(17, 0, bytes([1]))]  # STOP/power pipeline NOP
            f.write('struct Op { unsigned byte; void(GSU::*run)(); };\n')
            for op in sorted(set().union(*(set(data) for _, _, data in images + sparse))):
                f.write(f'static const Op op{op}={{{op},&GSU::native_{op:02x}}};\n')
            arrays(f, images)
            lookup(f, images, sparse)
            f.write('void snn::step_gsu(snn::CodeAddress a,unsigned opcode){a.byte=opcode;auto e=lookup(a);\n'
                    'if(!e){snn::gsu_origin=a;snn::missing("gsu",unsigned(superfx.regs.pbr<<16|superfx.regs.r[15]));}\n'
                    '(superfx.*e->run)();++snn::gsu_retired;}\n')
    return [dict(file=p.name, sha256=sha(p.read_bytes())) for p in files]


def dsp_program(media):
    """uPD7725 program ROM: every address bound offline to compiled semantics for its word."""
    head = ('// Local translation of input firmware; do not distribute.\n'
            '#include <sfc/sfc.hpp>\n#include "aot.hpp"\nusing namespace ares::SuperFamicom;\n')
    if 'dsp-firmware' not in media:
        return head + 'void snn::step_dsp(){snn::missing("dsp",unsigned(necdsp.regs.pc));}\n'
    data = media['dsp-firmware'][1]
    words = [int.from_bytes(data[n*3:n*3+3], 'little') for n in range(2048)]
    text = head + ''.join(f'static void w{w:06x}(){{necdsp.nativeStep<0x{w:06x}>();}}\n' for w in sorted(set(words)))
    text += 'struct DspOp{unsigned word;void(*run)();};\nstatic const DspOp program[2048]={\n'
    text += ''.join(f'{{0x{w:06x},&w{w:06x}}},' + ('\n' if n % 8 == 7 else '') for n, w in enumerate(words))
    # The program ROM is hashed firmware; the guard still compares the word the hardware holds.
    text += ('};\nvoid snn::step_dsp(){unsigned pc=unsigned(necdsp.regs.pc);\n'
             'if(pc>=2048)snn::missing("dsp",pc);const auto& e=program[pc];\n'
             'if(unsigned(necdsp.programROM[pc])!=e.word)snn::missing("dsp-fetch-guard",pc);\n'
             'e.run();++snn::dsp_retired;}\n')
    return text
