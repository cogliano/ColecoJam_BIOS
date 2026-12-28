;============================================================================
;  Graphics objects
;
;  OBJ (object descriptor):
;     +0 dw GRAPHICS   +2 dw STATUS
;     semi-mobile, mobile: +4 dw OLD_SCREEN
;     sprite:              +4 db SPRITE_INDEX
;     complex:             +4 dw component objects ...
;  STATUS: +0 FRAME, +1 dw X_LOCATION, +3 dw Y_LOCATION, +5 NEXT_GEN
;  GRAPHICS: +0 OBJ_TYPE (low nibble: 0 semi-mobile, 1 mobile, 2 sprite 8x8,
;            3 sprite 16x16, 4-15 complex)
;     semi-mobile: +1 FIRST_GEN_NAME, +2 NUMGEN, +3 dw generators (mode II
;                  colours follow the patterns), +5 frame pointers (1 word
;                  per frame)
;     sprites:     +1 FIRST_GEN_NAME, +2 dw generators, +4 NUMGEN,
;                  +5 dw frame table
;     mobile:               +1 FIRST_GEN_NAME (9 used), +2 colour,
;                           +3 dw frame table
;     complex:     OBJ_TYPE high nibble = components N; from +1, for each
;                  frame: dw component frame list, dw (dx,dy) offset list
;  Frames:   semi-mobile - pointer to: X_EXTENT, Y_EXTENT, names
;            sprite      - 2 bytes in the table: COLOR, SHAPE (+FIRST_GEN)
;            mobile      - pointer to 32 bytes: left 8x16, right 8x16
;            complex     - pointer to: (frame, dx, dy) per component
;  OLD_SCREEN: X_PAT_POS (80h = nothing saved), Y_PAT_POS, X_EXTENT,
;            Y_EXTENT, names.  It may be in RAM (7000h-) or in VRAM (<4000h).
;============================================================================

; ACTIVATE: HL = object.  Carry set: also move its generators to VRAM.
ACTIVATE_IMPL:
        push af
        push hl
        pop ix
        ld l,(ix+2)                 ; STATUS frame number starts at 0
        ld h,(ix+3)                 ; (Donkey Kong sets only X and Y)
        ld (hl),0
        ld l,(ix+0)
        ld h,(ix+1)
        ld a,(hl)
        and 0Fh
        cp 4
        jr c,AC_SIMPLE
        ld a,(hl)                   ; complex: components = high nibble
        rrca
        rrca
        rrca
        rrca
        and 0Fh
        ld b,a
        ld de,4
        add ix,de
        pop af
        inc b
        dec b
        ret z
AC2:    push bc
        push af
        push ix
        ld l,(ix+0)
        ld h,(ix+1)
        call ACTIVATE_IMPL
        pop ix
        pop af
        pop bc
        inc ix
        inc ix
        djnz AC2
        ret
AC_SIMPLE:
        ld c,a                      ; C = type
        cp 2
        jr nc,AC_NG                 ; sprites have no OLD_SCREEN
        push hl
        ld l,(ix+4)                 ; X_PAT_POS = 80h: nothing saved
        ld h,(ix+5)
        bit 7,h                     ; OLD_SCREEN 8000h+: none
        ld a,80h
        call z,OSB_PUT
        pop hl
        ld a,c
        cp 1
        jr nz,AC_NG
        pop af                      ; mobile: no generator list
        ret
AC_NG:  inc hl
        ld e,(hl)                   ; E = FIRST_GEN_NAME
        inc hl
        ld a,c
        cp 2
        jr nc,AC_SPR
        ld b,(hl)                   ; semi-mobile: NUMGEN, then generators
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        jr AC_HAVE
AC_SPR: ld a,(hl)                   ; sprite: generators, then NUMGEN
        inc hl
        ld d,(hl)
        inc hl
        ld b,(hl)
        ld l,a
        ld h,d
AC_HAVE:                            ; E first gen, B count, HL generator data
        push hl                     ; NEXT_GEN = FIRST_GEN_NAME + NUMGEN
        ld l,(ix+2)
        ld h,(ix+3)
        push de
        ld de,5
        add hl,de
        pop de
        ld a,e
        add a,b
        ld (hl),a
        pop hl
        pop af
        ret nc
        ld d,0                      ; DE = first generator
        push bc
        ld c,b
        ld b,0
        push bc
        pop iy                      ; IY = count
        pop bc
        ld a,c
        cp 2
        ld a,1                      ; sprite generators
        jr nc,AC4
        ld a,3                      ; pattern generators
