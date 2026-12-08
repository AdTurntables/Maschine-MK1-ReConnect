/* Simulator-Test der v7-Routinen (Belegung, SysEx, Regler) in ucsim_51 – nur für tests/simtest_v7.py, nie aufs Gerät.
 * Bindet main.c mit SIMTEST ein: EEPROM = ee_sim (0x8000), LEDs = led_sim (0x7000), MPAGE = P2.
 * Ergebnisse landen in erg (0x6000), das Prüfskript liest sie aus und vergleicht mit dem erwarteten Verhalten. */
#define SIMTEST
#include "main.c"

static __xdata __at(0x6000) u8 erg[2048];
static __xdata u8 pk[4];

static void paket(u8 b0, u8 b1, u8 b2, u8 b3) { pk[0] = b0; pk[1] = b1; pk[2] = b2; pk[3] = b3; midi_in(pk); }

/* SysEx F0 7D 4D 31 cmd seite [Halbbytes von 32 Byte ab wert, je +1] F7 als USB-MIDI-Pakete */
static __xdata u8 msg[80];
static void sysex(u8 cmd, u8 seite, u8 mit_daten, u8 wert)
{
    u8 n = 0, i;
    msg[n++] = 0xF0; msg[n++] = 0x7D; msg[n++] = 0x4D; msg[n++] = 0x31; msg[n++] = cmd; msg[n++] = seite;
    if (mit_daten)
        for (i = 0; i < 32; i++, wert++) { msg[n++] = wert >> 4; msg[n++] = wert & 15; }
    msg[n++] = 0xF7;
    for (i = 0; n - i > 3; i += 3) paket(0x04, msg[i], msg[i + 1], msg[i + 2]);
    n -= i;
    paket(n == 1 ? 0x05 : n == 2 ? 0x06 : 0x07, msg[i], n > 1 ? msg[i + 1] : 0, n > 2 ? msg[i + 2] : 0);
}

static void q_sichern(u16 ab)
{
    u16 i;
    for (i = 0; i < 256; i++) erg[ab + i] = q[i];
    erg[ab + 255] = qh;                  /* letzter Platz: Füllstand (höchstens 63 Pakete, Platz 255 nie benutzt) */
    qh = qt = 0;
}

void sim_ende(void) { for (;;) ; }

