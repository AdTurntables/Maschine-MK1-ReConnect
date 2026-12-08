/* Maschine MK1 – eigene class-compliant Firmware (Cypress FX2LP), Stufe A
 *
 * Eigenständig geschrieben (kein NI-Code). Hardware-Zugriffe nach der Landkarte in docs/HARDWARE_FX2.md.
 * USB-MIDI (Audio Class 1.0): EP2 OUT = MIDI vom Host, EP6 IN = MIDI zum Host, Kabel 0.
 *
 * Belegung (ab v7): steht im EEPROM ab CFG_ADR (160 Byte hinter der Firmware), der Editor (tools/reedit) schreibt sie per
 * SysEx. Fehlt sie oder ist die Prüfsumme falsch, gilt die Standardbelegung (cfg_standard):
 *   Tasten  -> Kanal 2, Note = Bit-Nr. (0..41), Velocity 127 / Note aus
 *   Pads    -> Kanal 1, Note 36..51
 *   Regler  -> Kanal 1, CC 20..27 (K1..K8), 28 Volume, 29 Tempo, 30 Swing, relativ (64 +/- n)
 *   LEDs    <- dieselbe Note/derselbe CC zurück = LED des Elements, Kanal 3 CC n = LED n roh (Wert/2)
 * Vendor-Requests: 0x56 I2C anhalten (vor 0xA0-Neuladen), 0x58/0x59 I2C schreiben/lesen, 0x5C Ergebnis letztes 0x58
 *   (alle übrigen Debug-Requests entfallen – Platz)
 */
#include "fx2regs.h"
#include "desc.h"

typedef unsigned char u8;
typedef unsigned int u16;
typedef signed int s16;

/* ---------- kleine Helfer ---------- */
static void delay_ms(u16 ms)
{
    u16 i;
    while (ms--)
        for (i = 0; i < 1100; i++) __asm__("nop");
}

/* ---------- Deskriptoren: zur Laufzeit an wortausgerichtete XDATA-Adressen kopieren (SUDPTR) ---------- */
#define DESC_BASE 0x3C00
/* Adressen stehen schon beim Übersetzen fest (Längen aus desc.h, je auf gerade Adresse) – ab v7 keine Variablen mehr */
#define D_NACH(a, d) (((a) + sizeof(d) + 1) & 0xFFFE)
#define A_DEV    DESC_BASE
#define A_QUAL   D_NACH(A_DEV, d_device)
#define A_CFG_HS D_NACH(A_QUAL, d_qual)
#define A_CFG_FS D_NACH(A_CFG_HS, d_cfg_hs)
#define A_OTH_HS D_NACH(A_CFG_FS, d_cfg_fs)
#define A_OTH_FS D_NACH(A_OTH_HS, d_cfg_hs)
#define A_STR0   D_NACH(A_OTH_FS, d_cfg_fs)
#define A_STR1   D_NACH(A_STR0, d_str0)
#define A_STR2   D_NACH(A_STR1, d_str1)
static __code const u16 a_str[4] = { A_STR0, A_STR1, A_STR2, SERIE_ADR };   /* Seriennummer ungepackt an fester Stelle (stub.asm) */

static void desc_put(u16 adr, __code const u8 *src, u8 len)
{
    __xdata u8 *d = (__xdata u8 *)adr;
    do *d++ = *src++; while (--len);
}

static void desc_init(void)
{
    desc_put(A_DEV, d_device, sizeof(d_device));
    desc_put(A_QUAL, d_qual, sizeof(d_qual));
    desc_put(A_CFG_HS, d_cfg_hs, sizeof(d_cfg_hs));
    desc_put(A_CFG_FS, d_cfg_fs, sizeof(d_cfg_fs));
    desc_put(A_OTH_HS, d_cfg_hs, sizeof(d_cfg_hs)); *(__xdata u8 *)(A_OTH_HS + 1) = 7;   /* Other Speed */
    desc_put(A_OTH_FS, d_cfg_fs, sizeof(d_cfg_fs)); *(__xdata u8 *)(A_OTH_FS + 1) = 7;
    desc_put(A_STR0, d_str0, sizeof(d_str0));
    desc_put(A_STR1, d_str1, sizeof(d_str1));
    desc_put(A_STR2, d_str2, sizeof(d_str2));
    (void)d_str3;
}

/* ---------- I2C (FX2-Controller) ---------- */
/* Auf DONE warten. Der Zweit-Chip dehnt den Takt (SCL) teils lange – FW 17 wartet unbegrenzt; wir bis ~1 s. */
static u8 i2c_done(void)
{
    u16 t = 0; u8 grob = 0;
    while (!(I2CS & bmI2DONE))
        if (++t == 0 && ++grob == 3) return 0;
    return !(I2CS & bmI2BERR);
}

static void i2c_stop(void)
{
    u16 t = 0;
    I2CS |= bmI2STOP;
    while ((I2CS & bmI2STOP) && ++t) ;
}

/* Beim Start: eine von der Vorgänger-Firmware (FW 13/17) unterbrochene Übertragung sauber beenden.
 * Der I2C-Controller wird beim 0xA0-Laden nicht zurückgesetzt; steht er mitten in einer Lesung, würde unser
 * erstes START einen Busfehler auslösen und der Zweit-Chip den Bus blockieren. */
static void i2c_recover(void)
{
    u8 dummy; u16 t;
    if (I2CS & bmI2DONE) {
        I2CS |= bmI2LASTRD;
        dummy = I2DAT;                       /* letztes Byte mit NACK takten (bei Lesung) */
        t = 0; while (!(I2CS & bmI2DONE) && ++t) ;
        I2CS |= bmI2STOP;
        dummy = I2DAT;
        (void)dummy;
        t = 0; while ((I2CS & bmI2STOP) && ++t) ;
    }
}

#ifdef SIMTEST
/* Simulator (firmware/simtest.c): EEPROM 0x51 als Speicher in ee_sim, Adresszeiger wie beim 24xx64 */
static __xdata __at(0x8000) u8 ee_sim[8192];
static __xdata u16 ee_zeiger;
static u8 i2c_write(u8 adr7, const u8 *buf, u8 n)
{
    if (adr7 != 0x51 || n < 2) return 1;
    ee_zeiger = ((u16)buf[0] << 8 | buf[1]) & 0x1FFF;
    for (n -= 2, buf += 2; n; n--) ee_sim[ee_zeiger++ & 0x1FFF] = *buf++;
    return 1;
}
static __xdata __at(0xA000) u8 chip_sim[29];   /* Tasten-/Reglerchip 0x23 im Simulator */
static u8 i2c_read(u8 adr7, __xdata u8 *buf, u8 n)
{
    if (adr7 == 0x23) { for (adr7 = 0; adr7 < n; adr7++) buf[adr7] = chip_sim[adr7]; return 1; }
    if (adr7 != 0x51) return 0;
    for (; n; n--) *buf++ = ee_sim[ee_zeiger++ & 0x1FFF];
    return 1;
}
#else
static u8 i2c_write(u8 adr7, const u8 *buf, u8 n)
{
    u8 i;
    I2CS |= bmI2START;
    I2DAT = adr7 << 1;
    i = 0;
    for (;;) {
        if (!i2c_done() || !(I2CS & bmI2ACK)) { i2c_stop(); return 0; }
        if (i == n) break;
        I2DAT = buf[i++];
    }
    i2c_stop();
    return 1;
}

static u8 i2c_read(u8 adr7, __xdata u8 *buf, u8 n)
{
    u8 i, dummy;
    I2CS |= bmI2START;
    I2DAT = (adr7 << 1) | 1;
    if (!i2c_done() || !(I2CS & bmI2ACK)) { i2c_stop(); return 0; }
    if (n == 1) I2CS |= bmI2LASTRD;
    dummy = I2DAT;                       /* startet das erste Lesen */
    (void)dummy;
    for (i = 0; i < n; i++) {
        if (!i2c_done()) { i2c_stop(); return 0; }
        if (i == (u8)(n - 2)) I2CS |= bmI2LASTRD;
        if (i == (u8)(n - 1)) I2CS |= bmI2STOP;
        buf[i] = I2DAT;
    }
    { u16 t = 0; while ((I2CS & bmI2STOP) && ++t) ; }
    return 1;
}

#endif

/* ---------- LEDs: Bit-Bang-SPI auf Port E (IOE.0 CS, IOE.1 Takt, IOE.2 Daten) ---------- */
#define N_LEDS 58
static void led_wait(void) { u8 k; for (k = 0; k < 4; k++) __asm__("nop"); }

