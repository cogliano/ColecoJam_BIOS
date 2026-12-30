;============================================================================
;  ColecoJam BIOS - an open-source, clean-room replacement for the
;  ColecoVision (North America) system ROM.
;
;  8 KB, Z80.  Assembles with tools/zasm.py (see Makefile / build.py).
;
;  Written from published interface descriptions only (entry-point
;  addresses, register conventions, cartridge header layout and RAM
;  variable addresses).  No original ROM code was consulted.
;
;  MIT License - see LICENSE.
;============================================================================

;---------------------------------------------------------------- hardware
VDP_DATA        equ 0BEh
VDP_CTRL        equ 0BFh
PSG_PORT        equ 0FFh
SET_KEYPAD      equ 080h            ; write: controllers to keypad/right-button mode
SET_JOY         equ 0C0h            ; write: controllers to joystick/left-button mode
CTRL_P1         equ 0FCh            ; read : controller 1
CTRL_P2         equ 0FFh            ; read : controller 2

;---------------------------------------------------------- cartridge header
CART_TEST       equ 8000h           ; AAh,55h = show title  /  55h,AAh = skip title
LOCAL_SPR_TBL   equ 8002h
SPRITE_ORDER    equ 8004h
WORK_BUFFER     equ 8006h
CONTROLLER_MAP  equ 8008h
START_GAME      equ 800Ah
GAME_NAME       equ 8024h           ; "LINE2/LINE1/YEAR"

;------------------------------------------------------- documented OS RAM
SND_LIST        equ 7020h           ; PTR_TO_LST_OF_SND_ADDRS
S_ON0           equ 7022h           ; area driving the noise channel
S_ON1           equ 7024h           ; area driving tone 1
S_ON2           equ 7026h           ; area driving tone 2
S_ON3           equ 7028h           ; area driving tone 3
SAVE_CTRL       equ 702Ah           ; last noise control written
STACK_TOP       equ 73B9h
TIMER_LENGTH    equ 73C0h           ; (names only: the BIOS keeps nothing in
                                    ;  73BAh-73C2h, where games put stacks)
TEST_SIG_NUM    equ 73C2h
VDP_MODE_WORD   equ 73C3h           ; copies of VDP registers 0 and 1
VDP_STATUS_BYTE equ 73C5h
DEFER_WRITES    equ 73C6h
MUX_SPRITES     equ 73C7h
RAND_NUM        equ 73C8h
QUEUE_SIZE      equ 73CAh
QUEUE_HEAD      equ 73CBh
QUEUE_TAIL      equ 73CCh
HEAD_ADDRESS    equ 73CDh
TAIL_ADDRESS    equ 73CFh
QUEUE_BUFFER    equ 73D1h           ; deferred-write queue, as in OS 7:
                                    ;  entries added at QUEUE_HEAD/HEAD_ADDRESS,
                                    ;  drawn from QUEUE_TAIL/TAIL_ADDRESS
TIMER_TABLE_BASE equ 73D3h
NEXT_TIMER_DATA equ 73D5h
DBNCE_BUFF      equ 73D7h           ; 20 bytes
SPIN_SW0_CT     equ 73EBh
SPIN_SW1_CT     equ 73ECh
S0_C0           equ 73EEh           ; joystick segment, controller 1 (active high)
S0_C1           equ 73EFh           ; joystick segment, controller 2
S1_C0           equ 73F0h           ; keypad segment, controller 1
S1_C1           equ 73F1h           ; keypad segment, controller 2
VRAM_ADDR_TABLE equ 73F2h
SPRITENAMETBL   equ 73F2h
SPRITEGENTBL    equ 73F4h
PATTERNNAMETBL  equ 73F6h
PATTERNGENTBL   equ 73F8h
COLORTABLE      equ 73FAh
SAVED_COUNT     equ 73FEh

;------------------------------------------- ColecoJam private scratch RAM

; title-screen working storage (only used before the cartridge starts)
T_FRAMES        equ 7100h
T_PREV          equ 7102h
T_VER           equ 7103h           ; frames left showing the version
LINEBUF         equ 7110h           ; 40 bytes

; timer status bits
T_DONE          equ 80h
T_REPEAT        equ 40h
T_FREE          equ 20h
T_EOT           equ 10h             ; last entry of the table
T_LONG          equ 08h

FONT_FIRST      equ 1Dh
FONT_LAST       equ 7Ch             ; LOAD_ASCII loads 60h characters

;============================================================================
;  Reset and restart vectors
;============================================================================
        org 0000h
BOOT_UP:
        ld sp,STACK_TOP
        jp POWER_UP

        org 0008h
        jp 800Ch
        org 0010h
        jp 800Fh
        org 0018h
        jp 8012h
        org 0020h
        jp 8015h
        org 0028h
        jp 8018h
        org 0030h
        jp 801Bh
        org 0038h
        jp 801Eh                    ; maskable interrupt (spinners)

;----------------------------------------------------------------------------
; RAND_GEN - 16-bit xorshift (7,9,8).  Returns HL = new value, A = L.
;----------------------------------------------------------------------------
        org 003Bh
RAND_GEN_IMPL:
        ld hl,(RAND_NUM)
        ld a,h
        or l
        jr nz,RG1
        inc hl                      ; never let the generator stick at 0
RG1:    ld a,h
        rra
        ld a,l
        rra
        xor h
        ld h,a
        ld a,l
        rra
        ld a,h
        rra
        xor l
        ld l,a
        xor h
        ld h,a
        ld (RAND_NUM),hl
        ld a,l
        ret

;----------------------------------------------------------------------------
; VDP address helpers.  DE = VRAM address.  Destroy A.
;----------------------------------------------------------------------------
VDP_SETW:
        ld a,e
        out (VDP_CTRL),a
        ld a,d
        and 3Fh
        or 40h
        out (VDP_CTRL),a
        ret

        org 0066h
        jp 8021h                    ; NMI (VDP frame interrupt) -> cartridge

        org 0069h
AMERICA:        db 60               ; 60 = NTSC / North America
ASCII_TABLE:    dw FONT_A           ; upper-case letters A-Z, then the rest of the set
NUMBER_TABLE:   dw FONT_0           ; digit patterns

VDP_SETR:
        ld a,e
        out (VDP_CTRL),a
        ld a,d
        and 3Fh
        out (VDP_CTRL),a
        ret

;============================================================================
;  Power-up and title screen
;============================================================================
POWER_UP:
        ld hl,7000h                 ; clear all of work RAM
        ld de,7001h
        ld bc,03FFh
        ld (hl),0
        ldir
        ld sp,STACK_TOP
        call TURN_OFF_SOUND_IMPL
        ld hl,0A5C3h
        ld (RAND_NUM),hl
        ld a,0FFh
        ld (SAVE_CTRL),a
        call READ_REGISTER_IMPL     ; clear any pending VDP interrupt
        call MODE_1_IMPL            ; display off, standard tables

        ld hl,(CART_TEST)
        ld a,l
        cp 55h
        jr nz,PU_TITLE
        ld a,h
        cp 0AAh
        jr z,START_CART             ; 55h AAh: cartridge asks to skip the title
PU_TITLE:
        call TITLE_DRAW
        call SHOW_VER
        ld hl,(CART_TEST)
        ld a,l
        cp 0AAh
        jr nz,NO_CART
        ld a,h
        cp 55h
        jr nz,NO_CART

        call TITLE_CART_TEXT
        call DISPLAY_ON
        call TITLE_WAIT
        call TITLE_TO_MODE1
START_CART:
        call TURN_OFF_SOUND_IMPL
        ld sp,STACK_TOP
        ld hl,(START_GAME)
        jp (hl)

NO_CART:
        ld hl,NOCART_TEXT
        call PRINT_LINES
        call DISPLAY_ON
        ld b,6                      ; 6 x 10 seconds
NC1:    push bc
        call FRAMES_10S
NC2:    call WAIT_FRAME
        ld hl,(T_FRAMES)
        dec hl
        ld (T_FRAMES),hl
        ld a,h
        or l
        jr nz,NC2
        pop bc
        djnz NC1
        ld bc,0180h                 ; blank the screen
        call WRITE_REGISTER_IMPL
NC_HANG:
        jr NC_HANG

;----------------------------------------------------------------------------
; Fixed-address helper entry points (documented low-memory routines)
;----------------------------------------------------------------------------
        org 0190h
DECLSN: jp DECLSN_IMPL
        org 019Bh
DECMSN: jp DECMSN_IMPL
        org 01A6h
MSNTOLSN: jp MSNTOLSN_IMPL
        org 01B1h
ADD816: jp ADD816_IMPL
        org 01D5h
LEAVE_EFFECT: jp LEAVE_EFFECT_IMPL

; The space up to 02EEh holds ordinary routines, placed around one more
; address that cartridges call directly.
DECLSN_IMPL:                        ; decrement low nibble of (HL)
        ld a,(hl)
        and 0Fh
        jr z,DL_UNDER
        dec (hl)
        ld a,(hl)
        and 0Fh                     ; Z if it reached zero
        ret
DL_UNDER:
        ld a,(hl)
        or 0Fh
        ld (hl),a
        scf                         ; borrow
        ret

DECMSN_IMPL:                        ; decrement high nibble of (HL)
        ld a,(hl)
        and 0F0h
        jr z,DM_UNDER
        ld a,(hl)
        sub 10h
        ld (hl),a
        and 0F0h
        ret
DM_UNDER:
        ld a,(hl)
        or 0F0h
        ld (hl),a
        scf
        ret