AC4:    push hl
        push de
        push bc
        call PUT_VRAM_NOW
        pop bc
        pop de
        pop hl
        ld a,c
        cp 2
        ret nc
        call IS_MODE2
        ret z
        ld a,2                      ; mode II: patterns into thirds 1 and 2
AC4A:   push af
        push hl
        push de
        push bc
        add a,d
        dec a
        ld d,a
        ld a,3
        call PUT_VRAM_NOW
        pop bc
        pop de
        pop hl
        pop af
        dec a
        jr nz,AC4A
        push de                     ; colours follow the patterns
        ld e,b
        ld d,0
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,de
        pop de
        ld b,3
AC5:    push bc
        push hl
        push de
        ld a,4
        call PUT_VRAM_NOW
        pop de
        pop hl
        pop bc
        inc d
        djnz AC5
        ret

; PUTOBJ: IX = object, B = parameter (mobile objects: 1-4 select OR /
; replace).  With DEFER_WRITES set, the object is queued for WRITER.
PUTOBJ_IMPL:
        ld a,(DEFER_WRITES)
        or a
        jp nz,QUEUE_ADD
PUTOBJ_NOW:
        ld l,(ix+0)
        ld h,(ix+1)
        ld a,(hl)
        and 0Fh
        jp z,PO_SEMI
        dec a
        jp z,PO_MOBILE
        dec a
        ld c,8
        jp z,PO_SPRITE
        dec a
        ld c,32
        jp z,PO_SPRITE
        jp PO_COMPLEX

; PX_TO_PTRN_POS: HL = signed pixel position -> A = HL / 8, clamped to
; -128..127
PX_TO_PTRN_POS:
        call ASR3
        ld a,h
        or a
        jr z,PP_POS
        inc a
        jr z,PP_NEG
        bit 7,h
        ld a,80h
        ret nz
        ld a,7Fh
        ret
PP_POS: ld a,l
        bit 7,a
        ret z
        ld a,7Fh
        ret
PP_NEG: ld a,l
        bit 7,a
        ret nz
        ld a,80h
        ret

; OSB_GET / OSB_PUT: one byte of an OLD_SCREEN (or frame) that may live in
; CPU memory (address >= 7000h) or in VRAM (address < 4000h)
VPEEK:      ; HL = VRAM address -> A
        ld a,l
        out (VDP_CTRL),a
        ld a,h
        and 3Fh
        out (VDP_CTRL),a
        nop
        nop
        in a,(VDP_DATA)
        ret

VPOKE:      ; HL = VRAM address, C = value
        ld a,l
        out (VDP_CTRL),a
        ld a,h
        and 3Fh
        or 40h
        out (VDP_CTRL),a
        ld a,c
        out (VDP_DATA),a
        ret

NAME_ADDR:  ; D = row, E = column (both on screen) -> HL = VRAM address
        ld a,d                      ; 32 * row: rotate right 3 gives the
        rrca                        ; high byte in bits 0-4 and the low
        rrca                        ; byte in bits 5-7
        rrca
        ld l,a
        and 1Fh
        ld h,a
        ld a,l
        and 0E0h
        add a,e
        ld l,a
        ld a,(PATTERNNAMETBL)
        add a,l
        ld l,a
        ld a,(PATTERNNAMETBL+1)
        adc a,h
        ld h,a
        ret

; FRAME_XFER: copy a block of names between the screen and memory,
; skipping cells that are off the screen.
;   HL = names (RAM/ROM/VRAM), D = row, E = column (signed),
;   B = Y extent, C = X extent, A = 0 memory -> screen, 1 screen -> memory
;   (when reading, off-screen cells are stored as 0)
; Each row's visible run is found once and copied in one stream with one
; VDP address set-up.  (Setting the address for every cell made big
; objects take more than a frame: Carnival at skill 4 dropped frames.)
FRAME_XFER:
        push af                     ; iy+7 mode, iy+6 current row
        push de                     ; iy+5 row, iy+4 column
        push bc                     ; iy+2/3 saved extents
        push bc                     ; iy+0 X extent, iy+1 rows left
        push iy
        ld iy,2
        add iy,sp
        ld (iy+6),d
        ld a,b
        or a
        jr z,FX_DONE
