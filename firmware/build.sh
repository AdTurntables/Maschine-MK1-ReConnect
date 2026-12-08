#!/bin/sh
# Baut die eigene MK1-Firmware in WSL (SDCC) -> build/mk1_midi.iic (C2-Image, gepackt, <= 8 KB)
# Ablauf: Deskriptoren + Schrift erzeugen, C übersetzen (entpackt bis 0x3000, XDATA 0x3000..0x3BFF),
# Entpacker (stub.asm, 0x3E00) assemblieren, mit tools/mk1pack.py packen und im Simulator prüfen.
set -e
cd "$(dirname "$0")"
python3 ../tools/gen_desc.py desc.h
python3 ../tools/gen_font.py font.h
python3 ../tools/gen_splash.py splash.h --vorschau build/startbild.png
mkdir -p build
sdcc -mmcs51 --model-small --std-c99 --opt-code-size \
     --code-loc 0x0000 --code-size 0x3000 --xram-loc 0x3000 --xram-size 0x0C00 \
     --iram-size 256 -o build/ main.c
cp stub.asm build/stub.asm
(cd build && sdas8051 -losg stub.asm && sdld -i stub.ihx stub.rel > /dev/null)
python3 ../tools/mk1pack.py build/main.ihx build/stub.ihx build/mk1_midi.iic --max 8032 ${SIM:+--simulator}   # ab v7: 0x1F60.. = Re:Edit-Belegung
grep -E "^(CSEG|CONST|XSEG)" build/main.map || true
