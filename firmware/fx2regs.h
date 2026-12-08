/* Cypress FX2LP – benötigte Register (nach Cypress-Datenblatt/TRM), für SDCC mcs51 */
#ifndef FX2REGS_H
#define FX2REGS_H

#define XREG(a) (*(volatile __xdata unsigned char *)(a))

/* SFR */
__sfr __at(0x80) IOA;
__sfr __at(0x81) SP;
__sfr __at(0x82) DPL;
__sfr __at(0x83) DPH;
__sfr __at(0x86) DPS;
__sfr __at(0x87) PCON;
__sfr __at(0x88) TCON;
__sfr __at(0x89) TMOD;
__sfr __at(0x8A) TL0;
__sfr __at(0x8C) TH0;
__sfr __at(0x8E) CKCON;
__sfr __at(0x90) IOB;
__sfr __at(0x91) EXIF;
#ifdef SIMTEST
__sfr __at(0xA0) MPAGE;              /* Simulator (8052): movx @Ri nimmt P2 als hohes Adressbyte */
#else
__sfr __at(0x92) MPAGE;
#endif
__sfr __at(0x98) SCON0;
__sfr __at(0x99) SBUF0;
__sfr __at(0x9A) AUTOPTRH1;
__sfr __at(0x9B) AUTOPTRL1;
__sfr __at(0xA0) IOC;
__sfr __at(0xA8) IE;
__sfr __at(0xAA) EP2468STAT;
__sfr __at(0xAF) AUTOPTRSETUP;
__sfr __at(0xB0) IOD;
__sfr __at(0xB1) IOE;
__sfr __at(0xB2) OEA;
__sfr __at(0xB3) OEB;
__sfr __at(0xB4) OEC;
__sfr __at(0xB5) OED;
__sfr __at(0xB6) OEE;
__sfr __at(0xB8) IP;
__sfr __at(0xBA) EP01STAT;
__sfr __at(0xC8) T2CON;
__sfr __at(0xCA) RCAP2L;
__sfr __at(0xCB) RCAP2H;
__sfr __at(0xCC) TL2;
__sfr __at(0xCD) TH2;
__sfr __at(0xD0) PSW;
__sfr __at(0xE8) EIE;

__sbit __at(0x8A) IT1;
__sbit __at(0x8B) IE1;
__sbit __at(0x98) RI0;
__sbit __at(0x99) TI0;
__sbit __at(0xAA) EX1;
__sbit __at(0xA9) ET0;
__sbit __at(0x8C) TR0;
__sbit __at(0xAC) ES0;
__sbit __at(0xAF) EA;

/* XDATA-Register */
#define CPUCS        XREG(0xE600)
#define IFCONFIG     XREG(0xE601)
#define PINFLAGSAB   XREG(0xE602)
#define PINFLAGSCD   XREG(0xE603)
#define FIFORESET    XREG(0xE604)
#define FIFOPINPOLAR XREG(0xE609)
#define REVCTL       XREG(0xE60B)
#define EP1OUTCFG    XREG(0xE610)
#define EP1INCFG     XREG(0xE611)
#define EP2CFG       XREG(0xE612)
#define EP4CFG       XREG(0xE613)
#define EP6CFG       XREG(0xE614)
#define EP8CFG       XREG(0xE615)
#define EP2FIFOCFG   XREG(0xE618)
#define EP4FIFOCFG   XREG(0xE619)
#define EP6FIFOCFG   XREG(0xE61A)
#define EP8FIFOCFG   XREG(0xE61B)
#define EP4AUTOINLENH XREG(0xE622)
#define EP4AUTOINLENL XREG(0xE623)
#define INPKTEND     XREG(0xE648)
#define OUTPKTEND    XREG(0xE649)
#define USBIE        XREG(0xE65C)
#define USBIRQ       XREG(0xE65D)
#define EPIE         XREG(0xE65E)
#define EPIRQ        XREG(0xE65F)
#define INTSETUP     XREG(0xE668)
#define PORTACFG     XREG(0xE670)
#define I2CS         XREG(0xE678)
#define I2DAT        XREG(0xE679)
#define I2CTL        XREG(0xE67A)
#define XAUTODAT1    XREG(0xE67B)
#define USBCS        XREG(0xE680)
#define TOGCTL       XREG(0xE683)
#define USBFRAMEH    XREG(0xE684)
#define USBFRAMEL    XREG(0xE685)
#define EP0BCH       XREG(0xE68A)
#define EP0BCL       XREG(0xE68B)
#define EP2BCH       XREG(0xE690)
#define EP2BCL       XREG(0xE691)
#define EP4BCH       XREG(0xE694)
#define EP4BCL       XREG(0xE695)
#define EP6BCH       XREG(0xE698)
#define EP6BCL       XREG(0xE699)
#define EP0CS        XREG(0xE6A0)
#define EP2CS        XREG(0xE6A3)
#define EP4CS        XREG(0xE6A4)
#define EP6CS        XREG(0xE6A5)
#define EP8CS        XREG(0xE6A6)
#define EP4FIFOFLGS  XREG(0xE6A8)
#define EP4FIFOBCH   XREG(0xE6AD)
#define EP4FIFOBCL   XREG(0xE6AE)
#define SUDPTRH      XREG(0xE6B3)
#define SUDPTRL      XREG(0xE6B4)
#define SUDPTRCTL    XREG(0xE6B5)
#define SETUPDAT     ((volatile __xdata unsigned char *)0xE6B8)
#define EP0BUF       ((volatile __xdata unsigned char *)0xE740)
#define EP2FIFOBUF   ((volatile __xdata unsigned char *)0xF000)
#define EP4FIFOBUF   ((volatile __xdata unsigned char *)0xF400)
#define EP6FIFOBUF   ((volatile __xdata unsigned char *)0xF800)

/* Bits */
#define bmSUDAV  0x01
#define bmSUTOK  0x04
#define bmSUSP   0x08
#define bmURES   0x10
#define bmHSGRANT 0x20
#define bmHSM    0x80   /* USBCS: High-Speed aktiv */
#define bmDISCON 0x08
#define bmRENUM  0x02
#define bmHSNAK  0x80
#define bmEPSTALL 0x01
#define bmI2START 0x80
#define bmI2STOP  0x40
#define bmI2LASTRD 0x20
#define bmI2BERR  0x04
#define bmI2ACK   0x02
#define bmI2DONE  0x01

#define SYNCDELAY do { __asm__("nop"); __asm__("nop"); __asm__("nop"); __asm__("nop"); __asm__("nop"); __asm__("nop"); __asm__("nop"); __asm__("nop"); } while (0)

#endif