static void led_byte(u8 v)
{
    u8 i;
    for (i = 0; i < 8; i++) {
        IOE &= ~0x02;
        if (v & 0x80) IOE |= 0x04; else IOE &= ~0x04;
        led_wait();
        IOE |= 0x02;
        led_wait();
        v <<= 1;
    }
    IOE &= ~0x02;
}

#ifdef SIMTEST
static __xdata __at(0x7000) u8 led_sim[64];
#endif
static void led_set(u8 idx, u8 val)
{
    if (idx >= N_LEDS) return;
#ifdef SIMTEST
    led_sim[idx] = val; return;
#endif
    IOE &= ~0x02;
    IOE |= 0x01;
    led_byte(idx);
    led_byte(val);
    IOE &= ~0x01;
}

/* Pad-LED-Index je Pad 1..16 (am Gerät geprüft 05.12.2026: je Reihe gespiegelt) */
static __code const u8 pad_led[16] = { 3, 2, 1, 0, 7, 6, 5, 4, 11, 10, 9, 8, 15, 14, 13, 12 };

/* LED je Tastenbit 0..41 (aus der offenen Bibliothek cabl, MaschineMK1.h; dort ab LED 31 um 1 höher, weil das zweite
 * LED-Paket bei 30 beginnt – passt zu allen am Gerät geprüften Nummern: Group A-H, Note Repeat). 0xFF = keine LED. */
static __code const u8 tast_led[42] = {
    16, 17, 18, 19, 20, 21, 22, 23,  0xFF, 28, 25, 24, 26, 27, 30, 31,   /* MUTE..SCENE, -, REC ERASE SHIFT GRID STEP> STEP< RESTART */
    37, 36, 33, 32, 34, 35, 38, 39,  47, 45, 43, 41, 40, 42, 44, 46,     /* Group E F G H D C B A, CONTROL BROWSE < SNAP AUTOWRITE > SAMPLING STEP */
    48, 49, 50, 51, 52, 53, 54, 55,  56, 29 };                           /* Display-Tasten 8..1, NOTE REPEAT, PLAY */
static __xdata u8 led_host[N_LEDS];      /* zuletzt vom Host gesetzte Helligkeit (nach dem Loslassen wieder) */

/* ---------- Belegung (ab v7): EEPROM CFG_ADR..0x1FFF, Format wie tools/reedit/mk1cfg.py ----------
 *   0 'M', 1 Version 1, 2 feste Velocity (0 = Anschlag), 3 Druck für Velocity 127 / 32, 4 LED-Helligkeit an (0..63),
 *   5 LED-Helligkeit Ruhe, 6 Display-Licht, 7 Kanal der Roh-LED-CCs (1..16, 0 = aus)
 *   8  Elemente 0..57 je [Typ | Umschalter<<2 | Kanal<<4, Nummer]: 0..41 Tasten (= Tastenbit), 42..57 Pads 1..16;
 *      Typ 0 aus, 1 Note, 2 CC, 3 Programmwechsel
 *   124 Regler 0..10 je [Art | Kanal<<4, CC]: Art 0 aus, 1 relativ 64 +/- n, 2 absolut 0..127, 3 relativ Zweierkomplement
 *   146..158 frei (0), 159 Prüfbyte: Summe aller 160 Byte = 0 */
#define EE 0x51
#define CFG_ADR 0x1F60
#define CFG_N 160
#define C_VEL 2
#define C_EMPF 3
#define C_LED_AN 4
#define C_LED_AUS 5
#define C_DISP 6
#define C_ROH 7
#define C_EL 8
#define C_KNOB 124
#define N_EL 58
/* cfg, sx und tgl liegen fest in Seite 0x3B: die Assembler-Routinen greifen mit MPAGE = 0x3B und movx @r0/@r1 zu
 * (cfg 0x3B00..9F, sx 0x3BA0..E7, tgl 0x3BE8..EF). XSEG endet weit davor (main.map), Deskriptoren ab 0x3C00. */
static __xdata __at(0x3B00) u8 cfg[CFG_N];
static __xdata __at(0x3BA0) u8 sx[72];   /* SysEx-Puffer (auch I2C-Puffer: sx+4 = Adresse + 32 Byte) */
static __xdata __at(0x3BE8) u8 tgl[8];   /* Umschalter-Zustand je Element */
static u8 ap1, ap2;                      /* Übergabe an die Assembler-Routinen (fest in DSEG, nicht überlagert) */
static void el_evt(u8 i) __naked;        /* Taste/Pad i, an = ap1, Velocity = ap2 */
#define EL_EVT(i, an, vel) do { ap1 = (an); ap2 = (vel); el_evt(i); } while (0)
static u8 el_led(u8 i) { return i < 42 ? tast_led[i] : pad_led[i - 42]; }

/* ---------- MIDI zum Host (Warteschlange aus 4-Byte-Ereignissen) ---------- */
static __xdata u8 q[256];
static u8 qh, qt;
static u8 configured;

static void anz_knob(u8 k);
static __xdata u8 kv[11];                /* Reglerwert 0..127 (Anzeige, absolute Art) */
static void anz_ein(__xdata u8 *p);
static u8 seq_an;                        /* 1 = Sequenzer-Modus (Pads/Tasten steuern den Sequenzer) */
static u8 seq_taste(u8 b, u8 an);
static void seq_pad(u8 p);
static void seq_regler(u8 k, s16 d);
static void seq_clock(u8 st);

static void q_put(u8 b0, u8 b1, u8 b2, u8 b3)
{
    if (!configured) return;
    if ((u8)(qh + 4) == qt) return;      /* voll: verwerfen */
    q[qh] = b0; q[qh + 1] = b1; q[qh + 2] = b2; q[qh + 3] = b3;
    qh += 4;
}


static void midi_flush(void)
{
    u8 n = 0;
    if (qh == qt || !configured) return;
    if (EP2468STAT & 0x20) return;       /* EP6 voll */
    while (qh != qt && n < 64) {
        EP6FIFOBUF[n] = q[qt]; EP6FIFOBUF[n + 1] = q[qt + 1];
        EP6FIFOBUF[n + 2] = q[qt + 2]; EP6FIFOBUF[n + 3] = q[qt + 3];
        qt += 4; n += 4;
    }
    EP6BCH = 0;
    SYNCDELAY;
    EP6BCL = n;
}

/* ---------- Zweit-Chip (I2C 0x23): Tasten + Regler ---------- */
#define CHIP 0x23
static __xdata u8 chip[29];
static __xdata u8 tasten_alt[6];
static volatile u8 chip_flag;
static __xdata u8 chip_ver;
static u8 i2c_letzt, chip_first = 1, i2c_aus = 1;   /* I2C erst nach chip_start() */
static __xdata u8 rx_ref[11], ry_ref[11];
static __xdata s16 racc[11];
static __xdata signed char rdir[11];              /* letzte Drehrichtung je Regler (0 = noch keine) */
static __code const u8 knob_lo[11] = { 20, 14, 8, 2, 18, 12, 6, 0, 16, 10, 4 };
#define KNOB_STEP 8
#define KNOB_DEAD 3

static __xdata u8 chip_tmp[64];
static void chip_init(void)
{
    static __code const u8 init1[5] = { 0x13, 0x01, 0x06, 0xFF, 0xF2 };
    static __code const u8 init2[2] = { 0x10, 0x05 };
    u8 b[5], i;
    for (i = 0; i < 5; i++) b[i] = init1[i];
    i2c_write(CHIP, b, 5);
    b[0] = init2[0]; b[1] = init2[1];
    i2c_write(CHIP, b, 2);
}

static u8 iabs(s16 v) { if (v < 0) v = -v; return v > 255 ? 255 : (u8)v; }

/* Regler k um ap1 Schritte (vorzeichenbehaftet, im Uhrzeigersinn positiv) gedreht -> kv (0..127), Anzeige, MIDI nach der
 * Belegung: relativ 64 +/- n, absolut kv, Zweierkomplement n & 0x7F (Assembler: C-Fassung war 145 Byte) */
static void knob_aus(u8 k) __naked
{
    __asm
	mov r7,dpl
	mov a,r7
	add a,#_kv
	mov dpl,a
	clr a
	addc a,#(_kv >> 8)
	mov dph,a
	movx a,@dptr
	add a,_ap1
	jnb acc.7,00550$
	mov a,_ap1
	rlc a
	mov a,#127
	jnc 00550$
	clr a
00550$:
	movx @dptr,a
	mov r6,a
	mov dpl,r7
	push ar6
	push ar7
	lcall _anz_knob
	pop ar7
	pop ar6
	mov a,r7
	add a,r7
	add a,#124
	mov r1,a
	mov _MPAGE,#0x3B
	movx a,@r1
	mov r5,a
	anl a,#3
	jz 00553$
	cjne a,#1,00551$
	mov a,_ap1
	add a,#64
	mov r6,a
	sjmp 00552$
00551$:
	cjne a,#3,00552$
	mov a,_ap1
	anl a,#0x7F
	mov r6,a
00552$:
	inc r1
	movx a,@r1
	mov _q_put_PARM_3,a
	mov a,r5
	swap a
	anl a,#0x0F
	orl a,#0xB0
	mov _q_put_PARM_2,a
	mov _q_put_PARM_4,r6
	mov dpl,#0x0B
	ljmp _q_put
00553$:
	ret
    __endasm;
}

