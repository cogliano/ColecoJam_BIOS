#!/usr/bin/env python3
"""zasm.py - a small two-pass Z80 assembler written for the ColecoJam BIOS.

Usage:  python3 zasm.py source.asm output.bin [--size N] [--fill 0xFF] [--sym out.sym]

Syntax summary
  label:            define label (colon optional when the label starts in column 0)
  name  equ expr    constant
  org   expr        set location counter (image is padded with the fill byte)
  db / defb         bytes and "strings"
  dw / defw         16-bit little-endian words
  ds / defs n[,v]   reserve n bytes (filled with v or the fill byte)
  include "file"    textual include
  assert expr[,"msg"]  fail the build unless expr is non-zero (checked in pass 2)
  Numbers: 123, 0FFh, $FF, 0xFF, %1010, 'A'.   $ = current address.
  Operators: + - * / % << >> & | ^ ~ ( )  and LOW(x) HIGH(x)

MIT License - part of the ColecoJam open BIOS project.
"""
import re
import sys
import os

R8 = {'b': 0, 'c': 1, 'd': 2, 'e': 3, 'h': 4, 'l': 5, 'a': 7}
RP = {'bc': 0, 'de': 1, 'hl': 2, 'sp': 3}
RP2 = {'bc': 0, 'de': 1, 'hl': 2, 'af': 3}
CC = {'nz': 0, 'z': 1, 'nc': 2, 'c': 3, 'po': 4, 'pe': 5, 'p': 6, 'm': 7}
ALU = {'add': 0, 'adc': 1, 'sub': 2, 'sbc': 3, 'and': 4, 'xor': 5, 'or': 6, 'cp': 7}
ROT = {'rlc': 0, 'rrc': 1, 'rl': 2, 'rr': 3, 'sla': 4, 'sra': 5, 'sll': 6, 'srl': 7}
IDX = {'ix': 0xDD, 'iy': 0xFD}

SIMPLE = {
    'nop': [0x00], 'halt': [0x76], 'di': [0xF3], 'ei': [0xFB], 'exx': [0xD9],
    'rlca': [0x07], 'rrca': [0x0F], 'rla': [0x17], 'rra': [0x1F], 'daa': [0x27],
    'cpl': [0x2F], 'scf': [0x37], 'ccf': [0x3F],
    'neg': [0xED, 0x44], 'retn': [0xED, 0x45], 'reti': [0xED, 0x4D],
    'rrd': [0xED, 0x67], 'rld': [0xED, 0x6F],
    'ldi': [0xED, 0xA0], 'cpi': [0xED, 0xA1], 'ini': [0xED, 0xA2], 'outi': [0xED, 0xA3],
    'ldd': [0xED, 0xA8], 'cpd': [0xED, 0xA9], 'ind': [0xED, 0xAA], 'outd': [0xED, 0xAB],
    'ldir': [0xED, 0xB0], 'cpir': [0xED, 0xB1], 'inir': [0xED, 0xB2], 'otir': [0xED, 0xB3],
    'lddr': [0xED, 0xB8], 'cpdr': [0xED, 0xB9], 'indr': [0xED, 0xBA], 'otdr': [0xED, 0xBB],
}


class AsmError(Exception):
    pass


def split_operands(s):
    """Split on commas that are not inside quotes or parentheses."""
    out, cur, depth, q = [], '', 0, None
    for ch in s:
        if q:
            cur += ch
            if ch == q:
                q = None
            continue
        if ch in '"\'' and not (ch == "'" and cur.strip().lower() == 'af'):
            q = ch
            cur += ch
        elif ch == '(':
            depth += 1
            cur += ch
        elif ch == ')':
            depth -= 1
            cur += ch
        elif ch == ',' and depth == 0:
            out.append(cur.strip())
            cur = ''
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def strip_comment(line):
    q = None
    for i, ch in enumerate(line):
        if q:
            if ch == q:
                q = None
        elif ch in '"\'':
            # af' is not a quote
            if ch == "'" and line[max(0, i - 2):i].lower() == 'af':
                continue
            q = ch
        elif ch == ';':
            return line[:i]
    return line


