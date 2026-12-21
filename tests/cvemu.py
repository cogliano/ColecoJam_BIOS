"""Minimal ColecoVision emulator used to test the ColecoJam BIOS.

Z80 core from the 'z80' Python package; TMS9918A video (graphics I/II,
sprites, status/interrupt), controller ports, SN76489 write log.
"""
import z80
from PIL import Image

CPU_HZ = 3579545
CYCLES_PER_FRAME = CPU_HZ // 60

PALETTE = [
    (0, 0, 0), (0, 0, 0), (33, 200, 66), (94, 220, 120), (84, 85, 237),
    (125, 118, 252), (212, 82, 77), (66, 235, 245), (252, 85, 84),
    (255, 121, 120), (212, 193, 84), (230, 206, 128), (33, 176, 59),
    (201, 91, 186), (204, 204, 204), (255, 255, 255)]

# keypad raw (active-low) nibbles
KEY_RAW = {'0': 0x0A, '1': 0x0D, '2': 0x07, '3': 0x0C, '4': 0x02, '5': 0x03,
           '6': 0x0E, '7': 0x05, '8': 0x01, '9': 0x0B, '*': 0x09, '#': 0x06}


class VDP:
    def __init__(self):
        self.vram = bytearray(0x4000)
        self.reg = [0] * 8
        self.addr = 0
        self.latch = None
        self.status = 0
        self.readbuf = 0
        self.writes = 0

    def write_ctrl(self, v):
        if self.latch is None:
            self.latch = v
            return
        lo, self.latch = self.latch, None
        if v & 0x80:
            self.reg[v & 7] = lo
        else:
            self.addr = ((v & 0x3F) << 8) | lo
            if not v & 0x40:            # read setup: pre-fetch
                self.readbuf = self.vram[self.addr]
                self.addr = (self.addr + 1) & 0x3FFF

    def read_ctrl(self):
        self.latch = None
        s = self.status
        self.status &= 0x1F
        return s

    def write_data(self, v):
        self.latch = None
        self.vram[self.addr] = v
        self.readbuf = v
        self.addr = (self.addr + 1) & 0x3FFF
        self.writes += 1

    def read_data(self):
        self.latch = None
        v = self.readbuf
        self.readbuf = self.vram[self.addr]
        self.addr = (self.addr + 1) & 0x3FFF
        return v

    # ------------------------------------------------------------ render
    def render(self):
        img = Image.new('RGB', (256, 192), PALETTE[self.reg[7] & 15])
        px = img.load()
        back = self.reg[7] & 15
        if not self.reg[1] & 0x40:
            return img                  # display blanked
        mode2 = bool(self.reg[0] & 2)
        name = (self.reg[2] & 0x0F) << 10
        if mode2:
            pat = (self.reg[4] & 4) << 11
            col = (self.reg[3] & 0x80) << 6
        else:
            pat = (self.reg[4] & 7) << 11
            col = self.reg[3] << 6
        for row in range(24):
            for c in range(32):
                n = self.vram[name + row * 32 + c]
                for line in range(8):
                    if mode2:
                        third = (row // 8) * 0x800
                        p = self.vram[pat + third + n * 8 + line]
                        cc = self.vram[col + third + n * 8 + line]
                    else:
                        p = self.vram[pat + n * 8 + line]
                        cc = self.vram[col + n // 8]
                    fg, bg = cc >> 4, cc & 15
                    for b in range(8):
                        clr = fg if p & (0x80 >> b) else bg
                        if clr == 0:
                            clr = back
                        px[c * 8 + b, row * 8 + line] = PALETTE[clr]
        # sprites
        sat = (self.reg[5] & 0x7F) << 7
        spg = (self.reg[6] & 7) << 11
        big = bool(self.reg[1] & 2)
        size = 16 if big else 8
        for i in range(32):
            y, x, n, c = self.vram[sat + i * 4: sat + i * 4 + 4]
            if y == 0xD0:
                break
            y = (y + 1) & 0xFF
            if y > 0xE0:
                y -= 256
            if c & 0x80:
                x -= 32
            clr = c & 15
            if clr == 0:
                continue
            if big:
                n &= 0xFC
            for r in range(size):
                for b in range(size):
                    q = (b // 8) * 16 + r if big else r
                    bits = self.vram[spg + n * 8 + q]
                    if bits & (0x80 >> (b % 8)):
                        X, Y = x + b, y + r
                        if 0 <= X < 256 and 0 <= Y < 192:
                            px[X, Y] = PALETTE[clr]
        return img


class ColecoVision:
    def __init__(self, bios, cart=None):
        self.m = z80.Z80Machine()
        mem = bytearray(0x10000)
        for i in range(0x2000, 0x8000):
            mem[i] = 0xFF
        mem[0x7000:0x7400] = bytes(0x400)
        mem[0:len(bios)] = bios
        for i in range(0x8000, 0x10000):
            mem[i] = 0xFF
        if cart:
            mem[0x8000:0x8000 + len(cart)] = cart
        self.m.set_memory_block(0, bytes(mem))
        self.vdp = VDP()
        self.psg = []
        self.mode = 'joy'
        # controller state: active-high sets
        self.pad = [dict(up=0, right=0, down=0, left=0, fire=0, arm=0, key=None) for _ in range(2)]
        self.rom_writes = []
        self.m.set_input_callback(self.port_in)
        self.m.set_output_callback(self.port_out)
        self.m.set_write_callback(self.mem_write)
        self.m.mark_addrs(0x0000, 0x2000, self.m.WRITE_MARK)
        self.m.mark_addrs(0x8000, 0x8000, self.m.WRITE_MARK)
        self.frames = 0
        self.nmis = 0
        self.nmi_line = False
        self.m.pc = 0

    def mem_write(self, addr, value):
        self.rom_writes.append((addr, value, self.m.pc))

    def port_in(self, port):
        p = port & 0xFF
        if 0xA0 <= p <= 0xBF:
            if p & 1:
                self.nmi_line = False       # reading status clears the frame flag
                return self.vdp.read_ctrl()
            return self.vdp.read_data()
        if p >= 0xE0:
            ctl = self.pad[(p >> 1) & 1]
            if self.mode == 'joy':
                v = (ctl['up'] * 1) | (ctl['right'] * 2) | (ctl['down'] * 4) | (ctl['left'] * 8) | (ctl['fire'] * 0x40)
                return (~v) & 0x7F | 0x30
            v = 0x0F if ctl['key'] is None else KEY_RAW[ctl['key']]
            return v | (0 if ctl['arm'] else 0x40) | 0x30
        return 0xFF

    def port_out(self, port, value):
        p = port & 0xFF
        if 0x80 <= p <= 0x9F:
            self.mode = 'key'
        elif 0xC0 <= p <= 0xDF:
            self.mode = 'joy'
        elif 0xA0 <= p <= 0xBF:
            if p & 1:
                self.vdp.write_ctrl(value)
                if not self.vdp.reg[1] & 0x20:
                    self.nmi_line = False
            else:
                self.vdp.write_data(value)
        elif p >= 0xE0:
            self.psg.append((self.frames, value))

    def nmi(self):
        m = self.m
        # a Z80 never takes an interrupt between a DD/FD prefix and its
        # opcode: finish the instruction first
        for _ in range(4):
            if str(m.index_rp_kind).upper().endswith('HL'):
                break
            m.ticks_to_stop = 1
            m.run()
        pc = m.pc
        if m.halted:                    # an interrupt ends HALT and returns
            m.halted = False            # to the instruction after it
            if m.memory[pc] == 0x76:
                pc = (pc + 1) & 0xFFFF
        sp = (m.sp - 2) & 0xFFFF
        m.memory[sp] = pc & 0xFF
        m.memory[(sp + 1) & 0xFFFF] = pc >> 8
        m.sp = sp
        m.pc = 0x66
        m.iff1 = 0
        self.nmis += 1

    def run_frames(self, n, until_pc=None):
        for _ in range(n):
            self.m.ticks_to_stop = CYCLES_PER_FRAME
            while True:
                ev = self.m.run()
                if self.m.ticks_to_stop <= 0 or ev & self.m._TICKS_LIMIT_HIT:
                    break
            self.frames += 1
            self.vdp.status |= 0x80
            # The VDP interrupt line is (frame flag AND enable); the Z80 NMI
            # is edge-triggered, so it fires when that line goes active -
            # including when the enable bit is set while the flag is pending.
            line = bool(self.vdp.status & 0x80) and bool(self.vdp.reg[1] & 0x20)
            if line and not self.nmi_line:
                self.nmi()
            self.nmi_line = line

    def call(self, addr, regs=None, max_frames=600, stack=0x73B9):
        """Call a subroutine and run until it returns to a trap address."""
        m = self.m
        trap = 0x2000 - 0  # address 2000h holds FFh (rst 38) - use breakpoint
        trap = 0x5FF0
        m.memory[trap] = 0x18          # jr $ (spin)
        m.memory[trap + 1] = 0xFE
        sp = stack - 2
        m.memory[sp] = trap & 0xFF
        m.memory[sp + 1] = trap >> 8
        m.sp = sp
        m.pc = addr
        for k, v in (regs or {}).items():
            setattr(m, k, v)
        for _ in range(max_frames):
            self.m.ticks_to_stop = 20000
            self.m.run()
            if m.pc in (trap, trap + 1):
                return True
        return False

    def screenshot(self, path, scale=3):
        img = self.vdp.render().resize((256 * scale, 192 * scale), Image.NEAREST)
        img.save(path)
        return img

    def screen_text(self):
        """Name table rendered as text using the loaded character codes."""
        r = self.vdp.reg
        name = (r[2] & 0x0F) << 10
        out = []
        for row in range(24):
            s = ''
            for c in range(32):
                n = self.vdp.vram[name + row * 32 + c]
                s += chr(n) if 0x20 <= n < 0x60 else ('@' if n == 0x1D else ('#' if n >= 0x80 else '.'))
            out.append(s.rstrip('.'))
        return '\n'.join(out)