static void knob(u8 k)
{
    u8 x = chip[knob_lo[k]], y = chip[knob_lo[k] + 1];
    s16 a, d;
    signed char n;
    u8 ax = x & 0x80 ? x - 128 : 128 - x, ay = y & 0x80 ? y - 128 : 128 - y;   /* Abstand von der Mitte */
    if (ax < ay) { d = (s16)x - rx_ref[k]; if (y <= 128) d = -d; }
    else { d = (s16)y - ry_ref[k]; if (x > 128) d = -d; }
    if ((u16)(d + KNOB_DEAD - 1) < 2 * KNOB_DEAD - 1) return;   /* -KNOB_DEAD < d < KNOB_DEAD */
    rx_ref[k] = x; ry_ref[k] = y;
    racc[k] = a = racc[k] + d;
    /* Richtungssperre gegen Zittern (K4 meldete ohne Bedienung ±1): der erste Schritt in eine neue Richtung braucht den
     * doppelten Weg, danach wie gewohnt. Im Modell (work/_knob_modell.py) Ruhe 593 -> 0 Ereignisse, Drehen unverändert. */
    n = a < 0 ? -1 : 1;
    if (n != rdir[k]) {
        if (iabs(a) < 2 * KNOB_STEP) return;
        rdir[k] = n;
    }
    /* ganze Schritte (Rest bleibt stehen); |d| <= 255 je Lesung, also nie mehr als 63 Schritte (ab v7 ohne Division) */
    n = 0;
    while (a >= KNOB_STEP) { a -= KNOB_STEP; n--; }
    while (a <= -KNOB_STEP) { a += KNOB_STEP; n++; }
    racc[k] = a;
    if (!n) return;
    if (seq_an && k >= 9) seq_regler(k, n);       /* Sequenzer-Modus: Tempo-/Swing-Regler stellen den Sequenzer */
    else { ap1 = n; knob_aus(k); }                /* n > 0 = im Uhrzeigersinn (am Gerät geprüft) */
}

static void chip_poll(void)
{
    u8 i, j, m, neu, diff, erp_neu, b, l;
    if (!i2c_read(CHIP, chip, 29)) return;
    /* gelegentlich kommt eine Lesung aus lauter Nullen oder um ein Byte verschoben (dann steht K1s Lage in den Tasten:
     * am Gerät 5 Tasten gleichzeitig für 1 ms, 06.12.2026) -> nur Lesungen mit dem Versionsbyte der ersten Lesungen */
    if (chip[28] == 0 || (!chip_first && chip[28] != chip_ver)) return;
    erp_neu = chip[27] & 0x80;           /* Bit 47: neue Reglerdaten (wie FW 17, 0EDF) */
    chip[27] &= 0x3F;                    /* Bit 46/47 sind Flags, keine Tasten */
    if (chip_first) {
        chip_ver = chip[28];
        for (i = 0; i < 6; i++) tasten_alt[i] = chip[22 + i];
        for (i = 0; i < 11; i++) { rx_ref[i] = chip[knob_lo[i]]; ry_ref[i] = chip[knob_lo[i] + 1]; racc[i] = 0; }
        chip_first--;                    /* nach dem Init liefert der Chip ein paar Übergangswerte */
        return;
    }
    if (erp_neu)
        for (i = 0; i < 11; i++) knob(i);
    /* el_evt ist __naked: SDCC rettet um den Aufruf keine Register -> nach EL_EVT darf hier nichts mehr kommen.
     * Darum eine Taste je Lesung; weitere geänderte Tasten folgen bei den nächsten Lesungen (tasten_alt nur dieses Bit) */
    for (i = 0, b = 0; i < 6; i++) {
        neu = chip[22 + i];
        diff = neu ^ tasten_alt[i];
        for (m = 1; m; m <<= 1, b++) {
            if (!(diff & m) || b >= 42) continue;                /* unverändert / keine Taste */
            l = neu & m;
            tasten_alt[i] ^= m;
            if (seq_taste(b, l)) {                               /* vom Sequenzer verbraucht: leuchtet, solange gedrückt */
                if (!(seq_an && (b & 0xF8) == 16)) { j = tast_led[b]; led_set(j, l ? cfg[C_LED_AN] : led_host[j]); }
            } else { EL_EVT(b, l, 127); return; }
        }
        tasten_alt[i] = neu;
    }
}

/* ---------- Pads: 16-Bit-Worte im EP4-Slave-FIFO (Bit 15-12 Sensor, 11-0 Druck), CPU liest und verwirft ---------- */
#define PAD_EIN   150                    /* Schwelle Note an (Druck 0..4095, Leerlauf 0) */
#define PAD_AUS    60                    /* Schwelle Note aus (Hysterese) */
#define PAD_WARTE   5                    /* Abtastungen für den Spitzenwert (Anschlagstärke) */
#define PAD_VOLL 3200                    /* Druck für Velocity 127 */
#define PAD_LOS    45                    /* Proben (~30 ms bei ~1500/s je Pad) durchgehend unter PAD_AUS bis Note aus:
                                            nach dem Aufprall-Impuls fällt der Druck ~20 ms ab, bevor der Finger nachdrückt */
static __xdata u16 pad_spitze[16];
static __xdata u8 pad_st[16];            /* 0 aus, 1..PAD_WARTE Anschlag läuft, 0x80 an */
static __xdata u8 pad_los[16];           /* Zähler "unter Schwelle" im Zustand an */

static void pad_probe(u8 sensor, u16 druck)
{
    __xdata u8 *ps = pad_st + sensor, *pl = pad_los + sensor;
    __xdata u16 *sp = pad_spitze + sensor;
    u8 st = *ps;
    u8 pad = (u8)(((3 - (sensor >> 2)) << 2) | (sensor & 3)) + 42;   /* Sensor -> Pad 1..16 -> Element 42..57 */
    if (st == 0) {
        if (druck >= PAD_EIN) { *ps = 1; *sp = druck; }
    } else if (st & 0x80) {
        if (druck >= PAD_AUS) *pl = 0;
        else if (++*pl >= PAD_LOS) {
            *ps = 0;
            if (!seq_an) EL_EVT(pad, 0, 0);
        }
    } else {
        if (druck > *sp) *sp = druck;
        if (++st > PAD_WARTE) {
            u16 v = *sp >> 3;
            v = ((v << 7) - v) / ((u16)cfg[C_EMPF] << 2 | 1);   /* x 127 / Empfindlichkeit, ohne 32-Bit-Rechnung (Platz) */
            if (v > 127) v = 127;
            if (!v) v = 1;
            if (cfg[C_VEL]) v = cfg[C_VEL];
            *ps = 0x80;                  /* vor EL_EVT: el_evt (__naked) zerstört ps/pl in den Registern */
            *pl = 0;
            if (seq_an) seq_pad(pad - 42); else EL_EVT(pad, 1, (u8)v);
        } else {
            *ps = st;
        }
    }
}

static void pad_poll(void)
{
    u16 n, k, w;
    n = ((u16)EP4FIFOBCH << 8) | EP4FIFOBCL;
    if (n < 32) return;
    if (n > 512) n = 512;
    n &= 0xFFFE;
    for (k = 0; k < n; k += 2) {
        w = EP4FIFOBUF[k] | ((u16)EP4FIFOBUF[k + 1] << 8);
        pad_probe((u8)(w >> 12), w & 0x0FFF);
    }
    INPKTEND = 0x84;                     /* Paket verwerfen (Skip) -> Quelle schreibt weiter */
    SYNCDELAY;
}

static void chip_start(void)
{
    chip_init();
    PORTACFG |= 0x02;                          /* PA1 = INT1# */
    IT1 = 1;                                   /* Flanke */
    IE1 = 0;
    EX1 = 1;
    chip_first = 10;
    i2c_aus = 0;
}

void int1_isr(void) __interrupt(2)
{
    chip_flag = 1;
}

/* ---------- SysEx vom Editor: F0 7D 4D 31 Befehl Seite [64 Halbbytes] F7 ----------
 * Befehl 1 = Seite (0..4, je 32 Byte) der Belegung ins EEPROM schreiben und sofort übernehmen, 2 = Seite lesen.
 * Antwort auf beide: F0 7D 4D 31 02 Seite [64 Halbbytes, aus dem EEPROM gelesen] F7. Nur CFG_ADR..0x1FFF ist erreichbar. */
