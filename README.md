# ColecoJam BIOS

An open-source, clean-room replacement for the ColecoVision system ROM
(North America version). 8 KB of Z80 assembly, MIT licensed.

![title screen](docs/title_cart.png)

## What it does

- **Boot and title screen.** Same flow as the North American BIOS:
  - Header `AA 55`: shows the title screen with the cartridge's
    `LINE2/LINE1/YEAR` text, waits **10 seconds** (600 frames at 60 Hz, from the
    `AMERICA` byte), then starts the game.
  - Header `55 AA`: starts the game right away, with no title screen.
  - No cartridge: shows the "turn game off before inserting cartridge or
    expansion module" message for 60 seconds, then blanks the screen and halts.
  - **New:** pressing any button on either controller (either fire button or
    any keypad key) skips the wait. The game starts when you let go, so the
    press doesn't carry into the game's skill-select screen. A button already
    held at power-on doesn't count, and the joystick doesn't skip.
- **Title.** The ColecoJam logo (from `assets/colecojam-logo.png`), 24
  characters wide (75% of the screen), with "OPEN SOURCE BIOS" below it. The
  white outline is dropped and each 8-pixel run of the letters takes the
  nearest palette color to the rainbow, giving solid color bands with no
  dithering. (`tools/gen_logo.py --dither` makes the earlier outlined,
  dithered version.) The title screen uses graphics mode II, which allows
  color per 8-pixel run. Before the game starts, the VDP goes back to mode 1
  with the font loaded, which is how the original title screen leaves it.
- **OS 7 interface.** All 53 jump-table entries at `1F61h`–`1FFDh`, the
  restart and interrupt vectors (`RST 08h`–`38h` → `800Ch`–`801Eh`, NMI
  `0066h` → `8021h`), `AMERICA`, `ASCII_TABLE` and `NUMBER_TABLE` at
  `0069h`–`006Dh`, the helpers `DECLSN`, `DECMSN`, `MSNTOLSN` and `ADD816` at
  `0190h`–`01B1h`, and the documented RAM variables at their documented
  addresses (`7020h`–`702Ah`, `73B9h`–`73FFh`).

| Area | Entry points |
|---|---|
| VDP | WRITE_REGISTER, READ_REGISTER, WRITE_VRAM, READ_VRAM, FILL_VRAM, INIT_TABLE, GET_VRAM, PUT_VRAM, MODE_1, LOAD_ASCII, GAME_OPT |
| Sprites / deferred writes | INIT_SPR_ORDER, WR_SPR_NM_TBL, INIT_WRITER, WRITER (MUX_SPRITES, DEFER_WRITES) |
| Controllers | CONTROLLER_SCAN, DECODER, POLLER (debounced), UPDATE_SPINNER |
| Timers | INIT_TIMER, REQUEST_SIGNAL, TEST_SIGNAL, FREE_SIGNAL, TIME_MGR |
| Sound | SOUND_INIT, PLAY_IT, PLAY_SONGS, SOUND_MAN, TURN_OFF_SOUND (fixed, frequency-swept and volume-swept notes, rests, noise, end and repeat) |
| Graphics objects | ACTIVATE, PUTOBJ (object in IX; semi-mobile, mobile, 8x8 and 16x16 sprite, complex), deferred PUTOBJ queue, REFLECT_VERTICAL, REFLECT_HORIZONTAL, ROTATE_90, ENLARGE |
| Skill screen | GAME_OPT clears VRAM, sets mode 1 and shows white letters on a blue background |
| Other | RAND_GEN, LEAVE_EFFECT (01D5h, for special sound effects), and the Pascal-callable variants (`…P`) |

The image is 6.8 KB of code and data, padded with `FFh` to exactly 8,192 bytes.

## Building

You only need Python 3. The assembler is included (`tools/zasm.py`).

```
python3 build.py              # -> build/colecojam.bin (8192 bytes)
python3 build.py --test       # build, then run the test suites
```

