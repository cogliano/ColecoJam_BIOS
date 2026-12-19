; Test cartridge for the ColecoJam BIOS.
; Build with:  python3 tools/zasm.py tests/testcart.asm build/testcart.rom
; Set HDR_SHOW to 1 for the AA 55 header (title shown) or 0 for 55 AA.
        org 8000h
        db (HDR_SHOW * 0AAh) + ((1 - HDR_SHOW) * 55h)
        db (HDR_SHOW * 55h) + ((1 - HDR_SHOW) * 0AAh)
        dw 7200h            ; local sprite table
        dw 7280h            ; sprite order
        dw 7290h            ; work buffer (128 bytes)
        dw 7310h            ; controller map
        dw START
        jp 0                ; rst 08
        jp 0
        jp 0
        jp 0
        jp 0
        jp 0                ; rst 30
        jp IRQ              ; rst 38 / IRQ
        jp NMI
        db "SELF TEST/PRESENTS COLECOJAM'S/2026"
START:
        ld a,42h
        ld (7300h),a        ; "game started" marker
        ld hl,(7302h)
        inc hl
        ld (7302h),hl
LOOP:   ld hl,(7304h)       ; main-loop counter
        inc hl
        ld (7304h),hl
        jr LOOP
NMI:    push af
        push hl
        ld hl,(7306h)
        inc hl
        ld (7306h),hl
        call 1FDCh          ; READ_REGISTER (acknowledge)
        pop hl
        pop af
        retn
IRQ:    reti
