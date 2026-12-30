#!/usr/bin/env python3
"""ColecoJam BIOS test suite.  Run from the project root:  python3 tests/run_tests.py"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from cvemu import ColecoVision, KEY_RAW   # noqa: E402
from zasm import Assembler                 # noqa: E402

OUT = os.path.join(ROOT, 'out')
os.makedirs(OUT, exist_ok=True)
BIOS = open(os.path.join(ROOT, 'build', 'colecojam.bin'), 'rb').read()
SYM = {}
for line in open(os.path.join(ROOT, 'build', 'colecojam.sym')):
    a, n = line.split()
    SYM[n] = int(a, 16)

E = dict(PLAY_SONGS=0x1F61, ACTIVATEP=0x1F64, PUTOBJP=0x1F67, REFLECT_VERTICAL=0x1F6A,
         REFLECT_HORIZONTAL=0x1F6D, ROTATE_90=0x1F70, ENLARGE=0x1F73, CONTROLLER_SCAN=0x1F76,
         DECODER=0x1F79, GAME_OPT=0x1F7C, LOAD_ASCII=0x1F7F, FILL_VRAM=0x1F82, MODE_1=0x1F85,
         UPDATE_SPINNER=0x1F88, INIT_TABLEP=0x1F8B, GET_VRAMP=0x1F8E, PUT_VRAMP=0x1F91,
         INIT_SPR_ORDERP=0x1F94, WR_SPR_NM_TBLP=0x1F97, INIT_TIMERP=0x1F9A, FREE_SIGNALP=0x1F9D,
         REQUEST_SIGNALP=0x1FA0, TEST_SIGNALP=0x1FA3, WRITE_REGISTERP=0x1FA6, WRITE_VRAMP=0x1FA9,
         READ_VRAMP=0x1FAC, INIT_WRITERP=0x1FAF, SOUND_INITP=0x1FB2, PLAY_ITP=0x1FB5,
         INIT_TABLE=0x1FB8, GET_VRAM=0x1FBB, PUT_VRAM=0x1FBE, INIT_SPR_ORDER=0x1FC1,
         WR_SPR_NM_TBL=0x1FC4, INIT_TIMER=0x1FC7, FREE_SIGNAL=0x1FCA, REQUEST_SIGNAL=0x1FCD,
         TEST_SIGNAL=0x1FD0, TIME_MGR=0x1FD3, TURN_OFF_SOUND=0x1FD6, WRITE_REGISTER=0x1FD9,
         READ_REGISTER=0x1FDC, WRITE_VRAM=0x1FDF, READ_VRAM=0x1FE2, INIT_WRITER=0x1FE5,
         WRITER=0x1FE8, POLLER=0x1FEB, SOUND_INIT=0x1FEE, PLAY_IT=0x1FF1, SOUND_MAN=0x1FF4,
         ACTIVATE=0x1FF7, PUTOBJ=0x1FFA, RAND_GEN=0x1FFD)

results = []


def check(name, cond, detail=''):
    results.append((name, bool(cond), detail))
    print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else '   ' + str(detail)))


def build_cart(show=True):
    src = os.path.join(HERE, 'testcart.asm')
    with tempfile.NamedTemporaryFile('w', suffix='.asm', dir=HERE, delete=False) as f:
        f.write('HDR_SHOW equ %d\n' % (1 if show else 0))
        f.write(open(src).read())
        tmp = f.name
    a = Assembler(0xFF)
    a.load(tmp)
    img, _ = a.assemble()
    os.unlink(tmp)
    data = bytearray([0xFF] * 0x2000)
    for addr, b in img.items():
        data[addr - 0x8000] = b
    return bytes(data)


CART_SHOW = build_cart(True)
CART_SKIP = build_cart(False)


def boot(cart=CART_SHOW):
    return ColecoVision(BIOS, cart)


def fresh():
    """A machine with the cartridge present and the OS initialised, for routine tests."""
    cv = boot(CART_SHOW)
    cv.run_frames(3)          # past power-up initialisation, title on screen
    return cv


def mem(cv, addr, n=1):
    return bytes(cv.m.memory[addr:addr + n])


def poke(cv, addr, data):
    for i, b in enumerate(data):
        cv.m.memory[addr + i] = b


def w16(cv, addr, v):
    poke(cv, addr, [v & 0xFF, v >> 8])


def r16(cv, addr):
    return cv.m.memory[addr] | cv.m.memory[addr + 1] << 8


def started(cv):
    return cv.m.memory[0x7300] == 0x42


def frames_until_start(cv, limit=2000, hook=None):
    for f in range(limit):
        if hook:
            hook(cv, f)
        cv.run_frames(1)
        if started(cv):
            return f + 1
    return None


# ===================================================================== size
check('ROM is exactly 8192 bytes', len(BIOS) == 8192, len(BIOS))
check('jump table at 1F61h-1FFFh', all(BIOS[a] == 0xC3 for a in range(0x1F61, 0x2000, 3)))
check('NMI vector 0066h jumps to 8021h', BIOS[0x66:0x69] == bytes([0xC3, 0x21, 0x80]))
check('AMERICA byte = 60', BIOS[0x69] == 60)
for i, v in enumerate([0x800C, 0x800F, 0x8012, 0x8015, 0x8018, 0x801B, 0x801E]):
    a = 8 * (i + 1)
    check('RST %02Xh -> %04Xh' % (a, v), BIOS[a:a + 3] == bytes([0xC3, v & 0xFF, v >> 8]))

# ============================================================= boot flows
cv = boot(CART_SHOW)
n = frames_until_start(cv)
check('title shown for 10 s (600 frames + drawing time) before the game starts', n is not None and 600 <= n <= 620, n)
check('cartridge entered with SP = 73B9h region', cv.m.sp <= 0x73B9 and cv.m.sp > 0x7300, hex(cv.m.sp))
check('no writes into ROM during boot', not cv.rom_writes, cv.rom_writes[:3])

cv = boot(CART_SHOW)
cv.run_frames(60)
cv.screenshot(os.path.join(OUT, 'title_cart.png'))
txt = cv.screen_text()
check('title shows the cartridge lines and year',
      'PRESENTS COLECOJAM\'S' in txt and 'SELF TEST' in txt and '@2026' in txt, txt)
check('title shows the ColecoJam logo (rows 4-5)', txt.split('\n')[4].strip('.').startswith('#'), txt)
check('title keeps the VDP frame interrupt off', not cv.vdp.reg[1] & 0x20)
check('title screen uses graphics mode II for the dithered logo', cv.vdp.reg[0] & 2 and cv.vdp.reg[3] == 0xFF and cv.vdp.reg[4] == 0x03)
cv2 = boot(CART_SHOW)
frames_until_start(cv2)
r2 = cv2.vdp.reg
check('game starts with the VDP back in mode 1, display on, font loaded',
      r2[0] == 0 and r2[1] & 0x40 and (r2[2], r2[3], r2[4]) == (6, 0x80, 0) and
      bytes(cv2.vdp.vram[0x41 * 8:0x42 * 8]) == BIOS[SYM['font_a']:SYM['font_a'] + 8], r2)


def press_at(frame, release, ctl=0, kind='fire', key=None):
    def hook(cv, f):
        p = cv.pad[ctl]
        if f == frame:
            if kind == 'key':
                p['key'] = key
            else:
                p[kind] = 1
        if f == release:
            p['key'] = None
            p[kind if kind != 'key' else 'arm'] = 0
    return hook


for label, ctl, kind, key in [('fire button, controller 1', 0, 'fire', None),
                              ('arm button, controller 2', 1, 'arm', None),
                              ('keypad 5, controller 2', 1, 'key', '5'),
                              ('keypad #, controller 1', 0, 'key', '#')]:
    cv = boot(CART_SHOW)
    n = frames_until_start(cv, hook=press_at(100, 110, ctl, kind, key))
    check('title skipped by ' + label + ' (starts after release)', n is not None and 110 <= n <= 114, n)

cv = boot(CART_SHOW)
cv.pad[0]['fire'] = 1                      # held from power-on: no skip
n = frames_until_start(cv)
check('a button held since power-on does not skip the title', n is not None and n >= 600, n)

cv = boot(CART_SHOW)
cv.pad[0]['up'] = 1                        # joystick is not a button
n = frames_until_start(cv, hook=lambda c, f: c.pad[0].update(left=1) if f == 50 else None)
check('joystick movement does not skip the title', n is not None and n >= 600, n)

cv = boot(CART_SKIP)
n = frames_until_start(cv)
check('55h AAh header skips the title screen', n is not None and n <= 2, n)

# BurgerTime's name has a 00h byte after the copyright sign: it shows as a
# blank, and the whole name and year still appear
name = b'\x1d\x001982 MAKER/PRESENTS SOME GAME/1984'
cart = bytearray(CART_SHOW)
cart[0x24:0x24 + len(name)] = name
cv = boot(bytes(cart))
cv.run_frames(60)
txt = cv.screen_text()
check('title: unprintable bytes in the name show as blanks',
      '@ 1982 MAKER' in txt and 'PRESENTS SOME GAME' in txt and '@1984' in txt
      and 'TURN GAME OFF' not in txt, txt)

cv = boot(None)
cv.run_frames(120)
check('no cartridge: message shown, nothing started', 'TURN GAME OFF' in cv.screen_text() and not started(cv))
cv.screenshot(os.path.join(OUT, 'title_nocart.png'))
cv.run_frames(3600 - 120 + 30)
check('no cartridge: screen blanks after 60 seconds', not cv.vdp.reg[1] & 0x40 and not started(cv))

# ========================================================== VDP routines
cv = fresh()
poke(cv, 0x7000, b'HELLO')
cv.call(E['WRITE_VRAM'], dict(hl=0x7000, de=0x1234, bc=5))
check('WRITE_VRAM', bytes(cv.vdp.vram[0x1234:0x1239]) == b'HELLO')
cv.call(E['READ_VRAM'], dict(hl=0x7010, de=0x1234, bc=5))
check('READ_VRAM', mem(cv, 0x7010, 5) == b'HELLO')
cv.call(E['FILL_VRAM'], dict(hl=0x3000, de=0x100, a=0x5A))
check('FILL_VRAM', bytes(cv.vdp.vram[0x3000:0x3100]) == b'\x5A' * 256 and cv.vdp.vram[0x3100] != 0x5A or cv.vdp.vram[0x3100] == 0)
cv.call(E['WRITE_REGISTER'], dict(bc=0x07F4))
check('WRITE_REGISTER', cv.vdp.reg[7] == 0xF4)
cv.call(E['WRITE_REGISTER'], dict(bc=0x01E2))
check('WRITE_REGISTER keeps VDP_MODE_WORD', cv.m.memory[0x73C4] == 0xE2)
cv.vdp.status = 0x9F
cv.call(E['READ_REGISTER'])
check('READ_REGISTER returns and saves status', cv.m.a == 0x9F and cv.m.memory[0x73C5] == 0x9F)

cv.call(E['MODE_1'])
r = cv.vdp.reg
check('MODE_1 register set-up', (r[0], r[1] & 0xFB, r[2], r[3], r[4], r[5], r[6]) == (0, 0x80, 6, 0x80, 0, 0x36, 7), r)
check('MODE_1 VRAM table pointers', [r16(cv, 0x73F2 + 2 * i) for i in range(5)] == [0x1B00, 0x3800, 0x1800, 0x0000, 0x2000])

cv.call(E['WRITE_REGISTER'], dict(bc=0x0002))   # graphics II
cv.call(E['INIT_TABLE'], dict(a=3, hl=0x0000))
cv.call(E['INIT_TABLE'], dict(a=4, hl=0x2000))
check('INIT_TABLE in mode II (pattern 0000h, colour 2000h)', cv.vdp.reg[4] == 0x03 and cv.vdp.reg[3] == 0xFF, cv.vdp.reg)
cv.call(E['INIT_TABLE'], dict(a=2, hl=0x3C00))
check('INIT_TABLE name table 3C00h', cv.vdp.reg[2] == 0x0F)
cv.call(E['MODE_1'])

poke(cv, 0x7000, b'ABC')
cv.call(E['PUT_VRAM'], dict(a=2, de=40, hl=0x7000, iy=3))
check('PUT_VRAM (name table item 40)', bytes(cv.vdp.vram[0x1800 + 40:0x1800 + 43]) == b'ABC')
check('PUT_VRAM saves SAVED_COUNT', r16(cv, 0x73FE) == 3)
poke(cv, 0x7000, bytes(range(16)))
cv.call(E['PUT_VRAM'], dict(a=3, de=0x41, hl=0x7000, iy=2))
check('PUT_VRAM (pattern items are 8 bytes)', bytes(cv.vdp.vram[0x41 * 8:0x41 * 8 + 16]) == bytes(range(16)))
cv.call(E['GET_VRAM'], dict(a=3, de=0x41, hl=0x7020, iy=2))
check('GET_VRAM', mem(cv, 0x7020, 16) == bytes(range(16)))
poke(cv, 0x7000, [10, 20, 30, 15])
cv.call(E['PUT_VRAM'], dict(a=0, de=2, hl=0x7000, iy=1))
check('PUT_VRAM sprite entry (4 bytes)', bytes(cv.vdp.vram[0x1B08:0x1B0C]) == bytes([10, 20, 30, 15]))

# multiplexed sprites -> local table
cv.m.memory[0x73C7] = 1
poke(cv, 0x7000, [1, 2, 3, 4, 5, 6, 7, 8])
cv.call(E['PUT_VRAM'], dict(a=0, de=1, hl=0x7000, iy=2))
check('MUX_SPRITES: PUT_VRAM goes to LOCAL_SPR_TBL', mem(cv, 0x7204, 8) == bytes([1, 2, 3, 4, 5, 6, 7, 8]))
poke(cv, 0x7200, [0x11, 0x12, 0x13, 0x14])
cv.call(E['INIT_SPR_ORDER'], dict(a=3))
check('INIT_SPR_ORDER', mem(cv, 0x7280, 3) == bytes([0, 1, 2]))
poke(cv, 0x7280, [2, 0, 1])
poke(cv, 0x7208, [0x21, 0x22, 0x23, 0x24])
cv.call(E['WR_SPR_NM_TBL'], dict(a=3))
check('WR_SPR_NM_TBL writes in SPRITE_ORDER order',
      bytes(cv.vdp.vram[0x1B00:0x1B0C]) == bytes([0x21, 0x22, 0x23, 0x24, 0x11, 0x12, 0x13, 0x14, 1, 2, 3, 4]),
      bytes(cv.vdp.vram[0x1B00:0x1B0C]).hex())
cv.m.memory[0x73C7] = 0

# PUT_VRAM is never deferred
cv.call(E['INIT_WRITER'], dict(a=4, hl=0x7100))
cv.m.memory[0x73C6] = 1
poke(cv, 0x7000, b'XY')
cv.call(E['PUT_VRAM'], dict(a=2, de=0, hl=0x7000, iy=2))
check('PUT_VRAM writes immediately even with DEFER_WRITES set', bytes(cv.vdp.vram[0x1800:0x1802]) == b'XY')
cv.m.memory[0x73C6] = 0

cv.call(E['LOAD_ASCII'])
fb = SYM['font_base']
check('LOAD_ASCII loads 60h characters from 1Dh', bytes(cv.vdp.vram[0x1D * 8:0x7D * 8]) == BIOS[fb:fb + 0x60 * 8])
check('LOAD_ASCII includes lower case', any(cv.vdp.vram[ord('a') * 8:ord('a') * 8 + 8]))
check('LOAD_ASCII makes character 0 blank', bytes(cv.vdp.vram[0:8]) == bytes(8))
check('ASCII_TABLE / NUMBER_TABLE point at "A" and "0"', r16(cv, 0x6A) == SYM['font_a'] and r16(cv, 0x6C) == SYM['font_0'])
# a game copying 26 letters from (006Ah) to its own character codes gets A-Z
asc = r16(cv, 0x6A)
check('26 letters from ASCII_TABLE are A-Z in order',
      all(BIOS[asc + i * 8: asc + i * 8 + 8] == BIOS[fb + (0x41 - 0x1D + i) * 8: fb + (0x41 - 0x1D + i) * 8 + 8] for i in range(26)))
cv.call(E['WRITE_REGISTER'], dict(bc=0x0002))       # leave the VDP in mode II first
cv.vdp.vram[0x3000] = 0x55
cv.call(E['GAME_OPT'])
cv.screenshot(os.path.join(OUT, 'game_opt.png'))
r = cv.vdp.reg
check('GAME_OPT shows the option screen', 'SKILL 4/TWO PLAYERS' in cv.screen_text() and r[1] == 0xC0)
check('GAME_OPT: white letters on a blue background', (r[7] & 15) == 4 and bytes(cv.vdp.vram[0x2000:0x2020]) == b'\xF4' * 32)
check('GAME_OPT clears VRAM and leaves mode 1', cv.vdp.vram[0x3000] == 0 and r[0] == 0 and (r[2], r[3], r[4]) == (6, 0x80, 0))

# ============================================================ controllers
cv = fresh()
cv.pad[0].update(right=1, up=1, fire=1)
cv.m.memory[0x73EB] = 3
cv.call(E['DECODER'], dict(hl=0x0000))
check('DECODER joystick: fire, N+E, spinner', (cv.m.h, cv.m.l, cv.m.e) == (0x40, 0x03, 3), (cv.m.h, cv.m.l, cv.m.e))
check('DECODER clears spinner count', cv.m.memory[0x73EB] == 0)
for k, code in [('0', 0), ('1', 1), ('5', 5), ('9', 9), ('*', 10), ('#', 11), (None, 15)]:
    cv.pad[1]['key'] = k
    cv.pad[1]['arm'] = 1
    cv.call(E['DECODER'], dict(hl=0x0101))
    check('DECODER keypad %s' % k, (cv.m.h, cv.m.l) == (0x40, code), (cv.m.h, cv.m.l))
cv.pad[1].update(arm=0, key=None)
cv.call(E['CONTROLLER_SCAN'])
check('CONTROLLER_SCAN stores segments', cv.m.memory[0x73EE] & 0x43 == 0x43)

# POLLER with a controller map at 7310h
poke(cv, 0x7310, [0x9F, 0x9F] + [0] * 10)
cv.pad[0].update(up=0, right=0, down=1, fire=1)
cv.pad[1].update(key='7', arm=1)
cv.call(E['POLLER'])
cv.call(E['POLLER'])
m = mem(cv, 0x7310, 12)
check('POLLER fills the controller map (debounced)',
      m[2] == 0x40 and m[3] == 0x04 and m[10] == 0x40 and m[11] == 7, m.hex())
cv.pad[1]['key'] = '3'
cv.call(E['POLLER'])
check('POLLER debounce holds a value for one poll', mem(cv, 0x7310, 12)[11] == 7)
cv.call(E['POLLER'])
check('POLLER accepts a stable new value', mem(cv, 0x7310, 12)[11] == 3)

# ================================================================ timers
cv = fresh()
cv.call(E['INIT_TIMER'], dict(hl=0x7100, de=0x7140))
cv.call(E['REQUEST_SIGNAL'], dict(hl=3, a=0))
s1 = cv.m.a
cv.call(E['REQUEST_SIGNAL'], dict(hl=2, a=1))
s2 = cv.m.a
cv.call(E['REQUEST_SIGNAL'], dict(hl=300, a=1))
s3 = cv.m.a
check('REQUEST_SIGNAL returns 0,1,2', (s1, s2, s3) == (0, 1, 2), (s1, s2, s3))
check('REQUEST_SIGNAL also returns the signal number in B', cv.m.b == 2, cv.m.b)
check('timer mode bytes: one-shot, REPEAT, REPEAT+LONG+EOT',
      (cv.m.memory[0x7100], cv.m.memory[0x7103], cv.m.memory[0x7106]) == (0x00, 0x40, 0x58),
      mem(cv, 0x7100, 9).hex())
cv.call(E['TIME_MGR']); cv.call(E['TIME_MGR'])
check('a fired repeating timer shows DONE (bit 7) in its mode byte', cv.m.memory[0x7103] & 0x80)
cv.call(E['TEST_SIGNAL'], dict(a=s2))
cv.call(E['INIT_TIMER'], dict(hl=0x7100, de=0x7140))
for ln, rp in ((3, 0), (2, 1), (300, 1)):
    cv.call(E['REQUEST_SIGNAL'], dict(hl=ln, a=rp))
log = []
for t in range(1, 7):
    cv.call(E['TIME_MGR'])
    row = []
    for s in (s1, s2):
        cv.call(E['TEST_SIGNAL'], dict(a=s))
        row.append(cv.m.a)
    log.append(row)
check('one-shot fires once after 3 frames', [r[0] for r in log] == [0, 0, 1, 0, 0, 0], log)
check('repeating timer fires every 2 frames', [r[1] for r in log] == [0, 1, 0, 1, 0, 1], log)
cnt = 0
for t in range(600):
    cv.call(E['TIME_MGR'])
    cv.call(E['TEST_SIGNAL'], dict(a=s3))
    cnt += cv.m.a
check('long repeating timer (300) fires twice in 600 frames', cnt == 2, cnt)
cv.call(E['FREE_SIGNAL'], dict(a=s2))
cv.call(E['REQUEST_SIGNAL'], dict(hl=5, a=0))
check('a freed signal number is reused', cv.m.a == s2 or cv.m.a == s1, cv.m.a)

# ==================================================================== math
cv = fresh()
cv.m.memory[0x7000] = 0x35
cv.call(SYM['declsn'], dict(hl=0x7000))
check('DECLSN', cv.m.memory[0x7000] == 0x34)
cv.m.memory[0x7000] = 0x30
cv.call(SYM['declsn'], dict(hl=0x7000))
check('DECLSN underflow', cv.m.memory[0x7000] == 0x3F and cv.m.f & 1)
cv.call(SYM['decmsn'], dict(hl=0x7000))
check('DECMSN', cv.m.memory[0x7000] == 0x2F)
cv.call(SYM['msntolsn'], dict(hl=0x7000))
check('MSNTOLSN', cv.m.memory[0x7000] == 0x22)
w16(cv, 0x7002, 0x1000)
cv.call(SYM['add816'], dict(hl=0x7002, a=0xFE))
check('ADD816 (signed)', r16(cv, 0x7002) == 0x0FFE)
check('fixed helper addresses', (SYM['declsn'], SYM['decmsn'], SYM['msntolsn'], SYM['add816']) == (0x190, 0x19B, 0x1A6, 0x1B1))
vals = set()
for i in range(200):
    cv.call(E['RAND_GEN'])
    vals.add(cv.m.hl)
check('RAND_GEN produces varied values', len(vals) == 200 and 0 not in vals)

# =================================================================== sound
cv = fresh()
# song list at 7100h: song 1 -> notes 7140h, area 7180h; song 2 -> 7160h, area 718Ah
w16(cv, 0x7100, 0x7140); w16(cv, 0x7102, 0x7180)
w16(cv, 0x7104, 0x7160); w16(cv, 0x7106, 0x718A)
# song 1 on tone channel 1: fixed note freq 0x1AB atn 2 len 3, rest 2, note freq 0x0FE atn 5 len 2, end
poke(cv, 0x7140, [0x40, 0xAB, 0x21, 3,  0x40 | 0x20 | 2,  0x40, 0xFE, 0x50, 2,  0x50])
# song 2 on noise: fixed noise note (header, unused byte, atn 3 | ctrl 5,
# len 4), then a volume-swept noise note (no unused byte), end
poke(cv, 0x7160, [0x00, 0x00, 0x35, 4,  0x02, 0x26, 1, 0x00, 0x00,  0x10])
cv.call(E['SOUND_INIT'], dict(b=2, hl=0x7100))
check('SOUND_INIT marks areas idle and ends the list', cv.m.memory[0x7180] == 0xFF and cv.m.memory[0x718A] == 0xFF and cv.m.memory[0x7194] == 0)
cv2 = fresh()                                            # areas not all named by songs 1..B
w16(cv2, 0x7100, 0x7140); w16(cv2, 0x7102, 0x7180)       # song 1 -> area 7180h
w16(cv2, 0x7104, 0x7140); w16(cv2, 0x7106, 0x7194)       # song 2 -> area 7194h (skips 718Ah)
poke(cv2, 0x718A, [0])
cv2.call(E['SOUND_INIT'], dict(b=3, hl=0x7100))
check('SOUND_INIT marks all B consecutive areas idle', [cv2.m.memory[a] for a in (0x7180, 0x718A, 0x7194, 0x719E)] == [0xFF, 0xFF, 0xFF, 0])
check('SOUND_INIT silences the chip', [v for _, v in cv.psg[-4:]] == [0x9F, 0xBF, 0xDF, 0xFF])
cv.call(E['PLAY_IT'], dict(b=1))
cv.call(E['PLAY_IT'], dict(b=2))
check('PLAY_IT loads the song', cv.m.memory[0x7180] == 0x41 and cv.m.memory[0x718A] == 0x02, (hex(cv.m.memory[0x7180]), hex(cv.m.memory[0x718A])))
frames = []
for f in range(10):
    cv.psg.clear()
    cv.call(E['PLAY_SONGS'])
    cv.call(E['SOUND_MAN'])
    frames.append([v for _, v in cv.psg])
# tone channel 0 bytes: 80h|lo nibble, freq>>4, 90h|atn
check('PLAY_SONGS outputs tone frequency and volume', frames[0][:3] == [0x8B, 0x1A, 0x92], [hex(x) for x in frames[0]])
check('PLAY_SONGS outputs noise control once, then volume', 0xE5 in frames[0] and 0xF3 in frames[0] and 0xE5 not in frames[1])
check('fixed noise note has an unused byte; a swept one does not (Jumpman Junior)',
      0xE6 in frames[4] and 0xF2 in frames[4] and 0xE5 not in frames[4], [[hex(x) for x in fr] for fr in frames[3:6]])
check('note lasts 3 frames then a rest (silent)', frames[2][:3] == [0x8B, 0x1A, 0x92] and frames[3][2] == 0x9F, [[hex(x) for x in fr] for fr in frames[:5]])
check('second note after the rest', frames[5][:3] == [0x8E, 0x0F, 0x95], [hex(x) for x in frames[5]])
check('song ends and channel goes quiet', cv.m.memory[0x7180] == 0xFF and frames[8][0] == 0x9F and cv.m.memory[0x718A] == 0xFF, [hex(x) for x in frames[8]])
# frequency sweep + attenuation sweep, and repeat
poke(cv, 0x7140, [0x43, 0x00, 0x01, 3, 0x11, 0x10, 0x23, 0x11,  0x58])
cv.call(E['PLAY_IT'], dict(b=1))
seq = []
for f in range(5):
    cv.call(E['SOUND_MAN'])
    seq.append((cv.m.memory[0x7183] | (cv.m.memory[0x7184] & 3) << 8, cv.m.memory[0x7184] >> 4))
check('frequency sweep steps by +16 each frame, attenuation by +2', seq[0] == (0x110, 2) and seq[1] == (0x120, 4), seq)
check('repeat restarts the song', cv.m.memory[0x7180] == 0x41, hex(cv.m.memory[0x7180]))
# priority: a later area on the same channel takes it over
poke(cv, 0x7160, [0x40, 0x34, 0x12, 20, 0x10])     # song 2 now on tone channel 1
cv.call(E['PLAY_IT'], dict(b=1))
cv.call(E['PLAY_IT'], dict(b=2))
check('later song data area owns a shared channel', r16(cv, 0x7024) == 0x718A, hex(r16(cv, 0x7024)))
# special effect note: header CH|04h + routine address + data.  Start entry
# (7 bytes) saves the data pointer; per-frame entry at +7 counts to 3, then
# calls LEAVE_EFFECT with HL = next note and jumps to 02EEh.
poke(cv, 0x7040, [0xDD, 0x75, 0x03,        # ld (ix+3),l
                  0xDD, 0x74, 0x04,        # ld (ix+4),h
                  0xC9,                    # ret
                  0x21, 0x00, 0x72,        # +7: ld hl,7200h
                  0x34,                    # inc (hl)
                  0x7E,                    # ld a,(hl)
                  0xFE, 0x03,              # cp 3
                  0xC0,                    # ret nz
                  0xDD, 0x6E, 0x03,        # ld l,(ix+3)
                  0xDD, 0x66, 0x04,        # ld h,(ix+4)
                  0xCD, 0xD5, 0x01,        # call LEAVE_EFFECT
                  0xC3, 0xEE, 0x02])       # jp 02EEh
cv.m.memory[0x7200] = 0
cv.m.memory[0x718A] = 0xFF                               # stop song 2 from the priority test
poke(cv, 0x7140, [0x44, 0x40, 0x70,  0x40, 0x11, 0x23, 2,  0x50])
cv.call(E['PLAY_IT'], dict(b=1))
check('effect note: area marked as song 62, start entry called',
      cv.m.memory[0x7180] == 0x7E and r16(cv, 0x7183) == 0x7143, (hex(cv.m.memory[0x7180]), hex(r16(cv, 0x7183))))
cv.psg.clear()
cv.call(E['PLAY_SONGS'])
check('PLAY_SONGS outputs an effect area\'s +3/+4 like any other (Zaxxon engine)',
      [v for _, v in cv.psg][:3] == [0x83, 0x14, 0x97], [hex(v) for _, v in cv.psg])
for f in range(3):
    cv.call(E['SOUND_MAN'])
check('per-frame entry (+7) runs each frame; LEAVE_EFFECT + 02EEh resume the song',
      cv.m.memory[0x7200] == 3 and cv.m.memory[0x7180] == 0x41 and cv.m.memory[0x7183] == 0x11,
      (cv.m.memory[0x7200], hex(cv.m.memory[0x7180]), hex(cv.m.memory[0x7183])))
# Beamrider: effect header C5h (bit 2 with type bits set); the per-frame entry
# builds notes in RAM, points (ix+1,2) at them and returns without LEAVE_EFFECT.
poke(cv, 0x7240, [0xC9] * 7 +                            # start entry: ret
                 [0x21, 0x60, 0x72,                      # +7: ld hl,7260h
                  0xDD, 0x75, 0x01,                      # ld (ix+1),l
                  0xDD, 0x74, 0x02,                      # ld (ix+2),h
                  0xC9])                                 # ret
poke(cv, 0x7260, [0x40, 0xF9, 0x53, 4, 0x10])           # tone 1: freq 3F9h atn 5 len 4, end
poke(cv, 0x7140, [0xC5, 0x40, 0x72, 0x10])
cv.call(E['PLAY_IT'], dict(bc=0x0100))
eff = cv.m.memory[0x7180]
cv.call(E['SOUND_MAN'])
check('effect header C5h is an effect; notes it points to without LEAVE_EFFECT then play (Beamrider hum)',
      eff == 0xFE and cv.m.memory[0x7180] == 0x41 and cv.m.memory[0x7183] == 0xF9 and cv.m.memory[0x7184] >> 4 == 5,
      (hex(eff), bytes(cv.m.memory[0x7180:0x718A]).hex(' ')))
# noise type 1 uses the tone layout: header, unused, atn|ctrl, len, sweep pair
poke(cv, 0x7140, [0x01, 0x00, 0x84, 6, 0x00, 0x00,  0x10])
cv.call(E['PLAY_IT'], dict(bc=0x0100))
check('noise type 1 note: tone layout, white noise at volume 8 (Beamrider sector page)',
      cv.m.memory[0x7180] == 0x01 and cv.m.memory[0x7184] == 0x84 and cv.m.memory[0x7185] == 6,
      bytes(cv.m.memory[0x7180:0x718A]).hex(' '))
# OS 7's documented VRAM count bug: counts under 256 or multiples of 256
# are exact, others move 256 bytes fewer (Decathlon depends on it)
def vram_count(entry, bc):
    cv.call(E['FILL_VRAM'], dict(hl=0x3000, de=0x400, a=0))
    poke(cv, 0x7100, [0x5A] * 0x300)
    if entry == 'WRITE_VRAM':
        cv.call(E['WRITE_VRAM'], dict(hl=0x7100, de=0x3000, bc=bc))
        return sum(1 for i in range(0x400) if cv.vdp.vram[0x3000 + i] == 0x5A)
    cv.call(E['FILL_VRAM'], dict(hl=0x3000, de=0x300, a=0xA5))
    poke(cv, 0x7100, [0] * 0x300)
    cv.call(E['READ_VRAM'], dict(hl=0x7100, de=0x3000, bc=bc))
    n = 0                           # bytes read: the run of A5h from 7100h
    while n < 0x2C0 and cv.m.memory[0x7100 + n] == 0xA5:
        n += 1
    return n
got = [vram_count('WRITE_VRAM', n) for n in (0x20, 0x100, 0x200, 0x120)]
check('WRITE_VRAM count: 20h, 100h, 200h exact; 120h moves 20h (OS 7 bug)',
      got == [0x20, 0x100, 0x200, 0x20], [hex(x) for x in got])
got = vram_count('READ_VRAM', 0x2B8)
check('READ_VRAM count 2B8h moves 1B8h bytes (Decathlon)', got == 0x1B8, hex(got))
# Frogger: the game points all four channels at its own areas and calls
# PLAY_SONGS; an area whose first byte is FFh must be silent.
poke(cv, 0x7300, [0xFF, 0, 0, 0x12, 0x03, 0, 0, 0, 0, 0])
poke(cv, 0x7022, [0x00, 0x73] * 4)
cv.psg.clear()
cv.call(E['PLAY_SONGS'])
check('PLAY_SONGS: an area marked FFh is silent on every channel (Frogger)',
      [v for _, v in cv.psg] == [0x9F, 0xBF, 0xDF, 0xFF], [hex(v) for _, v in cv.psg])
cv.call(E['TURN_OFF_SOUND'])
check('TURN_OFF_SOUND',[v for _, v in cv.psg[-4:]] == [0x9F, 0xBF, 0xDF, 0xFF])

# ================================================================= objects
cv = fresh()
cv.call(E['MODE_1'])
cv.call(E['LOAD_ASCII'])
cv.call(E['WRITE_REGISTER'], dict(bc=0x01C2))   # display on, 16x16 sprites
# --- 16x16 sprite object (type 3): OBJ 7000h, graphics 7010h, status 7030h
poke(cv, 0x7010, [3, 8, 0x40, 0x70, 4, 0xF0, 0x70])    # first gen 8, data 7040h, 4 gens, frames 70F0h
poke(cv, 0x7040, [0xFF] * 32)
poke(cv, 0x70F0, [0x0F, 0, 0x06, 4])                    # frame 0 white shape 0; frame 1 red shape 4
w16(cv, 0x7000, 0x7010); w16(cv, 0x7002, 0x7030); cv.m.memory[0x7004] = 3
poke(cv, 0x7030, [1, 100, 0, 50, 0, 0])
cv.call(E['ACTIVATE'], dict(hl=0x7000, f=1))
check('ACTIVATE loads sprite generators', bytes(cv.vdp.vram[0x3800 + 64:0x3800 + 96]) == b'\xFF' * 32)
check('ACTIVATE sets NEXT_GEN = FIRST_GEN_NAME + NUMGEN', cv.m.memory[0x7035] == 12)
check('ACTIVATE resets the STATUS frame number to 0 (Donkey Kong)', cv.m.memory[0x7030] == 0, cv.m.memory[0x7030])
cv.m.memory[0x7030] = 1
cv.call(E['PUTOBJ'], dict(ix=0x7000, b=0))
check('PUTOBJ (object in IX) writes y, x, name, colour', bytes(cv.vdp.vram[0x1B0C:0x1B10]) == bytes([50, 100, 12, 6]), bytes(cv.vdp.vram[0x1B0C:0x1B10]).hex())
poke(cv, 0x7030, [0, 0xF0, 0xFF, 10, 0])                # x = -16
cv.call(E['PUTOBJ'], dict(ix=0x7000))
check('16x16 sprite at x=-16 uses the early clock', bytes(cv.vdp.vram[0x1B0C:0x1B10]) == bytes([10, 16, 8, 0x8F]), bytes(cv.vdp.vram[0x1B0C:0x1B10]).hex())
poke(cv, 0x7030, [0, 0xC0, 0xFF, 10, 0])                # x = -64
cv.call(E['PUTOBJ'], dict(ix=0x7000))
check('off-screen sprite gets X=0 and colour 80h', bytes(cv.vdp.vram[0x1B0D:0x1B10]) == bytes([0, 8, 0x80]), bytes(cv.vdp.vram[0x1B0C:0x1B10]).hex())
cv.m.memory[0x7010] = 2                                  # 8x8 sprite: bound is -8
poke(cv, 0x7030, [0, 0xF0, 0xFF, 10, 0])                # x = -16
cv.call(E['PUTOBJ'], dict(ix=0x7000))
check('8x8 sprite at x=-16 is off screen', bytes(cv.vdp.vram[0x1B0D:0x1B10]) == bytes([0, 8, 0x80]), bytes(cv.vdp.vram[0x1B0C:0x1B10]).hex())
cv.m.memory[0x7010] = 3

# --- semi-mobile: 3x2 block 'ABCDEF', OLD_SCREEN at 7180h, over a background of '.'
poke(cv, 0x7060, [0, 0x41, 6, 0, 0, 0x78, 0x70])        # graphics; frame 0 pointer at +5 -> 7078h
poke(cv, 0x7078, [3, 2] + list(b'ABCDEF'))
w16(cv, 0x7008, 0x7060); w16(cv, 0x700A, 0x7034); w16(cv, 0x700C, 0x7180)
poke(cv, 0x7034, [0, 16, 0, 8, 0, 0])
cv.vdp.vram[0x1800:0x1B00] = b'.' * 768
cv.call(E['ACTIVATE'], dict(hl=0x7008, f=0))
check('ACTIVATE marks OLD_SCREEN empty (X_PAT_POS = 80h)', cv.m.memory[0x7180] == 0x80)
cv.call(E['PUTOBJ'], dict(ix=0x7008, b=0))
nt = bytes(cv.vdp.vram[0x1800:0x1B00])
check('PUTOBJ semi-mobile draws names', nt[32 + 2:32 + 5] == b'ABC' and nt[64 + 2:64 + 5] == b'DEF')
check('semi-mobile saves the background in OLD_SCREEN', mem(cv, 0x7180, 10) == bytes([2, 1, 3, 2]) + b'......', mem(cv, 0x7180, 10))
poke(cv, 0x7034, [0, 0xF0, 0xFF, 0xB8, 0])              # x = -16, y = 184 (last row)
cv.call(E['PUTOBJ'], dict(ix=0x7008))
nt = bytes(cv.vdp.vram[0x1800:0x1B00])
check('moving it restores the old background', nt[32 + 2:32 + 5] == b'...' and nt[64 + 2:64 + 5] == b'...')
check('PUTOBJ semi-mobile clips at the screen edges', nt[23 * 32:23 * 32 + 2] == b'C.' and nt.count(b'C') == 1 and nt.count(b'F') == 0)
poke(cv, 0x7034, [0, 240, 0, 80, 0])                    # column 30: one cell off the right
cv.call(E['PUTOBJ'], dict(ix=0x7008))
nt = bytes(cv.vdp.vram[0x1800:0x1B00])
check('semi-mobile clips at the right edge and saves 0 for off-screen cells',
      nt[10 * 32 + 30:10 * 32 + 32] == b'AB' and nt[11 * 32 + 30:11 * 32 + 32] == b'DE'
      and nt[11 * 32 + 32:11 * 32 + 33] != b'F'
      and mem(cv, 0x7180, 10) == bytes([30, 10, 3, 2]) + b'..\x00..\x00', mem(cv, 0x7180, 10))
# OLD_SCREEN kept in VRAM
w16(cv, 0x700C, 0x3C00)
cv.vdp.vram[0x3C00] = 0x80
poke(cv, 0x7034, [0, 80, 0, 80, 0])
cv.call(E['PUTOBJ'], dict(ix=0x7008))
check('OLD_SCREEN may live in VRAM', bytes(cv.vdp.vram[0x3C00:0x3C04]) == bytes([10, 10, 3, 2]) and cv.vdp.vram[0x3C04] == ord('.'))

# --- deferred PUTOBJ
cv.call(E['INIT_WRITER'], dict(a=3, hl=0x7300))
cv.m.memory[0x73C6] = 1
poke(cv, 0x7030, [1, 40, 0, 30, 0])
cv.call(E['PUTOBJ'], dict(ix=0x7000, b=7))
check('DEFER_WRITES: PUTOBJ is queued (3-byte entry: object, B)',
      cv.vdp.vram[0x1B0C] != 30 and mem(cv, 0x7300, 3) == bytes([0x00, 0x70, 7]), mem(cv, 0x7300, 3).hex())
cv.m.memory[0x7309] = 0xEE                               # guard byte after the 3 x 3-byte queue
for i in range(4):                                       # more than fit: extras draw at once
    cv.call(E['PUTOBJ'], dict(ix=0x7000, b=7))
check('queue never writes past its 3-byte entries', cv.m.memory[0x7309] == 0xEE)
cv.call(E['WRITER'])
check('WRITER draws the queued objects', bytes(cv.vdp.vram[0x1B0C:0x1B10]) == bytes([30, 40, 12, 6]))
check('queue empty after WRITER', cv.m.memory[0x73CB] == cv.m.memory[0x73CC])
cv.m.memory[0x73C6] = 0

# --- mobile: 16x16 box at (13, 21) over a background of 'X'
cv.vdp.vram[0x1800:0x1B00] = b'X' * 768
box = [0xFF] + [0x80] * 14 + [0xFF] + [0xFF] + [0x01] * 14 + [0xFF]
poke(cv, 0x7090, [1, 0xC0, 0xF4, 0xA0, 0x70])           # first gen C0h, colour, frames 70A0h
w16(cv, 0x70A0, 0x70B0)
poke(cv, 0x70B0, box)
w16(cv, 0x7020, 0x7090); w16(cv, 0x7022, 0x703A); w16(cv, 0x7024, 0x7190)
poke(cv, 0x703A, [0, 13, 0, 21, 0])
cv.call(E['ACTIVATE'], dict(hl=0x7020))
check('ACTIVATE marks mobile OLD_SCREEN empty', cv.m.memory[0x7190] == 0x80)
cv.call(E['PUTOBJ'], dict(ix=0x7020, b=1))
nt = bytes(cv.vdp.vram[0x1800:0x1B00])
check('PUTOBJ mobile places 3x3 generators', nt[2 * 32 + 1:2 * 32 + 4] == bytes([0xC0, 0xC1, 0xC2]) and nt[4 * 32 + 3] == 0xC8, nt[64:160].hex())
pg = cv.vdp.vram
check('mobile (B=1) ORs object and background', pg[0xC0 * 8 + 5] & 0x04 and pg[0xC0 * 8 + 0] == pg[ord('X') * 8 + 0],
      (hex(pg[0xC0 * 8 + 5]), hex(pg[0xC0 * 8]), hex(pg[ord('X') * 8])))
cv.screenshot(os.path.join(OUT, 'mobile_object.png'))
poke(cv, 0x703A, [0, 100, 0, 100, 0])
cv.call(E['PUTOBJ'], dict(ix=0x7020, b=2))
nt = bytes(cv.vdp.vram[0x1800:0x1B00])
check('moving a mobile object restores the old background', nt[2 * 32 + 1:2 * 32 + 4] == b'XXX' and nt[12 * 32 + 12] == 0xC0)
check('mobile (B=2) replaces the background', pg[0xC0 * 8 + 0] == 0 and pg[0xC0 * 8 + 4] == 0x0F, (hex(pg[0xC0 * 8]), hex(pg[0xC0 * 8 + 4])))

# --- complex (type 4, count in high nibble): two sprites at offsets (0,0) and (16,0)
w16(cv, 0x7100, 0x7110); w16(cv, 0x7102, 0x7120); w16(cv, 0x7104, 0x7000); w16(cv, 0x7106, 0x7108)
poke(cv, 0x7110, [0x24, 0x30, 0x71, 0x38, 0x71])       # type 4, 2 components; frames 7130h, offsets 7138h
poke(cv, 0x7130, [0, 1])                                 # component frames
poke(cv, 0x7138, [0, 0, 16, 0])                          # (dx, dy) per component
w16(cv, 0x7108, 0x7010); w16(cv, 0x710A, 0x7140); cv.m.memory[0x710C] = 4
poke(cv, 0x7120, [0, 60, 0, 70, 0])
cv.call(E['PUTOBJ'], dict(ix=0x7100, b=0))
check('PUTOBJ complex positions components (frame 0)',
      bytes(cv.vdp.vram[0x1B0C:0x1B10]) == bytes([70, 60, 8, 0x0F]) and bytes(cv.vdp.vram[0x1B10:0x1B14]) == bytes([70, 76, 12, 6]),
      (bytes(cv.vdp.vram[0x1B0C:0x1B10]).hex(), bytes(cv.vdp.vram[0x1B10:0x1B14]).hex()))
poke(cv, 0x7110, [0x24, 0x30, 0x71, 0x38, 0x71, 0x32, 0x71, 0x3C, 0x71])  # frame 1 pair
poke(cv, 0x7132, [1, 0]); poke(cv, 0x713C, [0, 8, 32, 8])
cv.m.memory[0x7120] = 1
cv.call(E['PUTOBJ'], dict(ix=0x7100, b=0))
check('PUTOBJ complex frame 1 uses its own frame and offset lists',
      bytes(cv.vdp.vram[0x1B0C:0x1B10]) == bytes([78, 60, 12, 6]) and bytes(cv.vdp.vram[0x1B10:0x1B14]) == bytes([78, 92, 8, 0x0F]),
      (bytes(cv.vdp.vram[0x1B0C:0x1B10]).hex(), bytes(cv.vdp.vram[0x1B10:0x1B14]).hex()))

# ============================================================ transforms
cv = fresh()
cv.call(E['MODE_1'])
glyph = [0b11110000, 0b10000000, 0b11100000, 0b10000000, 0b10000000, 0, 0, 0]  # an 'F'
cv.vdp.vram[0x100 * 0 + 0x60 * 8:0x60 * 8 + 8] = bytes(glyph)


def gen(n):
    return list(cv.vdp.vram[n * 8:n * 8 + 8])


def rev(b):
    return int('{:08b}'.format(b)[::-1], 2)


poke(cv, 0x7290, [0xAA] * 128)           # work buffer: transforms may only use 16 bytes
cv.call(E['REFLECT_VERTICAL'], dict(a=3, de=0x60, hl=0x61, bc=1))
check('REFLECT_VERTICAL mirrors left-right (across a vertical axis)', gen(0x61) == [rev(b) for b in glyph], gen(0x61))
cv.call(E['REFLECT_HORIZONTAL'], dict(a=3, de=0x60, hl=0x62, bc=1))
check('REFLECT_HORIZONTAL flips top-bottom (across a horizontal axis)', gen(0x62) == glyph[::-1], gen(0x62))
cv.call(E['ROTATE_90'], dict(a=3, de=0x60, hl=0x63, bc=1))
want = [sum(((glyph[7 - c] >> (7 - r)) & 1) << (7 - c) for c in range(8)) for r in range(8)]
check('ROTATE_90 (clockwise)', gen(0x63) == want, (gen(0x63), want))
cv.call(E['ENLARGE'], dict(a=3, de=0x60, hl=0x64, bc=1))
tl = gen(0x64)
check('ENLARGE (top-left quarter doubles pixels)', tl[0] == 0xFF and tl[1] == 0xFF and tl[2] == 0xC0, tl)
# mode II: the pattern table is transformed in all three screen thirds
cv.call(E['WRITE_REGISTER'], dict(bc=0x0002))
cv.call(E['INIT_TABLE'], dict(a=3, hl=0x0000))
cv.call(E['INIT_TABLE'], dict(a=4, hl=0x2000))
for t in range(3):
    cv.vdp.vram[t * 0x800 + 0x60 * 8:t * 0x800 + 0x60 * 8 + 8] = bytes(glyph)
    cv.vdp.vram[0x2000 + t * 0x800 + 0x60 * 8:0x2000 + t * 0x800 + 0x60 * 8 + 8] = bytes(range(0x11, 0x19))
cv.call(E['REFLECT_VERTICAL'], dict(a=3, de=0x60, hl=0x70, bc=1))
check('mode II: REFLECT_VERTICAL writes every screen third (DK rivet-screen Kong)',
      all(list(cv.vdp.vram[t * 0x800 + 0x70 * 8:t * 0x800 + 0x70 * 8 + 8]) == [rev(b) for b in glyph] for t in range(3)) and
      all(bytes(cv.vdp.vram[0x2000 + t * 0x800 + 0x70 * 8:0x2000 + t * 0x800 + 0x70 * 8 + 8]) == bytes(range(0x11, 0x19)) for t in range(3)))
cv.call(E['MODE_1'])
check('transforms use only 16 bytes of WORK_BUFFER', mem(cv, 0x72A0, 112) == b'\xAA' * 112)
check('ENLARGE writes four generators', gen(0x66)[0] == 0x00 and gen(0x65) == [0xC0, 0xC0] + [0] * 6, (gen(0x65), gen(0x66)))

# ==================================================== Pascal entry points
# Parameters follow the CALL as a list of words: the address of each value,
# or for VAR parameters the address itself; a 0 word means "the next word is
# the address of a word holding it".  The call returns after the list.
cv = fresh()
cv.call(E['MODE_1'])
poke(cv, 0x7060, b'WXYZ')
w16(cv, 0x7050, 0x7060); w16(cv, 0x7052, 0x1234); w16(cv, 0x7054, 4)
# Zaxxon's pattern: WRITE_VRAMP  dw 0, 7050h (-> 7060h) ; dw 7052h ; dw 7054h
poke(cv, 0x7000, [0xCD, 0xA9, 0x1F, 0x00, 0x00, 0x50, 0x70, 0x52, 0x70, 0x54, 0x70,
                  0x3E, 0x42, 0x32, 0x58, 0x70, 0xC9])          # ld a,42h ; ld (7058h),a ; ret
cv.m.memory[0x7058] = 0
ok = cv.call(0x7000)
check('WRITE_VRAMP reads the inline parameter list (Zaxxon style)', bytes(cv.vdp.vram[0x1234:0x1238]) == b'WXYZ')
check('WRITE_VRAMP returns after the list', ok and cv.m.memory[0x7058] == 0x42 and cv.m.sp == 0x73B9)
# PUT_VRAMP (TABLE_CODE, START_INDEX, SLICE: BYTE; VAR DATA; ITEM_COUNT)
cv.m.memory[0x7070] = 2; cv.m.memory[0x7071] = 100; cv.m.memory[0x7072] = 0; w16(cv, 0x7074, 2)
poke(cv, 0x7010, [0xCD, 0x91, 0x1F, 0x70, 0x70, 0x71, 0x70, 0x72, 0x70, 0x60, 0x70, 0x74, 0x70, 0xC9])
cv.call(0x7010)
check('PUT_VRAMP: byte, byte, byte, VAR and integer parameters', bytes(cv.vdp.vram[0x1800 + 100:0x1800 + 102]) == b'WX')
# TEST_SIGNALP is a function: result in A and HL
cv.call(E['INIT_TIMER'], dict(hl=0x7100, de=0x7140))
cv.call(E['REQUEST_SIGNAL'], dict(hl=1, a=0))
cv.call(E['TIME_MGR'])
cv.m.memory[0x7080] = 0
poke(cv, 0x7020, [0xCD, 0xA3, 0x1F, 0x80, 0x70, 0xC9])
cv.call(0x7020)
check('TEST_SIGNALP returns the result in A and HL', cv.m.a == 1 and cv.m.hl == 1, (cv.m.a, hex(cv.m.hl)))

# Smurf: WRITE_REGISTER leaves A = register number; INIT_TABLE keeps DE
cv.call(E['WRITE_REGISTER'], dict(bc=0x0206, a=0x55))
check('WRITE_REGISTER returns A = register number', cv.m.a == 2, hex(cv.m.a))
cv.call(E['INIT_TABLE'], dict(a=2, hl=0x1800, de=0x1234))
check('INIT_TABLE preserves DE', cv.m.de == 0x1234, hex(cv.m.de))

# Montezuma's Revenge: FILL_VRAM keeps HL (it writes digits, then INC HL)
cv.call(E['FILL_VRAM'], dict(a=0x33, hl=0x1840, de=1))
check('FILL_VRAM preserves HL', cv.m.hl == 0x1840 and cv.vdp.vram[0x1840] == 0x33, hex(cv.m.hl))

# Defender copies 300h bytes of font straight from 15A3h (space first)
check('font in the original place: space at 15A3h, "A" 21h characters later',
      BIOS[0x15A3:0x15AB] == bytes(8) and any(BIOS[0x15A3 + 0x21 * 8:0x15A3 + 0x22 * 8])
      and (BIOS[0x6A] | BIOS[0x6B] << 8) == 0x15A3 + 0x21 * 8)

# DK Jr puts its stack at 73C2h: the BIOS keeps no scratch in 73BAh-73C2h
poke(cv, 0x73BA, [0xA5] * 9)
poke(cv, 0x7310, [0x9F, 0x9F] + [0] * 10)
cv.call(E['POLLER'])
cv.call(E['INIT_TIMER'], dict(hl=0x7100, de=0x7140))
cv.call(E['REQUEST_SIGNAL'], dict(hl=300, a=0))
cv.call(E['REQUEST_SIGNAL'], dict(hl=5, a=1))
cv.call(E['TIME_MGR'])
check('POLLER, REQUEST_SIGNAL and TIME_MGR leave 73BAh-73C2h alone',
      mem(cv, 0x73BA, 9) == bytes([0xA5] * 9), mem(cv, 0x73BA, 9).hex())

# Cabbage Patch Kids rebuilds the original title screen from BIOS pieces
lst = BIOS[0x18A3:0x18A3 + 49]
check('18A3h holds 48 glyph numbers and FFh, each glyph inside the BIOS',
      lst[48] == 0xFF and all(0x14C3 + 8 * n + 8 <= 0x1F61 for n in lst[:48])
      and any(BIOS[0x14C3 + 8 * n:0x14C3 + 8 * n + 8] != bytes(8) for n in lst[:48]))
cv.psg.clear()
cv.call(0x023B)
check('023Bh silences all four sound channels',
      sorted(v for _, v in cv.psg) == [0x9F, 0xBF, 0xDF, 0xFF], cv.psg)
poke(cv, 0x7300, list(range(1, 7)))
cv.call(E['FILL_VRAM'], dict(a=0, hl=0x1800, de=0x300))
cv.call(0x080B, dict(hl=0x7300, bc=0x0203, de=0x0504))
v = cv.vdp.vram
check('080Bh writes a B x C block of names at row D, column E',
      v[0x1800 + 5 * 32 + 4:0x1800 + 5 * 32 + 7] == bytes([1, 2, 3])
      and v[0x1800 + 6 * 32 + 4:0x1800 + 6 * 32 + 7] == bytes([4, 5, 6])
      and v[0x1800 + 5 * 32 + 7] == 0 and v[0x1800 + 7 * 32 + 4] == 0)

# Zaxxon Super Game calls 1105h once at start-up; it must just return
before = bytes(cv.m.memory[0x7000:0x7400])
cv.call(0x1105, dict(hl=0x80A0, ix=0xC976))
check('1105h returns without changing RAM (Zaxxon Super Game)',
      BIOS[0x1105] == 0xC9 and bytes(cv.m.memory[0x7000:0x73B0]) == before[:0x3B0])

# Super DK Deluxe walks the deferred-write queue itself, so its layout must
# be OS 7's: 73CBh/73CDh = where entries are added, 73CCh/73CFh = where
# WRITER reads, 73D1h = buffer start; entries are object address + B
cv.call(E['INIT_WRITER'], dict(a=3, hl=0x7340))
r16 = lambda a: cv.m.memory[a] | cv.m.memory[a + 1] << 8
ok = r16(0x73D1) == 0x7340 and r16(0x73CD) == 0x7340 and r16(0x73CF) == 0x7340
poke(cv, 0x73C6, [1])                                   # DEFER_WRITES on
poke(cv, 0x7360, [0x00, 0x75])                          # an object record
cv.call(E['PUTOBJ'], dict(ix=0x7360, bc=0x0500))
ok = ok and bytes(cv.m.memory[0x7340:0x7343]) == bytes([0x60, 0x73, 0x05]) \
     and cv.m.memory[0x73CB] == 1 and cv.m.memory[0x73CC] == 0 and r16(0x73CD) == 0x7343
check('deferred-write queue uses the OS 7 layout (Super DK Deluxe)', ok,
      bytes(cv.m.memory[0x73CA:0x73D3]).hex(' '))
poke(cv, 0x73C6, [0])
check('06E3h jumps to the immediate PUTOBJ; 1D8Ah is jp (ix) (Super DK Deluxe)',
      BIOS[0x06E3] == 0xC3 and BIOS[0x06E4] | BIOS[0x06E5] << 8 == SYM['putobj_now']
      and BIOS[0x1D8A:0x1D8C] == bytes([0xDD, 0xE9]))
cv.call(E['FILL_VRAM'], dict(hl=0x3000, de=0x10, a=0))
cv.call(0x1D8A, dict(ix=E['FILL_VRAM'], hl=0x3000, de=0x10, a=0x77))
check('calling 1D8Ah with IX = FILL_VRAM runs FILL_VRAM',
      bytes(cv.vdp.vram[0x3000:0x3010]) == bytes([0x77]) * 16)

# Carnival keeps the hit column in C across PUTOBJ: BC, DE and HL survive
poke(cv, 0x73C6, [0])
poke(cv, 0x7360, [0x00, 0x75, 0x40, 0x73, 0x00, 0x80])  # descriptor: graphics,
poke(cv, 0x7340, [0, 0x10, 0, 0x10, 0])                 # status, no OLD_SCREEN
poke(cv, 0x7500, [0x00, 0, 0, 0, 0, 0x10, 0x75])        # semi-mobile, frame 0
poke(cv, 0x7510, [1, 1, 0x41])                          # 1x1 frame
r = cv.call(E['PUTOBJ'], dict(ix=0x7360, bc=0xD368, de=0x1234, hl=0x5678))
check('PUTOBJ keeps BC, DE and HL (Carnival)',
      (cv.m.bc, cv.m.de, cv.m.hl) == (0xD368, 0x1234, 0x5678),
      '%04X %04X %04X' % (cv.m.bc, cv.m.de, cv.m.hl))
check('title shows the version v1.25', b'v1.25' in BIOS)

# Zaxxon reads the VDP port numbers out of the BIOS
check('VDP control port number at 1D43h, data port at 1D47h', BIOS[0x1D43] == 0xBF and BIOS[0x1D47] == 0xBE)

# ============================================ IX / IY preserved for callers
cv = fresh()
cv.call(E['MODE_1'])
w16(cv, 0x7100, 0x7140); w16(cv, 0x7102, 0x7180)
poke(cv, 0x7140, [0x40, 0xAB, 0x21, 3, 0x50])
cv.call(E['SOUND_INIT'], dict(b=1, hl=0x7100))
poke(cv, 0x7010, [3, 8, 0x40, 0x70, 4, 0xF0, 0x70]); poke(cv, 0x70F0, [0x0F, 0])
w16(cv, 0x7000, 0x7010); w16(cv, 0x7002, 0x7030); cv.m.memory[0x7004] = 1
poke(cv, 0x7030, [0, 10, 0, 10, 0, 0])
bad = []
for name, regs in [('PLAY_IT', dict(b=1)), ('SOUND_MAN', {}), ('ACTIVATE', dict(hl=0x7000, f=1)),
                   ('PUTOBJ', dict(ix=0x7000, b=0)), ('WRITER', {}),
                   ('REFLECT_VERTICAL', dict(a=3, de=0x60, hl=0x61, bc=1)),
                   ('REFLECT_HORIZONTAL', dict(a=3, de=0x60, hl=0x61, bc=1)),
                   ('ROTATE_90', dict(a=3, de=0x60, hl=0x61, bc=1)),
                   ('ENLARGE', dict(a=3, de=0x60, hl=0x64, bc=1))]:
    r = dict(ix=0x1234, iy=0x5678)
    r.update(regs)
    cv.call(E[name], r)
    if name == 'PUTOBJ':
        ok = cv.m.ix == 0x7000 and cv.m.iy == 0x5678
    else:
        ok = (cv.m.ix, cv.m.iy) == (0x1234, 0x5678)
    if not ok:
        bad.append((name, hex(cv.m.ix), hex(cv.m.iy)))
check('routines that use IX/IY internally give them back', not bad, bad)

# =========================================================== summary
bad = [r for r in results if not r[1]]
print('\n%d tests, %d failed' % (len(results), len(bad)))
sys.exit(1 if bad else 0)