The tests also need `pip install z80 pillow`.

## The font

`src/font.inc` holds the 8×8 characters `LOAD_ASCII` loads: codes `1Dh`–`7Ch`
(©, ™, upper and lower case, digits and punctuation). The project ships an **original drawing** in the same blocky
style, so the repository contains nothing copied from the Coleco ROM.

To use the **exact glyphs of the original BIOS**, point the importer at a dump
of a BIOS you own:

```
python3 build.py --font-from my_coleco_bios.bin
```

`tools/import_font.py` runs that ROM in the test emulator as a black box,
calls its public `MODE_1` and `LOAD_ASCII` entry points, and records the
characters it draws into video RAM. No ROM code is read or copied. Don't
redistribute a build made that way unless you have the right to.

## Testing

- `tests/test_zasm.py` checks 541 instruction forms from the assembler against
  the independent decoder in the `z80` package.
- `tests/run_tests.py` boots the ROM in a small ColecoVision emulator
  (`tests/cvemu.py`: Z80, TMS9918A video, controllers, sound-chip log) and runs
  158 checks. They cover title timing and skipping, both header types, the
  no-cartridge screen, every VDP, controller, timer, sound and object routine,
  the transforms, the Pascal entry points, and that nothing is ever written
  into ROM.

Screenshots from the tests are written to `out/`.

To see what a real cartridge asks of the BIOS, run
`python3 tests/trace_cart.py game.col`. It plays the game in the test
emulator, presses keypad 1 on the option screen, and logs every OS call with
its registers. It also flags resets, runaway stacks and writes into ROM.

## Clean-room notes and compatibility

The code was written from *interface and behavior* descriptions: entry
addresses, register conventions, data-structure layouts, RAM variable
addresses, and what each routine does. Those facts came from the published
ColecoVision Coding Guide. No original ROM code was copied or translated.

Version 1.1 corrected several conventions that version 1.0 had guessed wrong:

- `PUTOBJ` takes the object in **IX** (not HL).
- Object type 3 is a 16×16 sprite. Complex objects are types 4 to 15.
- Semi-mobile and mobile objects save and restore the background through
  their `OLD_SCREEN` (X_PAT_POS, Y_PAT_POS, X_EXTENT, Y_EXTENT, names). It can
  sit in RAM or VRAM, and `80h` in X_PAT_POS means nothing is saved.
- `DEFER_WRITES` queues **PUTOBJ** calls in 3-byte entries (object, B), and
  `WRITER` draws them. `PUT_VRAM` is never deferred.
- The transforms use only 16 bytes of `WORK_BUFFER` and work one 8×8
  generator at a time.
- The timer mode bits are DONE 7, REPEAT 6, FREE 5, EOT 4, LONG 3.
- When two sound areas share a channel, the later area takes it. Song 62
  special effects call their routine each frame until it jumps to
  `LEAVE_EFFECT`.
- `GAME_OPT` clears VRAM, sets mode 1, and draws white on blue. `LOAD_ASCII`
  loads 60h characters from 1Dh and makes character 0 blank.
- `ASCII_TABLE` (006Ah) points at the letter A, as games copy A–Z from it.
- Routines that use IX or IY internally restore them before returning.

Version 1.3 matched the layouts real cartridges use, after tracing Carnival:

- A semi-mobile object's frame pointers are stored directly at GRAPHICS+5,
  one word per frame.
- A complex object keeps its component count in the high nibble of OBJ_TYPE.
  GRAPHICS+1 points to one frame byte per component, and GRAPHICS+3 points to
  one (dx, dy) pixel offset pair per component.
- An OLD_SCREEN address of 8000h or above means the background is not saved.
- `SOUND_INIT` marks all B consecutive song data areas idle, starting at
  song 1's area.