FX_ROW: ld b,(iy+0)                 ; B = cells left in this row
        ld a,b
        or a
        jr z,FX_NR
        ld a,(iy+6)
        cp 24
        jr nc,FX_SKIP               ; row off the screen
        ld e,(iy+4)
FX_LEAD:
        bit 7,e                     ; cells left of column 0
        jr z,FX_VIS
        call FX_OFF1
        inc e
        djnz FX_LEAD
        jr FX_NR
FX_VIS: ld a,32
        sub e
        jr c,FX_SKIP                ; starts right of the screen
        jr z,FX_SKIP
        cp b
        jr c,FX_RUN                 ; A = visible cells
        ld a,b
FX_RUN: ld c,a
        ld a,b
        sub c
        push af                     ; cells after the visible run
        ld b,c
        ld d,(iy+6)
        push hl
        call NAME_ADDR
        ex de,hl                    ; DE = screen address
        pop hl
        ld a,h
        cp 70h
        jr c,FX_SLOW                ; names kept in VRAM: cell by cell
        ld a,e
        out (VDP_CTRL),a
        ld a,d
        and 3Fh
        bit 0,(iy+7)
        jr nz,FX_RD
        or 40h
        out (VDP_CTRL),a
FX_W:   ld a,(hl)
        out (VDP_DATA),a
        inc hl
        djnz FX_W
        jr FX_TAIL
FX_RD:  out (VDP_CTRL),a
        ex (sp),hl                  ; give the VDP time to fetch the first byte
        ex (sp),hl
FX_R:   in a,(VDP_DATA)
        ld (hl),a
        inc hl
        djnz FX_R
FX_TAIL:
        pop af
        ld b,a
        or a
        jr z,FX_NR
FX_SKIP:                            ; B cells off the screen
        call FX_OFF1
        djnz FX_SKIP
FX_NR:  inc (iy+6)
        dec (iy+1)
        jr nz,FX_ROW
FX_DONE:
        pop iy
        pop bc
        pop bc
        pop de
        pop af
        ret

FX_SLOW:                            ; B cells, HL = names in VRAM, DE = screen
        bit 0,(iy+7)
        jr nz,FX_SR
        call OSB_GET
        ex de,hl
        ld c,a
        call VPOKE
        ex de,hl
        jr FX_SN
FX_SR:  ex de,hl
        call VPEEK
        ex de,hl
        call OSB_PUT
FX_SN:  inc de
        inc hl
        djnz FX_SLOW
        jr FX_TAIL

FX_OFF1:                            ; one off-screen cell: skip, or store 0
        bit 0,(iy+7)
        jr z,FX_O2
        xor a
        call OSB_PUT
FX_O2:  inc hl
        ret

; PUT_FRAME: HL = names, D = Y_PAT_POS, E = X_PAT_POS, B = Y_EXTENT,
;            C = X_EXTENT
PUT_FRAME:
        xor a
        jp FRAME_XFER

; GET_BKGRND: same parameters, HL = destination
GET_BKGRND:
        ld a,1
        jp FRAME_XFER

OLD_SAVE:   ; HL = OLD_SCREEN, D row, E column, B Y extent, C X extent
        bit 7,h                     ; 8000h and above: no OLD_SCREEN
        ret nz
        ld a,e
        call OSB_PUT
        inc hl
        ld a,d
        call OSB_PUT
        inc hl
        ld a,c
        call OSB_PUT
        inc hl
        ld a,b
        call OSB_PUT
        inc hl
        jp GET_BKGRND

OLD_RESTORE:    ; HL = OLD_SCREEN: put back the saved names
        bit 7,h
        ret nz
        call OSB_GET
        cp 80h
        ret z
        ld e,a
        ld a,80h
        call OSB_PUT
        inc hl
        call OSB_GET
        ld d,a
        inc hl
        call OSB_GET
        ld c,a
        inc hl
        call OSB_GET
        ld b,a
        inc hl
        jp PUT_FRAME

