"""Cross-check zasm encodings against the independent 'z80' package decoder."""
import sys, re, itertools
sys.path.insert(0, sys.argv[1] if len(sys.argv) > 1 else 'tools')
from zasm import Assembler
import z80
dec = z80.Z80InstrBuilder()

r8 = ['b','c','d','e','h','l','a']
mem = ['(hl)','(ix+5)','(iy-3)']
rp = ['bc','de','hl','sp']
cc = ['nz','z','nc','c','po','pe','p','m']
ins = []
for a in r8+mem:
    for b in r8+mem:
        if a in mem and b in mem: continue
        ins.append(f'ld {a},{b}')
    ins.append(f'ld {a},12h')
    for op in ['add a,','adc a,','sub ','sbc a,','and ','xor ','or ','cp ']:
        ins.append(op+a)
    for op in ['inc','dec','rlc','rrc','rl','rr','sla','sra','srl']:
        ins.append(f'{op} {a}')
    for bit in (0,3,7):
        for op in ['bit','set','res']:
            ins.append(f'{op} {bit},{a}')
for op in ['add a,','adc a,','sub ','sbc a,','and ','xor ','or ','cp ']:
    ins.append(op+'0FEh')
for p in rp:
    ins += [f'ld {p},1234h', f'ld {p},(1234h)', f'ld (1234h),{p}', f'inc {p}', f'dec {p}',
            f'add hl,{p}', f'adc hl,{p}', f'sbc hl,{p}']
for p in ['bc','de','hl','af','ix','iy']:
    ins += [f'push {p}', f'pop {p}']
for x in ['ix','iy']:
    ins += [f'ld {x},1234h', f'ld {x},(1234h)', f'ld (1234h),{x}', f'inc {x}', f'dec {x}',
            f'add {x},bc', f'add {x},de', f'add {x},{x}', f'add {x},sp', f'jp ({x})', f'ex (sp),{x}', f'ld sp,{x}']
for c in cc:
    ins += [f'jp {c},1234h', f'call {c},1234h', f'ret {c}']
for c in ['nz','z','nc','c']:
    ins.append(f'jr {c},10h')
ins += ['jr 10h','djnz 10h','jp 1234h','call 1234h','ret','jp (hl)','ex de,hl',"ex af,af'",'ex (sp),hl',
        'ld a,(bc)','ld a,(de)','ld (bc),a','ld (de),a','ld a,(1234h)','ld (1234h),a','ld sp,hl',
        'ld a,i','ld a,r','ld i,a','ld r,a','in a,(0FCh)','out (0BEh),a','im 0','im 1','im 2',
        'rst 0','rst 8','rst 38h']
for r in r8:
    ins += [f'in {r},(c)', f'out (c),{r}']
ins += list(__import__('zasm').SIMPLE.keys())

def norm(s):
    s = s.lower()
    s = re.sub(r'0x([0-9a-f]+)', lambda m: str(int(m.group(1),16)), s)
    s = re.sub(r'\b([0-9][0-9a-f]*)h\b', lambda m: str(int(m.group(1),16)), s)
    return s.replace(' ', '')

bad = 0
for t in ins:
    a = Assembler()
    a.lines = [('t', 1, '\torg 0'), ('t', 2, '\t' + t)]
    img, _ = a.assemble()
    code = bytes(img[i] for i in sorted(img))
    try:
        instr, size = dec.build_instr(0, code + b'\0\0\0\0')
        got = str(instr)
    except Exception as e:
        got = 'ERR ' + str(e)
        size = -1
    want = t
    # relative jumps are decoded as absolute targets from address 0
    if norm(got) != norm(want) or size != len(code):
        print('MISMATCH: %-18s -> %-30s %s (size %d vs %d)' % (t, ' '.join('%02X' % x for x in code), got, size, len(code)))
        bad += 1
print('checked', len(ins), 'instructions,', bad, 'mismatches')
