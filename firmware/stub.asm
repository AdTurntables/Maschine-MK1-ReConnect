; Entpacker für die gepackte MK1-Firmware (eigenständig geschrieben).
;
; Der FX2 lädt beim Start (EEPROM-Boot oder 0xA0-Laden) die C2-Sätze in den RAM:
;   0x0000      LJMP 0x3E00 (wird beim Entpacken überschrieben)
;   SRC..0x3DFF gepackte Firmware
;   0x3E00      dieses Programm
;   0x3F70      Parameter: SRC hi, SRC lo, ENDE hi, ENDE lo
;   0x3F80      Seriennummer-Deskriptor (ungepackt, Werkzeuge setzen dort die Seriennummer ein)
; Entpackt wird vorwärts nach 0x0000..ENDE-1 (im selben RAM, Code = XDATA), danach LJMP 0x0000.
;
; Format (Bitstrom, je Byte höchstes Bit zuerst):
;   1 + 8 Bit                 Literal
;   0 + Gamma(L-1) + Abstand  Treffer der Länge L (2..255)
;       Gamma(v): n Nullen, dann v in n+1 Bit (beginnt mit 1)
;       Abstand: 1 + 8 Bit (Abstand-1 = 0..255) oder 0 + 12 Bit (Abstand-1 = 0..4095)
; tools/mk1pack.py packt (optimale Zerlegung), rechnet das Entpacken im selben RAM nach und prüft es im Simulator.
;
; Register: R6:R7 Quelle, R4:R5 Ziel, R3 Bitpuffer, R2 Bits übrig, R1:R0 Wert, B Länge; IRAM 0x30/0x31 Ende, 0x32/0x33 Zähler

        .module stub
        .area   STUB (ABS,CODE)
        .org    0x3E00

start:  mov     dptr,#0xE600            ; CPUCS
        mov     a,#0x12
        movx    @dptr,a                 ; 48 MHz
        mov     dptr,#0x3F70
        movx    a,@dptr
        mov     r6,a                    ; Quelle hi
        inc     dptr
        movx    a,@dptr
        mov     r7,a                    ; Quelle lo
        inc     dptr
        movx    a,@dptr
        mov     0x30,a                  ; Ende hi
        inc     dptr
        movx    a,@dptr
        mov     0x31,a                  ; Ende lo
        mov     r4,#0                   ; Ziel = 0x0000
        mov     r5,#0
        mov     r2,#0                   ; Bitpuffer leer

schleife:
        mov     a,r4
        cjne    a,0x30,weiter
        mov     a,r5
        cjne    a,0x31,weiter
        ljmp    0x0000                  ; fertig: Firmware starten

weiter: acall   bit
        jnc     treffer
        mov     a,#8                    ; Literal
        acall   bits
        mov     a,r0
        acall   setzen
        sjmp    schleife

treffer:
        mov     0x33,#0                 ; Gamma: Nullen zählen
tz:     acall   bit
        jc      tz1
        inc     0x33
        sjmp    tz
tz1:    mov     r0,#1
        mov     r1,#0
        mov     a,0x33
        jz      tz2
        acall   bits                    ; restliche Bits anhängen
tz2:    mov     a,r0
        inc     a
        mov     b,a                     ; Länge = Wert + 1
        acall   bit                     ; Abstand kurz (1) oder lang (0)
        mov     r0,#0
        mov     r1,#0
        mov     a,#8
        jc      kurz
        mov     a,#12
kurz:   acall   bits                    ; R1:R0 = Abstand - 1
        clr     c                       ; Quelle = Ziel - (Abstand-1) - 1
        mov     a,r5
        subb    a,r0
        mov     r0,a
        mov     a,r4
        subb    a,r1
        mov     r1,a
        clr     c
        mov     a,r0
        subb    a,#1
        mov     r0,a
        mov     a,r1
        subb    a,#0
        mov     r1,a
kopie:  mov     dph,r1
        mov     dpl,r0
        movx    a,@dptr
        inc     dptr
        mov     r1,dph
        mov     r0,dpl
        acall   setzen
        djnz    b,kopie
        sjmp    schleife

; A Bits (1..16) von links in R1:R0 schieben
bits:   mov     0x32,a
bits1:  acall   bit
        mov     a,r0
        rlc     a
        mov     r0,a
        mov     a,r1
        rlc     a
        mov     r1,a
        djnz    0x32,bits1
        ret

; nächstes Bit nach C
bit:    mov     a,r2
        jnz     bit1
        acall   holen
        mov     r3,a
        mov     r2,#8
bit1:   dec     r2
        mov     a,r3
        rlc     a
        mov     r3,a
        ret

holen:  mov     dph,r6
        mov     dpl,r7
        movx    a,@dptr
        inc     dptr
        mov     r6,dph
        mov     r7,dpl
        ret

setzen: mov     dph,r4
        mov     dpl,r5
        movx    @dptr,a
        inc     dptr
        mov     r4,dph
        mov     r5,dpl
        ret
