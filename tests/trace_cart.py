#!/usr/bin/env python3
"""Run a cartridge on the ColecoJam BIOS in the test emulator and log what it
asks of the BIOS.

    python3 tests/trace_cart.py game.col [--key 1] [--frames 1500] [--bios build/colecojam.bin]

Presses the given keypad key once the game-option screen is up, then logs
every call into the OS jump table (1F61h-1FFDh) and the fixed low-memory
entries, with registers, plus resets (jumps back to 0000h), stack overflow
into RAM below 7000h, and writes into ROM.  Screenshots go to out/trace_*.png.
"""
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from cvemu import ColecoVision   # noqa: E402

NAMES = ['PLAY_SONGS', 'ACTIVATEP', 'PUTOBJP', 'REFLECT_VERTICAL', 'REFLECT_HORIZONTAL', 'ROTATE_90',
         'ENLARGE', 'CONTROLLER_SCAN', 'DECODER', 'GAME_OPT', 'LOAD_ASCII', 'FILL_VRAM', 'MODE_1',
         'UPDATE_SPINNER', 'INIT_TABLEP', 'GET_VRAMP', 'PUT_VRAMP', 'INIT_SPR_ORDERP', 'WR_SPR_NM_TBLP',
         'INIT_TIMERP', 'FREE_SIGNALP', 'REQUEST_SIGNALP', 'TEST_SIGNALP', 'WRITE_REGISTERP',
         'WRITE_VRAMP', 'READ_VRAMP', 'INIT_WRITERP', 'SOUND_INITP', 'PLAY_ITP', 'INIT_TABLE',
         'GET_VRAM', 'PUT_VRAM', 'INIT_SPR_ORDER', 'WR_SPR_NM_TBL', 'INIT_TIMER', 'FREE_SIGNAL',
         'REQUEST_SIGNAL', 'TEST_SIGNAL', 'TIME_MGR', 'TURN_OFF_SOUND', 'WRITE_REGISTER',
         'READ_REGISTER', 'WRITE_VRAM', 'READ_VRAM', 'INIT_WRITER', 'WRITER', 'POLLER', 'SOUND_INIT',
         'PLAY_IT', 'SOUND_MAN', 'ACTIVATE', 'PUTOBJ', 'RAND_GEN']
ENTRY = {0x1F61 + 3 * i: n for i, n in enumerate(NAMES)}
ENTRY.update({0x0190: 'DECLSN', 0x019B: 'DECMSN', 0x01A6: 'MSNTOLSN', 0x01B1: 'ADD816', 0x01D5: 'LEAVE_EFFECT'})


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        sys.exit(1)
    cart = open(args[0], 'rb').read()
    key = args[args.index('--key') + 1] if '--key' in args else '1'
    frames = int(args[args.index('--frames') + 1]) if '--frames' in args else 1500
    bios_path = args[args.index('--bios') + 1] if '--bios' in args else os.path.join(ROOT, 'build', 'colecojam.bin')
    cv = ColecoVision(open(bios_path, 'rb').read(), cart[:0x8000])
    out = os.path.join(ROOT, 'out')
    os.makedirs(out, exist_ok=True)

    calls = Counter()
    log = []
    m = cv.m
    state = dict(started=False, stop=False)
    ALWAYS = ('GAME_OPT', 'MODE_1', 'INIT_TABLE', 'ACTIVATE', 'SOUND_INIT', 'INIT_TIMER',
              'INIT_WRITER', 'LOAD_ASCII', 'LEAVE_EFFECT')

    def on_read(addr):
        if m.pc == addr:                      # opcode fetch
            if addr == 0x0000 and state['started']:
                log.append('%5d RESET: execution reached 0000h (sp=%04X)' % (cv.frames, m.sp))
                state['stop'] = True
            elif addr in ENTRY:
                name = ENTRY[addr]
                calls[name] += 1
                ret = m.memory[m.sp] | m.memory[(m.sp + 1) & 0xFFFF] << 8
                if ret >= 0x8000:
                    state['started'] = True
                if calls[name] <= 5 or name in ALWAYS:
                    log.append('%5d %-18s af=%04X bc=%04X de=%04X hl=%04X ix=%04X iy=%04X sp=%04X from=%04X' % (
                        cv.frames, name, m.af, m.bc, m.de, m.hl, m.ix, m.iy, m.sp, ret))
        return m.memory[addr]

    m.set_read_callback(on_read)
    for addr in ENTRY:
        m.mark_addrs(addr, 1, m.READ_MARK)
    m.mark_addrs(0, 1, m.READ_MARK)

    def step_frame():
        cv.run_frames(1)
        if 0x2000 < m.sp < 0x7000:
            log.append('%5d STACK below RAM: sp=%04X pc=%04X' % (cv.frames, m.sp, m.pc))
            return False
        return not state['stop']

    pressed_at = None
    for f in range(frames):
        if not step_frame():
            break
        if calls['GAME_OPT'] and pressed_at is None and f > 0:
            pressed_at = f + 30
        if pressed_at is not None and f == pressed_at:
            cv.pad[0]['key'] = key
            log.append('%5d -- pressed keypad %s' % (cv.frames, key))
        if pressed_at is not None and f == pressed_at + 10:
            cv.pad[0]['key'] = None
        if f in ((pressed_at or -10) - 1, (pressed_at or -10) + 120, frames - 1):
            cv.screenshot(os.path.join(out, 'trace_%05d.png' % cv.frames), scale=2)
    cv.screenshot(os.path.join(out, 'trace_last.png'), scale=2)
    print('\n'.join(log[-400:]))
    print('\ncall counts:', dict(calls.most_common()))
    print('ROM writes:', cv.rom_writes[:10])
    print('screen:\n' + cv.screen_text())


if __name__ == '__main__':
    main()