static u8 sxn;
static void sx_byte(u8 b) { if (b == 0xF0) sxn = 0; if (sxn < 72) sx[sxn++] = b; }

/* i2c_write(EE, sx + 4, a): Adresse (+ Daten) ans EEPROM */
static void sx_i2c(void) __naked
{
    __asm
	mov _i2c_write_PARM_3,a
	mov _i2c_write_PARM_2,#0xA4
	mov (_i2c_write_PARM_2 + 1),#0x3B
	mov (_i2c_write_PARM_2 + 2),#0x00
	mov dpl,#0x51
	ljmp _i2c_write
    __endasm;
}

/* Nachricht fertig: prüfen, ggf. Seite schreiben (Halbbytes in sx+6 an Ort und Stelle zu Bytes, davor die
 * EEPROM-Adresse in sx+4/5), dann zurücklesen (bei Schreiben auch nach cfg) und als Antwort senden (Assembler, C-Fassung 396 Byte) */
static void sx_fertig(void) __naked
{
    __asm
	sjmp 00597$
00599$:
	ret
00597$:
	mov _MPAGE,#0x3B
	mov r0,#0xA1
	movx a,@r0
	cjne a,#0x7D,00599$
	inc r0
	movx a,@r0
	cjne a,#0x4D,00599$
	inc r0
	movx a,@r0
	cjne a,#0x31,00599$
	inc r0
	movx a,@r0
	mov r6,a
	inc r0
	movx a,@r0
	add a,#0xFB
	jc 00599$
	add a,#5
	swap a
	rl a
	mov r4,a
	add a,#0x60
	movx @r0,a
	dec r0
	mov a,#0x1F
	movx @r0,a
	cjne r6,#1,00510$
	mov a,_sxn
	cjne a,#71,00599$
	mov r0,#0xA6
	mov r1,#0xA6
	mov r7,#32
00511$:
	movx a,@r0
	anl a,#0x0F
	swap a
	mov r3,a
	inc r0
	movx a,@r0
	anl a,#0x0F
	orl a,r3
	movx @r1,a
	inc r0
	inc r1
	djnz r7,00511$
	push ar4
	mov a,#34
	lcall _sx_i2c
	mov dptr,#10
	lcall _delay_ms
	mov a,#2
	lcall _sx_i2c
	pop ar4
	mov _i2c_read_PARM_2,r4
	mov (_i2c_read_PARM_2 + 1),#0x3B
	mov _i2c_read_PARM_3,#32
	mov dpl,#0x51
	lcall _i2c_read
	sjmp 00512$
00510$:
	cjne r6,#2,00599$
00512$:
	mov a,#2
	lcall _sx_i2c
	mov _i2c_read_PARM_2,#0xA6
	mov (_i2c_read_PARM_2 + 1),#0x3B
	mov _i2c_read_PARM_3,#32
	mov dpl,#0x51
	lcall _i2c_read
	mov _MPAGE,#0x3B
	mov r0,#0xC5
	mov r1,#0xE5
	mov r7,#32
00513$:
	movx a,@r0
	mov r3,a
	anl a,#0x0F
	movx @r1,a
	dec r1
	mov a,r3
	swap a
	anl a,#0x0F
	movx @r1,a
	dec r1
	dec r0
	djnz r7,00513$
	mov r0,#0xA5
	movx a,@r0
	add a,#0xA0
	swap a
	rr a
	movx @r0,a
	dec r0
	mov a,#2
	movx @r0,a
	mov r0,#0xE6
	mov a,#0xF7
	movx @r0,a
	mov r0,#0xA0
00514$:
	mov _MPAGE,#0x3B
	movx a,@r0
	mov _q_put_PARM_2,a
	inc r0
	movx a,@r0
	mov _q_put_PARM_3,a
	inc r0
	movx a,@r0
	mov _q_put_PARM_4,a
	inc r0
	mov dpl,#4
	push ar0
	lcall _q_put
	pop ar0
	cjne r0,#0xE5,00514$
	mov _MPAGE,#0x3B
	movx a,@r0
	mov _q_put_PARM_2,a
	mov _q_put_PARM_3,#0xF7
	mov _q_put_PARM_4,#0
	mov dpl,#6
	ljmp _q_put
    __endasm;
}

/* Elemente mit (Kanal<<4 | Typ) = dpl und Nummer ap1 bekommen die LED-Helligkeit ap2 (Host-Rückmeldung; Assembler) */
static void led_rueck(u8 st) __naked
{
    __asm
	mov r6,dpl
	mov r7,#0
	mov r1,#8
00520$:
	mov _MPAGE,#0x3B
	movx a,@r1
	anl a,#0xF3
	xrl a,r6
	jnz 00521$
	inc r1
	movx a,@r1
	dec r1
	cjne a,_ap1,00521$
	mov dpl,r7
	push ar1
	push ar6
	push ar7
	lcall _el_led
	mov a,dpl
	cjne a,#58,00523$
00523$:
	jnc 00522$
	mov r5,a
	add a,#_led_host
	mov dpl,a
	clr a
	addc a,#(_led_host >> 8)
	mov dph,a
	mov a,_ap2
	movx @dptr,a
	mov _led_set_PARM_2,a
	mov dpl,r5
	lcall _led_set
00522$:
	pop ar7
	pop ar6
	pop ar1
00521$:
	inc r1
	inc r1
	inc r7
	cjne r7,#58,00520$
	ret
    __endasm;
}

/* ---------- MIDI vom Host -> LEDs ---------- */
static void midi_in(__xdata u8 *p)
{
    u8 cin = p[0] & 0x0F, st = p[1], d1 = p[2], d2 = p[3], typ = 1;
    if (cin >= 4 && cin <= 7) {                  /* SysEx */
        sx_byte(st);
        if (cin != 5) sx_byte(d1);
        if (cin == 4 || cin == 7) sx_byte(d2);
        if (cin != 4) sx_fertig();
        return;
    }
    if (cin == 0x0F) { seq_clock(st); return; }   /* Echtzeit-Byte (MIDI-Clock, Start, Stop) */
    if (seq_an) return;                  /* Sequenzer-Modus: LEDs gehören dem Sequenzer */
    if (cin >= 0x08) anz_ein(p);
    d2 >>= 1;
    if (cin == 0x0B) {
        typ = 2;
        if ((st & 0x0F) + 1 == cfg[C_ROH]) {     /* Roh-LED: CC n = LED n */
            if (d1 < N_LEDS) led_host[d1] = d2;
            led_set(d1, d2);
            return;
        }
    } else if (cin != 0x09 && cin != 0x08) return;
    if ((st & 0xF0) == 0x80) d2 = 0;
    ap1 = d1; ap2 = d2;
    led_rueck((st & 0x0F) << 4 | typ);   /* dieselbe Note / derselbe CC zurück = LED des Elements */
}

static void ep2_poll(void)
{
    u16 n, i;
    if (EP2468STAT & 0x01) return;       /* EP2 leer */
    n = ((u16)EP2BCH << 8) | EP2BCL;
    for (i = 0; i + 3 < n; i += 4) midi_in(&EP2FIFOBUF[i]);
    OUTPKTEND = 0x82;                    /* Puffer freigeben (skip) */
}

/* ---------- USB ---------- */
static void display_init_pins(void);
static void disp_sel(u8 d);
static void disp_wr(u8 b);
static void disp_cmd(u8 c);
static void disp_init(u8 d);
static void disp_fill(u8 d, u8 wert);
static void ep0_ack(void) { EP0CS |= bmHSNAK; }
static void ep0_stall(void) { EP0CS |= bmEPSTALL; }

static void ep0_send(u8 n)
{
    EP0BCH = 0;
    SYNCDELAY;
    EP0BCL = n;
}

static void sud_send(u16 adr)
{
    SUDPTRH = adr >> 8;
    SYNCDELAY;
    SUDPTRL = adr & 0xFF;
}

static void reset_ep_toggles(void)
{
    TOGCTL = 0x02; TOGCTL = 0x22;        /* EP2 OUT */
    TOGCTL = 0x16; TOGCTL = 0x36;        /* EP6 IN */
}

static void arm_out(void)
{
    OUTPKTEND = 0x82; SYNCDELAY;
    OUTPKTEND = 0x82; SYNCDELAY;
}