def enclosed(op):
    """True if op is entirely wrapped by one pair of parentheses."""
    if not (op.startswith('(') and op.endswith(')')):
        return False
    depth = 0
    for i, ch in enumerate(op):
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
            if depth == 0 and i != len(op) - 1:
                return False
    return True


class Assembler:
    def __init__(self, fill=0xFF):
        self.symbols = {}
        self.fill = fill
        self.lines = []

    # ---------------------------------------------------------------- source
    def load(self, path, depth=0):
        if depth > 8:
            raise AsmError('include nesting too deep')
        base = os.path.dirname(path)
        with open(path, encoding='latin-1') as f:
            for n, raw in enumerate(f, 1):
                text = strip_comment(raw.rstrip('\n'))
                m = re.match(r'\s*include\s+"([^"]+)"', text, re.I)
                if m:
                    self.load(os.path.join(base, m.group(1)), depth + 1)
                    continue
                self.lines.append((path, n, text))

    # ----------------------------------------------------------- expressions
    def eval(self, expr, pc, final):
        e = expr.strip()
        tokens = []
        i = 0
        while i < len(e):
            ch = e[i]
            if ch.isspace():
                i += 1
                continue
            if ch == "'" and i + 2 < len(e) and e[i + 2] == "'":
                tokens.append(str(ord(e[i + 1])))
                i += 3
                continue
            m = re.match(r'\$([0-9a-fA-F]+)', e[i:])
            if m:
                tokens.append(str(int(m.group(1), 16)))
                i += len(m.group(0))
                continue
            if ch == '$':
                tokens.append(str(pc))
                i += 1
                continue
            m = re.match(r'%([01]+)', e[i:])
            if m and (not tokens or tokens[-1] in '(+-*/%&|^~<<>>,'):
                tokens.append(str(int(m.group(1), 2)))
                i += len(m.group(0))
                continue
            m = re.match(r'0x[0-9a-fA-F]+|[0-9][0-9a-fA-F]*[hH]\b|[0-9]+\b', e[i:])
            if m:
                t = m.group(0)
                if t.lower().startswith('0x'):
                    v = int(t, 16)
                elif t[-1] in 'hH':
                    v = int(t[:-1], 16)
                else:
                    v = int(t)
                tokens.append(str(v))
                i += len(t)
                continue
            m = re.match(r'[A-Za-z_.][A-Za-z0-9_.]*', e[i:])
            if m:
                name = m.group(0)
                low = name.lower()
                if low in ('low', 'high'):
                    tokens.append('_' + low)
                elif low in self.symbols:
                    tokens.append(str(self.symbols[low]))
                else:
                    if final:
                        raise AsmError('undefined symbol: ' + name)
                    tokens.append('0')
                i += len(name)
                continue
            if e[i:i + 2] in ('<<', '>>', '==', '!=', '<=', '>='):
                tokens.append(e[i:i + 2])
                i += 2
                continue
            if ch in '<>':
                tokens.append(ch)
                i += 1
                continue
            if ch in '+-*/%&|^~()':
                tokens.append('//' if ch == '/' else ch)
                i += 1
                continue
            raise AsmError('bad character in expression: ' + expr)
        py = ' '.join(tokens)
        try:
            return int(eval(py, {'__builtins__': {}},
                            {'_low': lambda x: x & 0xFF, '_high': lambda x: (x >> 8) & 0xFF}))
        except Exception:
            raise AsmError('bad expression: ' + expr)

    # ------------------------------------------------------------- operands
    def operand(self, op, pc, final):
        """Classify an operand. Returns (kind, value)."""
        o = op.strip()
        low = o.lower()
        if low in R8:
            return ('r', R8[low])
        if low in ('ix', 'iy'):
            return ('idx', low)
        if low in ('bc', 'de', 'hl', 'sp', 'af'):
            return ('rp', low)
        if low == "af'":
            return ('af2', None)
        if low in ('i', 'r'):
            return ('ir', low)
        if enclosed(o):
            inner = o[1:-1].strip()
            il = inner.lower()
            if il == 'hl':
                return ('(hl)', None)
            if il in ('bc', 'de', 'sp', 'c'):
                return ('(' + il + ')', None)
            m = re.match(r'(ix|iy)\s*([+-].*)?$', il)
            if m:
                d = 0
                if m.group(2):
                    d = self.eval(inner[2:], pc, final)
                if final and not -128 <= d <= 127:
                    raise AsmError('index displacement out of range')
                return ('(idx)', (m.group(1), d & 0xFF))
            return ('(nn)', self.eval(inner, pc, final))
        return ('n', self.eval(o, pc, final))

    # ------------------------------------------------------------- encoding
    def encode(self, mnem, ops, pc, final):
        m = mnem.lower()
        if m in SIMPLE:
            return list(SIMPLE[m])
        P = []
        for i, o in enumerate(ops):
            is_cc = i == 0 and o.strip().lower() in CC and (
                (m in ('jp', 'jr', 'call') and len(ops) == 2) or m == 'ret')
            P.append(('cc', CC[o.strip().lower()]) if is_cc else self.operand(o, pc, final))

        def n8(v):
            if final and not -128 <= v <= 255:
                raise AsmError('byte value out of range: %d' % v)
            return v & 0xFF

        def n16(v):
            if final and not -32768 <= v <= 65535:
                raise AsmError('word value out of range')
            return [v & 0xFF, (v >> 8) & 0xFF]

        def rel(v, size):
            d = v - (pc + size)
            if final and not -128 <= d <= 127:
                raise AsmError('relative jump out of range (%d)' % d)
            return d & 0xFF

        def r8code(p):
            """Return (prefix, code, disp) for r / (hl) / (ix+d)."""
            if p[0] == 'r':
                return (None, p[1], None)
            if p[0] == '(hl)':
                return (None, 6, None)
            if p[0] == '(idx)':
                return (IDX[p[1][0]], 6, p[1][1])
            return None

        def emit_r(pre, body, disp):
            out = []
            if pre:
                out.append(pre)
            out.append(body[0])
            if disp is not None:
                out.append(disp)
            out += body[1:]
            return out

        k = [p[0] for p in P]

        if m == 'ld':
            a, b = P
            ra, rb = r8code(a), r8code(b)
            if ra and rb:
                if ra[0] and rb[0]:
                    raise AsmError('ld (ix),(ix) invalid')
                if ra[1] == 6 and rb[1] == 6:
                    raise AsmError('invalid ld')
                pre = ra[0] or rb[0]
                disp = ra[2] if ra[0] else rb[2]
                return emit_r(pre, [0x40 | ra[1] << 3 | rb[1]], disp)
            if ra and b[0] == 'n':
                return emit_r(ra[0], [0x06 | ra[1] << 3, n8(b[1])], ra[2])
            if a == ('r', 7):
                if b[0] == '(bc)':
                    return [0x0A]
                if b[0] == '(de)':
                    return [0x1A]
                if b[0] == '(nn)':
                    return [0x3A] + n16(b[1])
                if b == ('ir', 'i'):
                    return [0xED, 0x57]
                if b == ('ir', 'r'):
                    return [0xED, 0x5F]
            if b == ('r', 7):
                if a[0] == '(bc)':
                    return [0x02]
                if a[0] == '(de)':
                    return [0x12]
                if a[0] == '(nn)':
                    return [0x32] + n16(a[1])
                if a == ('ir', 'i'):
                    return [0xED, 0x47]
                if a == ('ir', 'r'):
                    return [0xED, 0x4F]
            if a[0] == 'rp' and a[1] != 'af':
                if b[0] == 'n':
                    return [0x01 | RP[a[1]] << 4] + n16(b[1])
                if b[0] == '(nn)':
                    if a[1] == 'hl':
                        return [0x2A] + n16(b[1])
                    return [0xED, 0x4B | RP[a[1]] << 4] + n16(b[1])
                if a[1] == 'sp' and b[0] == 'rp' and b[1] == 'hl':
                    return [0xF9]
                if a[1] == 'sp' and b[0] == 'idx':
                    return [IDX[b[1]], 0xF9]
            if a[0] == 'idx':
                if b[0] == 'n':
                    return [IDX[a[1]], 0x21] + n16(b[1])
                if b[0] == '(nn)':
                    return [IDX[a[1]], 0x2A] + n16(b[1])
            if a[0] == '(nn)':
                if b[0] == 'rp' and b[1] == 'hl':
                    return [0x22] + n16(a[1])
                if b[0] == 'rp' and b[1] != 'af':
                    return [0xED, 0x43 | RP[b[1]] << 4] + n16(a[1])
                if b[0] == 'idx':
                    return [IDX[b[1]], 0x22] + n16(a[1])
            raise AsmError('invalid ld operands')

        if m in ('push', 'pop'):
            base = 0xC5 if m == 'push' else 0xC1
            a = P[0]
            if a[0] == 'rp' and a[1] in RP2:
                return [base | RP2[a[1]] << 4]
            if a[0] == 'idx':
                return [IDX[a[1]], base | 0x20]
            raise AsmError('invalid push/pop')

        if m == 'ex':
            a, b = P
            if a == ('rp', 'de') and b == ('rp', 'hl'):
                return [0xEB]
            if a == ('rp', 'af') and b[0] == 'af2':
                return [0x08]
            if a[0] == '(sp)':
                if b == ('rp', 'hl'):
                    return [0xE3]
                if b[0] == 'idx':
                    return [IDX[b[1]], 0xE3]
            raise AsmError('invalid ex')

        if m in ALU:
            if len(P) == 2:
                a, b = P
                if a == ('rp', 'hl') and b[0] == 'rp' and b[1] != 'af':
                    if m == 'add':
                        return [0x09 | RP[b[1]] << 4]
                    if m == 'adc':
                        return [0xED, 0x4A | RP[b[1]] << 4]
                    if m == 'sbc':
                        return [0xED, 0x42 | RP[b[1]] << 4]
                if a[0] == 'idx' and m == 'add':
                    if b[0] == 'rp' and b[1] in ('bc', 'de', 'sp'):
                        return [IDX[a[1]], 0x09 | RP[b[1]] << 4]
                    if b == a:
                        return [IDX[a[1]], 0x29]
                if a != ('r', 7):
                    raise AsmError('invalid alu operands')
                P = [b]
            b = P[0]
            rb = r8code(b)
            if rb:
                return emit_r(rb[0], [0x80 | ALU[m] << 3 | rb[1]], rb[2])
            if b[0] == 'n':
                return [0xC6 | ALU[m] << 3, n8(b[1])]
            raise AsmError('invalid alu operand')

        if m in ('inc', 'dec'):
            a = P[0]
            ra = r8code(a)
            if ra:
                return emit_r(ra[0], [(0x04 if m == 'inc' else 0x05) | ra[1] << 3], ra[2])
            if a[0] == 'rp' and a[1] != 'af':
                return [(0x03 if m == 'inc' else 0x0B) | RP[a[1]] << 4]
            if a[0] == 'idx':
                return [IDX[a[1]], 0x23 if m == 'inc' else 0x2B]
            raise AsmError('invalid inc/dec')

        if m in ROT:
            ra = r8code(P[0])
            if not ra:
                raise AsmError('invalid shift operand')
            op = ROT[m] << 3 | ra[1]
            if ra[0]:
                return [ra[0], 0xCB, ra[2], op]
            return [0xCB, op]

        if m in ('bit', 'set', 'res'):
            bit = P[0][1]
            if P[0][0] != 'n' or not 0 <= bit <= 7:
                raise AsmError('bad bit number')
            ra = r8code(P[1])
            if not ra:
                raise AsmError('invalid bit operand')
            op = {'bit': 0x40, 'res': 0x80, 'set': 0xC0}[m] | bit << 3 | ra[1]
            if ra[0]:
                return [ra[0], 0xCB, ra[2], op]
            return [0xCB, op]

        if m == 'jp':
            if len(P) == 1:
                a = P[0]
                if a[0] == '(hl)':
                    return [0xE9]
                if a[0] == '(idx)' and a[1][1] == 0:
                    return [IDX[a[1][0]], 0xE9]
                if a[0] == 'n':
                    return [0xC3] + n16(a[1])
                raise AsmError('invalid jp')
            return [0xC2 | P[0][1] << 3] + n16(P[1][1])
        if m == 'jr':
            if len(P) == 1:
                return [0x18, rel(P[0][1], 2)]
            if P[0][1] > 3:
                raise AsmError('jr condition must be nz/z/nc/c')
            return [0x20 | P[0][1] << 3, rel(P[1][1], 2)]
        if m == 'djnz':
            return [0x10, rel(P[0][1], 2)]
        if m == 'call':
            if len(P) == 1:
                return [0xCD] + n16(P[0][1])
            return [0xC4 | P[0][1] << 3] + n16(P[1][1])
        if m == 'ret':
            if not P:
                return [0xC9]
            return [0xC0 | P[0][1] << 3]
        if m == 'rst':
            v = P[0][1]
            if v not in (0, 8, 16, 24, 32, 40, 48, 56):
                raise AsmError('bad rst')
            return [0xC7 | v]
        if m == 'im':
            return [0xED, {0: 0x46, 1: 0x56, 2: 0x5E}[P[0][1]]]
        if m == 'in':
            a, b = P
            if a == ('r', 7) and b[0] == '(nn)':
                return [0xDB, n8(b[1])]
            if a[0] == 'r' and b[0] == '(c)':
                return [0xED, 0x40 | a[1] << 3]
            raise AsmError('invalid in')
        if m == 'out':
            a, b = P
            if a[0] == '(nn)' and b == ('r', 7):
                return [0xD3, n8(a[1])]
            if a[0] == '(c)' and b[0] == 'r':
                return [0xED, 0x41 | b[1] << 3]
            raise AsmError('invalid out')
        raise AsmError('unknown instruction: ' + mnem)

    # ---------------------------------------------------------------- passes
    def parse_line(self, text):
        label = None
        m = re.match(r'^([A-Za-z_.][A-Za-z0-9_.]*):?(?=\s|$)', text) if text[:1] not in ' \t' else None
        if not m:
            m = re.match(r'^\s*([A-Za-z_.][A-Za-z0-9_.]*):', text)
        rest = text
        if m:
            label = m.group(1)
            rest = text[m.end():]
        rest = rest.strip()
        if not rest:
            return label, None, []
        parts = rest.split(None, 1)
        mnem = parts[0]
        ops = split_operands(parts[1]) if len(parts) > 1 else []
        return label, mnem, ops

    def data_bytes(self, ops, pc, final, word=False):
        out = []
        for o in ops:
            if not word and len(o) >= 2 and o[0] == '"' and o[-1] == '"':
                out += [ord(c) for c in o[1:-1]]
            elif not word and len(o) >= 3 and o[0] == "'" and o[-1] == "'" and len(o) > 3:
                out += [ord(c) for c in o[1:-1]]
            else:
                v = self.eval(o, pc + len(out), final)
                if word:
                    out += [v & 0xFF, (v >> 8) & 0xFF]
                else:
                    if final and not -128 <= v <= 255:
                        raise AsmError('byte out of range: ' + o)
                    out.append(v & 0xFF)
        return out

    def run_pass(self, final):
        pc = 0
        image = {}
        listing = []
        for (path, n, text) in self.lines:
            try:
                label, mnem, ops = self.parse_line(text)
                ml = mnem.lower() if mnem else None
                if ml == 'equ':
                    if not label:
                        raise AsmError('equ needs a name')
                    self.symbols[label.lower()] = self.eval(ops[0], pc, final)
                    continue
                if label:
                    key = label.lower()
                    if final is False and key in self.symbols and self._seen.get(key):
                        raise AsmError('duplicate label ' + label)
                    self._seen[key] = True
                    self.symbols[key] = pc
                if not mnem:
                    continue
                start = pc
                if ml == 'org':
                    pc = self.eval(ops[0], pc, True)
                    continue
                if ml in ('db', 'defb', 'defm'):
                    data = self.data_bytes(ops, pc, final)
                elif ml in ('dw', 'defw'):
                    data = self.data_bytes(ops, pc, final, word=True)
                elif ml in ('ds', 'defs'):
                    cnt = self.eval(ops[0], pc, True)
                    v = self.eval(ops[1], pc, final) if len(ops) > 1 else self.fill
                    data = [v & 0xFF] * cnt
                elif ml == 'assert':
                    if final and not self.eval(ops[0], pc, True):
                        msg = ops[1] if len(ops) > 1 else ops[0]
                        raise AsmError('assertion failed: ' + msg)
                    continue
                elif ml == 'end':
                    break
                else:
                    data = self.encode(mnem, ops, pc, final)
                for i, b in enumerate(data):
                    a = pc + i
                    if final and a in image:
                        raise AsmError('overlapping code at %04X' % a)
                    image[a] = b
                if final:
                    listing.append('%04X  %-24s %s' % (start, ' '.join('%02X' % b for b in data[:8]), text.rstrip()))
                pc += len(data)
            except AsmError as e:
                raise AsmError('%s:%d: %s\n    %s' % (os.path.basename(path), n, e, text.strip()))
        return image, listing

    def assemble(self):
        self._seen = {}
        self.run_pass(False)
        self._seen = {}
        self.run_pass(False)          # second sizing pass settles forward refs
        self._seen = {}
        return self.run_pass(True)