- Special effects: when the effect note (channel | 04h, routine address,
  data) is reached, the routine is called with A = song number and HL = its
  data. After that its entry at +7 is called every frame with IX = the
  area. It finishes by calling `LEAVE_EFFECT` with HL = the next note, then
  jumping to 02EEh. `PLAY_SONGS` doesn't play an effect area's bytes as a
  note.

Version 1.4 fixed what tracing Donkey Kong showed:

- `REFLECT_VERTICAL` mirrors left-right, across a vertical axis.
  `REFLECT_HORIZONTAL` flips top-bottom, across a horizontal axis. Earlier
  versions had them swapped, which garbled DK's right-facing ape.
- Sprite GRAPHICS is: type, FIRST_GEN_NAME, generator pointer (word),
  NUMGEN, then the frame table pointer. Semi-mobile keeps NUMGEN before
  the generator pointer.
- A complex object has one pair of pointers (frame list, offset list) per
  frame, starting at GRAPHICS+1. Mario is a complex object and was
  invisible while he changed frames.
- The test emulator now raises the frame interrupt the way the hardware
  does. It fires when interrupts are enabled while the frame flag is
  pending, and never between a DD/FD prefix and its opcode.

Version 1.5 fixed what tracing Zaxxon showed:

- Pascal entries (`…P`) read a list of words that follows the CALL, one per
  parameter. Each word is the address of the value. For a VAR parameter the
  word is the address itself. A 0 word means the next word is the address
  of a word holding it. The routine returns after the list. Each routine
  uses its descriptor from the guide (`WRITE_VRAMP`: VAR data, dest, count;
  `PUT_VRAMP`: table, start, slice, VAR data, count; and so on), and
  parameters are gathered in PARAM_AREA (73BAh).
- Zaxxon reads the VDP port numbers out of the BIOS at 1D43h (control,
  BFh) and 1D47h (data, BEh). Two small routines put those bytes there.

Version 1.6: in graphics mode II, `REFLECT_VERTICAL`, `REFLECT_HORIZONTAL`,
`ROTATE_90` and `ENLARGE` now work on the pattern table (and its colors)
in all three screen thirds, just as `ACTIVATE` does. Donkey Kong mirrors
its ape once at start-up, and on the rivet screen the ape sits across two
thirds.

Version 1.7: `REQUEST_SIGNAL` returns the signal number in B as well as A.
Mouse Trap's death sequence uses B, left over from the call, as its
flash-count loop counter. Before this fix the next life took about 13
seconds to start instead of about 1.

