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
  138 checks. They cover title timing and skipping, both header types, the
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
tools/import_font.py   captures the font from your own BIOS dump
tests/                 emulator, test cartridge, test suites
```
