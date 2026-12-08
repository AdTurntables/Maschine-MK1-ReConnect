#!/usr/bin/env python3
"""Re:Edit MK1 - grafischer MIDI-Editor fuer die Maschine MK1 mit eigener Firmware (ab v7).

Kleiner Server nur auf 127.0.0.1: liefert die Oberflaeche (ui/), die Standardbelegung und die Vorlagen, prueft eine
Belegung und rechnet sie in die 160-Byte-Tabelle und die SysEx-Nachrichten um (mk1cfg.py). Das Schreiben und Lesen
selbst macht die Oberflaeche per Web MIDI ueber dieselbe USB-MIDI-Verbindung - kein Treiber, keine Firmware-Datei;
die Firmware selbst wird dabei nie veraendert, nur der Belegungsbereich 0x1F60..0x1FFF im EEPROM.

Start:  python3 reedit.py             eigenes Fenster (Chrome/Edge im App-Modus), Ende mit dem Fenster
        python3 reedit.py --extern    nur Server; endet, wenn das Fenster keine Lebenszeichen mehr schickt
        python3 reedit.py --kein-browser   nur Server bis Strg+C (Entwicklung)
"""
import argparse
import json
import os
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import mk1cfg  # noqa: E402

VERSION = "1.0"
UI = os.path.join(HIER, "ui")
VORLAGEN = os.path.join(HIER, "vorlagen")
PORT = 8643                     # F1-Re:Edit nutzt 8642
MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
        ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon",
        ".webp": "image/webp", ".ttf": "font/ttf", ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8"}


class App:
    last_ping = 0.0
    PING_TIMEOUT = 150          # s; versteckte Fenster drosseln Timer bis auf 1x/min
    FIRST_PING = 90             # s bis zum ersten Lebenszeichen


def vorlagen():
    out = []
    if os.path.isdir(VORLAGEN):
        for f in sorted(os.listdir(VORLAGEN)):
            if not f.endswith(".json"):
                continue
            try:
                with open(os.path.join(VORLAGEN, f), encoding="utf-8") as fh:
                    v = json.load(fh)
                m = mk1cfg.normalisieren(v["belegung"])
                out.append({"datei": f, "name": v.get("name", f), "name_en": v.get("name_en") or v.get("name", f),
                            "beschreibung": v.get("beschreibung", ""),
                            "beschreibung_en": v.get("beschreibung_en") or v.get("beschreibung", ""), "belegung": m})
            except (OSError, ValueError, KeyError, TypeError) as e:
                out.append({"datei": f, "fehler": str(e)})
    return out


def pruefen(m):
    """Belegung -> Tabelle (hex), SysEx-Nachrichten zum Schreiben, doppelte Belegungen."""
    b = mk1cfg.to_bytes(m)
    return {"ok": True, "tabelle": b.hex().upper(), "adresse": mk1cfg.CFG_ADR,
            "sysex": [mk1cfg.sysex_schreiben(b, s) for s in range(mk1cfg.SEITEN)],
            "doppelte": mk1cfg.doppelte(m)}


def aus_bytes(d):
    """{"tabelle": hex} (aus der MK1 gelesen) -> Belegung oder Grund, warum sie nicht gilt."""
    try:
        b = bytes.fromhex(str(d.get("tabelle", "")))
    except ValueError:
        return {"ok": False, "fehler": "keine Hex-Daten"}
    grund = mk1cfg.pruefen(b)
    if grund:
        # leer: nie eine Belegung geschrieben (geloescht oder Reste aelterer Firmware ohne Kennung 'M' 1)
        leer = len(b) == mk1cfg.CFG_N and (b[0] != mk1cfg.MAGIC or b[1] != mk1cfg.VERSION)
        return {"ok": False, "leer": leer, "fehler": grund}
    return {"ok": True, "belegung": mk1cfg.from_bytes(b)}