def main():
    args = sys.argv[1:]
    if len(args) < 2:
        print(__doc__)
        sys.exit(1)
    src, out = args[0], args[1]
    size, fill, sym = None, 0xFF, None
    i = 2
    while i < len(args):
        if args[i] == '--size':
            size = int(args[i + 1], 0)
            i += 2
        elif args[i] == '--fill':
            fill = int(args[i + 1], 0)
            i += 2
        elif args[i] == '--sym':
            sym = args[i + 1]
            i += 2
        else:
            raise SystemExit('unknown option ' + args[i])
    asm = Assembler(fill)
    try:
        asm.load(src)
        image, listing = asm.assemble()
    except AsmError as e:
        print('error:', e)
        sys.exit(1)
    top = max(image) + 1 if image else 0
    if size is None:
        size = top
    if top > size:
        print('error: image is %d bytes, larger than %d' % (top, size))
        sys.exit(1)
    data = bytearray([fill] * size)
    for a, b in image.items():
        data[a] = b
    with open(out, 'wb') as f:
        f.write(data)
    root = os.path.splitext(out)[0]
    with open(root + '.lst', 'w') as f:
        f.write('\n'.join(listing) + '\n')
    if sym:
        with open(sym, 'w') as f:
            for k, v in sorted(asm.symbols.items(), key=lambda kv: kv[1]):
                f.write('%04X %s\n' % (v & 0xFFFF, k))
    print('%s: %d bytes used of %d' % (out, len(image), size))


if __name__ == '__main__':
    main()