static void get_descriptor(void)
{
    u8 typ = SETUPDAT[3], idx = SETUPDAT[2];
    u8 hs = (USBCS & bmHSM) ? 1 : 0;
    switch (typ) {
    case 1: sud_send(A_DEV); break;
    case 2: sud_send(hs ? A_CFG_HS : A_CFG_FS); break;
    case 3: if (idx < 4) sud_send(a_str[idx]); else ep0_stall(); break;
    case 6: sud_send(A_QUAL); break;
    case 7: sud_send(hs ? A_OTH_FS : A_OTH_HS); break;
    default: ep0_stall();
    }
}

static void handle_setup(void)
{
    u8 rt = SETUPDAT[0], rq = SETUPDAT[1];
    u16 wv = SETUPDAT[2] | ((u16)SETUPDAT[3] << 8);
    u8 wi = SETUPDAT[4], wl = SETUPDAT[6];

    if ((rt & 0x60) == 0x00) {                       /* Standard */
        switch (rq) {
        case 0x00: EP0BUF[0] = 0; EP0BUF[1] = 0; ep0_send(2); break;   /* GET_STATUS */
        case 0x01:                                   /* CLEAR_FEATURE */
            if ((rt & 0x1F) == 2) {
                u8 ep = wi;
                if (ep == 0x02) { EP2CS &= ~bmEPSTALL; TOGCTL = 0x02; TOGCTL = 0x22; }
                else if (ep == 0x86) { EP6CS &= ~bmEPSTALL; TOGCTL = 0x16; TOGCTL = 0x36; }
            }
            break;
        case 0x03: break;                            /* SET_FEATURE: ignorieren */
        case 0x06: get_descriptor(); break;
        case 0x08: EP0BUF[0] = configured; ep0_send(1); break;
        case 0x09:
            configured = (u8)wv;
            if (configured) { reset_ep_toggles(); qh = qt = 0; }
            break;
        case 0x0A: EP0BUF[0] = 0; ep0_send(1); break;
        case 0x0B: if (wv != 0) ep0_stall(); break;
        default: ep0_stall();
        }
    } else if ((rt & 0x60) == 0x40) {                /* Vendor: Debug */
        u8 i;
        switch (rq) {
        /* 0x51 (XDATA lesen), 0x53 (Status), 0x54, 0x55, 0x57 entfallen (Platz, ab v7) */
        case 0x56: i2c_aus = 1; break;               /* vor dem Neuladen: kein I2C mehr starten */
        case 0x58:                                   /* I2C schreiben: wValue = Adresse (7 Bit), Daten im OUT-Datenteil */
            { u8 n = 0;
              if (wl) {                              /* Datenteil annehmen (ohne Datenteil = nur Adresse, ACK-Polling) */
                  u16 t = 0;
                  EP0BCH = 0; EP0BCL = 0;
                  while ((EP0CS & 0x02) && ++t) ;
                  n = t ? EP0BCL : 0;
              }
              if (n > 64) n = 64;
              for (i = 0; i < n; i++) chip_tmp[i] = EP0BUF[i];
              i2c_letzt = i2c_write((u8)wv, chip_tmp, n); }
            break;
        case 0x59:                                   /* I2C lesen: wValue = Adresse, wLength = Anzahl */
            if (wl > 64) wl = 64;
            if (!i2c_read((u8)wv, chip_tmp, wl)) wl = 0;
            for (i = 0; i < wl; i++) EP0BUF[i] = chip_tmp[i];
            ep0_send(wl);
            break;
        case 0x5C: EP0BUF[0] = i2c_letzt; ep0_send(1); break;   /* Ergebnis des letzten 0x58 (1 = ACK) */
        default: ep0_stall();
        }
    } else {
        ep0_stall();
    }
    ep0_ack();
}

static void usb_poll(void)
{
    u8 irq = USBIRQ;
    if (irq & bmURES) { USBIRQ = bmURES; configured = 0; }
    if (irq & bmHSGRANT) USBIRQ = bmHSGRANT;
    if (irq & bmSUSP) USBIRQ = bmSUSP;
    if (irq & bmSUDAV) { USBIRQ = bmSUDAV; handle_setup(); }
}

/* ---------- Hardware-Init ---------- */
static void fifo_init(void)
{
    REVCTL = 0x03;                SYNCDELAY;
    IFCONFIG = 0xCB;              SYNCDELAY;   /* intern 48 MHz, asynchron, Slave-FIFO (Pads) */
    EP1OUTCFG = 0x00;             SYNCDELAY;
    EP1INCFG = 0x00;              SYNCDELAY;
    EP2CFG = 0xA2;                SYNCDELAY;   /* EP2 OUT bulk 512x2 */
    EP4CFG = 0xE0;                SYNCDELAY;   /* EP4 IN bulk (Pad-FIFO, nicht im Deskriptor) */
    EP6CFG = 0xE2;                SYNCDELAY;   /* EP6 IN bulk 512x2 */
    EP8CFG = 0xA0;                SYNCDELAY;
    EP2FIFOCFG = 0x00;            SYNCDELAY;
    EP4FIFOCFG = 0x05;            SYNCDELAY;   /* manuell (kein AUTOIN), ZEROLEN, 16 Bit */
    EP6FIFOCFG = 0x00;            SYNCDELAY;
    EP8FIFOCFG = 0x00;            SYNCDELAY;
    FIFORESET = 0x80;             SYNCDELAY;
    FIFORESET = 0x02;             SYNCDELAY;
    FIFORESET = 0x04;             SYNCDELAY;
    FIFORESET = 0x06;             SYNCDELAY;
    FIFORESET = 0x08;             SYNCDELAY;
    FIFORESET = 0x00;             SYNCDELAY;
    FIFOPINPOLAR = 0x3C;          SYNCDELAY;
    PINFLAGSAB = 0xBD;            SYNCDELAY;
    EP4AUTOINLENH = 0x00;         SYNCDELAY;
    EP4AUTOINLENL = 0x40;         SYNCDELAY;
    arm_out();                                 /* EP2 */
    OUTPKTEND = 0x88; SYNCDELAY;               /* EP8 wie FW 17 */
    OUTPKTEND = 0x88; SYNCDELAY;
}

static void display_init_pins(void)
{
    IOA &= ~0x80;                              /* Display-Reset */
    IOE |= 0x10; IOE |= 0x20; IOE |= 0x40;
    delay_ms(2);
    IOA |= 0x80;
    IOE |= 0x08;
    delay_ms(10);
}

/* ---------- Displays (2 x ST7529-artig, 255x64, 2 Byte = 3 Pixel) ----------
 * 8080-Bus wie FW 17 (Routine 1182): Daten auf Port C, IOE.5 = WR (steigende Flanke übernimmt),
 * IOE.4 = A0 (0 Befehl, 1 Daten), IOE.7 = Auswahl (1 = Display 0, 0 = Display 1).
 * Init-Folge wie die offene Bibliothek cabl (MaschineMK1.cpp). */
static void disp_sel(u8 d) { if (d) IOE &= ~0x80; else IOE |= 0x80; }
static void disp_wr(u8 b) { IOC = b; IOE &= ~0x20; IOE |= 0x20; }
static void disp_cmd(u8 c) { IOE &= ~0x10; disp_wr(c); IOE |= 0x10; }

/* [n][Befehl][n-1 Parameter] ..., 0xFF = 20 ms warten, 0 = Ende */
static __code const u8 disp_tab[] = {
    1, 0x30,  4, 0xCA, 0x04, 0x0F, 0x00,  0xFF,
    2, 0xBB, 0x00,  1, 0xD1,  1, 0x94,  3, 0x81, 0x1E, 0x02,  0xFF,
    2, 0x20, 0x08,  0xFF,  2, 0x20, 0x0B,  0xFF,
    1, 0xA6,  1, 0x31,  4, 0x32, 0x00, 0x00, 0x05,  1, 0x34,  1, 0x30,
    4, 0xBC, 0x00, 0x01, 0x02,  1, 0x25,  0xFF,  1, 0xAF,  0xFF,
    4, 0xBC, 0x02, 0x01, 0x01,  1, 0xA7,  3, 0x81, 0x25, 0x02,  0   /* A7 = invers: heller Grund, dunkle Schrift (am Gerät gewählt) */
};

static void disp_init(u8 d)
{
    __code const u8 *p = disp_tab;
    u8 n;
    disp_sel(d);
    while ((n = *p++) != 0) {
        if (n == 0xFF) { delay_ms(20); continue; }
        disp_cmd(*p++);
        while (--n) disp_wr(*p++);
    }
}

static void disp_win(u8 z0, u8 z1, u8 s0, u8 s1)
{
    disp_cmd(0x75); disp_wr(z0); disp_wr(z1);           /* Zeilen */
    disp_cmd(0x15); disp_wr(s0); disp_wr(s1);           /* Spalten (je 3 Pixel) */
    disp_cmd(0x5C);                                     /* RAM schreiben */
}