OBJ_POS:    ; IX = object -> D = row, E = column, A = frame
        call GET_STATUS
        push af
        push bc
        ex de,hl
        call PX_TO_PTRN_POS
        pop hl
        push af
        call PX_TO_PTRN_POS
        ld d,a
        pop af
        ld e,a
        pop af
        ret


; -------- semi-mobile: a block of names, background saved in OLD_SCREEN
PO_SEMI:
        ld l,(ix+4)
        ld h,(ix+5)
        call OLD_RESTORE
        call OBJ_POS
        ld l,(ix+0)                 ; frame pointers start at GRAPHICS+5
        ld h,(ix+1)
        ld bc,5
        add hl,bc
        add a,a
        ld c,a
        ld b,0
        add hl,bc
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                      ; HL = frame
        ld c,(hl)                   ; X extent
        inc hl
        ld b,(hl)                   ; Y extent
        inc hl
        push hl
        ld l,(ix+4)
        ld h,(ix+5)
        call OLD_SAVE
        pop hl
        jp PUT_FRAME

; -------- sprites: one sprite attribute entry.  C = size bound (8 or 32)
PO_SPRITE:
        push hl                     ; graphics
        ld a,c
        neg
        ld b,a
        ld c,0
        push bc
        pop iy                      ; IY high byte = -size
        call GET_STATUS
        pop hl
        push de                     ; x
        push bc                     ; y
        ld c,a                      ; frame
        inc hl
        ld b,(hl)                   ; FIRST_GEN_NAME
        ld de,4
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                      ; frame table
        ld a,c
        add a,a
        ld e,a
        ld d,0
        add hl,de
        ld c,(hl)                   ; COLOR
        inc hl
        ld a,(hl)
        add a,b
        ld b,a                      ; name
        pop hl                      ; y: visible from -size to 191
        ld a,h
        or a
        jr z,PS_Y1
        inc a
        jr nz,PS_HIDE
        push iy
        pop af                      ; A = -size
        dec a
        cp l
        jr nc,PS_HIDE
        jr PS_Y2
PS_Y1:  ld a,l
        cp 0C0h
        jr nc,PS_HIDE
PS_Y2:  ld e,l                      ; E = y
        pop hl                      ; x: visible from -size to 255
        ld a,h
        or a
        jr z,PS_X2
        inc a
        jr nz,PS_HIDE2
        push iy
        pop af                      ; A = -size
        dec a
        cp l
        jr nc,PS_HIDE2
        ld a,l
        add a,32                    ; early clock for negative x
        ld l,a
        set 7,c
PS_X2:  ld d,l                      ; D = x
        jr PS_WRITE
PS_HIDE:
        pop hl
PS_HIDE2:
        ld e,0C0h                   ; off screen: X = 0, colour 80h
        ld d,0
        ld c,80h
PS_WRITE:
        ld a,b
        ld b,c
        ld c,a                      ; B = colour, C = name
        push bc
        push de                     ; memory: y, x, name, colour
        ld hl,0
        add hl,sp
        ld e,(ix+4)
        ld d,0
        ld a,(MUX_SPRITES)
        or a
        jr nz,PS_MUX
        ex de,hl                    ; straight to the sprite attribute table
        add hl,hl
        add hl,hl
        ld a,(VRAM_ADDR_TABLE)
        add a,l
        out (VDP_CTRL),a
        ld a,(VRAM_ADDR_TABLE+1)
        adc a,h
        and 3Fh
        or 40h
        out (VDP_CTRL),a
        ex de,hl
        ld b,4
PS_W4:  ld a,(hl)                   ; 37 cycles a byte, as in WRITE_VRAM
        out (VDP_DATA),a
        inc hl
        djnz PS_W4
        pop de
        pop bc
        ret
PS_MUX: ld iy,1                     ; multiplexed: the RAM copy
        xor a
        call PUT_VRAM_NOW
        pop de
        pop bc
        ret