Version 1.8 (Smurf Rescue in Gargamel's Castle):
- `WRITE_REGISTER` returns with A = the register number.
- `INIT_TABLE` preserves DE.
- Smurf builds each new screen by pointing the name table at a buffer at
  1B00h, reading it back with `GET_VRAM`, and drawing it in strips. It
  uses A and DE from before those calls, so the old values made it read the
  wrong place and the scenery came out as solid pink.
- The Pascal-entry parameter lists for `INIT_TIMERP`, `REQUEST_SIGNALP`
  and `SOUND_INITP` now match what games pass.

Version 1.9: `ACTIVATE` resets the object's STATUS frame number to 0.
At the end of each level Donkey Kong activates a small object, fills in
only its X and Y, and draws it. The frame number was left over from the
previous level (3, for an object with two frames), so `PUTOBJ` read a
garbage frame and copied hundreds of bytes into the name table. That is
why the next level's background was scrambled when it was reached by
finishing a level, though not when it was the first screen drawn.

Version 1.10: `FILL_VRAM` preserves HL (and returns DE = 0).
Montezuma's Revenge draws its score one digit at a time: `FILL_VRAM` with
one byte at HL, then `INC HL`. With HL left at 0, every digit after the
first went to VRAM 0001h, which is part of the blank tile in one of the four
pattern tables the game cycles through. The score never appeared, and
after the key was picked up the background flickered with pink dots.

Version 1.11: the font is at the same address as in the original BIOS, with
the space character at 15A3h and codes 7Dh-7Fh following as blanks. Defender
copies 300h bytes of character patterns straight from 15A3h instead of
calling `LOAD_ASCII`. With the font elsewhere, its blue player-selection
screen was garbled.

Version 1.12: the BIOS keeps no scratch variables in 73BAh-73C2h. That
range is the original's Pascal parameter area, and some games put their
stack there: Donkey Kong Jr. sets SP to 73C2h. `POLLER`, `QUEUE_ADD`,
`REQUEST_SIGNAL` and the sprite code used to keep working values there.
`POLLER` runs every frame, so it overwrote return addresses on DK Jr.'s
stack. The game then crashed back into a BIOS wait loop and never reached
the player-select screen. Those values now live in registers or on the
stack.

Version 1.13 (Cabbage Patch Kids: Adventures in the Park): the game's
header skips the BIOS title, and it then builds its own copy of the
original title screen from pieces of the original BIOS:
- It calls 023Bh at start-up. This now silences the sound chip, the same as
  `TURN_OFF_SOUND`. The game clears RAM and sets up the VDP itself straight
  after, so only hardware set-up could matter there.
- It reads a list of 48 glyph numbers at 18A3h (ended by FFh) and copies
  glyph n from 14C3h + 8n into patterns 60h-8Fh. These now hold the
  COLECOJAM logo, cut to fit the original logo's 22 x 2 cell layout
  (`tools/gen_compat_logo.py`). The game supplies its own colours, one per
  column group, which gives a rainbow.
- It calls 080Bh to write blocks of names: HL = names, B = rows,
  C = columns, D = row, E = column. That routine now exists.
Before, those addresses held ordinary code and data, so the game read
garbage, crashed and restarted about three times a second: the flickering
blue screen. To make room, some routines moved into the unused space
between 01D8h and 02EDh.

Version 1.14 (BurgerTime): in the cartridge's name, bytes the font has no
character for show as blanks. Before, the title text stopped at them.
BurgerTime's name has a 00h after the copyright sign, so its title screen
showed only two copyright signs. The BIOS's own messages now end each line
with "/" instead of 00h, so they still stop where they should.

Version 1.15 (Carnival, skill 4): faster object drawing. Carnival waits for
each video frame itself, so whenever a frame's work took longer than a
frame, an animation step came a frame late and the screen hitched. The
heavy frames were where its periodic scroll copy met the redraw of a large
complex object (about a dozen parts). In the test emulator, over 4,900
frames of play with five input patterns, frames that ran late went from
908 to 94. The worst case went from about 140,000 to about 88,000 CPU
cycles (one frame is 59,659). Changes:
- `FRAME_XFER` (semi-mobile objects, OLD_SCREEN save and restore) works
  out each row's visible run once and streams it with one VDP address
  set-up, instead of setting the address for every cell.
- Sprite objects write their four attribute bytes straight to the sprite
  attribute table. Multiplexed sprites still go to the RAM copy.
- `NAME_ADDR` multiplies the row by 32 with a rotate.
- Complex objects keep a pointer to the parent's position, instead of
  working out stack offsets twice per part.
- `WRITE_VRAM` and `READ_VRAM` use an 8-bit inner loop: 37 cycles a byte,
  which is still within the VDP's access time during active display.
To make room, some small helpers moved into the unused space near 0200h,
and the Pascal descriptors moved after the font.

Version 1.16 (Jumpman Junior): fixed noise notes have an unused byte.
Following the coding guide's NOISE diagrams, a fixed noise note is header,
unused byte, attenuation | noise type, length (4 bytes). A volume-swept
noise note has no unused byte: header, attenuation | noise type, length,
sweep step, step length (5 bytes). The BIOS read both without the unused
byte. Jumpman Junior's footstep sound (`00 00 35 01`: one frame of white
noise at volume 3) became 53 frames of full-volume periodic noise,
restarted with every step. That was a high-pitched buzz, broken only when a
gunshot took over the noise channel. With the documented layout, every
song in every cartridge tested decodes cleanly, including two BurgerTime
songs that did not before.