/* ganzes Bild mit einem Bytewert füllen */
static void disp_fill(u8 d, u8 wert)
{
    u16 n;
    disp_sel(d);
    disp_win(0, 63, 0, 84);
    for (n = 0; n < 64 * 170; n++) disp_wr(wert);
}

/* ---------- Live-Anzeige ----------
 * Links großes Raster 21 x 4 Zeichen (Schrift doppelt: 12 x 16 Pixel = 4 Spaltenadressen), rechts kleines 42 x 8 (6 x 8 Pixel).
 * want[] = gewünschter Inhalt, shown[] = schon gezeichnet. Die Hauptschleife zeichnet je Durchlauf höchstens
 * ein geändertes Zeichen (anz_step), damit Pads und USB nicht warten. Zeichen 0x80+k = Balkenstück, k Zeilen von unten. */
#include "font.h"
#define ANZ_N (84 + 336)
#define W(d, l, c) (want + ((d) ? 84 + (l) * 42 : (l) * 21) + (c))
static __xdata u8 want[ANZ_N], shown[ANZ_N];
static u16 anz_pos = ANZ_N - 1;
static u8 anz_c = 41, anz_l = 7, anz_d = 1;

static void t_str(__xdata u8 *p, __code const char *s) { while (*s) *p++ = *s++; }
static void t_num(__xdata u8 *p, u8 v)
{
    p[2] = '0' + v % 10; v /= 10;
    p[1] = v ? '0' + v % 10 : ' ';
    p[0] = v >= 10 ? '0' + v / 10 : ' ';
}
static void t_hex(__xdata u8 *p, u8 v)
{
    static __code const char h[] = "0123456789ABCDEF";
    p[0] = h[v >> 4]; p[1] = h[v & 15];
}

/* 3 Pixel (Bit 2 = links) als 2 Byte im 2B3P-Format */
static void disp_px3(u8 m)
{
    disp_wr(((m & 4) ? 0xF8 : 0) | ((m & 2) ? 0x07 : 0));
    disp_wr(((m & 2) ? 0xE0 : 0) | ((m & 1) ? 0x1F : 0));
}

static void disp_cell(u8 c)
{
    u8 gross = !anz_d, sh = gross + 1, h = 8 << gross, y, gy, x, z, s;
    u16 m;
    __code const u8 *g = font + (u8)(c - 0x20) + ((u16)(u8)(c - 0x20) << 2);   /* x 5 ohne Multiplikation */
    z = anz_l * h; s = anz_c << sh;
    disp_sel(anz_d);
    disp_win(z, z + h - 1, s, s + (gross ? 3 : 1));
    for (y = 0; y < h; y++) {
        gy = y >> gross;
        m = 0;
        if (c & 0x80) { if (y >= 8 - (c & 0x7F)) m = 0x3F; }
        else if (gy < 7 && c >= 0x20 && c < 0x60) {
            for (x = 0; x < 5; x++) { m <<= sh; if (g[x] & (1 << gy)) m |= sh | 1; }   /* groß: jeder Punkt 2 breit */
            m <<= sh;
        }
        if (gross) { disp_px3(m >> 9); disp_px3(m >> 6); }
        disp_px3(m >> 3); disp_px3(m);
    }
}

static void anz_step(void)
{
    u8 n, c;
    for (n = 0; n < 24; n++) {
        if (++anz_c == (anz_d ? 42 : 21)) { anz_c = 0; if (++anz_l == (anz_d ? 8 : 4)) { anz_l = 0; anz_d ^= 1; } }
        if (++anz_pos == ANZ_N) anz_pos = 0;
        c = want[anz_pos];
        if (c != shown[anz_pos]) { shown[anz_pos] = c; disp_cell(c); return; }
    }
}

/* Regler k: 0..7 Balken rechts (Zahl Zeile 0, Balken Zeile 1..6), 8..10 Zahl links */
static __code const u8 knob_pos[3] = { 3, 10, 16 };
static void anz_knob(u8 k)
{
    __xdata u8 *p;
    u8 r, f, lvl = kv[k];
    if (seq_an) return;
    if (k >= 8) { t_num(W(0, 2, 0) + knob_pos[k - 8], lvl); return; }
    p = W(1, 0, 1) + k + (k << 2);
    t_num(p, lvl);
    lvl = (lvl >> 2) + (lvl >> 3);             /* 0..46 */
    p += 6 * 42;                               /* unterste Balkenzeile */
    for (r = 0; r < 6; r++) {
        f = lvl >= 8 ? 8 : lvl;
        lvl -= f;
        f |= 0x80;
        p[0] = f; p[1] = f; p[2] = f; p[3] = f;
        p -= 42;
    }
}

/* Taste (0..41) oder Pad (42..57) gedrückt (ap1 != 0) / losgelassen, Velocity ap2 -> MIDI nach der Belegung (Umschalter:
 * nur Drücken zählt, Zustand in tgl), LED (Taste: Helligkeit cfg[C_LED_AN], Pad: Velocity/2; aus = Host-Wert), Anzeige.
 * Assembler (C-Fassung war 279 Byte); Anzeigeadressen: W(0,1,15) = want+36, W(0,0,4) = +4, W(0,0,14) = +14, W(0,1,4) = +25 */
__code const u8 typ_st[4] = { 0, 0x90, 0xB0, 0xC0 };   /* Statusbyte je Typ (nicht static: nur aus Assembler benutzt) */
static void el_evt(u8 i) __naked
{
    __asm
	mov r7,dpl
	mov a,r7
	add a,r7
	add a,#8
	mov r1,a
	mov _MPAGE,#0x3B
	movx a,@r1
	mov r6,a
	inc r1
	movx a,@r1
	mov r5,a
	mov a,r6
	jnb acc.2,00530$
	mov a,_ap1
	jnz 00528$
	ret
00528$:
	mov a,r7
	rr a
	rr a
	rr a
	anl a,#0x1F
	add a,#0xE8
	mov r0,a
	mov a,r7
	anl a,#7
	inc a
	mov r2,a
	mov a,#0x80
00529$:
	rl a
	djnz r2,00529$
	mov r2,a
	movx a,@r0
	xrl a,r2
	movx @r0,a
	anl a,r2
	mov _ap1,a
00530$:
	mov a,_ap1
	jnz 00531$
	mov _ap2,a
00531$:
	mov a,r6
	anl a,#3
	jz 00535$
	mov dptr,#_typ_st
	movc a,@a+dptr
	mov r3,_ap1
	cjne a,#0x90,00532$
	cjne r3,#0,00533$
	mov a,#0x80
	sjmp 00533$
00532$:
	cjne a,#0xC0,00533$
	cjne r3,#0,00533$
	sjmp 00535$
00533$:
	mov r4,a
	mov _q_put_PARM_4,_ap2
	cjne a,#0xC0,00526$
	mov _q_put_PARM_4,#0
00526$:
	swap a
	anl a,#0x0F
	mov dpl,a
	mov a,r6
	swap a
	anl a,#0x0F
	orl a,r4
	mov _q_put_PARM_2,a
	mov _q_put_PARM_3,r5
	push ar5
	push ar7
	lcall _q_put
	pop ar7
	pop ar5
00535$:
	mov dpl,r7
	push ar5
	push ar7
	lcall _el_led
	pop ar7
	pop ar5
	mov r4,dpl
	mov a,_ap1
	jz 00536$
	cjne r7,#42,00537$
00537$:
	jnc 00538$
	mov _MPAGE,#0x3B
	mov r0,#4
	movx a,@r0
	sjmp 00540$
00538$:
	mov a,_ap2
	clr c
	rrc a
	sjmp 00540$
00536$:
	mov a,r4
	add a,#_led_host
	mov dpl,a
	clr a
	addc a,#(_led_host >> 8)
	mov dph,a
	movx a,@dptr
00540$:
	mov _led_set_PARM_2,a
	mov dpl,r4
	push ar5
	push ar7
	lcall _led_set
	pop ar7
	pop ar5
	mov a,_ap1
	jz 00539$
	cjne r7,#42,00541$
00541$:
	jnc 00542$
	mov _t_num_PARM_2,r7
	mov dptr,#(_want + 36)
	ljmp _t_num
00542$:
	mov a,r7
	add a,#0xD7
	mov _t_num_PARM_2,a
	mov dptr,#(_want + 4)
	push ar5
	lcall _t_num
	pop ar5
	mov _t_num_PARM_2,r5
	mov dptr,#(_want + 14)
	lcall _t_num
	mov _t_num_PARM_2,_ap2
	mov dptr,#(_want + 25)
	ljmp _t_num
00539$:
	ret
    __endasm;
}