; -------- complex: OBJ_TYPE high nibble = number of components N.  For
; frame F, GRAPHICS+1+4F holds a pointer to N component frame numbers and
; a pointer to N (dx, dy) pixel offsets.  Component objects follow the OBJ
; at +4.  Each is drawn with the same parameter B.
PO_COMPLEX:
        push bc                     ; parameter
        call GET_STATUS             ; A frame, DE x, BC y
        push bc                     ; parent y
        push de                     ; parent x
        ld l,(ix+0)
        ld h,(ix+1)
        ld c,a                      ; frame
        ld a,(hl)
        rrca
        rrca
        rrca
        rrca
        and 0Fh
        jr z,PC_NONE0
        ld b,a                      ; N
        inc hl                      ; pointer pair for this frame:
        push bc                     ; GRAPHICS + 1 + 4*frame
        ld b,0
        add hl,bc
        add hl,bc
        add hl,bc
        add hl,bc
        pop bc
        ld e,(hl)
        inc hl
        ld d,(hl)                   ; DE = component frame list
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                      ; HL = offset list
        push bc
PC_F2:  pop bc
        push iy
        ld iy,2                     ; IY -> parent x (+0), y (+2), B (+5)
        add iy,sp
PC1:    push bc
        push de
        push hl
        push ix
        ld c,(ix+4)
        ld b,(ix+5)
        push bc
        pop ix                      ; IX = component
        ld c,(ix+2)
        ld b,(ix+3)                 ; BC = component status
        ld a,(de)
        ld (bc),a                   ; frame
        inc bc
        ld a,(hl)                   ; x = parent x + dx
        add a,(iy+0)
        ld (bc),a
        inc bc
        ld a,(iy+1)
        adc a,0
        ld (bc),a
        inc bc
        inc hl
        ld a,(hl)                   ; y = parent y + dy
        add a,(iy+2)
        ld (bc),a
        inc bc
        ld a,(iy+3)
        adc a,0
        ld (bc),a
        ld b,(iy+5)                 ; parameter B
        push iy
        call PUTOBJ_NOW
        pop iy
        pop ix
        inc ix                      ; next component pointer
        inc ix
        pop hl
        inc hl
        inc hl
        pop de
        inc de
        pop bc
        djnz PC1
        pop iy
PC_NONE0:
        pop de
        pop de
        pop bc
        ret

; -------- mobile: a 16x16 bitmap merged with the background in 3x3 cells.
; B = 2 or 4: replace the background instead of OR-ing with it.
; Work buffer: 72 bytes of composed patterns, then +72 column, +73 row,
; +74 x shift, +75 y shift, +76,77 graphics, +80 frame, +81..83 scratch,
; +84 parameter (85 bytes in all).
PO_MOBILE:
        push bc                     ; parameter
        ld l,(ix+4)
        ld h,(ix+5)
        push hl                     ; OLD_SCREEN
        call OLD_RESTORE
        call GET_STATUS
        ld l,(ix+0)
        ld h,(ix+1)
        ld ix,(WORK_BUFFER)
        ld (ix+76),l
        ld (ix+77),h
        ld (ix+80),a
        ld a,e
        and 07h
        ld (ix+74),a
        ld a,c
        and 07h
        ld (ix+75),a
        push bc
        ex de,hl
        call PX_TO_PTRN_POS
        ld (ix+72),a
        pop hl
        call PX_TO_PTRN_POS
        ld (ix+73),a
        pop hl                      ; OLD_SCREEN
        pop bc
        ld (ix+84),b
        ld d,(ix+73)
        ld e,(ix+72)
        ld bc,0303h
        call OLD_SAVE
        call MOB_GATHER
        call MOB_DRAW
        jp MOB_PUT

CELL_POS:   ; B = cell 0-8, D = base row, E = base column
            ; -> D = row, E = column, carry set if off screen
        ld a,b
        ld c,0
CPS1:   cp 3
        jr c,CPS2
        sub 3
        inc c
        jr CPS1
CPS2:   add a,e
        ld e,a
        ld a,c
        add a,d
        ld d,a
        ld a,e
        cp 32
        ccf
        ret c
        ld a,d
        cp 24
        ccf
        ret

GEN_OFS:    ; A = name, D = row -> HL = offset into generator/colour table
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        call IS_MODE2
        ret z
        ld a,d                      ; mode II: select the screen third
        and 18h
        add a,h
        ld h,a
        ret

PAT_ADDR:
        call GEN_OFS
        push de
        ld de,(PATTERNGENTBL)
        add hl,de
        pop de
        ret