Version 1.17 (BurgerTime speed): less BIOS work in the frame interrupt.
BurgerTime moves the chef when a 5-frame countdown (kept by its frame
interrupt) reaches zero. Its main loop checks the countdown once a pass,
so when a pass runs past a frame the step slips to the 6th frame: 20%
slower. The interrupt's BIOS calls take time away from the main loop.
- `WR_SPR_NM_TBL` walks the order list with one pointer and writes each
  sprite's four bytes unrolled, still 32 cycles apart, which is safe during
  active display. About 4,400 cycles a frame became about 3,100. It moved
  into free space after the screen text.
- `POLLER` works per controller without building a stack frame.
BurgerTime's interrupt went from about 14,500 to 12,400 cycles a frame.
In the test emulator, the main-loop passes that fit in one frame during a
ladder climb doubled. Most climbing passes are still longer than a frame
there, because of the game's own logic.

Version 1.18 (Zaxxon): `PLAY_SONGS` outputs the frequency and attenuation
of a data area running a special effect, the same as any other area. The
coding guide's OS7 listing checks only for the inactive code FFh there. A
special effect keeps its frequency and attenuation at +3/+4, and the BIOS
sends them out. Zaxxon's engine drone is such an effect, sharing tone
channel 3 with an enemy-fire sound (song 9). The BIOS skipped effect
areas, so the drone never played. When the fire sound was stopped,
nothing was sent to channel 3 any more, and the fire sound's last tone (at
volume 3) stayed on.

The following are still best-effort reconstructions to check against real
cartridges:

- The mobile object format, and the mobile B selector (1 and 3
  OR with the background, 2 and 4 replace it).
- The ENLARGE quadrant order (TL, BL, TR, BR).
- The ROTATE_90 direction (clockwise).
- How `LEAVE_EFFECT` finds the song number when several songs share one area
  (it picks the first song listed for that area).

## Layout

```
build.py               build script
src/bios.asm           main source (boot, title, VDP, controllers, timers, sound, Pascal entries, jump table)
src/graphics.inc       graphics objects and generator transforms
src/font.inc           8x8 character set (generated)
src/logo.inc           title logo bitmap (generated)
assets/colecojam-logo.png  logo artwork
tools/zasm.py          Z80 assembler
tools/gen_font.py      draws font.inc from ASCII art
tools/gen_logo.py      converts the logo PNG to a mode II bitmap (logo.inc)
tools/gen_compat_logo.py  logo data at 18A3h for games that rebuild the
                       original title screen (compat_logo.inc)
tools/import_font.py   captures the font from your own BIOS dump
tests/                 emulator, test cartridge, test suites
```

Version 1.19 (Beamrider): three sound fixes.

- Noise notes of types 1 and 3 use the tone layout (header, unused byte,
  attenuation | control, length, sweep data). Beamrider's "Sector 01 GO!"
  page plays such a note. The BIOS read it without the unused byte, which
  gave full volume and periodic noise instead of white noise at volume 8:
  the high-pitched buzz.
- Any note header with bit 2 set is a special effect. Beamrider's in-play
  background (the engine hum) starts with header C5h.
- A special effect can end by pointing the data area at ordinary notes and
  returning, instead of calling `LEAVE_EFFECT`. Beamrider's hum builds its
  notes in RAM that way. After each per-frame call, the BIOS now checks for
  this and carries on with those notes. The effect also stores the song
  number at +5 when it starts, so `LEAVE_EFFECT` knows which song a shared
  data area belongs to.