MSNTOLSN_IMPL:                      ; copy high nibble of (HL) to low nibble
        ld a,(hl)
        and 0F0h
        ld b,a
        rrca
        rrca
        rrca
        rrca
        or b
        ld (hl),a
        ret

ADD816_IMPL:                        ; (HL) word += signed A
        ld e,a
        add a,a
        sbc a,a
        ld d,a
        ld a,(hl)
        add a,e
        ld (hl),a
        inc hl
        ld a,(hl)
        adc a,d
        ld (hl),a
        dec hl
        ret


;----------------------------------------------------------------------------
; 023Bh: called by Cabbage Patch Kids (Adventures in the Park) as the first
; thing at start-up, before it clears RAM and sets up the VDP itself, so all
; it can be relied on for is hardware set-up.  Here it silences the sound
; chip, the same as TURN_OFF_SOUND.
;----------------------------------------------------------------------------
; VRAM helpers for the object routines (graphics.inc)
OSB_GET:                            ; HL -> A
        ld a,h
        cp 70h
        jp c,VPEEK
        ld a,(hl)
        ret
OSB_PUT:                            ; HL, A
        push bc
        ld c,a
        ld a,h
        cp 70h
        jr c,OSP_V
        ld (hl),c
        pop bc
        ret
OSP_V:  call VPOKE
        pop bc
        ret

; object helpers (graphics.inc)
GET_STATUS:                         ; IX = obj -> A frame, DE x, BC y
        ld l,(ix+2)
        ld h,(ix+3)
        ld a,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        ret

        assert $ <= 023Bh
        org 023Bh
TURN_OFF_SOUND_IMPL:
        ld a,9Fh
        out (PSG_PORT),a
        ld a,0BFh
        out (PSG_PORT),a
        ld a,0DFh
        out (PSG_PORT),a
        ld a,0FFh
        out (PSG_PORT),a
        ret

;--------------------------------------------------------------- GAME_OPT
; Clears VRAM, sets mode 1 and shows the skill/players menu in white
; letters on a blue background.  The VDP is left in mode 1, display on.
GAME_OPT_IMPL:
        ld hl,0000h
        ld de,4000h
        xor a
        call FILL_VRAM_IMPL
        call MODE_1_IMPL
        ld bc,0704h                 ; dark blue backdrop
        call WRITE_REGISTER_IMPL
        ld hl,(COLORTABLE)
        ld de,20h
        ld a,0F4h                   ; white on dark blue
        call FILL_VRAM_IMPL
        call LOAD_ASCII_IMPL
        ld hl,(SPRITENAMETBL)       ; no sprites
        ld de,1
        ld a,0D0h
        call FILL_VRAM_IMPL
GO1:    ld hl,OPTION_TEXT
GO2:    ld a,(hl)
        cp 0FFh
        jr z,GO4
        inc hl
        push hl
        ld l,a                      ; row -> name table offset + column 5
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,5
        add hl,de
        ld de,(PATTERNNAMETBL)
        add hl,de
        ex de,hl
        call VDP_SETW
        pop hl
GO3:    ld a,(hl)
        inc hl
        or a
        jr z,GO2
        out (VDP_DATA),a
        jr GO3
GO4:    ld bc,01C0h                 ; display on
        jp WRITE_REGISTER_IMPL

CONTROLLER_SCAN_IMPL:
        out (SET_JOY),a
        call CTRL_DELAY
        in a,(CTRL_P1)
        cpl
        ld (S0_C0),a
        in a,(CTRL_P2)
        cpl
        ld (S0_C1),a
        out (SET_KEYPAD),a
        call CTRL_DELAY
        in a,(CTRL_P1)
        cpl
        ld (S1_C0),a
        in a,(CTRL_P2)
        cpl
        ld (S1_C1),a
        ret

READ_PORT_C:                        ; C = controller 0/1 -> A = inverted port
        ld a,c
        or a
        jr nz,RPC2
        in a,(CTRL_P1)
        cpl
        ret
RPC2:   in a,(CTRL_P2)
        cpl
        ret

COUNT_BC:   ; BC = count (not 0) -> B = count mod 256 (0 = 256), C = loops
        ld a,c
        ld c,b
        ld b,a
        or a
        ret z
        inc c
        ret
; CALC_OFFSET: D = Y_PAT_POS, E = X_PAT_POS -> DE = 32 * Y + X
CALC_OFFSET:
        push hl
        ld l,d
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld d,0
        add hl,de
        ex de,hl
        pop hl
        ret

        assert $ <= 02EEh
        org 02EEh
EFFECT_EXIT:                        ; effect routines jump here after
        ret                         ; LEAVE_EFFECT to hand back control

;----------------------------------------------------------------------------
DISPLAY_ON:                         ; 16K, display on, mode 1, NMI off
        ld bc,01C0h
        jp WRITE_REGISTER_IMPL

;----------------------------------------------------------------------------
; TITLE_DRAW - graphics mode II title: font in all three screen thirds,
; white text, and the dithered ColecoJam logo (tiles from code 80h, rows
; LOGO_TOP.., centred) with two colours per 8x1 pixel run.
;----------------------------------------------------------------------------
LOGO_TOP        equ 4
TITLE_DRAW:
        ld bc,0002h                 ; graphics mode II
        call WRITE_REGISTER_IMPL
        ld a,3
        ld hl,0000h
        call INIT_TABLE_IMPL
        ld a,4
        ld hl,2000h
        call INIT_TABLE_IMPL
        ld hl,0000h                 ; clear patterns and names
        ld de,1B00h
        xor a
        call FILL_VRAM_IMPL
        ld hl,1B00h                 ; no sprites
        ld de,1
        ld a,0D0h
        call FILL_VRAM_IMPL
        ld hl,2000h                 ; white text everywhere
        ld de,1800h
        ld a,0F0h
        call FILL_VRAM_IMPL
        ld de,FONT_FIRST*8          ; font into each third
        ld b,3
TD_FONT:
        push bc
        push de
        ld hl,FONT_BASE
        ld bc,(FONT_LAST-FONT_FIRST+1)*8
        call WRITE_VRAM_IMPL
        pop hl
        ld de,0800h
        add hl,de
        ex de,hl
        pop bc
        djnz TD_FONT
        ld hl,LOGO_PAT              ; logo tiles from code 80h, first third
        ld de,80h*8
        ld bc,LOGO_TILES*8
        call WRITE_VRAM_IMPL
        ld hl,LOGO_COL
        ld de,2000h+80h*8
        ld bc,LOGO_TILES*8
        call WRITE_VRAM_IMPL
        ld hl,LOGO_MAP              ; names: tile number + 80h
        ld de,1800h + LOGO_TOP*32 + (32-LOGO_COLS)/2
        ld b,LOGO_ROWS
TD_ROW: push bc
        call VDP_SETW
        ld b,LOGO_COLS
TD_CELL:
        ld a,(hl)
        add a,80h
        out (VDP_DATA),a
        inc hl
        djnz TD_CELL
        ex de,hl
        ld bc,32
        add hl,bc
        ex de,hl
        pop bc
        djnz TD_ROW
        ld bc,0701h                 ; black backdrop
        call WRITE_REGISTER_IMPL
        ld hl,SUBTITLE_TEXT
        jp PRINT_LINES

; TITLE_TO_MODE1 - before starting the game, leave the VDP the way the
; original title screen does: mode 1, standard tables, font loaded, white
; text, display on.
TITLE_TO_MODE1:
        call HIDE_VER               ; title skipped within 2 seconds
        call MODE_1_IMPL
        ld hl,2000h
        ld de,20h
        ld a,0F0h
        call FILL_VRAM_IMPL
        jp DISPLAY_ON

;----------------------------------------------------------------------------
; TITLE_CART_TEXT - show "LINE2/LINE1/YEAR" from the cartridge header
;----------------------------------------------------------------------------
TITLE_CART_TEXT:
        ld hl,GAME_NAME
        ld c,32
        call COPY_FIELD             ; first field = LINE2 (lower line)
        push hl
        ld e,15
        call PRINT_CENTERED
        pop hl
        ld c,32
        call COPY_FIELD             ; second field = LINE1 (upper line)
        push hl
        ld e,13
        call PRINT_CENTERED
        pop hl
        ld c,4                      ; year: up to four characters
        ld de,LINEBUF+1
        call COPY_FIELD_DE
        inc b
        ld a,FONT_FIRST             ; copyright sign
        ld (LINEBUF),a
        ld e,21
        jp PRINT_CENTERED