/* letzte MIDI-Nachricht vom Host */
static void anz_ein(__xdata u8 *p)
{
    __xdata u8 *z = W(0, 3, 9);
    if (seq_an) return;
    t_hex(z, p[1]); t_hex(z + 3, p[2]); t_hex(z + 6, p[3]);
}

static void anz_init(void)               /* Grundbild; shown[] bleibt (zeigt, was wirklich auf dem Display steht) */
{
    __xdata u8 *p = want;
    u16 i;
    u8 k;
    for (i = 0; i < ANZ_N; i++) *p++ = ' ';
    if (seq_an) return;                    /* Sequenzer-Bild schreibt seq_modus */
    t_str(W(0, 0, 0), "PAD ---  NOTE ---");
    t_str(W(0, 1, 0), "VEL ---  TASTE ---");
    t_str(W(0, 2, 0), "VOL    TMP    SW");
    t_str(W(0, 3, 0), "MIDI EIN -- -- --");
    p = W(1, 7, 2);
    for (k = 0; k < 11; k++) {
        anz_knob(k);
        if (k < 8) { p[0] = 'K'; p[1] = '1' + k; p += 5; }
    }
}

/* ---------- Sequenzer: 16 Spuren x 16 Schritte, 8 Patterns (nach dem Vorbild der Mikro-MK2-Planung) ----------
 * Spur n spielt Note 35+n (wie Pad n), Kanal 1. SHIFT + STEP schaltet Controller- <-> Sequenzer-Modus; der Sequenzer
 * läuft im Controller-Modus weiter. Im Sequenzer-Modus: Pad = Schritt der gewählten Spur an/aus, SELECT + Pad = Spur wählen
 * (Vorhören), ERASE + Pad = Spur löschen, MUTE + Pad = Spur stumm, Group A-H = Pattern (Wechsel am Taktende),
 * PLAY = Start/Stop, RESTART = von vorn, STEP </> = Spur -/+, Tempo-/Swing-Regler = Tempo 40-250 / Swing 0-50 %.
 * MIDI-Clock vom Host (F8/FA/FB/FC) hat Vorrang vor dem eigenen Takt. Patterns liegen nur im RAM. */
#define T_MUTE 0
#define T_SELECT 2
#define T_ERASE 10
#define T_SHIFT 11
#define T_STEP_R 13
#define T_STEP_L 14
#define T_RESTART 15
#define T_STEP 31
#define T_PLAY 41
static __code const u8 grp_bit[8] = { 23, 22, 21, 20, 16, 17, 18, 19 };
static __code const u8 grp_led[8] = { 39, 38, 35, 34, 37, 36, 33, 32 };

static __xdata u16 pat[8][16];           /* Bit s = Schritt s */
static __xdata u16 stumm, klingt;
static __xdata u8 pad_hell[16], grp_hell[8];
static u8 laeuft, schritt, spur, pnr, pneu, bpm = 120, swing, clk, ext, ms_alt;
static u16 slen, sdelta, sms;
static volatile u8 ms_isr;

void t0_isr(void) __interrupt(1)
{
    TH0 = (u8)((65536 - 4000) >> 8);     /* 1 ms bei 48 MHz / 12 */
    TL0 = (u8)(65536 - 4000);
    ms_isr++;
}

static u8 gehalten(u8 b) { return tasten_alt[b >> 3] & (1 << (b & 7)); }

static void seq_len(void)
{
    u8 i;
    slen = 15000u / bpm;                  /* Sechzehntel in ms */
    sdelta = 0;
    for (i = swing; i; i--) sdelta += slen;   /* slen * swing ohne Multiplikation (Platz) */
    sdelta /= 100;
}

static void seq_noten_aus(void)
{
    u8 t;
    u16 b = 1;
    for (t = 36; t < 52; t++, b <<= 1)
        if (klingt & b) q_put(0x08, 0x80, t, 0);
    klingt = 0;
}

static void seq_led(void)
{
    u8 s, v;
    u16 b = 1, m = pat[pnr][spur];
    for (s = 0; s < 16; s++, b <<= 1) {
        v = (m & b) ? 12 : 0;
        if (laeuft && s == schritt) v = 63;
        if (!seq_an) v = led_host[pad_led[s]];
        if (v != pad_hell[s]) { pad_hell[s] = v; led_set(pad_led[s], v); }
    }
    for (s = 0; s < 8; s++) {
        v = seq_an ? (s == pnr ? 63 : (s == pneu ? 12 : 0)) : led_host[grp_led[s]];
        if (v != grp_hell[s]) { grp_hell[s] = v; led_set(grp_led[s], v); }
    }
}

/* Anzeige im Sequenzer-Modus: links groß, rechts die 16 Schritte der Spur mit Laufmarke */
static void seq_anz(void)
{
    u8 s, c;
    u16 b = 1, m = pat[pnr][spur];
    __xdata u8 *p;
    if (!seq_an) return;
    *W(0, 0, 15) = 'A' + pnr;
    t_num(W(0, 1, 4), spur + 1); t_num(W(0, 1, 13), spur + 36);
    *W(0, 1, 20) = (stumm & (1u << spur)) ? 'M' : ' ';
    if (ext) t_str(W(0, 2, 5), "EXT"); else t_num(W(0, 2, 5), bpm);
    t_num(W(0, 2, 13), swing);
    t_str(W(0, 3, 0), laeuft ? "PLAY" : "STOP");
    t_num(W(0, 3, 15), schritt + 1);
    for (s = 0; s < 16; s++, b <<= 1) {
        p = W(1, 2, 2) + s * 2 + (s >> 2);
        c = (m & b) ? 0x88 : ' ';
        p[0] = c; p[42] = c; p[84] = c;
        p[126] = c == ' ' ? 0x81 : c;
        p[168] = (laeuft && s == schritt) ? '^' : ' ';
    }
}

static void seq_zeigen(void) { seq_led(); seq_anz(); }

static void seq_weiter(void)
{
    u8 t;
    u16 b = 1, m;
    schritt = (schritt + 1) & 15;
    if (!schritt) pnr = pneu;            /* Pattern-Wechsel am Taktende */
    sms = 0;
    seq_noten_aus();
    m = 1u << schritt;
    for (t = 0; t < 16; t++, b <<= 1)
        if ((pat[pnr][t] & m) && !(stumm & b)) { q_put(0x09, 0x90, t + 36, 100); klingt |= b; }
    seq_zeigen();
}

static void seq_start(void) { laeuft = 1; schritt = 15; clk = 5; seq_weiter(); }
static void seq_stop(void) { laeuft = 0; seq_noten_aus(); seq_zeigen(); }

static void seq_tick(void)
{
    while (ms_alt != ms_isr) {
        ms_alt++;
        if (ext && !--ext) seq_anz();
        if (!laeuft || ext) continue;
        if (++sms >= ((schritt & 1) ? slen - sdelta : slen + sdelta)) seq_weiter();
        else if (sms == slen >> 1) seq_noten_aus();
    }
}

/* MIDI-Echtzeit vom Host: 6 Clocks je Sechzehntel */
static void seq_clock(u8 st)
{
    if (st == 0xF8) {
        if (!ext) { ext = 250; seq_anz(); }
        ext = 250;                       /* 250 ms ohne Clock -> wieder eigener Takt */
        if (!laeuft) return;
        if (++clk >= 6) { clk = 0; seq_weiter(); }
        else if (clk == 3) seq_noten_aus();
    } else if (st == 0xFA) { ext = 250; laeuft = 1; schritt = 15; clk = 5; }
    else if (st == 0xFB) laeuft = 1;
    else if (st == 0xFC) seq_stop();
}

static void anz_init(void);
static void seq_modus(u8 an)
{
    u8 t;
    for (t = 36; t < 52; t++) q_put(0x08, 0x80, t, 0);   /* keine hängenden Pad-/Sequenzer-Noten */
    klingt = 0;
    seq_an = an;
    if (an) EL_EVT(T_SHIFT, 0, 0);                        /* SHIFT ging im Controller-Modus als Note an raus */
    anz_init();                                           /* ab hier seq_an statt an: el_evt (__naked) zerstört r7 */
    if (seq_an) {
        t_str(W(0, 0, 0), "SEQUENZER  PAT");
        t_str(W(0, 1, 0), "SPUR     NOTE");
        t_str(W(0, 2, 0), "TEMPO     SW");
        t_str(W(0, 3, 0), "STOP    SCHRITT");
    }
    for (t = 0; t < 16; t++) pad_hell[t] = 0xFF;   /* LEDs neu setzen (der Host kann sie verändert haben) */
    for (t = 0; t < 8; t++) grp_hell[t] = 0xFF;
    seq_zeigen();
}

