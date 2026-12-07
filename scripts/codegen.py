"""Address-bound native operations over the physical memories selected by hardware."""
import json
import re
from content import sha
from family import board_text
from ram_aot import discover, game_boy_writes


def captures_from(directory):
    files = sorted(directory.glob('*.bin')) if directory.exists() else []
    if len(files) > 200 or sum(p.stat().st_size for p in files) > 1024**3:
        raise ValueError('discovery budget exceeded')
    cpu, spc, gb = [], [], []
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
            if kind not in (2, 3, 4, 5, 8, 9, 13, 14, 15) or base % 65536 or base >= 8 * 1024 * 1024 or not 0 < len(data) <= 65536:
                raise ValueError('invalid native discovery image: ' + p.name)
            (gb if kind >= 13 else cpu).append((kind, base, data))
    return cpu, spc, gb, files


def arrays(f, images):
    for n, (_, _, data) in enumerate(images):
        f.write(f'static const Op* const image{n}[]={{\n')
        for start in range(0, len(data), 32):
            f.write(','.join('&op' + str(v) for v in data[start:start + 32]) + ',\n')
        f.write('};\n')


def lookup(f, images):
    f.write('static const Op* lookup(snn::CodeAddress a){\n')
    for n, (kind, base, _) in enumerate(images):
        f.write(f'if(a.kind=={kind} && a.offset>={base} && a.offset-{base}<std::size(image{n})){{'
                f'auto e=image{n}[a.offset-{base}];if(e->byte==a.byte)return e;}}\n')
    f.write('return nullptr;}\n')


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
    cpu_images, spc_images, gb_images, files = captures_from(captures)
    static_cpu, static_spc, report = discover(info, rom, media)
    static_gb = game_boy_writes(media)
    report['gb_constant_write_variants'] = len(static_gb)
    (out / 'preparation.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    spc_images = static_spc + [(0, data) for data in spc_images]
    extra = [(kind, 0, media[role][1]) for role, kind in
             [('slot-a', 6), ('slot-b', 7), ('bs-memory', 5), ('bs-flash', 5)] if role in media]
    cpu_images = [(1, 0, rom)] + extra + static_cpu + cpu_images
    if 'gb-rom' in media:
        gb_images = [(11, 0, media['gb-rom'][1]), (12, 0, media['gb-boot'][1])] + static_gb + gb_images
    prefix = ('// Local translation of input software; do not distribute.\n'
              '#include <sfc/sfc.hpp>\n#include "aot.hpp"\n#include <cstring>\n'
              'using namespace ares;\nusing namespace ares::SuperFamicom;\n')
    with (out / 'cpu-guest.cpp').open('w', encoding='utf-8', newline='\n') as f:
        f.write(prefix + 'struct Op { unsigned byte; void(WDC65816::*run[4])(); };\n')
        for op in sorted(set().union(*(set(data) for _, _, data in cpu_images))):
            f.write(f'static const Op op{op}={{{op},{{' + ','.join(f'&WDC65816::native_{op:02x}_{m}' for m in range(4)) + '}};\n')
        arrays(f, cpu_images)
        lookup(f, cpu_images)
        f.write('void snn::step_cpu(){unsigned pc=cpu.r.pc.d;auto e=lookup(snn::cpu_address(pc));\n'
                'if(!e)snn::missing("cpu",pc);unsigned mode=(cpu.r.p.m?2:0)|(cpu.r.p.x?1:0);\n'
                'if(cpu.nativeFetch()!=e->byte)snn::missing("cpu-fetch-guard",pc);\n'
                '(cpu.*e->run[mode])();++snn::cpu_retired;}\n')
        metadata(f, info, ipl, media)
    with (out / 'spc-guest.cpp').open('w', encoding='utf-8', newline='\n') as f:
        f.write(prefix + 'struct Op { unsigned byte; void(SPC700::*run)(); };\n')
        for op in sorted(set(ipl).union(*(set(data) for _, data in spc_images))):
            f.write(f'static const Op op{op}={{{op},&SPC700::native_{op:02x}}};\n')
        arrays(f, [(0, 0, ipl)] + [(0, base, data) for base, data in spc_images])
        f.write('void snn::step_spc(){unsigned pc=smp.r.pc.w;const Op* e=nullptr;\n'
                'if(pc>=0xffc0 && smp.nativeIPL())e=image0[pc-0xffc0];\n'
                'else if((pc&0xfff0)!=0xf0){[[maybe_unused]] unsigned v=smp.nativePeek(pc);\n')
        for n, (base, _) in enumerate(spc_images, 1):
            f.write(f'if(!e && pc>={base} && pc-{base}<std::size(image{n}) && image{n}[pc-{base}]->byte==v)e=image{n}[pc-{base}];\n')
        f.write('}\nif(!e)snn::missing("spc",pc);\n'
                'if(smp.nativeFetch()!=e->byte)snn::missing("spc-fetch-guard",pc);\n'
                '(smp.*e->run)();++snn::spc_retired;}\n')
    with (out / 'gb-guest.cpp').open('w', encoding='utf-8', newline='\n') as f:
        f.write(prefix + 'struct Op {unsigned byte;void(SM83::*run)();void(SM83::*cb)();bool prefix;};\n')
        for op in sorted(set().union(*(set(data) for _, _, data in gb_images))):
            f.write(f'static const Op op{op}={{{op},&SM83::native_{op:02x},&SM83::native_cb_{op:02x},{str(op == 0xcb).lower()}}};\n')
        arrays(f, gb_images)
        lookup(f, gb_images)
        f.write('void snn::step_gb(){auto& gb=ares::GameBoy::cpu;unsigned pc=gb.r.pc.word;\n'
                'auto e=lookup(snn::gb_address(pc));if(!e)snn::missing("sm83",pc);\n'
                'if(gb.nativeFetch()!=e->byte)snn::missing("sm83-fetch-guard",pc);\n'
                'if(e->prefix){pc=gb.r.pc.word;auto cb=lookup(snn::gb_address(pc));\n'
                'if(!cb)snn::missing("sm83",pc);\n'
                'if(gb.nativeFetch()!=cb->byte)snn::missing("sm83-fetch-guard",pc);(gb.*cb->cb)();}\n'
                'else (gb.*e->run)();++snn::gb_retired;}\n')
    return [dict(file=p.name, sha256=sha(p.read_bytes())) for p in files]