COL_ADDR:
        call GEN_OFS
        push de
        ld de,(COLORTABLE)
        add hl,de
        pop de
        ret

MOB_GATHER:                         ; background patterns -> work slots
        push ix
        pop hl
        ld b,0
MG1:    push bc
        push hl
        ld d,(ix+73)
        ld e,(ix+72)
        call CELL_POS
        jr c,MG_OFF
        ld a,(ix+84)
        cp 2
        jr z,MG_OFF                 ; replace modes: start from blank
        cp 4
        jr z,MG_OFF
        call NAME_ADDR
        call VPEEK
        call PAT_ADDR
        ex de,hl
        pop hl
        push hl
        ld bc,8
        call READ_VRAM_IMPL
        jr MG2
MG_OFF: pop hl
        push hl
        ld b,8
MGZ:    ld (hl),0
        inc hl
        djnz MGZ
MG2:    pop hl
        ld bc,8
        add hl,bc
        pop bc
        inc b
        ld a,b
        cp 9
        jr c,MG1
        ret

MOB_DRAW:                           ; OR the frame bitmap into the work area
        ld l,(ix+76)
        ld h,(ix+77)
        inc hl
        inc hl
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                      ; frame table
        ld a,(ix+80)
        add a,a
        ld e,a
        ld d,0
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                      ; HL = bitmap
        ld c,0
MD1:    push bc
        push hl
        ld a,(ix+75)                ; target pixel row
        add a,c
        ld b,a
        and 07h
        ld c,a
        ld a,b
        and 18h
        ld b,a
        add a,a
        add a,b
        add a,c
        ld (ix+81),a                ; offset in the work area
        ld a,(hl)
        ld de,16
        add hl,de
        ld e,(hl)
        ld d,a
        ld l,0                      ; D E L = 24-pixel row
        ld a,(ix+74)
        or a
        jr z,MD3
        ld b,a
MD2:    srl d
        rr e
        rr l
        djnz MD2
MD3:    ld (ix+82),l
        push ix
        pop hl
        ld c,(ix+81)
        ld b,0
        add hl,bc
        ld a,(hl)
        or d
        ld (hl),a
        ld bc,8
        add hl,bc
        ld a,(hl)
        or e
        ld (hl),a
        add hl,bc
        ld a,(hl)
        or (ix+82)
        ld (hl),a
        pop hl
        inc hl
        pop bc
        inc c
        ld a,c
        cp 16
        jr c,MD1
        ret

; 1105h: an address inside the original BIOS that some cartridges call
; directly (one Interphase game, and Zaxxon Super Game, once at start-up).
; What the original routine does there isn't documented; both run correctly
; when the call simply returns, while landing in the middle of other code
; restarted Zaxxon Super Game before its skill screen.
        assert $ <= 1105h, "code before the 1105h entry runs past it"
        org 1105h
        ret

MOB_PUT:                            ; write patterns, colours and names
        push ix
        pop hl
        ld b,0
MP1:    push bc
        push hl
        ld d,(ix+73)
        ld e,(ix+72)
        call CELL_POS
        jr c,MP2
        ld (ix+83),d
        ld l,(ix+76)
        ld h,(ix+77)
        inc hl
        ld a,(hl)
        add a,b
        ld (ix+81),a                ; generator name for this cell
        inc hl
        ld a,(hl)
        ld (ix+82),a                ; colour
        call NAME_ADDR
        ld c,(ix+81)
        call VPOKE
        ld a,(ix+81)
        call PAT_ADDR
        ex de,hl
        pop hl
        push hl
        ld bc,8
        call WRITE_VRAM_IMPL
        call IS_MODE2
        jr z,MP2
        ld d,(ix+83)
        ld a,(ix+81)
        call COL_ADDR
        ld de,8
        ld a,(ix+82)
        call FILL_VRAM_IMPL
MP2:    pop hl
        ld bc,8
        add hl,bc
        pop bc
        inc b
        ld a,b
        cp 9
        jr c,MP1
        ret

