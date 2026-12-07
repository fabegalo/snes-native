"""Address-bound native operations; no runtime opcode decoder is generated."""
import json
from pathlib import Path


def generate(info, rom, ipl, captures, out):
    out.mkdir(parents=True, exist_ok=True)
    cpu_images, spc_images = [], []
    files = sorted(captures.glob('*.bin')) if captures.exists() else []
    if len(files) > 200 or sum(p.stat().st_size for p in files) > 1024**3:
        raise ValueError('discovery budget exceeded')
    from content import sha
    for p in files:
        data = p.read_bytes()
        if p.name != p.name.split('-')[0] + '-' + sha(data) + '.bin':
            raise ValueError('capture hash mismatch: ' + p.name)
        if p.name.startswith('cpu-') and len(data) == 131072:
            cpu_images.append(data)
        elif p.name.startswith('spc-') and len(data) == 65536:
            spc_images.append(data)
        else:
            raise ValueError('invalid native discovery image: ' + p.name)
    prefix = '#include <sfc/sfc.hpp>\n#include "aot.hpp"\nusing namespace ares;\nusing namespace ares::SuperFamicom;\n'
    for cpu, images, original in [('cpu', cpu_images, rom), ('spc', spc_images, ipl)]:
        path = out / (cpu + '-guest.cpp')
        with path.open('w', encoding='utf-8', newline='\n') as f:
            f.write('// Local translation of input software; do not distribute.\n' + prefix)
            if cpu == 'cpu':
                f.write('struct Op { unsigned byte; void(WDC65816::*run[4])(); };\n')
                for op in sorted(set(original).union(*(set(b) for b in images))):
                    f.write(f'static const Op op{op}={{{op},{{' + ','.join(f'&WDC65816::native_{op:02x}_{m}' for m in range(4)) + '}};\n')
            else:
                f.write('struct Op { unsigned byte; void(SPC700::*run)(); };\n')
                for op in sorted(set(original).union(*(set(b) for b in images))):
                    f.write(f'static const Op op{op}={{{op},&SPC700::native_{op:02x}}};\n')
            for n, data in enumerate([original] + images):
                f.write(f'static const Op* const image{n}[]={{\n')
                for start in range(0, len(data), 32):
                    f.write(','.join('&op' + str(v) for v in data[start:start + 32]) + ',\n')
                f.write('};\n')
            if cpu == 'cpu':
                f.write('void snn::step_cpu(){\nunsigned pc=cpu.r.pc.d; const Op* e=nullptr; int off=bus.nativeROMOffset(pc);\n'
                        'if(off>=0 && unsigned(off)<std::size(image0))e=image0[off];\n'
                        'else { unsigned a=pc; if(!(a&0x40e000))a=0x7e0000|(a&0x1fff);\n'
                        'if(a>=0x7e0000 && a<=0x7fffff){ [[maybe_unused]] unsigned i=a-0x7e0000; [[maybe_unused]] unsigned v=cpu.wram[i];\n')
                for n in range(1, len(images) + 1):
                    f.write(f'if(!e && image{n}[i]->byte==v)e=image{n}[i];\n')
                f.write('}}\nif(!e)snn::missing("cpu",pc);\n'
                        'unsigned mode=(cpu.r.p.m?2:0)|(cpu.r.p.x?1:0);\n'
                        'if(cpu.nativeFetch()!=e->byte)snn::missing("cpu-fetch-guard",pc);\n'
                        '(cpu.*e->run[mode])(); ++snn::cpu_retired; }\n')
                from content import sha
                from content import boards
                for name, value in [('rom_sha256', info['sha256']), ('ipl_sha256', sha(ipl)),
                                    ('boards_sha256', sha(boards(info['mapping'], info['sram_bytes'], info['bytes']).encode())),
                                    ('board', info['mapping'].upper()), ('region', info['region'])]:
                    f.write('const char* snn::' + name + '(){return ' + json.dumps(value) + ';}\n')
                f.write(f'unsigned snn::save_size(){{return {info["sram_bytes"]};}}\n')
                f.write(f'bool snn::persistent_save(){{return {str(info["battery_backed"]).lower()};}}\n')
            else:
                f.write('void snn::step_spc(){unsigned pc=smp.r.pc.w; const Op* e=nullptr;\n'
                        'if(pc>=0xffc0 && smp.nativeIPL())e=image0[pc-0xffc0];\n'
                        'else if((pc&0xfff0)!=0xf0){[[maybe_unused]] unsigned v=smp.nativePeek(pc);\n')
                for n in range(1, len(images) + 1):
                    f.write(f'if(!e && image{n}[pc]->byte==v)e=image{n}[pc];\n')
                f.write('}\nif(!e)snn::missing("spc",pc);\n'
                        'if(smp.nativeFetch()!=e->byte)snn::missing("spc-fetch-guard",pc);\n'
                        '(smp.*e->run)();++snn::spc_retired;}\n')
    return [dict(file=p.name, sha256=sha(p.read_bytes())) for p in files]