class Handler(BaseHTTPRequestHandler):
    server_version = "ReEditMK1/" + VERSION

    def log_message(self, fmt, *args):      # leise
        pass

    def send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def local_host(self):
        """Nur die lokale Adresse (Schutz gegen DNS-Rebinding)."""
        return self.headers.get("Host", "").rsplit(":", 1)[0].lower() in ("127.0.0.1", "localhost")

    def same_origin(self):
        """Anfragen mit Inhalt nur von der eigenen Seite (Schutz gegen fremde Webseiten im selben Browser)."""
        if not self.local_host() or self.headers.get("X-ReEdit") != "1":
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin == "http://%s" % self.headers.get("Host", "")

    def do_GET(self):
        if not self.local_host():
            return self.send(403, {"fehler": "nur lokal"})
        path = self.path.split("?")[0]
        if path == "/":
            path = "/index.html"
        if path == "/api/ping":
            App.last_ping = time.time()
            return self.send(200, {"ok": True, "app": "ReEditMK1"})
        if path == "/api/status":
            return self.send(200, {"version": VERSION, "adresse": mk1cfg.CFG_ADR, "groesse": mk1cfg.CFG_N})
        if path == "/api/default":
            return self.send(200, mk1cfg.default_mapping())
        if path == "/api/vorlagen":
            return self.send(200, vorlagen())
        rel = os.path.normpath(path.lstrip("/"))
        full = os.path.join(UI, rel)
        if rel.startswith("..") or os.path.isabs(rel) or not os.path.isfile(full):
            return self.send(404, {"fehler": "nicht gefunden"})
        with open(full, "rb") as fh:
            data = fh.read()
        return self.send(200, data, MIME.get(os.path.splitext(full)[1], "application/octet-stream"))

    def do_POST(self):
        path = self.path.split("?")[0]
        if not self.same_origin():
            self.close_connection = True
            return self.send(403, {"fehler": "nur von der eigenen Seite"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 200_000:
                return self.send(413, {"fehler": "Anfrage zu groß"})
            d = json.loads(self.rfile.read(n) or b"null")
        except ValueError:
            return self.send(400, {"ok": False, "fehler": "kein JSON"})
        try:
            if path == "/api/pruefen":
                return self.send(200, pruefen(d))
            if path == "/api/normalisieren":
                return self.send(200, {"ok": True, "belegung": mk1cfg.normalisieren(d)})
            if path == "/api/aus_bytes":
                return self.send(200, aus_bytes(d))
        except mk1cfg.BelegungsFehler as e:
            return self.send(200, {"ok": False, "fehler": str(e)})
        except (AttributeError, TypeError) as e:
            return self.send(200, {"ok": False, "fehler": "Belegung unlesbar (%s)" % e})
        return self.send(404, {"fehler": "nicht gefunden"})


# ---------------------------------------------------------------- Fenster (wie Re:Edit F1)
def app_browsers():
    """Chromium-Browser fuer ein Fenster ohne Browser-Oberflaeche (Web MIDI mit SysEx geht nur dort)."""
    out = []
    if os.name == "nt":
        roots = [os.environ.get(k, "") for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
        rel = [r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe",
               r"BraveSoftware\Brave-Browser\Application\brave.exe", r"Chromium\Application\chrome.exe"]
        out += [os.path.join(r, x) for x in rel for r in roots if r]
    elif sys.platform == "darwin":
        for name in ("Google Chrome", "Microsoft Edge", "Brave Browser", "Chromium"):
            for base in ("/Applications", os.path.expanduser("~/Applications")):
                out.append("%s/%s.app/Contents/MacOS/%s" % (base, name, name))
    else:
        import shutil
        out += [shutil.which(x) or "" for x in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge")]
    seen = []
    for x in out:
        if x and os.path.isfile(x) and x not in seen:
            seen.append(x)
    return seen


def profile_dir():
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    d = os.path.join(base, "ReEdit-MK1", "fenster")
    os.makedirs(d, exist_ok=True)
    return d


def open_window(url):
    for exe in app_browsers():
        try:
            flags = 0x08000000 if os.name == "nt" else 0          # CREATE_NO_WINDOW
            return subprocess.Popen([exe, "--app=" + url, "--user-data-dir=" + profile_dir(), "--window-size=1480,940",
                                     "--no-first-run", "--no-default-browser-check", "--disable-features=Translate"],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
        except OSError:
            continue
    webbrowser.open(url)
    return None


def running_instance(port):
    import urllib.request
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/api/ping" % port, timeout=1.5) as r:
            return json.loads(r.read()).get("app") == "ReEditMK1"
    except Exception:      # noqa: BLE001
        return False


def main(argv=None):
    ap = argparse.ArgumentParser(description="Re:Edit MK1 - MIDI-Editor fuer die Maschine MK1 (eigene Firmware ab v7)")
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--kein-browser", action="store_true", help="nur Server bis Strg+C (Entwicklung)")
    ap.add_argument("--extern", action="store_true", help="nur Server; endet, wenn das Fenster keine Lebenszeichen mehr schickt")
    ap.add_argument("--browser", action="store_true", help="im normalen Browser statt im eigenen Fenster")
    a = ap.parse_args(argv)
    url = "http://127.0.0.1:%d/" % a.port
    if running_instance(a.port):
        if not (a.kein_browser or a.extern):
            webbrowser.open(url) if a.browser else open_window(url)
        print("Re:Edit MK1 laeuft schon: %s" % url)
        return
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    except OSError as e:
        sys.exit("Re:Edit MK1 kann Port %d nicht oeffnen (%s)." % (a.port, e))
    print("Re:Edit MK1 %s laeuft: %s" % (VERSION, url))
    if a.kein_browser:
        print("  Beenden mit Strg+C.")
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        return
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    proc = None if (a.browser or a.extern) else open_window(url)
    if a.browser:
        webbrowser.open(url)
    t0 = time.time()
    print("  Re:Edit MK1 endet mit dem Fenster.")
    try:
        while True:
            time.sleep(1)
            if proc is not None and proc.poll() is not None and time.time() - t0 > 8:
                break
            last = App.last_ping
            if last == 0 and time.time() - t0 > App.FIRST_PING:
                break
            if last and time.time() - last > App.PING_TIMEOUT:
                break
    except KeyboardInterrupt:
        pass
    srv.shutdown()


if __name__ == "__main__":
    main()