;============================================================================
;  Generator transforms - A = table code, DE = first source item,
;  HL = first destination item, BC = number of items.  Each 8x8 generator
;  is read into WORK_BUFFER+0, transformed into WORK_BUFFER+8 and written
;  out (16 bytes of work buffer).  In mode II the pattern table is done in
;  all three screen thirds, colour generators included.  Writes are never
;  deferred.
;============================================================================
REFLECT_VERTICAL_IMPL:             ; mirror across a vertical axis
        push hl
        ld hl,XF_HORZ
        push hl
        ld hl,XF_COPY               ; colours unchanged
        jr GEN_XFORM
REFLECT_HORIZONTAL_IMPL:           ; mirror across a horizontal axis
        push hl
        ld hl,XF_VERT
        push hl
        ld hl,XF_VERT               ; colour rows flip too
        jr GEN_XFORM
ROTATE_90_IMPL:
        push hl
        ld hl,XF_ROT
        push hl
        ld hl,XF_COPY
GEN_XFORM:
        push hl                     ; IX+6 colour routine
        push bc                     ; IX+4 count
        push de                     ; IX+2 source
        push af                     ; IX+1 table   (IX+8 pattern routine,
        ld ix,0                     ;               IX+10 destination)
        add ix,sp
GX1:    ld a,(ix+4)
        or (ix+5)
        jp z,GX_END
        call GX_THIRDS              ; mode II pattern table: all 3 thirds
GX1T:   push bc
        ld a,(ix+1)
        ld l,(ix+8)
        ld h,(ix+9)
        ld c,0
        call GX_ONE
        call GX_HAS_COLOR
        jr z,GX1C
        ld a,4
        ld l,(ix+6)
        ld h,(ix+7)
        ld c,0
        call GX_ONE
GX1C:   pop bc
        call GX_NEXT_THIRD
        jr nz,GX1T
GX2:    ld l,(ix+2)
        ld h,(ix+3)
        inc hl
        ld (ix+2),l
        ld (ix+3),h
        ld l,(ix+10)
        ld h,(ix+11)
        inc hl
        ld (ix+10),l
        ld (ix+11),h
        ld l,(ix+4)
        ld h,(ix+5)
        dec hl
        ld (ix+4),l
        ld (ix+5),h
        jr GX1
GX_END: ld hl,12
        add hl,sp
        ld sp,hl
        ret

GX_THIRDS:                          ; B = number of screen thirds to process
        call GX_HAS_COLOR
        ld b,1
        ret z
        ld b,3
        ret

; GX_NEXT_THIRD: B = thirds left.  NZ: items moved on by 256 (next third),
; go round again.  Z: done, items moved back to the first third.
GX_NEXT_THIRD:
        dec b
        jr z,GXN_DONE
        inc (ix+3)                  ; source item + 256
        inc (ix+11)                 ; destination item + 256
        or 1                        ; NZ
        ret
GXN_DONE:
        push bc
        call GX_THIRDS
        dec b
        ld a,(ix+3)
        sub b
        ld (ix+3),a
        ld a,(ix+11)
        sub b
        ld (ix+11),a
        pop bc
        xor a                       ; Z
        ret

GX_HAS_COLOR:                       ; NZ if pattern table in mode II
        ld a,(ix+1)
        cp 3
        jp z,IS_MODE2
        xor a
        ret

; GX_ONE: A = table, HL = routine, C = destination offset (items).
; Source item at IX+2, destination item at IX+10.
GX_ONE: push bc
        push hl
        push af
        ld e,(ix+2)
        ld d,(ix+3)
        call ITEM_ADDR
        ld hl,(WORK_BUFFER)
        ld bc,8
        call READ_VRAM_IMPL
        pop af
        pop hl
        pop bc
        push af
        push bc
        call GX_CALL
        pop bc
        pop af
        ld e,(ix+10)
        ld d,(ix+11)
        ld l,a
        ld a,e
        add a,c
        ld e,a
        ld a,d
        adc a,0
        ld d,a
        ld a,l
        call ITEM_ADDR
        ld hl,(WORK_BUFFER)
        ld bc,8
        add hl,bc
        jp WRITE_VRAM_IMPL

GX_CALL:
        jp (hl)

ITEM_ADDR:  ; A = table, DE = item -> DE = VRAM address.  HL kept.
        push hl
        ld c,a
        call ITEM_SHIFT
        ex de,hl
        ld a,b
        or a
        jr z,IA2
IA1:    add hl,hl
        djnz IA1