Version 1.20 (Frogger): `PLAY_SONGS` silences a channel whose song data
area is marked inactive (FFh in its first byte). Frogger has its own
music routine. It points the four channel pointers at its own areas,
calls `PLAY_SONGS`, then restores that RAM. Its noise area is always
marked FFh. The BIOS played that area's leftover bytes instead, which gave
full-volume periodic noise: a steady high-pitched buzz from the moment the
game screen appeared. The test emulator now also resumes after `HALT`
when the frame interrupt arrives, as a Z80 does. Frogger's main loop ends
with `HALT`.

Version 1.21 (Decathlon): the public `WRITE_VRAM`, `READ_VRAM`, `PUT_VRAM`
and `GET_VRAM` entries, and their Pascal-style versions, copy OS 7's
documented count bug. Counts under 256 and exact multiples of 256 are
exact; any other count moves 256 bytes fewer. Decathlon reads 2B8h bytes
of font from video RAM into RAM that also holds its game variables, and
relies on only 1B8h bytes arriving. With the exact count, its state
variables were filled with font bytes: the game jumped into empty memory,
so the title screen froze and its text was garbled. The BIOS's own
transfers still use exact counts. Frogger and BurgerTime also pass such
counts and now get the same shorter transfers as on the original; their
screens are unchanged.

Version 1.22 (Zaxxon Super Game): address 1105h holds a plain `ret`.
Zaxxon Super Game (Team Pixelboy, 2012) calls this address inside the
original BIOS once at start-up, and it's also on the list of unofficial
BIOS addresses that Interphase games use. In this BIOS it fell in the middle
of the mobile-object code, which then returned to address 0: the console
restarted, so the game kept cycling between the BIOS title screen and its
own title and never reached the skill screen. What the original routine
does isn't documented, but the game starts and plays normally when the call
just returns.

Version 1.23 (Super DK Deluxe): two more fixed addresses, and the
deferred-write queue now uses OS 7's RAM layout.

- 1D8Ah holds `jp (ix)`. The game makes its BIOS calls through this
  address, with IX set to a jump-table entry. In this BIOS it was in the
  middle of the "no cartridge" screen text, so the CPU ran through text as
  code. The text after it and part of the code for the VRAM count bug moved
  to make room.
- 06E3h jumps to the immediate PUTOBJ, which draws an object regardless
  of `DEFER_WRITES`. The game's own copy of WRITER calls this address for
  each queued object; it was in the middle of DECODER.
- The deferred-write queue matches OS 7. 73CBh and 73CDh say where the
  next entry is added, 73CCh and 73CFh say where WRITER reads, and 73D1h
  holds the buffer start. Entries are 3 bytes: object address, then the
  PUTOBJ parameter. The game reads the queue with its own code, so the old
  layout (same addresses, different roles) handed it garbage entries, and
  play restarted the console as soon as it began.

Donkey Kong, Carnival and BurgerTime take very slightly different timing
through the new queue code, so their attract sequences and random events
can play out differently from 1.22. What they draw is unchanged.

Version 1.24: the BIOS version ("v1.24") appears in the top-right corner
of the boot screen (the title screen, or the "no cartridge" screen) for its
first 2 seconds, then is blanked. If the title is skipped within those 2
seconds, it's blanked before the game starts. The text is `VER_TEXT` in
`src/bios.asm`; update it with each release. WAIT_FRAME, which only the boot
screens use, moved after the screen text to make room.

Version 1.25 (Carnival): PUTOBJ preserves BC, DE and HL, along with IX and
IY. Carnival keeps the column of a hit target in C across its PUTOBJ call.
If the hit is at the screen edge, it then clears the off-screen half of
that target, which is waiting to wrap around. This BIOS returned with C
changed, almost always to an "edge" value, so after nearly every hit the
game wiped halves of other targets in transit. Those targets came back
around with a half missing and flickered as the rows scrolled, a strip at
a time ("redrawn from right to left", 2–3 times a second), mostly owls and
ducks. The version-display code moved before 080Bh to make room. The title
now shows v1.25.