/* Taste: 1 = vom Sequenzer verbraucht (geht nicht als MIDI raus) */
static u8 seq_taste(u8 b, u8 an)
{
    u8 i;
    if (b == T_STEP && gehalten(T_SHIFT)) { if (an) seq_modus(!seq_an); return 1; }
    if (!seq_an) return 0;
    if (!an) return 1;
    if (b == T_PLAY) { if (laeuft) seq_stop(); else seq_start(); return 1; }
    if (b == T_RESTART) { seq_start(); return 1; }
    if (b == T_STEP_L) spur = (spur - 1) & 15;
    else if (b == T_STEP_R) spur = (spur + 1) & 15;
    else for (i = 0; i < 8; i++) if (b == grp_bit[i]) { pneu = i; if (!laeuft) pnr = i; }
    seq_zeigen();
    return 1;
}

static void seq_pad(u8 p)
{
    u16 b = 1u << p;
    if (gehalten(T_SELECT)) { spur = p; q_put(0x09, 0x90, p + 36, 100); q_put(0x08, 0x80, p + 36, 0); }
    else if (gehalten(T_ERASE)) pat[pnr][p] = 0;
    else if (gehalten(T_MUTE)) stumm ^= b;
    else pat[pnr][spur] ^= b;
    seq_zeigen();
}

static void seq_regler(u8 k, s16 d)
{
    s16 v = (k == 9 ? bpm : swing) + d;
    if (k == 9) { if (v < 40) v = 40; if (v > 250) v = 250; bpm = (u8)v; }
    else { if (v < 0) v = 0; if (v > 50) v = 50; swing = (u8)v; }
    seq_len();
    seq_anz();
}

/* Startbild: links „Maschine“, rechts „Re:Connect“ in eigener Schrift (tools/gen_splash.py, tools/eigenschrift.py).
 * Das Bild liegt in halber Auflösung vor; jedes Pixel wird 2 x 2 gezeichnet, Wörter mittig. */
#include "splash.h"
/* 3 Pixel abc -> 6 Pixel aabbcc als zwei Gruppen (hohes Halbbyte aab, niedriges bcc) */
static __code const u8 spl_dbl[8] = { 0x00, 0x03, 0x14, 0x17, 0x60, 0x63, 0x74, 0x77 };
static void spl_wort(u8 d, __code const u8 *q, u8 g, u8 hb, u8 h)
{
    u8 y, n, b, z0 = 32 - h, c0 = 42 - g;
    __code const u8 *p;
    disp_sel(d);
    disp_win(z0, z0 + 2 * h - 1, c0, c0 + 2 * g - 1);
    for (y = 0; y < 2 * h; y++) {
        p = q + (y >> 2);
        for (n = g; n; n--) {
            b = *p; p += hb;
            if (!(y & 2)) b >>= 4;
            b = spl_dbl[b & 7];
            disp_px3(b >> 4); disp_px3(b);
        }
    }
}

static void startbild(void)
{
    spl_wort(0, spl_bm + SPL0_OFS, SPL0_G, SPL0_HB, SPL0_H);
    spl_wort(1, spl_bm + SPL1_OFS, SPL1_G, SPL1_HB, SPL1_H);
    delay_ms(2500);
    disp_fill(0, 0);
    disp_fill(1, 0);
}

static void renumerate(void)
{
    USBCS |= bmDISCON;
    startbild();                               /* steht in der Abmeldezeit */
    delay_ms(300);
    USBIRQ = 0xFF;
    EPIRQ = 0xFF;
    EXIF &= ~0x10;
    USBCS |= bmRENUM;
    USBCS &= ~bmDISCON;
}

/* Umschalter aus; Belegung aus dem EEPROM; fehlt sie (Prüfsumme/Kennung falsch), gilt die Standardbelegung (wie bis v6):
 * Tasten Kanal 2, Note = Tastenbit; Pads Kanal 1, Note 36..51; Regler Kanal 1, CC 20..30 relativ (Assembler) */
__code const u8 cfg_kopf[8] = { 'M', 1, 0, 100, 63, 0, 63, 3 };   /* Kopf der Standardbelegung (nur aus Assembler benutzt) */
static void cfg_laden(void) __naked
{
    __asm
	mov _MPAGE,#0x3B
	mov r0,#0xE8
	clr a
00509$:
	movx @r0,a
	inc r0
	cjne r0,#0xF0,00509$
	mov r0,#0xA4
	mov a,#0x1F
	movx @r0,a
	inc r0
	mov a,#0x60
	movx @r0,a
	mov a,#2
	lcall _sx_i2c
	mov a,dpl
	jz 00501$
	mov _i2c_read_PARM_2,#_cfg
	mov (_i2c_read_PARM_2 + 1),#(_cfg >> 8)
	mov _i2c_read_PARM_3,#160
	mov dpl,#0x51
	lcall _i2c_read
	mov a,dpl
	jz 00501$
	mov _MPAGE,#0x3B
	clr a
	mov r0,a
	mov r2,a
00502$:
	movx a,@r0
	add a,r2
	mov r2,a
	inc r0
	cjne r0,#160,00502$
	jnz 00501$
	mov r0,a
	movx a,@r0
	cjne a,#0x4D,00501$
	inc r0
	movx a,@r0
	cjne a,#1,00501$
	ret
00501$:
	mov _MPAGE,#0x3B
	mov dptr,#_cfg_kopf
	mov r0,#0
00503$:
	mov a,r0
	movc a,@a+dptr
	movx @r0,a
	inc r0
	cjne r0,#8,00503$
	mov r7,#0
00504$:
	mov a,r7
	mov r6,#0x11
	mov r5,a
	cjne a,#42,00505$
00505$:
	jc 00507$
	mov r6,#0x01
	add a,#0xFA
	mov r5,a
	cjne r7,#58,00506$
00506$:
	jc 00507$
	mov a,r7
	add a,#0xDA
	mov r5,a
00507$:
	mov a,r6
	movx @r0,a
	inc r0
	mov a,r5
	movx @r0,a
	inc r0
	inc r7
	cjne r7,#69,00504$
	clr a
00508$:
	movx @r0,a
	inc r0
	cjne r0,#160,00508$
	ret
    __endasm;
}

#ifndef SIMTEST
void main(void)
{
    u8 letzter_frame = 0, t20 = 0;
    u16 i;

    delay_ms(2);                               /* laufendes I2C-Byte der Vorgänger-Firmware abwarten */
    i2c_recover();
    OEA = 0x88; OEC = 0xFF; OED = 0xFF; OEE = 0xFF;
    IOE &= ~0x03;
    EA = 0;
    CPUCS = 0x12;                              /* 48 MHz, CLKOUT an (wie FW 17) */
    I2CTL = 0x00;                              /* 100 kHz! Der Zweit-Chip blockiert bei 400 kHz den Bus (EEPROM-Boot stellt 400 ein) */
    INTSETUP = 0;
    USBIE = 0;
    EPIE = 0;
    desc_init();
    cfg_laden();
    fifo_init();
    display_init_pins();
    for (letzter_frame = 0; letzter_frame < N_LEDS - 1; letzter_frame++) led_set(letzter_frame, led_host[letzter_frame] = cfg[C_LED_AUS]);
    for (letzter_frame = 0; letzter_frame < 2; letzter_frame++) {
        disp_init(letzter_frame);
        disp_fill(letzter_frame, 0);               /* leer */
    }
    for (i = 0; i < ANZ_N; i++) { shown[i] = ' '; }  /* Displays sind leer */
    for (i = 0; i < 11; i++) kv[i] = 64;
    anz_init();
    seq_len();
    TMOD = (TMOD & 0xF0) | 0x01;               /* Timer 0: 16 Bit, 1-ms-Takt für den Sequenzer */
    TH0 = (u8)((65536 - 4000) >> 8); TL0 = (u8)(65536 - 4000);
    ET0 = 1; TR0 = 1;
    led_set(57, cfg[C_DISP]);                      /* Display-Beleuchtung (beide; LED 56 = Note Repeat, am Gerät geprüft) */
    letzter_frame = 0;
    renumerate();
    EA = 1;
    chip_start();

    for (;;) {
        usb_poll();
        if (chip_flag && !i2c_aus) { chip_flag = 0; chip_poll(); }
        if (USBFRAMEL != letzter_frame) {      /* ~1 ms */
            letzter_frame = USBFRAMEL;
            if (++t20 >= 20) { t20 = 0; if (!i2c_aus) chip_poll(); }   /* Rückfall, falls INT1 verpasst */
        }
        if (configured) ep2_poll();
        pad_poll();
        midi_flush();
        seq_tick();
        anz_step();
    }
}
#endif