IA2:    ld a,c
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
        pop hl
        ret

WB_IN_OUT:  ; HL = WORK_BUFFER, DE = WORK_BUFFER + 8
        ld hl,(WORK_BUFFER)
        ld de,8
        ex de,hl
        add hl,de
        ex de,hl
        ret

XF_COPY:
        call WB_IN_OUT
        ld bc,8
        ldir
        ret

XF_VERT:                            ; flip top to bottom
        call WB_IN_OUT
        ld bc,7
        add hl,bc
        ld b,8
XV1:    ld a,(hl)
        ld (de),a
        dec hl
        inc de
        djnz XV1
        ret

XF_HORZ:                            ; mirror left to right
        call WB_IN_OUT
        ld b,8
XH1:    ld a,(hl)
        ld c,8
XH2:    rra
        rl (ix+0)                   ; (scratch: frame byte F, restored below)
        dec c
        jr nz,XH2
        ld a,(ix+0)
        ld (de),a
        inc hl
        inc de
        djnz XH1
        ret

XF_ROT:                             ; rotate 90 degrees clockwise
        call WB_IN_OUT
        ld bc,7
        add hl,bc                   ; HL = last source row
        ld b,8
XR1:    ld a,(hl)
        push hl
        push de
        ex de,hl                    ; HL = output rows
        ld c,8
XR2:    add a,a
        rl (hl)
        inc hl
        dec c
        jr nz,XR2
        pop de
        pop hl
        dec hl
        djnz XR1
        ret

; ENLARGE: each source generator becomes four destination generators at
; double size, in the order top-left, bottom-left, top-right, bottom-right.
ENLARGE_IMPL:
        push hl                     ; IX+10 destination
        push hl                     ; IX+8 (unused)
        push hl                     ; IX+6 (unused)
        push bc                     ; IX+4 count
        push de                     ; IX+2 source
        push af                     ; IX+1 table
        ld ix,0
        add ix,sp
EN1:    ld a,(ix+4)
        or (ix+5)
        jp z,GX_END
        call GX_THIRDS
ENT:    push bc
        ld c,0
EN2:    push bc
        ld a,c
        ld (ix+6),a                 ; quadrant
        ld a,(ix+1)
        ld hl,EN_PAT
        call GX_ONE
        call GX_HAS_COLOR
        jr z,EN3
        pop bc
        push bc
        ld a,4
        ld hl,EN_COL
        call GX_ONE
EN3:    pop bc
        inc c
        ld a,c
        cp 4
        jr c,EN2
        pop bc
        call GX_NEXT_THIRD
        jr nz,ENT
        ld l,(ix+2)
        ld h,(ix+3)
        inc hl
        ld (ix+2),l
        ld (ix+3),h
        ld l,(ix+10)
        ld h,(ix+11)
        ld bc,4
        add hl,bc
        ld (ix+10),l
        ld (ix+11),h
        ld l,(ix+4)
        ld h,(ix+5)
        dec hl
        ld (ix+4),l
        ld (ix+5),h
        jr EN1

EN_SRC:     ; HL = WB + 0 or 4 (rows for this quadrant), DE = WB + 8
        call WB_IN_OUT
        ld a,(ix+6)
        and 1
        ret z
        ld bc,4
        add hl,bc
        ret

EN_PAT:     ; double the left or right half of four rows
        call EN_SRC
        ld b,4
EP1:    ld a,(hl)
        bit 1,(ix+6)
        jr nz,EP2
        rrca
        rrca
        rrca
        rrca
EP2:    call EXPAND_NIB
        ld (de),a
        inc de
        ld (de),a
        inc de
        inc hl
        djnz EP1
        ret

EN_COL:     ; colours: each of four rows used twice
        call EN_SRC
        ld b,4
EC1:    ld a,(hl)
        ld (de),a
        inc de
        ld (de),a
        inc de
        inc hl
        djnz EC1
        ret

EXPAND_NIB: ; A low nibble -> each bit doubled into a byte
        push bc
        rlca
        rlca
        rlca
        rlca
        ld c,a
        ld b,4
        xor a
EXN1:   add a,a
        add a,a
        sla c
        jr nc,EXN2
        or 3
EXN2:   djnz EXN1
        pop bc
        ret