void main(void)
{
    u16 i;
    u8 s;
    configured = 1;
    for (i = 0; i < 8192; i++) ee_sim[i] = 0xFF;
    cfg_laden();                                       /* EEPROM leer -> Standardbelegung */
    for (i = 0; i < 160; i++) erg[256 + i] = cfg[i];
    for (i = 0; i < 11; i++) kv[i] = 64;

    EL_EVT(0, 1, 127); EL_EVT(0, 0, 0);                /* MUTE: Kanal 2 Note 0 */
    EL_EVT(42, 1, 100); erg[420] = led_sim[3];         /* Pad 1: Kanal 1 Note 36, LED 3 = 50 */
    EL_EVT(42, 0, 0); erg[421] = led_sim[3];
    cfg[C_EL + 10] = 0x36; cfg[C_EL + 11] = 70;        /* Taste 5: CC 70, Umschalter, Kanal 4 */
    EL_EVT(5, 1, 127); EL_EVT(5, 0, 0); erg[422] = led_sim[21];
    EL_EVT(5, 1, 127); EL_EVT(5, 0, 0); erg[423] = led_sim[21];
    cfg[C_EL + 12] = 0x03; cfg[C_EL + 13] = 5;         /* Taste 6: Programmwechsel 5, Kanal 1 */
    EL_EVT(6, 1, 127); EL_EVT(6, 0, 0);
    cfg[C_EL + 14] = 0x00;                             /* Taste 7: aus */
    EL_EVT(7, 1, 127); EL_EVT(7, 0, 0);
    ap1 = 2; knob_aus(0);                              /* K1 relativ +2 */
    cfg[C_KNOB + 2] = 0x22; ap1 = 3; knob_aus(1);      /* K2 absolut, Kanal 3: 67 */
    cfg[C_KNOB + 4] = 0x03; ap1 = 0xFF; knob_aus(2);   /* K3 Zweierkomplement -1 */
    ap1 = 100; knob_aus(1);                            /* K2 absolut: 127 (Grenze) */
    cfg[C_KNOB + 6] = 0x02; ap1 = (u8)-70; knob_aus(3);   /* K4 absolut: 0 (Grenze) */
    cfg[C_KNOB + 8] = 0x00; ap1 = 5; knob_aus(4);      /* K5 aus: nichts senden, Wert zählt */
    for (i = 0; i < 11; i++) erg[424 + i] = kv[i];
    paket(0x09, 0x91, 0x00, 100); erg[435] = led_sim[16];   /* Host: Kanal 2 Note 0 -> MUTE-LED 50 */
    paket(0x0B, 0xB2, 57, 20); erg[436] = led_sim[57];      /* Roh-LED Kanal 3 */
    paket(0x09, 0x90, 36, 0x7F); erg[437] = led_sim[3];     /* Pad-1-LED 63 */
    paket(0x08, 0x80, 36, 0x40); erg[438] = led_sim[3];     /* Note aus -> 0 */
    paket(0x0B, 0xB3, 70, 0x7F); erg[439] = led_sim[21];    /* CC 70 Kanal 4 -> LED der Taste 5 */
    q_sichern(0);

    sysex(1, 1, 1, 0x10);                              /* Seite 1 schreiben: 0x10..0x2F */
    sysex(2, 4, 0, 0);                                 /* Seite 4 lesen */
    sysex(2, 5, 0, 0);                                 /* Seite 5 gibt es nicht: keine Antwort */
    sysex(1, 5, 1, 0x40);                              /* Seite 5 schreiben: abgelehnt */
    paket(0x04, 0xF0, 0x7D, 0x4D); paket(0x06, 0x32, 0xF7, 0);   /* fremde Kennung: nichts */
    q_sichern(512);
    for (i = 0; i < 160; i++) erg[1024 + i] = ee_sim[0x1F60 + i];
    for (i = 0; i < 32; i++) erg[1184 + i] = cfg[32 + i];

    /* gültige Belegung im EEPROM: Standard, Pad 1 = Note 60 Kanal 10, Prüfsumme -> cfg_laden übernimmt sie */
    for (i = 0; i < 160; i++) ee_sim[0x1F60 + i] = erg[256 + i];
    ee_sim[0x1F60 + C_EL + 84] = 0x91; ee_sim[0x1F60 + C_EL + 85] = 60;
    for (i = 0, s = 0; i < 159; i++) s += ee_sim[0x1F60 + i];
    ee_sim[0x1F60 + 159] = -s;
    cfg_laden();
    for (i = 0; i < 160; i++) erg[768 + i] = cfg[i];
    ee_sim[0x1F60 + 20] ^= 1;                          /* ein Bit kippen -> Standard */
    cfg_laden();
    erg[930] = cfg[C_EL + 84]; erg[931] = cfg[C_EL + 85];

    /* echte Aufrufwege (Fehler 06.12.: el_evt ist __naked, SDCC rettet davor keine Register -> pad_probe schrieb den
     * Pad-Zustand ins Leere, alle Pads lösten dauernd aus): Pad über pad_probe, Tasten über chip_poll, seq_modus */
    qh = qt = 0;
    cfg[C_VEL] = 99;                                   /* feste Velocity: Erwartung unabhängig von der Empfindlichkeit */
    for (i = 0; i < 20; i++) pad_probe(12, 300);       /* Sensor 12 = Pad 1: genau ein Note an */
    erg[1272] = pad_st[12];
    for (i = 0; i < 60; i++) pad_probe(12, 0);         /* losgelassen: genau ein Note aus */
    for (i = 0; i < 20; i++) pad_probe(12, 0);
    erg[1273] = pad_st[12];
    for (i = 0; i < 29; i++) chip_sim[i] = 0;
    chip_sim[28] = 0x11;                               /* Versionsbyte */
    chip_poll();                                       /* erste Lesung: nur Ausgangslage */
    chip_poll();                                       /* nichts gedrückt: nichts */
    chip_sim[22] = 0x03;                               /* Taste 0 und 1 gleichzeitig */
    chip_poll(); chip_poll(); chip_poll(); chip_poll();   /* zwei Note an, dann nichts mehr */
    chip_sim[22] = 0;
    chip_poll(); chip_poll(); chip_poll();             /* zwei Note aus */
    erg[1274] = tasten_alt[0];
    q_sichern(1280);
    seq_modus(1); erg[1275] = seq_an; erg[1276] = qh;  /* 16 Noten aus + SHIFT aus */
    qh = qt = 0;
    seq_modus(0); erg[1277] = seq_an; erg[1278] = qh;  /* 16 Noten aus */
    qh = qt = 0;
    sim_ende();
}