;----------------------------------------------------------------------------
; COPY_FIELD - copy text from HL into LINEBUF, stopping at '/' or after C
; characters.  Bytes the font has no character for show as blanks
; (BurgerTime's name has a 00h after the copyright sign).
; Returns B = length, HL = just past the '/' (if one was found).
;----------------------------------------------------------------------------
COPY_FIELD:
        ld de,LINEBUF
COPY_FIELD_DE:
        ld b,0
CF1:    ld a,(hl)
        cp '/'
        jr z,CF_SLASH
        cp FONT_FIRST
        jr c,CF_BLANK
        cp FONT_LAST+1
        jr c,CF_PUT
CF_BLANK:
        ld a,' '
CF_PUT: ld (de),a
        inc de
        inc hl
        inc b
        dec c
        jr nz,CF1
        ret
CF_SLASH:
        inc hl
        ret

;----------------------------------------------------------------------------
; PRINT_CENTERED - write B characters from LINEBUF centred on row E
;----------------------------------------------------------------------------
PRINT_CENTERED:
        ld a,b
        or a
        ret z
        ld l,e
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,32
        sub b
        srl a
        add a,l
        ld l,a
        ld de,(PATTERNNAMETBL)
        add hl,de
        ex de,hl
        ld hl,LINEBUF
        ld c,b
        ld b,0
        jp WRITE_VRAM_IMPL

;----------------------------------------------------------------------------
; PRINT_LINES - HL = list of (row, "text/") ... terminated by row 0FFh
;----------------------------------------------------------------------------
PRINT_LINES:
        ld a,(hl)
        cp 0FFh
        ret z
        inc hl
        push af
        ld c,32
        call COPY_FIELD             ; each line ends with '/'
        pop af
        push hl
        ld e,a
        call PRINT_CENTERED
        pop hl
        jr PRINT_LINES

;----------------------------------------------------------------------------
; TITLE_WAIT - wait the standard title time (10 seconds) unless any button
; on either controller is newly pressed; then wait for it to be released.
;----------------------------------------------------------------------------
TITLE_WAIT:
        call FRAMES_10S
        call READ_BUTTONS
        ld (T_PREV),a
TW1:    call WAIT_FRAME
        call READ_BUTTONS
        ld b,a
        ld a,(T_PREV)
        cpl
        and b                       ; buttons that went down since last frame
        ld a,b
        ld (T_PREV),a
        jr nz,TW_SKIP
        ld hl,(T_FRAMES)
        dec hl
        ld (T_FRAMES),hl
        ld a,h
        or l
        jr nz,TW1
        ret
TW_SKIP:
        call WAIT_FRAME             ; let go of the button before starting
        call READ_BUTTONS
        or a
        jr nz,TW_SKIP
        ret

FRAMES_10S:                         ; T_FRAMES = frames in 10 seconds
        ld a,(AMERICA)
        ld l,a
        ld h,0
        add hl,hl
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de
        ld (T_FRAMES),hl
        ret


;----------------------------------------------------------------------------
; READ_BUTTONS - A = non-zero if any fire/arm button or keypad key is down
; on either controller.
;----------------------------------------------------------------------------
READ_BUTTONS:
        out (SET_JOY),a
        call CTRL_DELAY
        in a,(CTRL_P1)
        cpl
        and 40h
        ld c,a
        in a,(CTRL_P2)
        cpl
        and 40h
        or c
        ld c,a
        out (SET_KEYPAD),a
        call CTRL_DELAY
        in a,(CTRL_P1)
        cpl
        and 4Fh
        or c
        ld c,a
        in a,(CTRL_P2)
        cpl
        and 4Fh
        or c
        ret

CTRL_DELAY:
        push bc
        ld b,8
CD1:    djnz CD1
        pop bc
        ret

;============================================================================
;  VDP routines
;============================================================================

; WRITE_VRAM: HL = source, DE = VRAM address, BC = count
WRITE_VRAM_IMPL:
        ld a,b
        or c
        ret z
        call VDP_SETW
        call COUNT_BC               ; B = inner count, C = outer count
WV1:    ld a,(hl)                   ; 37 cycles a byte: still slow enough
        out (VDP_DATA),a            ; for the VDP during active display
        inc hl
        djnz WV1
        dec c
        jr nz,WV1
        ret

; READ_VRAM: HL = destination, DE = VRAM address, BC = count
READ_VRAM_IMPL:
        ld a,b
        or c
        ret z
        call VDP_SETR
        call COUNT_BC
RV1:    in a,(VDP_DATA)
        ld (hl),a
        inc hl
        djnz RV1
        dec c
        jr nz,RV1
        ret

; FILL_VRAM: HL = VRAM address, DE = count, A = value
FILL_VRAM_IMPL:
        ld c,a
        push hl                     ; HL (address) survives the call:
        ex de,hl                    ; Montezuma's Revenge writes its score
        call VDP_SETW               ; digits with FILL_VRAM, then INC HL
FV1:    ld a,h
        or l
        jr z,FV2
        ld a,c
        out (VDP_DATA),a
        dec hl
        jr FV1
FV2:    ld d,h                      ; DE = 0 on return
        ld e,l
        pop hl
        ret

; WRITE_REGISTER: B = register, C = value
WRITE_REGISTER_IMPL:
        ld a,b
        or a
        jr nz,WR1
        ld a,c
        ld (VDP_MODE_WORD),a
        jr WR2
WR1:    dec a
        jr nz,WR2
        ld a,c
        ld (VDP_MODE_WORD+1),a
WR2:    ld a,c
        out (VDP_CTRL),a
        ld a,b
        and 07h
        or 80h
        out (VDP_CTRL),a
        ld a,b                  ; games rely on A = register number on return
        ret

; READ_REGISTER: A = VDP status (also saved in VDP_STATUS_BYTE)
READ_REGISTER_IMPL:
        in a,(VDP_CTRL)
        ld (VDP_STATUS_BYTE),a
        ret

IS_MODE2:                           ; NZ if graphics mode II is selected
        ld a,(VDP_MODE_WORD)
        and 02h
        ret

; INIT_TABLE: A = table code (0 sprite attr, 1 sprite gen, 2 name,
;             3 pattern gen, 4 colour), HL = VRAM address
INIT_TABLE_IMPL:
        push de                     ; games rely on DE surviving the call
        call IT_BODY
        pop de
        ret
IT_BODY:
        push hl
        ld c,a
        ld e,a
        ld d,0
        ld hl,VRAM_ADDR_TABLE
        add hl,de
        add hl,de
        pop de
        ld (hl),e
        inc hl
        ld (hl),d
        ld a,c
        or a
        jr nz,IT1
        ld a,e                      ; sprite attributes: reg 5 = addr / 80h
        rla
        ld a,d
        rla
        ld c,a
        ld b,5
        jp WRITE_REGISTER_IMPL
IT1:    dec a
        jr nz,IT2
        ld a,d                      ; sprite generators: reg 6 = addr / 800h
        rrca
        rrca
        rrca
        and 1Fh
        ld c,a
        ld b,6
        jp WRITE_REGISTER_IMPL
IT2:    dec a
        jr nz,IT3
        ld a,d                      ; names: reg 2 = addr / 400h
        rrca
        rrca
        and 3Fh
        ld c,a
        ld b,2
        jp WRITE_REGISTER_IMPL
IT3:    dec a
        jr nz,IT4
        ld a,d                      ; pattern generators: reg 4
        rrca
        rrca
        rrca
        and 1Fh
        ld c,a
        call IS_MODE2
        jr z,IT3A
        ld a,c
        and 04h
        or 03h
        ld c,a
IT3A:   ld b,4
        jp WRITE_REGISTER_IMPL
IT4:    call IS_MODE2               ; colours: reg 3
        jr z,IT4A
        ld c,7Fh
        bit 5,d
        jr z,IT4B
        ld c,0FFh
        jr IT4B
IT4A:   ld a,e
        rlca
        rlca
        and 03h
        ld c,a
        ld a,d
        add a,a
        add a,a
        or c
        ld c,a
IT4B:   ld b,3
        jp WRITE_REGISTER_IMPL

; ITEM_SHIFT: A = table code -> B = log2(item size).  Destroys A.
ITEM_SHIFT:
        or a
        ld b,2                      ; sprite attribute entry: 4 bytes
        ret z
        cp 2
        ld b,0                      ; name table: 1 byte
        ret z
        cp 4
        ld b,3                      ; generators: 8 bytes
        ret nz
        call IS_MODE2               ; colour table: 8 bytes (mode II) or 1
        ret nz
        ld b,0
        ret

; CALC_VRAM: A = table, DE = first item, IY = item count
;            -> DE = VRAM address, BC = byte count.  HL preserved.
CALC_VRAM:
        push hl
        ld c,a
        call ITEM_SHIFT
        ex de,hl
        push iy
        pop de
        ld a,b
        or a
        jr z,CV2
CV1:    add hl,hl
        ex de,hl
        add hl,hl
        ex de,hl
        djnz CV1
CV2:    push de
        ld a,c
        add a,a
        ld e,a
        ld d,0
        push hl
        ld hl,VRAM_ADDR_TABLE
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        pop hl
        add hl,de
        ex de,hl
        pop bc
        pop hl
        ret

; LOCAL_SPR_ADDR: DE = first entry, IY = count
;                 -> DE = address in LOCAL_SPR_TBL, BC = bytes.  HL kept.
LOCAL_SPR_ADDR:
        push hl
        ex de,hl
        add hl,hl
        add hl,hl
        ld de,(LOCAL_SPR_TBL)
        add hl,de
        push hl
        push iy
        pop hl
        add hl,hl
        add hl,hl
        ld b,h
        ld c,l
        pop de
        pop hl
        ret

; PUT_VRAM: A = table, DE = first item, HL = data, IY = item count
PUT_VRAM_IMPL:
        ld (SAVED_COUNT),iy
PUT_VRAM_NOW:
        or a
        jr nz,PV1
        ld a,(MUX_SPRITES)
        or a
        ld a,0
        jr z,PV1
        call LOCAL_SPR_ADDR         ; multiplexed sprites: update RAM copy
        ld a,b
        or c
        ret z
        ldir
        ret
PV1:    call CALC_VRAM
        jp WRITE_VRAM_IMPL

; GET_VRAM: A = table, DE = first item, HL = buffer, IY = item count
GET_VRAM_IMPL:
        ld (SAVED_COUNT),iy
        or a
        jr nz,GV1
        ld a,(MUX_SPRITES)
        or a
        ld a,0
        jr z,GV1
        call LOCAL_SPR_ADDR
        ex de,hl
        ld a,b
        or c
        ret z
        ldir
        ret
GV1:    call CALC_VRAM
        jp READ_VRAM_IMPL

;---------------------------------------------------------- deferred writes
; When DEFER_WRITES is set, PUTOBJ queues the object instead of drawing it.
; Queue entries are 3 bytes: object address, PUTOBJ parameter B.

; INIT_WRITER: A = queue size in entries, HL = queue address
INIT_WRITER_IMPL:                   ; A = queue size, HL = buffer
        ld (QUEUE_SIZE),a
        ld (QUEUE_BUFFER),hl
        ld (HEAD_ADDRESS),hl
        ld (TAIL_ADDRESS),hl
        xor a
        ld (QUEUE_HEAD),a
        ld (QUEUE_TAIL),a
        ret

; The queue layout matches OS 7's because some cartridges walk it with
; their own copy of WRITER (Super DK Deluxe).  Entries are 3 bytes: the
; object address and the PUTOBJ parameter B.
Q_ADVANCE:                          ; A = index, HL = its entry address ->
        inc a                       ; the next index and entry address,
        ld de,3                     ; wrapping to the buffer start
        add hl,de
        push hl
        ld hl,QUEUE_SIZE
        cp (hl)
        pop hl
        ret nz
        xor a
        ld hl,(QUEUE_BUFFER)
        ret

QUEUE_ADD:                          ; IX = object, B = parameter
        ld a,(QUEUE_HEAD)
        ld hl,(HEAD_ADDRESS)
        push hl
        call Q_ADVANCE
        ld c,a
        ld a,(QUEUE_TAIL)
        cp c
        jr z,QA_FULL
        ex (sp),hl                  ; HL = slot to fill, stack = next slot
        push ix
        pop de
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (hl),b
        pop hl
        ld (HEAD_ADDRESS),hl
        ld a,c
        ld (QUEUE_HEAD),a           ; publish the entry last
        ret
QA_FULL:
        pop hl                      ; queue full: draw straight away
        jp PUTOBJ_NOW

WRITER_IMPL:
WT1:    ld a,(QUEUE_TAIL)
        ld hl,QUEUE_HEAD
        cp (hl)
        ret z
        ld hl,(TAIL_ADDRESS)
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld b,(hl)
        push de
        pop ix
        call PUTOBJ_NOW
        ld a,(QUEUE_TAIL)
        ld hl,(TAIL_ADDRESS)
        call Q_ADVANCE
        ld (TAIL_ADDRESS),hl
        ld (QUEUE_TAIL),a
        jr WT1

;------------------------------------------------------------ sprite order
; INIT_SPR_ORDER: A = number of sprites
INIT_SPR_ORDER_IMPL:
        or a
        ret z
        ld b,a
        ld hl,(SPRITE_ORDER)
        xor a
ISO1:   ld (hl),a
        inc hl
        inc a
        djnz ISO1
        ret

;--------------------------------------------------------------- MODE_1
MODE_1_IMPL:
        ld bc,0000h
        call WRITE_REGISTER_IMPL
        ld bc,0180h                 ; 16K, display blank, no NMI
        call WRITE_REGISTER_IMPL
        ld hl,MODE1_TABLES
        ld b,5
M1A:    push bc
        ld a,5
        sub b
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ex de,hl
        call INIT_TABLE_IMPL
        pop hl
        pop bc
        djnz M1A
        ld bc,0700h
        jp WRITE_REGISTER_IMPL

MODE1_TABLES:
        dw 1B00h, 3800h, 1800h, 0000h, 2000h

;------------------------------------------------------------- LOAD_ASCII
LOAD_ASCII_IMPL:
        ld hl,(PATTERNGENTBL)       ; character 0 is a blank
        ld de,8
        xor a
        call FILL_VRAM_IMPL
        ld hl,(PATTERNGENTBL)
        ld de,FONT_FIRST*8
        add hl,de
        ex de,hl
        ld hl,FONT_BASE
        ld bc,(FONT_LAST-FONT_FIRST+1)*8
        jp WRITE_VRAM_IMPL

;============================================================================
;  Controllers
;============================================================================
; DECODER: H = controller (0/1), L = segment (0 joystick, 1 keypad)
;   segment 0 -> H = fire (40h if pressed), L = joystick bits
;                (1 N, 2 E, 4 S, 8 W), E = spinner count (then cleared)
;   segment 1 -> H = arm button (40h), L = key (0-9, 10 '*', 11 '#', 0Fh none)
DECODER_IMPL:
        ld c,h
        ld a,l
        or a
        jr nz,DC_KEY
        out (SET_JOY),a
        call CTRL_DELAY
        call READ_PORT_C
        ld b,a
        and 40h
        ld h,a
        ld a,b
        and 0Fh
        ld l,a
        push hl
        ld hl,SPIN_SW0_CT
        ld b,0
        add hl,bc
        jr DC_SPIN

; 06E3h: draw an object now (IX = object, B = parameter), whatever
; DEFER_WRITES says.  Super DK Deluxe calls this address inside the original
; BIOS from its own copy of WRITER.
        assert $ <= 06E3h, "code before the 06E3h entry runs past it"
        org 06E3h
        jp PUTOBJ_NOW

DC_SPIN:
        ld e,(hl)
        ld (hl),b
        pop hl
        ret
DC_KEY: out (SET_KEYPAD),a
        call CTRL_DELAY
        call READ_PORT_C
        ld b,a
        and 40h
        ld h,a
        ld a,b
        call KEY_DECODE
        ld l,a
        ret

KEY_DECODE:                         ; A = inverted port -> A = key code
        cpl
        and 0Fh
        push hl
        ld hl,KEY_TABLE
        add a,l
        ld l,a
        ld a,0
        adc a,h
        ld h,a
        ld a,(hl)
        pop hl
        ret

KEY_TABLE:      ; indexed by the raw (active-low) keypad nibble
        db 0Fh,08h,04h,05h,0Fh,07h,0Bh,02h
        db 0Fh,0Ah,00h,09h,03h,01h,06h,0Fh

; UPDATE_SPINNER - call from the cartridge's maskable-interrupt handler
UPDATE_SPINNER_IMPL:
        in a,(CTRL_P1)
        ld hl,SPIN_SW0_CT
        call SPIN_ONE
        in a,(CTRL_P2)
        ld hl,SPIN_SW1_CT
SPIN_ONE:
        bit 4,a
        ret nz
        bit 5,a
        jr z,SPO1
        inc (hl)
        ret
SPO1:   dec (hl)
        ret

; DEBOUNCE: A = new value, HL -> (previous, stable), DE -> output
DEBOUNCE:
        cp (hl)
        ld (hl),a
        ret nz
        inc hl
        ld (hl),a
        dec hl
        ld (de),a
        ret

; POLLER - read both controllers into the CONTROLLER_MAP area
; (map: enable byte for each controller, then 5 bytes for controller 0 and
; 5 for controller 1: fire, joystick, spinner, arm, keypad)
POLLER_IMPL:
        push iy
        call CONTROLLER_SCAN_IMPL
        ld hl,(CONTROLLER_MAP)
        ld b,(hl)                   ; controller 0
        bit 7,b
        jr z,PO1
        push hl
        inc hl
        inc hl
        ex de,hl                    ; DE = its 5 bytes
        ld hl,DBNCE_BUFF
        ld iy,S0_C0
        call PO_CTRL
        pop hl
PO1:    inc hl
        ld b,(hl)                   ; controller 1
        bit 7,b
        jr z,PO2
        ld de,6
        add hl,de
        ex de,hl
        ld hl,DBNCE_BUFF+10
        ld iy,S0_C1
        call PO_CTRL
PO2:    pop iy
        ret

; PO_CTRL: B = enable bits, IY -> segment 0 byte (segment 1 is at +2),
;          DE -> the controller's 5 map bytes, HL -> its debounce pairs
PO_CTRL:
        bit 0,b                     ; fire
        jr z,PC_1
        ld a,(iy+0)
        and 40h
        call DEBOUNCE
PC_1:   inc hl
        inc hl
        inc de
        bit 1,b                     ; joystick
        jr z,PC_2
        ld a,(iy+0)
        and 0Fh
        call DEBOUNCE
PC_2:   inc hl
        inc hl
        inc de
        bit 2,b                     ; spinner: add the count, clear it
        jr z,PC_3
        push hl
        push iy
        pop hl
        push bc
        ld bc,SPIN_SW0_CT-S0_C0
        add hl,bc
        pop bc
        ld a,(de)
        add a,(hl)
        ld (de),a
        ld (hl),0
        pop hl
PC_3:   inc hl
        inc hl
        inc de
        bit 3,b                     ; arm button
        jr z,PC_4
        ld a,(iy+2)
        and 40h
        call DEBOUNCE
PC_4:   inc hl
        inc hl
        inc de
        bit 4,b                     ; keypad
        ret z
        ld a,(iy+2)
        call KEY_DECODE
        jp DEBOUNCE

;============================================================================
;  Timers
;  Entry = mode byte + 2 data bytes.  Mode bits: 7 DONE, 6 REPEAT, 5 FREE,
;  4 EOT (last entry), 3 LONG.
;    one-shot short : count                one-shot long : count LSB, MSB
;    repeating short: count, original      repeating long: pointer to a
;    4-byte data block (count LSB/MSB, original LSB/MSB)
;============================================================================

; BIOS version, shown in the top-right corner of the title screen for the
; first 2 seconds
VER_TEXT:
        db "v1.25"
VER_LEN         equ $-VER_TEXT
VER_ADDR        equ 1800h+32-VER_LEN    ; name table, row 0, right-aligned
SHOW_VER:
        ld a,(AMERICA)              ; 2 seconds of frames
        add a,a
        ld (T_VER),a
        ld hl,VER_TEXT
        ld de,VER_ADDR
        ld bc,VER_LEN
        jp WRITE_VRAM_IMPL
HIDE_VER:
        ld hl,VER_ADDR
        ld de,VER_LEN
        ld a,' '
        jp FILL_VRAM_IMPL

;----------------------------------------------------------------------------
; 080Bh: write a block of names to the screen.  Called directly by
; cartridges that draw their own copy of the original title screen
; (Cabbage Patch Kids: Adventures in the Park).
;   HL = names, row by row   B = rows   C = columns   D = row   E = column
;----------------------------------------------------------------------------
        assert $ <= 080Bh, "code before PUT_BLOCK runs past 080Bh"
        org 080Bh
PUT_BLOCK:
PB1:    push bc
        push hl
        call NAME_ADDR              ; HL = VRAM address of (D, E)
        push de
        ex de,hl
        call VDP_SETW
        pop de
        pop hl
        ld b,c
PB2:    ld a,(hl)
        out (VDP_DATA),a
        inc hl
        djnz PB2
        pop bc
        inc d
        djnz PB1
        ret

; INIT_TIMER: HL = timer table, DE = timer data block
INIT_TIMER_IMPL:
        ld (TIMER_TABLE_BASE),hl
        ld (NEXT_TIMER_DATA),de
        ld (hl),T_FREE|T_EOT
        ret

TIMER_ENTRY:                        ; A = signal -> HL = entry
        ld l,a
        ld h,0
        ld e,l
        ld d,h
        add hl,hl
        add hl,de
        ld de,(TIMER_TABLE_BASE)
        add hl,de
        ret

; REQUEST_SIGNAL: HL = length in frames, A = 0 one-shot / other repeating
;                 -> A = B = signal number
REQUEST_SIGNAL_IMPL:
        ex de,hl                    ; DE = length, B = repeat flag; no RAM
        ld b,a                      ; scratch (games put their stack there)
        ld hl,(TIMER_TABLE_BASE)
        ld c,0
RS1:    ld a,(hl)
        bit 5,a                     ; free?
        jr nz,RS_REUSE
        bit 4,a                     ; end of table?
        jr nz,RS_APPEND
        inc hl
        inc hl
        inc hl
        inc c
        jr RS1
RS_REUSE:
        and T_EOT                   ; keep the end-of-table mark
        push af
        push hl
        call RS_FILL
        pop hl
        pop af
        or b
        ld (hl),a
        ld a,c
        ld b,c                      ; signal number in A and B (games rely
        ret                         ; on B, e.g. Mouse Trap's death flash)
RS_APPEND:
        push hl                     ; current last entry
        inc hl
        inc hl
        inc hl
        inc c
        push hl
        call RS_FILL
        pop hl
        ld a,b
        or T_EOT
        ld (hl),a                   ; new last entry becomes valid ...
        pop hl
        res 4,(hl)                  ; ... before the old one stops being last
        ld a,c
        ld b,c
        ret

RS_FILL:                            ; HL = entry -> data written, B = mode
        inc hl
        ld a,b
        or a
        jr nz,RF_REP
        ld (hl),e                   ; one-shot
        inc hl
        ld (hl),d
        ld b,0
        ld a,d
        or a
        ret z
        ld b,T_LONG
        ret
RF_REP: ld a,d
        or a
        jr nz,RF_LONG
        ld (hl),e                   ; short repeating: count, original
        inc hl
        ld (hl),e
        ld b,T_REPEAT
        ret
RF_LONG:
        push hl
        ld hl,(NEXT_TIMER_DATA)
        push hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (NEXT_TIMER_DATA),hl
        pop de
        pop hl
        ld (hl),e
        inc hl
        ld (hl),d
        ld b,T_REPEAT|T_LONG
        ret

; TEST_SIGNAL: A = signal -> A = 1 (NZ) if it has fired, else 0 (Z).
; A fired one-shot signal is released when tested.
TEST_SIGNAL_IMPL:
        call TIMER_ENTRY
        bit 7,(hl)
        jr z,TS_NO
        res 7,(hl)
        bit 6,(hl)
        jr nz,TS_YES
        set 5,(hl)
TS_YES: ld a,1
        or a
        ret
TS_NO:  xor a
        ret

; FREE_SIGNAL: A = signal
FREE_SIGNAL_IMPL:
        call TIMER_ENTRY
        ld a,(hl)
        or T_FREE
        ld (hl),a
        and T_REPEAT|T_LONG
        cp T_REPEAT|T_LONG
        ret nz
        inc hl                      ; give back the data block if it was
        ld e,(hl)                   ; the most recently allocated one
        inc hl
        ld d,(hl)
        ld hl,4
        add hl,de
        push de
        ld de,(NEXT_TIMER_DATA)
        or a
        sbc hl,de
        pop de
        ret nz
        ld (NEXT_TIMER_DATA),de
        ret

; TIME_MGR: call once per frame (from the NMI handler)
TIME_MGR_IMPL:
        ld hl,(TIMER_TABLE_BASE)
        ld a,h
        or l
        ret z
TM1:    ld b,(hl)
        bit 5,b                     ; free
        jr nz,TM_NEXT
        bit 6,b
        jr nz,TM_REP
        bit 7,b                     ; one-shot already fired
        jr nz,TM_NEXT
        push hl
        inc hl
        bit 3,b
        jr nz,TM_OL
        ld a,(hl)                   ; short one-shot
        or a
        jr z,TM_FIRE
        dec (hl)
        jr nz,TM_POP
        jr TM_FIRE
TM_OL:  ld e,(hl)                   ; long one-shot
        inc hl
        ld d,(hl)
        ld a,d
        or e
        jr z,TM_FIRE
        dec de
        ld (hl),d
        dec hl
        ld (hl),e
        ld a,d
        or e
        jr nz,TM_POP
TM_FIRE:
        pop hl
        set 7,(hl)
        jr TM_NEXT
TM_POP: pop hl
TM_NEXT:
        bit 4,b
        ret nz
        inc hl
        inc hl
        inc hl
        jr TM1
TM_REP: push hl
        inc hl
        bit 3,b
        jr nz,TM_LONG
        dec (hl)
        jr nz,TM_POP
        inc hl
        ld a,(hl)
        dec hl
        ld (hl),a
        jr TM_FIRE
TM_LONG:
        ld e,(hl)
        inc hl
        ld d,(hl)
        ex de,hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        dec de
        ld a,d
        or e
        jr nz,TML2
        inc hl                      ; reload from the second word
        ld e,(hl)
        inc hl
        ld d,(hl)
        dec hl
        dec hl
        ld (hl),d
        dec hl
        ld (hl),e
        jr TM_FIRE
TML2:   ld (hl),d
        dec hl
        ld (hl),e
        jr TM_POP

;============================================================================
;  Math helpers
;============================================================================
;============================================================================
;  Sound
;  Song data area (10 bytes):
;   +0 channel<<6 | song number (0FFh = idle; a 0 after the last area ends
;      the list)   +1,2 next note   +3 frequency low   +4 attenuation<<4 |
;      frequency high (tone) or noise control (noise)   +5 length / steps
;   +6 frequency sweep timer   +7 frequency step   +8 attenuation step|count
;   +9 attenuation sweep timer
;============================================================================
; SOUND_INIT: B = number of song data areas, HL = LST_OF_SND_ADDRS.
; The areas are consecutive 10-byte blocks starting at song 1's area; all
; B of them are marked idle and a 0 is stored after the last one.
SOUND_INIT_IMPL:
        ld (SND_LIST),hl
        ld a,b
        or a
        jr z,SI2
        inc hl
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                      ; HL = first area
        ld de,10
SI1:    ld (hl),0FFh
        add hl,de
        djnz SI1
        ld (hl),0
SI2:    ld hl,0
        ld (S_ON0),hl
        ld (S_ON1),hl
        ld (S_ON2),hl
        ld (S_ON3),hl
        ld a,0FFh
        ld (SAVE_CTRL),a
        jp TURN_OFF_SOUND_IMPL

SONG_ENTRY:                         ; B = song -> HL = its list entry
        push de
        ld l,b
        ld h,0
        dec hl
        add hl,hl
        add hl,hl
        ld de,(SND_LIST)
        add hl,de
        pop de
        ret

; PLAY_IT: B = song number
PLAY_IT_IMPL:
        call SONG_ENTRY
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        push hl
        pop ix
        ld (ix+1),e
        ld (ix+2),d
        ld c,b
        call LOAD_NOTE
        jp UPDATE_S_ON

; LOAD_NOTE: IX = area, C = song number, (IX+1) = note pointer
LOAD_NOTE:
        ld l,(ix+1)
        ld h,(ix+2)
        ld b,2
LN0:    ld a,(hl)
        bit 5,a
        jr nz,LN_REST
        bit 4,a
        jr z,LN_NOTE
        bit 3,a                     ; end (10h) or repeat (18h)
        jr z,LN_END
        dec b
        jr z,LN_END
        push bc
        ld b,c
        call SONG_ENTRY
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        pop bc
        jr LN0
LN_END: ld (ix+0),0FFh
        ret
LN_REST:
        ld d,a
        and 0C0h
        or c
        ld (ix+0),a
        ld a,d
        and 1Fh
        ld (ix+5),a
        ld (ix+4),0F0h
        ld (ix+6),0
        ld (ix+9),0
        inc hl
        jr LN_STORE
LN_NOTE:
        ld d,a
        bit 2,d                     ; any header with bit 2: special effect
        jr nz,LN_EFFECT             ; (Beamrider uses C5h)
        ld a,d
        and 0C0h
        or c
        ld (ix+0),a
        inc hl
        ld (ix+6),0
        ld a,d
        and 0C0h
        jr nz,LN_TONE
        bit 0,d                     ; noise.  Fixed (0): header, unused,
        jr nz,LN_NZF                ; atn|control, length.  Volume swept (2):
        bit 1,d                     ; header, atn|control, length, sweep.
        jr nz,LN_NZ                 ; Types 1 and 3 are laid out like a tone
        inc hl                      ; note (Beamrider): header, unused,
LN_NZ:  ld a,(hl)                   ; atn|control, length, frequency sweep
        ld (ix+4),a                 ; (ignored: noise has no frequency),
        inc hl                      ; then the volume sweep for type 3.
        ld a,(hl)
        ld (ix+5),a
        inc hl
        jr LN_ATN
LN_NZF: inc hl
        ld a,(hl)
        ld (ix+4),a
        inc hl
        ld a,(hl)
        ld (ix+5),a
        inc hl
        inc hl
        inc hl
        jr LN_ATN
LN_TONE:
        ld a,(hl)
        ld (ix+3),a
        inc hl
        ld a,(hl)
        ld (ix+4),a
        inc hl
        ld a,(hl)
        ld (ix+5),a
        inc hl
        bit 0,d
        jr z,LN_ATN
        ld a,(hl)
        ld (ix+6),a
        inc hl
        ld a,(hl)
        ld (ix+7),a
        inc hl
LN_ATN: ld (ix+9),0
        bit 1,d
        jr z,LN_STORE
        ld a,(hl)
        ld (ix+8),a
        inc hl
        ld a,(hl)
        ld (ix+9),a
        inc hl
LN_STORE:
        ld (ix+1),l
        ld (ix+2),h
        ret
LN_EFFECT:
        ld (ix+5),c                 ; the song number, kept for LEAVE_EFFECT
        ld a,d                      ; (an effect may use its bits 7-6)
        and 0C0h
        or 3Eh
        ld (ix+0),a
        ld (ix+1),l                 ; remember the effect note
        ld (ix+2),h
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)                   ; DE = effect routine
        inc hl                      ; HL = its data
        ld a,c                      ; A = song number
        push ix
        call CALL_DE
        pop ix
        ret

FIRST_AREA:                         ; IX = first song data area, Z if none
        ld hl,(SND_LIST)
        ld a,h
        or l
        ret z
        inc hl
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        push hl
        pop ix
        or h
        ret

; SOUND_MAN: call once per frame after PLAY_SONGS
SOUND_MAN_IMPL:
        call FIRST_AREA
        ret z
SM1:    ld a,(ix+0)
        or a
        jr z,UPDATE_S_ON
        inc a
        call nz,AREA_TICK
        ld de,10
        add ix,de
        jr SM1

; Special effects.  An effect note is: header (channel | 04h), address of
; the effect routine, then data for the routine.  When the note is reached
; the routine is called with A = song number, HL = its data, IX = the song
; data area (song number 62 is shown in the area).  Every frame after that
; the routine's second entry, 7 bytes in, is called with IX = the area.
; The effect may use area bytes 3-9 freely.  To finish, it calls
; LEAVE_EFFECT with HL = the next note, then jumps to 02EEh.

; LEAVE_EFFECT (01D5h): IX = song data area, HL = next note.
LEAVE_EFFECT_IMPL:
        ld (ix+1),l
        ld (ix+2),h
        ld a,(ix+5)                 ; song number saved when the effect
        and 3Fh                     ; started (several songs can share an
        ld c,a                      ; area, as in Beamrider)
        jp LOAD_NOTE

; UPDATE_S_ON: areas are scanned in order; the last active area that uses
; a channel owns it
UPDATE_S_ON:
        ld hl,0
        ld (S_ON0),hl
        ld (S_ON1),hl
        ld (S_ON2),hl
        ld (S_ON3),hl
        call FIRST_AREA
        ret z
US1:    ld a,(ix+0)
        or a
        ret z
        cp 0FFh
        jr z,US2
        rlca
        rlca
        and 03h
        add a,a
        ld e,a
        ld d,0
        ld hl,S_ON0
        add hl,de
        push ix
        pop de
        ld (hl),e
        inc hl
        ld (hl),d
US2:    ld de,10
        add ix,de
        jr US1

NIB_SWAP:                           ; A = A >> 4 (high nibble to low)
        rrca
        rrca
        rrca
        rrca
        and 0Fh
        ret

; AREA_TICK: advance one song data area (IX) by one frame
AREA_TICK:
        ld a,(ix+0)
        and 3Fh
        cp 3Eh
        jp z,EFFECT_TICK
        ld a,(ix+9)                 ; attenuation sweep
        or a
        jr z,AT_FREQ
        ld b,a
        dec a
        and 0Fh
        jr nz,AT_CNT
        ld a,b
        call NIB_SWAP
        ld c,a
        ld a,b
        and 0F0h
        or c
        ld (ix+9),a
        ld a,(ix+8)
        ld b,a
        dec a
        and 0Fh
        jr nz,AT_STEP
        ld (ix+9),0                 ; sweep finished
        jr AT_FREQ
AT_STEP:
        ld c,a
        ld a,b
        and 0F0h
        or c
        ld (ix+8),a
        ld a,b
        and 0F0h
        add a,(ix+4)
        ld (ix+4),a
        jr AT_FREQ
AT_CNT: ld c,a
        ld a,b
        and 0F0h
        or c
        ld (ix+9),a
AT_FREQ:
        ld a,(ix+6)                 ; frequency sweep
        or a
        jr z,AT_DUR
        ld b,a
        dec a
        and 0Fh
        jr nz,AF_CNT
        ld a,b
        call NIB_SWAP
        ld c,a
        ld a,b
        and 0F0h
        or c
        ld (ix+6),a
        ld a,(ix+7)
        ld e,a
        add a,a
        sbc a,a
        ld d,a
        ld l,(ix+3)
        ld a,(ix+4)
        and 03h
        ld h,a
        add hl,de
        ld (ix+3),l
        ld a,h
        and 03h
        ld h,a
        ld a,(ix+4)
        and 0FCh
        or h
        ld (ix+4),a
        jr AT_DUR
AF_CNT: ld c,a
        ld a,b
        and 0F0h
        or c
        ld (ix+6),a
        ret
AT_DUR: dec (ix+5)
        ret nz
        ld a,(ix+0)
        and 3Fh
        ld c,a
        jp LOAD_NOTE

; PLAY_SONGS: send the current note of each channel to the sound chip
PLAY_SONGS_IMPL:
        ld hl,(S_ON1)
        ld c,0
        call PS_TONE
        ld hl,(S_ON2)
        ld c,1
        call PS_TONE
        ld hl,(S_ON3)
        ld c,2
        call PS_TONE
        ld hl,(S_ON0)
        ld a,h
        or l
        jr z,PSN0
        ld a,(hl)                   ; an area marked inactive (FFh) is silent:
        inc a                       ; Frogger points the channels at its own
        jr nz,PSN1                  ; areas and marks unused ones that way
PSN0:   ld a,0FFh
        out (PSG_PORT),a
        ret
PSN1:   ld de,4
        add hl,de
        ld a,(hl)
        and 07h
        ld b,a
        ld a,(SAVE_CTRL)
        cp b
        jr z,PSN2
        ld a,b
        ld (SAVE_CTRL),a
        or 0E0h
        out (PSG_PORT),a
PSN2:   ld a,(hl)
        call NIB_SWAP
        or 0F0h
        out (PSG_PORT),a
        ret

PS_TONE:                            ; HL = area or 0, C = chip channel 0-2
        ld a,c
        rrca
        rrca
        rrca
        ld b,a
        ld a,h
        or l
        jr z,PT0
        ld a,(hl)                   ; inactive area (FFh): silent
        inc a
        jr nz,PT1
PT0:    ld a,b
        or 9Fh
        out (PSG_PORT),a
        ret
PT1:    inc hl                      ; effect areas too: the effect keeps
                                    ; its frequency and volume at +3/+4
        inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,e
        and 0Fh
        or b
        or 80h
        out (PSG_PORT),a
        ld a,d
        and 03h
        rlca
        rlca
        rlca
        rlca
        ld c,a
        ld a,e
        call NIB_SWAP
        or c
        out (PSG_PORT),a
        ld a,d
        call NIB_SWAP
        or b
        or 90h
        out (PSG_PORT),a
        ret

        include "graphics.inc"

;============================================================================
;  Pascal-callable entry points.
;  The CALL is followed by a list of words, one per parameter - or two when
;  the first is 0, the next word then being the address of a word that
;  holds the parameter's source.  Each routine's descriptor gives the
;  parameter count, then one word per parameter: low byte = length, high
;  byte = flag.  Flag bit 7 set (0FFFEh, VAR parameters): the word itself
;  is stored.  Otherwise the word is the address of the value and <length>
;  bytes are copied from it.  Values are gathered in PARAM_AREA (73BAh) and
;  the routine returns to the instruction after the list.
;============================================================================
PARAM_AREA      equ 73BAh

; P_GET: DE = descriptor.  Stack: return into the P entry, then the
; caller's return address (= its parameter list).  Fills PARAM_AREA and
; makes the caller resume after the list.  IX, IY preserved.
P_GET:  pop bc                      ; return into the P entry
        pop hl                      ; parameter list
        push ix
        push iy
        push bc
        push de
        pop ix                      ; IX = descriptor
        call PARAM_COPY
        pop bc
        pop iy
        pop ix
        push hl                     ; caller resumes after the list
        push bc
        ret

; PARAM_COPY: HL = list, IX = descriptor -> HL = past the list
PARAM_COPY:
        ld iy,PARAM_AREA
        ld b,(ix+0)
        inc ix
        inc ix
PC_NEXT:
        push bc
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,d
        or e
        jr nz,PC_HAVE
        ld e,(hl)                   ; 0: next word = address of the word
        inc hl
        ld d,(hl)
        inc hl
        ex de,hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ex de,hl
PC_HAVE:
        bit 7,(ix+1)
        jr z,PC_COPY
        ld (iy+0),e                 ; store the word itself
        ld (iy+1),d
        inc iy
        inc iy
        jr PC_END
PC_COPY:
        push hl                     ; copy <length> bytes from (DE)
        ld c,(ix+0)
        ld b,(ix+1)
        ex de,hl
        push iy
        pop de
        ldir
        push de
        pop iy
        pop hl
PC_END: inc ix
        inc ix
        pop bc
        djnz PC_NEXT
        ret

ACTIVATEP:                          ; (VAR OBJ; MOVE:BOOLEAN)
        ld de,D_ACTIVATE
        call P_GET
        ld hl,(PARAM_AREA)
        ld a,(PARAM_AREA+2)
        or a
        jp z,ACTIVATE_SAFE
        scf
        jp ACTIVATE_SAFE

PUTOBJP:                            ; (VAR DATA; PARAM:BYTE)
        ld de,D_PUTOBJ
        call P_GET
        push ix
        ld ix,(PARAM_AREA)
        ld a,(PARAM_AREA+2)
        ld b,a
        call PUTOBJ_SAFE
        pop ix
        ret

INIT_TABLEP:                        ; (TABLE_CODE:BYTE; TABLE_ADDRESS)
        ld de,D_INITTAB
        call P_GET
        ld a,(PARAM_AREA)
        ld hl,(PARAM_AREA+1)
        jp INIT_TABLE_IMPL

GET_VRAMP:                          ; (TABLE_CODE, START_INDEX, SLICE: BYTE;
        ld de,D_VRAMQ               ;  VAR DATA; ITEM_COUNT)
        call P_GET
        push iy
        call VRAMQ_ARGS
        call GET_VRAM_OS
        pop iy
        ret

PUT_VRAMP:
        ld de,D_VRAMQ
        call P_GET
        push iy
        call VRAMQ_ARGS
        call PUT_VRAM_OS
        pop iy
        ret

VRAMQ_ARGS:
        ld a,(PARAM_AREA)
        ld de,(PARAM_AREA+1)
        ld hl,(PARAM_AREA+3)
        ld iy,(PARAM_AREA+5)
        ret

INIT_SPR_ORDERP:                    ; (SPRITE_COUNT:BYTE)
        ld de,D_BYTE
        call P_GET
        ld a,(PARAM_AREA)
        jp INIT_SPR_ORDER_IMPL

WR_SPR_NM_TBLP:                     ; (SPRITE_COUNT:BYTE)
        ld de,D_BYTE
        call P_GET
        ld a,(PARAM_AREA)
        jp WR_SPR_NM_TBL_IMPL

INIT_TIMERP:                        ; (TIMER_TABLE, TIMER_DATA: INTEGER)
        ld de,D_TWOWORD
        call P_GET
        ld hl,(PARAM_AREA)
        ld de,(PARAM_AREA+2)
        jp INIT_TIMER_IMPL

FREE_SIGNALP:                       ; (SIGNAL:BYTE)
        ld de,D_BYTE
        call P_GET
        ld a,(PARAM_AREA)
        jp FREE_SIGNAL_IMPL

REQUEST_SIGNALP:                    ; (REPEAT:BOOLEAN; LENGTH:INTEGER): BYTE
        ld de,D_REQSIG
        call P_GET
        ld a,(PARAM_AREA)
        ld hl,(PARAM_AREA+1)
        call REQUEST_SIGNAL_IMPL
        ld l,a
        ld h,0
        ret

TEST_SIGNALP:                       ; (SIGNAL:BYTE): BOOLEAN
        ld de,D_BYTE
        call P_GET
        ld a,(PARAM_AREA)
        call TEST_SIGNAL_IMPL
        ld l,a
        ld h,0
        ret

WRITE_REGISTERP:                    ; (REGISTER:BYTE; VALUE:BYTE)
        ld de,D_TWOBYTE
        call P_GET
        ld hl,(PARAM_AREA)
        ld b,l
        ld c,h
        jp WRITE_REGISTER_IMPL

WRITE_VRAMP:                        ; (VAR DATA; DEST:INTEGER; COUNT:INTEGER)
        ld de,D_RWVRAM
        call P_GET
        call RWVRAM_ARGS
        jp WRITE_VRAM_OS

READ_VRAMP:                         ; (VAR DATA; SRCE:INTEGER; COUNT:INTEGER)
        ld de,D_RWVRAM
        call P_GET
        call RWVRAM_ARGS
        jp READ_VRAM_OS

RWVRAM_ARGS:
        ld hl,(PARAM_AREA)
        ld de,(PARAM_AREA+2)
        ld bc,(PARAM_AREA+4)
        ret

INIT_WRITERP:                       ; (SIZE:BYTE; VAR A_QUEUE)
        ld de,D_BYTEVAR
        call P_GET
        ld a,(PARAM_AREA)
        ld hl,(PARAM_AREA+1)
        jp INIT_WRITER_IMPL



SOUND_INITP:                        ; (AREAS:BYTE; SOUND_LIST:INTEGER)
        ld de,D_BYTEWORD
        call P_GET
        ld a,(PARAM_AREA)
        ld b,a
        ld hl,(PARAM_AREA+1)
        jp SOUND_INIT_IMPL

PLAY_ITP:                           ; (SONG:BYTE)
        ld de,D_BYTE
        call P_GET
        ld a,(PARAM_AREA)
        ld b,a
        jp PLAY_IT_SAFE


;============================================================================
;  Data
;============================================================================
;----------------------------------------------------------------------------
; Entry wrappers: these routines use IX/IY internally; callers get both back
;----------------------------------------------------------------------------
REFLECT_VERTICAL_SAFE:
        push ix
        push iy
        call REFLECT_VERTICAL_IMPL
        jr POP_IX_IY
REFLECT_HORIZONTAL_SAFE:
        push ix
        push iy
        call REFLECT_HORIZONTAL_IMPL
        jr POP_IX_IY
ROTATE_90_SAFE:
        push ix
        push iy
        call ROTATE_90_IMPL
        jr POP_IX_IY
ENLARGE_SAFE:
        push ix
        push iy
        call ENLARGE_IMPL
        jr POP_IX_IY
WRITER_SAFE:
        push ix
        push iy
        call WRITER_IMPL
        jr POP_IX_IY
PLAY_IT_SAFE:
        push ix
        push iy
        call PLAY_IT_IMPL
        jr POP_IX_IY
SOUND_MAN_SAFE:
        push ix
        push iy
        call SOUND_MAN_IMPL
        jr POP_IX_IY
ACTIVATE_SAFE:
        push ix
        push iy
        call ACTIVATE_IMPL
        jr POP_IX_IY
PUTOBJ_SAFE:                        ; PUTOBJ keeps BC, DE and HL as well:
        push bc                     ; Carnival keeps the hit column in C
        push de                     ; across it, and a wrong C makes the
        push hl                     ; game clear targets as they wrap
        push ix
        push iy
        call PUTOBJ_IMPL
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        ret
POP_IX_IY:
        pop iy
        pop ix
        ret

;----------------------------------------------------------------------------
; The font sits where the original BIOS keeps it: the space character at
; 15A3h.  Some cartridges (Defender, for one) copy 300h bytes of character
; patterns straight from 15A3h instead of calling LOAD_ASCII.  Codes 7Dh-7Fh
; follow as blanks so that copy reads no code.
;
; Right after it, at 18A3h, comes the logo data for cartridges that rebuild
; the original title screen themselves (see tools/gen_compat_logo.py).
;----------------------------------------------------------------------------
        assert $ <= 158Bh, "code before the font runs past 158Bh"
        org 158Bh
        include "font.inc"
        ds 24, 0
        assert FONT_BASE == 158Bh
        assert FONT_BASE + (20h - FONT_FIRST) * 8 == 15A3h, "space must be at 15A3h"
        assert $ == 18A3h
        include "compat_logo.inc"
        assert COMPAT_GLYPHS == 14C3h + 8 * 131

; object helper (graphics.inc)
ASR3:                               ; HL = HL >> 3 (signed)
        sra h
        rr l
        sra h
        rr l
        sra h
        rr l
        ret

; Pascal entry parameter descriptors (see P_GET):
; count, then per parameter length | flag << 8
D_ACTIVATE:     dw 2, 0FFFEh, 1
D_PUTOBJ:       dw 2, 2, 1
D_INITTAB:      dw 2, 1, 2
D_VRAMQ:        dw 5, 1, 1, 1, 0FFFEh, 2
D_BYTE:         dw 1, 1
D_TWOBYTE:      dw 2, 1, 1
D_RWVRAM:       dw 3, 0FFFEh, 2, 2
D_BYTEVAR:      dw 2, 1, 0FFFEh
D_TWOWORD:      dw 2, 2, 2
D_BYTEWORD:     dw 2, 1, 2
D_REQSIG:       dw 2, 1, 2

        include "logo.inc"

END_OF_CODE:
        assert END_OF_CODE <= 1D42h, "code overlaps the fixed port bytes at 1D42h"

;----------------------------------------------------------------------------
; Some cartridges (Zaxxon, for one) read the VDP port numbers out of the
; BIOS at 1D43h (control) and 1D47h (data), so they stay correct on other
; hardware.  These two routines put those bytes where the games look.
;----------------------------------------------------------------------------
        org 1D42h
VDP_OUT_CTRL:   out (VDP_CTRL),a    ; 1D43h = control port
                ret
                nop
VDP_OUT_DATA:   out (VDP_DATA),a    ; 1D47h = data port
                ret
        assert VDP_OUT_CTRL == 1D42h
        assert VDP_OUT_DATA == 1D46h

;----------------------------------------------------------------------------
; Screen text (placed after the fixed port bytes)
;----------------------------------------------------------------------------
SUBTITLE_TEXT:
        db 7,"OPEN SOURCE BIOS/"
        db 0FFh

; (code that fits in the gap before the fixed 1D8Ah entry)
OS_COUNT:
        ld a,c
        or a
        ret z
        ld a,b
        or a
        ret z
        dec b
        ret
WRITE_VRAM_OS:
        call OS_COUNT
        jp WRITE_VRAM_IMPL
READ_VRAM_OS:
        call OS_COUNT
        jp READ_VRAM_IMPL
PUT_VRAM_OS:
        or a                        ; sprite attributes: at most 128 bytes
        jp z,PUT_VRAM_IMPL
        ld (SAVED_COUNT),iy
        call CALC_VRAM
        call OS_COUNT
        jp WRITE_VRAM_IMPL

; 1D8Ah: jp (ix).  Super DK Deluxe calls OS 7 entries through this address
; inside the original BIOS, with IX = the jump-table address to run.
        assert $ <= 1D8Ah, "code before the 1D8Ah entry runs past it"
        org 1D8Ah
        jp (ix)

NOCART_TEXT:
        db 11,"TURN GAME OFF/"
        db 13,"BEFORE INSERTING/"
        db 15,"CARTRIDGE OR/"
        db 17,"EXPANSION MODULE./"
        db 21,1Dh,"2026 COLECOJAM/"
        db 0FFh

OPTION_TEXT:
        db 1,"TO SELECT GAME OPTION,",0
        db 3,"PRESS BUTTON ON KEYPAD.",0
        db 6,"1 = SKILL 1/ONE PLAYER",0
        db 8,"2 = SKILL 2/ONE PLAYER",0
        db 10,"3 = SKILL 3/ONE PLAYER",0
        db 12,"4 = SKILL 4/ONE PLAYER",0
        db 15,"5 = SKILL 1/TWO PLAYERS",0
        db 17,"6 = SKILL 2/TWO PLAYERS",0
        db 19,"7 = SKILL 3/TWO PLAYERS",0
        db 21,"8 = SKILL 4/TWO PLAYERS",0
        db 0FFh

END_OF_TEXT:

; Code that fits in the space left before the jump table

; WR_SPR_NM_TBL: A = number of sprites.  Copies LOCAL_SPR_TBL to VRAM in
; the order given by SPRITE_ORDER.
WR_SPR_NM_TBL_IMPL:
        or a
        ret z
        ld b,a
        ld de,(SPRITENAMETBL)
        call VDP_SETW
        ld de,(SPRITE_ORDER)
WS1:    ld a,(de)                   ; sprite number (0-31)
        inc de
        add a,a
        add a,a
        ld hl,(LOCAL_SPR_TBL)
        add a,l
        ld l,a
        jr nc,WS2
        inc h
WS2:    ld a,(hl)                   ; four bytes, 32 cycles apart: safe for
        out (VDP_DATA),a            ; the VDP during active display too
        inc hl
        ld a,(hl)
        nop
        nop
        out (VDP_DATA),a
        inc hl
        ld a,(hl)
        nop
        nop
        out (VDP_DATA),a
        inc hl
        ld a,(hl)
        nop
        nop
        out (VDP_DATA),a
        djnz WS1
        ret

; special effect per-frame call (see AREA_TICK)
EFFECT_TICK:
        ld l,(ix+1)
        ld h,(ix+2)
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,7
        add hl,de
        ex de,hl
        push ix
        call CALL_DE
        pop ix
        ld a,(ix+0)                 ; did the effect point the area at
        and 3Fh                     ; ordinary notes (Beamrider) instead of
        cp 3Eh                      ; calling LEAVE_EFFECT?  Then it is
        ret nz                      ; done: carry on from those notes.
        ld l,(ix+1)
        ld h,(ix+2)
        bit 2,(hl)
        ret nz
        jp LEAVE_EFFECT_IMPL

CALL_DE:
        push de
        ret
; Public VRAM transfer entries keep OS 7's documented count bug: a count
; that is neither under 256 nor a multiple of 256 moves 256 bytes fewer.
; Games were tested with it (Decathlon reads 2B8h bytes of font into RAM
; that holds its variables and relies on only 1B8h arriving).  The BIOS's
; own transfers use the exact routines.
GET_VRAM_OS:
        or a
        jp z,GET_VRAM_IMPL
        ld (SAVED_COUNT),iy
        call CALC_VRAM
        call OS_COUNT
        jp READ_VRAM_IMPL

WAIT_FRAME:                         ; boot screens: wait for the next frame,
        in a,(VDP_CTRL)             ; then count down the version display
WF1:    in a,(VDP_CTRL)
        rlca
        jr nc,WF1
VER_TICK:                           ; once a frame on the boot screens:
        ld a,(T_VER)                ; blank the version when 2 s are up
        or a
        ret z
        dec a
        ld (T_VER),a
        ret nz
        jp HIDE_VER

END_OF_EXTRA:
        assert END_OF_EXTRA <= 1F61h, "text and code overlap the jump table"


;============================================================================
;  OS 7 jump table (fixed addresses)
;============================================================================
        org 1F61h
PLAY_SONGS:             jp PLAY_SONGS_IMPL
ACTIVATEP_E:            jp ACTIVATEP
PUTOBJP_E:              jp PUTOBJP
REFLECT_VERTICAL:       jp REFLECT_VERTICAL_SAFE
REFLECT_HORIZONTAL:     jp REFLECT_HORIZONTAL_SAFE
ROTATE_90:              jp ROTATE_90_SAFE
ENLARGE:                jp ENLARGE_SAFE
CONTROLLER_SCAN:        jp CONTROLLER_SCAN_IMPL
DECODER:                jp DECODER_IMPL
GAME_OPT:               jp GAME_OPT_IMPL
LOAD_ASCII:             jp LOAD_ASCII_IMPL
FILL_VRAM:              jp FILL_VRAM_IMPL
MODE_1:                 jp MODE_1_IMPL
UPDATE_SPINNER:         jp UPDATE_SPINNER_IMPL
INIT_TABLEP_E:          jp INIT_TABLEP
GET_VRAMP_E:            jp GET_VRAMP
PUT_VRAMP_E:            jp PUT_VRAMP
INIT_SPR_ORDERP_E:      jp INIT_SPR_ORDERP
WR_SPR_NM_TBLP_E:       jp WR_SPR_NM_TBLP
INIT_TIMERP_E:          jp INIT_TIMERP
FREE_SIGNALP_E:         jp FREE_SIGNALP
REQUEST_SIGNALP_E:      jp REQUEST_SIGNALP
TEST_SIGNALP_E:         jp TEST_SIGNALP
WRITE_REGISTERP_E:      jp WRITE_REGISTERP
WRITE_VRAMP_E:          jp WRITE_VRAMP
READ_VRAMP_E:           jp READ_VRAMP
INIT_WRITERP_E:         jp INIT_WRITERP
SOUND_INITP_E:          jp SOUND_INITP
PLAY_ITP_E:             jp PLAY_ITP
INIT_TABLE:             jp INIT_TABLE_IMPL
GET_VRAM:               jp GET_VRAM_OS
PUT_VRAM:               jp PUT_VRAM_OS
INIT_SPR_ORDER:         jp INIT_SPR_ORDER_IMPL
WR_SPR_NM_TBL:          jp WR_SPR_NM_TBL_IMPL
INIT_TIMER:             jp INIT_TIMER_IMPL
FREE_SIGNAL:            jp FREE_SIGNAL_IMPL
REQUEST_SIGNAL:         jp REQUEST_SIGNAL_IMPL
TEST_SIGNAL:            jp TEST_SIGNAL_IMPL
TIME_MGR:               jp TIME_MGR_IMPL
TURN_OFF_SOUND:         jp TURN_OFF_SOUND_IMPL
WRITE_REGISTER:         jp WRITE_REGISTER_IMPL
READ_REGISTER:          jp READ_REGISTER_IMPL
WRITE_VRAM:             jp WRITE_VRAM_OS
READ_VRAM:              jp READ_VRAM_OS
INIT_WRITER:            jp INIT_WRITER_IMPL
WRITER:                 jp WRITER_SAFE
POLLER:                 jp POLLER_IMPL
SOUND_INIT:             jp SOUND_INIT_IMPL
PLAY_IT:                jp PLAY_IT_SAFE
SOUND_MAN:              jp SOUND_MAN_SAFE
ACTIVATE:               jp ACTIVATE_SAFE
PUTOBJ:                 jp PUTOBJ_SAFE
RAND_GEN:               jp RAND_GEN_IMPL

        assert PLAY_SONGS == 1F61h
        assert INIT_TABLE == 1FB8h
        assert PUT_VRAM == 1FBEh
        assert WRITE_VRAM == 1FDFh
        assert POLLER == 1FEBh
        assert RAND_GEN == 1FFDh
        assert $ == 2000h
