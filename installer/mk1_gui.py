"""Fenster des Re:Connect-MK1-Installers (tkinter), nach dem Vorbild von Re:Connect F1 (installer/reconnect_f1_gui.py).

Schritte: Sprache -> Willkommen -> Hinweis (muss bestaetigt werden) -> MK1 pruefen -> Installieren (Firmware ins
EEPROM und, wenn angehakt, der Editor Re:Edit MK1 auf den Rechner: reedit_install.py) -> Fertig. Dazu
"Backup zurueckspielen ...". Die Arbeit macht die getestete Klasse Installer aus mk1_installer.py in einem eigenen
Thread; Ausgaben und Fortschritt kommen ueber eine Warteschlange zurueck.
"""
import os
import queue
import sys
import threading

try:
    import tkinter as tk
    from tkinter import ttk, filedialog
    import tkinter.font as tkfont
except Exception:                                   # noqa: BLE001 - ohne tkinter: Textmenue
    tk = None

BG, PANEL, PANEL2, LINE, TEXT, MUTE, ACC, ACC2, OK, BAD = (
    "#e9ecf1", "#ffffff", "#f4f6f9", "#dde2e9", "#1c2028", "#566070", "#f06a00", "#c65600", "#1fa45d", "#d63c3c")

G = {
    "steps": (["Sprache", "Willkommen", "Hinweis", "MK1 prüfen", "Installieren", "Fertig"],
              ["Language", "Welcome", "Notice", "Check MK1", "Install", "Done"]),
    "lang_title": "Language  ·  Sprache",
    "lang_sub": "Choose the language for the installer.\nWähle die Sprache für den Installer.",
    "yes": ("Ja", "Yes"), "no": ("Nein", "No"), "ok": ("OK", "OK"),
    "back": ("< Zurück", "< Back"), "next": ("Weiter >", "Next >"), "cancel": ("Abbrechen", "Cancel"),
    "close": ("Schließen", "Close"), "restore": ("Backup zurückspielen …", "Write back a backup …"),
    "welcome_sub": ("Die Maschine MK1 als frei belegbarer USB-MIDI-Controller – auch am iPad, ohne Treiber.",
                    "The Maschine MK1 as a freely mappable USB MIDI controller – also on the iPad, no drivers."),
    "welcome_body": ("Dieser Assistent bringt die Firmware %s auf deine Maschine MK1: Standard-USB-MIDI (class "
                     "compliant) mit Pads samt Anschlag, allen Tasten und Reglern, LEDs, beiden Displays und einem "
                     "kleinen Step-Sequencer. Die Belegung änderst du mit dem Editor Re:Edit MK1.\n\n"
                     "Vorher wird geprüft, ob deine MK1 passt, und ihr EEPROM wird komplett gesichert. "
                     "Mit diesem Backup kommst du jederzeit zu NIs Firmware zurück.",
                     "This wizard puts the %s firmware on your Maschine MK1: standard USB MIDI (class compliant) "
                     "with velocity-sensitive pads, all buttons and knobs, LEDs, both displays and a small step "
                     "sequencer. You change the mapping with the Re:Edit MK1 editor.\n\n"
                     "It first checks that your MK1 is suitable and backs up its whole EEPROM. "
                     "With this backup you can return to NI's firmware at any time."),
    "needs": ("Bitte vorbereiten", "Before you start"),
    "needs_list": (["Maschine MK1 (die erste Maschine, 2009)",
                    "Treiber „Maschine Controller“ von Native Instruments installiert (nur zum Schreiben nötig)",
                    "USB-Kabel direkt am Computer, kein Hub; Maschine und Controller Editor geschlossen"],
                   ["Maschine MK1 (the first Maschine, 2009)",
                    "Native Instruments “Maschine Controller” driver installed (only needed for writing)",
                    "USB cable directly to the computer, no hub; Maschine and Controller Editor closed"]),
    "notice_title": ("Bitte lesen", "Please read"),
    "agree": ("Ich habe diesen Hinweis gelesen und verstanden. Ich benutze %s vollständig auf eigene Gefahr.",
              "I have read and understood this notice. I use %s entirely at my own risk."),
    "check_title": ("MK1 prüfen", "Check MK1"),
    "check_sub": ("Das EEPROM der MK1 (8 KB, dort liegt ihre Firmware) wird zweimal gelesen, automatisch als Backup "
                  "gespeichert und erkannt. Auf die MK1 wird nichts geschrieben.",
                  "The MK1's EEPROM (8 KB, it holds its firmware) is read twice, saved automatically as a backup "
                  "and identified. Nothing is written to the MK1."),
    "check_go": ("Prüfen", "Check"), "check_again": ("Erneut prüfen", "Check again"),
    "running": ("Bitte warten …", "Please wait …"),
    "res_ok": ("Deine MK1 ist geeignet.", "Your MK1 is suitable."),
    "res_done": ("%s ist schon installiert.", "%s is already installed."),
    "res_upd": ("Eine andere Fassung von %s ist installiert. Installieren bringt die neue (deine Belegung bleibt).",
                "A different build of %s is installed. Installing brings the new one (your mapping stays)."),
    "res_broken": ("Ein Schreibvorgang wurde unterbrochen. Installieren repariert das.",
                   "A write was interrupted. Installing repairs it."),
    "res_no": ("Unbekannter Inhalt in der MK1. Es wird nichts geschrieben.",
               "Unknown content in the MK1. Nothing will be written."),
    "res_err": ("Prüfung nicht möglich. Details siehe unten.", "Check not possible. See details below."),
    "backup_dir": ("Backups: %s", "Backups: %s"),
    "inst_title": ("Installieren", "Install"),
    "inst_warn": ("Während des Schreibens (etwa 20 Sekunden) das USB-Kabel nicht trennen. Danach wird das EEPROM zur "
                  "Kontrolle zurückgelesen. Weicht etwas ab, wird automatisch das Backup zurückgespielt.",
                  "Do not unplug the USB cable while writing (about 20 seconds). The EEPROM is then read back for "
                  "verification. On any mismatch the backup is written back automatically."),
    "inst_go": ("Jetzt installieren", "Install now"),
    "inst_confirm": ("%s jetzt in die MK1 schreiben?", "Write %s to the MK1 now?"),
    "inst_ok": ("Installiert und geprüft.", "Installed and verified."),
    "inst_bad": ("Nicht installiert. Details siehe unten.", "Not installed. See details below."),
    "done_title": ("Fertig", "Done"),
    "done_body": ("%s ist im EEPROM. Die MK1 kurz abziehen und wieder anstecken: ohne NI-Treiber meldet sie sich "
                  "jetzt als USB-MIDI-Gerät „Maschine MK1“ – am iPad (mit Kamera-Adapter) und am Mac.\n\n"
                  "• Belegung ändern: mit dem Editor Re:Edit MK1\n"
                  "• Sequencer: SHIFT + STEP\n"
                  "• Windows: NIs Treiber startet mit dieser Firmware nicht (Code 10). Damit die MK1 hier als "
                  "MIDI-Gerät läuft: Geräte-Manager → „Maschine Controller“ → Gerät deinstallieren, Haken „Treiber "
                  "entfernen“, MK1 neu einstecken\n"
                  "• Zurück zu NIs Firmware: „Backup zurückspielen …“ (mit eigener Firmware nur am Mac)",
                  "%s is in the EEPROM. Unplug the MK1 briefly and plug it in again: without NI's driver it now "
                  "shows up as the USB MIDI device “Maschine MK1” – on the iPad (with camera adapter) and on the Mac."
                  "\n\n"
                  "• Change the mapping: with the Re:Edit MK1 editor\n"
                  "• Sequencer: SHIFT + STEP\n"
                  "• Windows: NI's driver does not start with this firmware (code 10). For the MK1 to work as a MIDI "
                  "device here: Device Manager → “Maschine Controller” → uninstall device, tick “remove driver”, "
                  "plug the MK1 in again\n"
                  "• Back to NI's firmware: “Write back a backup …” (with this firmware only on a Mac)"),
    "reedit_opt": ("Editor Re:Edit MK1 mit installieren (Startmenü und Desktop)",
                   "Also install the Re:Edit MK1 editor (Start menu and desktop)"),
    "reedit_run": ("Re:Edit MK1 wird installiert …", "Installing Re:Edit MK1 …"),
    "reedit_open": ("Re:Edit MK1 öffnen", "Open Re:Edit MK1"),
    "reedit_again": ("Re:Edit MK1 installieren", "Install Re:Edit MK1"),
    "rs_confirm": ("Dieses Backup jetzt komplett in die MK1 schreiben?\n%s\n\nVorher wird der aktuelle Stand gesichert.",
                   "Write this backup completely to the MK1 now?\n%s\n\nThe current state is backed up first."),
    "rs_ok": ("Zurückgespielt und geprüft.", "Written back and verified."),
    "rs_bad": ("Nicht zurückgespielt. Details im Protokoll.", "Not written back. See the log."),
    "busy": ("Bitte warten, bis der Vorgang fertig ist.", "Please wait until the operation has finished."),
    "footer": ("Privates Hobby-Projekt, nicht von Native Instruments. Keine Gewähr.",
               "Private hobby project, not by Native Instruments. No warranty."),
}

MAC_TEXTS = {
    "driver": ("macOS: kein Treiber nötig – der Zugriff über libusb ist experimentell und an der MK1 noch nicht "
               "getestet (zum Lesen wird die eigene Firmware kurz in den RAM geladen, wie es NIs Treiber tut)",
               "macOS: no driver needed – access via libusb is experimental and not yet tested on the MK1 (for "
               "reading, the own firmware is briefly loaded into RAM, as NI's driver does)"),
    "reedit_opt": ("Editor Re:Edit MK1 mit installieren (Ordner Programme)",
                   "Also install the Re:Edit MK1 editor (Applications folder)"),
}


def platform_texts(platform=None):
    """Texte ausserhalb von Windows: kein NI-Treiber (libusb), kein Windows-Absatz auf der Fertig-Seite."""
    platform = sys.platform if platform is None else platform
    if platform == "win32":
        return
    for L in (0, 1):
        G["needs_list"][L][1] = MAC_TEXTS["driver"][L]
    if platform == "darwin":
        G["reedit_opt"] = MAC_TEXTS["reedit_opt"]
    G["done_body"] = tuple("\n".join(ln for ln in b.split("\n") if not ln.startswith("• Windows"))
                           for b in G["done_body"])


platform_texts()


def disclaimer_paragraphs(text):
    """Den Hinweis aus dem Textmenue (feste Zeilen, ===-Rahmen) als Ueberschrift + Absaetze/Punkte."""
    blocks, cur = [], []
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln or set(ln) == {"="}:
            if cur:
                blocks.append(cur)
                cur = []
            continue
        cur.append(ln)
    if cur:
        blocks.append(cur)
    head, paras = blocks[0][0], []
    for blk in blocks[1:]:
        start = True
        for ln in blk:
            if start or ln.startswith("- "):
                paras.append("•  " + ln[2:] if ln.startswith("- ") else ln)
                start = False
            else:
                paras[-1] += " " + ln
    return head, paras


def reedit_available():
    """Bringt dieses Installer-Programm Re:Edit MK1 mit (reedit_install.py)? Aus den Quellen: nein."""
    try:
        import reedit_install
        return sys.platform in ("win32", "darwin") and reedit_install.payload() is not None
    except Exception:                               # noqa: BLE001
        return False


def dpi_aware():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:                           # noqa: BLE001
            pass


def available():
    if tk is None:
        return False
    try:
        r = tk.Tk()
        r.withdraw()
        r.destroy()
        return True
    except Exception:                               # noqa: BLE001
        return False


class _QueueWriter:
    def __init__(self, q):
        self.q = q

    def write(self, s):
        if s:
            self.q.put(("log", s))

    def flush(self):
        pass


def make_ask(zi, holder):
    """ask() fuer den Installer im Fenster: Entscheidungen fallen vorher im Fenster, hier nur nach Schluessel."""
    def ask(prompt, key=None):
        a = holder.answers
        if key == "disclaimer":
            return zi.DISCLAIMER_WORD if a.get("disclaimer") else "-"
        if key == "confirm":
            return zi.t("yes_word") if a.get("confirm") else "-"
        return "-"
    ask.keyed = True
    return ask


class App:
    LAST = 5                                        # Index der Seite "Fertig"

    def __init__(self, zi, backup_dir, intro, opener=None):
        self.zi = zi
        self.L = zi.LANG
        self.q = queue.Queue()
        self.busy = False
        self.accepted = None
        self.kind = None
        self.answers = {}
        self.page = 0
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("%s – Installer %s" % (zi.PRODUCT, zi.VERSION))
        self.root.configure(bg=BG)
        self.k = max(1.0, self.root.winfo_fpixels("1i") / 96.0)
        self.root.geometry("%dx%d" % (self.px(880), self.px(620)))
        self.root.minsize(self.px(800), self.px(580))
        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        fams = set(tkfont.families())
        self.font = next((f for f in ("Segoe UI Variable Text", "Segoe UI", "SF Pro Text", "Helvetica Neue", "Arial")
                          if f in fams), "TkDefaultFont")
        st = ttk.Style(self.root)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("R.Horizontal.TProgressbar", troughcolor=PANEL2, background=ACC, bordercolor=LINE,
                     lightcolor=ACC, darkcolor=ACC, thickness=14)
        self.reedit_avail = reedit_available()
        self.want_reedit = tk.BooleanVar(master=self.root, value=self.reedit_avail)
        self.reedit_offered = False
        self.reedit = None
        self.inst = zi.Installer(opener=opener, backup_dir=backup_dir, ask=make_ask(zi, self))
        self.inst.on_progress = lambda p: self.q.put(("progress", p))
        self._build()
        sys.stdout = _QueueWriter(self.q)
        self.root.after(60, self._pump)
        if intro:
            self._intro()
        else:
            self._show_main()

    # ------------------------------------------------------------------ Grundgeruest
    def next_on(self, state):
        on = state == "normal"
        self.b_next.configure(state=state, bg=ACC if on else PANEL2, cursor="hand2" if on else "arrow")

    def px(self, n):
        return int(n * self.k)

    def g(self, key):
        v = G[key]
        return v[self.L] if isinstance(v, tuple) else v

    def F(self, size, weight="normal"):
        return (self.font, size, weight)

    def button(self, parent, text, cmd, primary=False):
        return tk.Button(parent, text=text, command=cmd, font=self.F(10, "bold" if primary else "normal"),
                         bg=ACC if primary else PANEL, fg="#ffffff" if primary else TEXT,
                         activebackground=ACC2 if primary else PANEL2, activeforeground="#ffffff" if primary else TEXT,
                         disabledforeground="#a3abb8", relief="flat", bd=0, padx=16, pady=7, cursor="hand2",
                         highlightthickness=1, highlightbackground=LINE)

    def _build(self):
        r = self.root
        side = tk.Frame(r, bg=PANEL, width=self.px(230), highlightthickness=1, highlightbackground=LINE)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        head = tk.Frame(side, bg=PANEL)
        head.pack(anchor="w", padx=24, pady=(26, 0))
        tk.Label(head, text="Re:", font=self.F(20, "bold"), bg=PANEL, fg=ACC, padx=0, bd=0).pack(side="left")
        tk.Label(head, text="Connect", font=self.F(20, "bold"), bg=PANEL, fg=TEXT, padx=0, bd=0).pack(side="left")
        tk.Label(side, text="MK1", font=self.F(30, "bold"), bg=PANEL, fg=TEXT).pack(anchor="w", padx=22)
        tk.Label(side, text="Installer %s" % self.zi.VERSION, font=self.F(9), bg=PANEL, fg=MUTE).pack(
            anchor="w", padx=26, pady=(2, 22))
        self.step_labels = []
        for _ in self.g("steps"):
            lab = tk.Label(side, text="", font=self.F(11), bg=PANEL, fg=MUTE, anchor="w")
            lab.pack(fill="x", padx=14, pady=2, ipady=5)
            self.step_labels.append(lab)
        self.footer = tk.Label(side, text="", font=self.F(8), bg=PANEL, fg=MUTE, wraplength=self.px(190), justify="left")
        self.footer.pack(side="bottom", anchor="w", padx=20, pady=18)
        main = tk.Frame(r, bg=BG)
        main.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(main, bg=BG)
        self.body.pack(fill="both", expand=True, padx=34, pady=(28, 10))
        bar = tk.Frame(main, bg=BG)
        bar.pack(fill="x", padx=34, pady=(0, 22))
        self.b_rs = self.button(bar, "", self.restore_dialog)
        self.b_rs.pack(side="left")
        self.b_cancel = self.button(bar, "", self.quit)
        self.b_cancel.pack(side="right")
        self.b_next = self.button(bar, "", self.next, primary=True)
        self.b_next.pack(side="right", padx=(0, 10))
        self.b_back = self.button(bar, "", self.back)
        self.b_back.pack(side="right", padx=(0, 10))
        self._relabel()

    def _relabel(self):
        for i, name in enumerate(self.g("steps")):
            self.step_labels[i].configure(text="  %d   %s" % (i + 1, name))
        self.footer.configure(text=self.g("footer"))
        self.b_rs.configure(text=self.g("restore"))
        self.b_back.configure(text=self.g("back"))
        self.b_cancel.configure(text=self.g("cancel"))

    def clear(self):
        for w in self.body.winfo_children():
            w.destroy()

    def h1(self, text, sub=None):
        tk.Label(self.body, text=text, font=self.F(20, "bold"), bg=BG, fg=TEXT, anchor="w").pack(fill="x")
        if sub:
            tk.Label(self.body, text=sub, font=self.F(10), bg=BG, fg=MUTE, anchor="w", justify="left",
                     wraplength=self.px(580)).pack(fill="x", pady=(6, 14))

    def text(self, parent, txt, size=10, fg=TEXT, bold=False, bg=BG):
        lab = tk.Label(parent, text=txt, font=self.F(size, "bold" if bold else "normal"), bg=bg, fg=fg, anchor="w",
                       justify="left", wraplength=self.px(580))
        lab.pack(fill="x")
        return lab

    def logbox(self, height=9):
        fr = tk.Frame(self.body, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        fr.pack(fill="both", expand=True, pady=(12, 0))
        self.log = tk.Text(fr, height=height, bg=PANEL, fg=TEXT, font=("Consolas", 9), relief="flat", bd=8,
                           wrap="word", state="disabled")
        self.log.pack(fill="both", expand=True)

    def dialog(self, text, question=True):
        top = tk.Toplevel(self.root, bg=BG)
        top.title(self.zi.PRODUCT)
        top.transient(self.root)
        top.resizable(False, False)
        tk.Label(top, text=text, font=self.F(11), bg=BG, fg=TEXT, wraplength=self.px(440), justify="left").pack(
            anchor="w", padx=26, pady=(24, 18))
        res = {"v": False}
        bar = tk.Frame(top, bg=BG)
        bar.pack(fill="x", padx=26, pady=(0, 22))

        def done(v):
            res["v"] = v
            top.grab_release()
            top.destroy()
        if question:
            self.button(bar, self.g("no"), lambda: done(False)).pack(side="right")
            self.button(bar, self.g("yes"), lambda: done(True), primary=True).pack(side="right", padx=(0, 10))
        else:
            self.button(bar, self.g("ok"), lambda: done(True), primary=True).pack(side="right")
        top.protocol("WM_DELETE_WINDOW", lambda: done(False))
        top.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - top.winfo_width()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - top.winfo_height()) // 3
        top.geometry("+%d+%d" % (max(x, 0), max(y, 0)))
        top.grab_set()
        top.focus_force()
        self.root.wait_window(top)
        return res["v"]

    # ------------------------------------------------------------------ Intro: kleine MK1, Pads laufen als Welle
    def _intro(self):
        W, H = self.px(520), self.px(400)
        top = tk.Toplevel(self.root, bg="#15181e")
        top.overrideredirect(True)
        try:
            top.attributes("-topmost", True)
        except tk.TclError:
            pass
        top.geometry("%dx%d+%d+%d" % (W, H, (top.winfo_screenwidth() - W) // 2, (top.winfo_screenheight() - H) // 2))
        c = tk.Canvas(top, width=W, height=H, bg="#15181e", highlightthickness=0, cursor="hand2")
        c.pack()
        c.create_rectangle(30, 30, 490, 350, fill="#23272f", outline="#3a404b", width=2)
        lcd = [c.create_rectangle(x, 58, x + 92, 104, fill="#0d2a38", outline="#2b4b5c") for x in (56, 162)]
        txt = [c.create_text(x + 46, 81, text="", font=("Consolas", 12, "bold"), fill="#2bb3ee") for x in (56, 162)]
        for i in range(4):
            c.create_oval(64 + i * 50, 128, 94 + i * 50, 158, fill="#c8ccd2", outline="#5b6270")
        for r in range(2):
            for k in range(3):
                c.create_rectangle(58 + k * 62, 196 + r * 52, 106 + k * 62, 228 + r * 52, fill="#3a404b",
                                   outline="#4b525e")
        pads = []
        for r in range(4):
            for k in range(4):
                x, y = 288 + k * 48, 58 + r * 70
                pads.append((r, k, c.create_rectangle(x, y, x + 40, y + 60, fill="#30353f", outline="#454c58")))
        title = c.create_text(260, 378, text="Maschine MK1 - Re:Connect", font=self.F(12, "bold"), fill="#15181e")
        words = ("Maschine", "Re:Connect")
        st = {"i": 0, "done": False}

        def finish(_=None):
            if st["done"]:
                return
            st["done"] = True
            top.destroy()
            self._show_main()

        def frame():
            if st["done"]:
                return
            i = st["i"]
            for r, k, item in pads:
                on = (r + k - i // 3) % 7 == 0 and i < 54
                c.itemconfigure(item, fill=ACC if on else "#30353f")
            for n, w in enumerate(words):
                c.itemconfigure(txt[n], text=w[:max(0, i // 2 - n * 3)])
            c.itemconfigure(title, fill=ACC if i > 8 else "#15181e")
            st["i"] += 1
            if st["i"] > 64:
                self.root.after(200, finish)
            else:
                self.root.after(45, frame)
        del lcd
        c.scale("all", 0, 0, self.k, self.k)
        for w in (top, c):
            w.bind("<Button-1>", finish)
        top.bind("<Key>", finish)
        frame()

    def _show_main(self):
        self.root.deiconify()
        self.show(0)

    # ------------------------------------------------------------------ Seiten
    def show(self, n):
        self.page = n
        for i, lab in enumerate(self.step_labels):
            lab.configure(fg=ACC if i == n else (TEXT if i < n else MUTE), bg=PANEL2 if i == n else PANEL,
                          font=self.F(11, "bold" if i == n else "normal"))
        self.clear()
        self.b_back.configure(state="normal" if 0 < n < self.LAST else "disabled")
        self.b_next.configure(text=self.g("next"))
        self.next_on("normal")
        self.b_cancel.configure(text=self.g("close") if n == self.LAST else self.g("cancel"))
        getattr(self, "p%d" % n)()

    def p0(self):
        self.h1(G["lang_title"], G["lang_sub"])
        row = tk.Frame(self.body, bg=BG)
        row.pack(anchor="w", pady=10)
        for L, name in ((0, "Deutsch"), (1, "English")):
            self.button(row, name, lambda L=L: self.set_lang(L), primary=(L == self.L)).pack(side="left", padx=(0, 12))
        self.next_on("disabled")

    def set_lang(self, L):
        self.L = L
        self.zi.LANG = L
        self._relabel()
        self.show(1)

    def p1(self):
        self.h1(self.zi.PRODUCT, self.g("welcome_sub"))
        self.text(self.body, self.g("welcome_body") % self.zi.PRODUCT)
        tk.Frame(self.body, bg=BG, height=14).pack()
        box = tk.Frame(self.body, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        box.pack(fill="x")
        inner = tk.Frame(box, bg=PANEL)
        inner.pack(fill="x", padx=16, pady=12)
        self.text(inner, self.g("needs"), 10, bold=True, bg=PANEL)
        for s in self.g("needs_list"):
            self.text(inner, "•  " + s, 10, fg=MUTE, bg=PANEL)

    def p2(self):
        self.h1(self.g("notice_title"))
        fr = tk.Frame(self.body, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        fr.pack(fill="both", expand=True)
        tx = tk.Text(fr, bg=PANEL, fg=TEXT, font=self.F(10), relief="flat", bd=12, wrap="word", height=14,
                     spacing1=2, spacing3=4)
        head, paras = disclaimer_paragraphs(self.zi.disclaimer_text())
        tx.tag_configure("h", font=self.F(12, "bold"), spacing3=8)
        tx.insert("end", head + "\n", "h")
        tx.insert("end", "\n".join(paras))
        tx.configure(state="disabled")
        tx.pack(fill="both", expand=True)
        if self.accepted is None:
            self.accepted = tk.BooleanVar(value=False)
        tk.Checkbutton(self.body, text=self.g("agree") % self.zi.PRODUCT, variable=self.accepted,
                       font=self.F(10), bg=BG, fg=TEXT, activebackground=BG, selectcolor=PANEL,
                       wraplength=self.px(560), justify="left", anchor="w",
                       command=lambda: self.next_on("normal" if self.accepted.get() else "disabled")).pack(
            fill="x", pady=(12, 0))
        self.next_on("normal" if self.accepted.get() else "disabled")

    def p3(self):
        self.h1(self.g("check_title"), self.g("check_sub"))
        self.res = self.text(self.body, "", 12, bold=True)
        self.text(self.body, self.g("backup_dir") % self.inst.backup_dir, 9, fg=MUTE)
        row = tk.Frame(self.body, bg=BG)
        row.pack(anchor="w", pady=10)
        self.b_check = self.button(row, self.g("check_again") if self.kind else self.g("check_go"), self.run_check,
                                   primary=self.kind is None)
        self.b_check.pack(side="left")
        self.logbox()
        self._show_kind()

    def _show_kind(self):
        k = self.kind
        texts = {None: ("", MUTE), "fehler": (self.g("res_err"), BAD),
                 "ziel": (self.g("res_done") % self.zi.PRODUCT, OK),
                 "eigen": (self.g("res_upd") % self.zi.PRODUCT, ACC2),
                 "abgebrochen": (self.g("res_broken"), ACC2),
                 "unbekannt": (self.g("res_no"), BAD), "ni": (self.g("res_ok"), OK)}
        txt, col = texts.get(k, ("", MUTE))
        self.res.configure(text=txt, fg=col)
        self.next_on("normal" if k in ("ni", "eigen", "abgebrochen", "ziel") else "disabled")

    def run_check(self):
        self.res.configure(text=self.g("running"), fg=MUTE)

        def done(r):
            self.kind = r[0] if isinstance(r, tuple) else "fehler"
            if self.page == 3:
                self.b_check.configure(text=self.g("check_again"))
                self._show_kind()
        self.work(self.inst.check, done)

    def p4(self):
        if self.kind == "ziel":
            self.show(5)
            return
        self.h1(self.g("inst_title"), self.g("inst_warn"))
        self.res = self.text(self.body, "", 12, bold=True)
        self.bar = ttk.Progressbar(self.body, style="R.Horizontal.TProgressbar", maximum=100)
        self.bar.pack(fill="x", pady=(10, 6))
        row = tk.Frame(self.body, bg=BG)
        row.pack(anchor="w", pady=6)
        self.b_inst = self.button(row, self.g("inst_go"), self.run_install, primary=True)
        self.b_inst.pack(side="left")
        if self.reedit_avail:
            tk.Checkbutton(self.body, text=self.g("reedit_opt"), variable=self.want_reedit, font=self.F(10), bg=BG,
                           fg=TEXT, activebackground=BG, selectcolor=PANEL, anchor="w").pack(fill="x", pady=(4, 0))
            self.reedit_offered = True
        self.logbox(8)
        self.next_on("disabled")

    def run_install(self):
        if not self.dialog(self.g("inst_confirm") % self.zi.PRODUCT):
            return
        self.answers = {"disclaimer": bool(self.accepted and self.accepted.get()), "confirm": True}
        self.b_inst.configure(state="disabled", bg=PANEL2)
        self.res.configure(text=self.g("running"), fg=MUTE)

        def done(ok):
            self.answers = {}
            if ok is True:
                self.res.configure(text=self.g("inst_ok"), fg=OK)
                self.kind = "ziel"
                self.next_on("normal")
                if self.reedit_avail and self.want_reedit.get():
                    self.install_reedit()
            else:
                self.res.configure(text=self.g("inst_bad"), fg=BAD)
                self.b_inst.configure(state="normal", bg=ACC)
        self.work(self.inst.install, done, expect_kind=self.kind)

    def p5(self):
        self.h1(self.g("done_title"))
        self.text(self.body, self.g("done_body") % self.zi.PRODUCT, 11)
        self.next_on("disabled")
        if not self.reedit_avail:
            return
        tk.Frame(self.body, bg=BG, height=16).pack()
        self.reedit_state = self.text(self.body, "", 10)
        row = tk.Frame(self.body, bg=BG)
        row.pack(anchor="w", pady=10)
        self.b_reedit = self.button(row, self.g("reedit_open"), self.open_reedit, primary=True)
        self.b_reedit.pack(side="left")
        if self.reedit is None and self.reedit_offered and self.want_reedit.get():
            self.install_reedit()
        else:
            self._show_reedit()

    # ------------------------------------------------------------------ Re:Edit MK1 auf den Rechner
    def install_reedit(self):
        if self.busy or not self.reedit_avail:
            return
        import reedit_install
        if hasattr(self, "reedit_state") and self.reedit_state.winfo_exists():
            self.reedit_state.configure(text=self.g("reedit_run"), fg=MUTE)

        def run():
            ok, path, lines = reedit_install.install(self.L)
            for ln in lines:
                print(ln)
            return (ok, path, lines)

        def done(r):
            self.reedit = r if isinstance(r, tuple) else (False, None, [str(r)])
            if self.page == 4:
                self.next_on("normal")
            elif self.page == self.LAST:
                self.next_on("disabled")
            self._show_reedit()
        self.work(run, done)

    def _show_reedit(self):
        if self.page != self.LAST or not hasattr(self, "b_reedit") or not self.b_reedit.winfo_exists():
            return
        r = self.reedit
        if r is None:
            self.reedit_state.configure(text="")
            self.b_reedit.configure(text=self.g("reedit_again"), command=self.install_reedit)
            return
        ok, _path, lines = r
        self.reedit_state.configure(text="\n".join(lines), fg=OK if ok else BAD)
        if ok:
            self.b_reedit.configure(text=self.g("reedit_open"), command=self.open_reedit)
        else:
            self.b_reedit.configure(text=self.g("reedit_again"), command=self.install_reedit)

    def open_reedit(self):
        if self.reedit and self.reedit[0]:
            import reedit_install
            try:
                reedit_install.launch(self.reedit[1])
            except OSError as e:
                self.dialog(str(e), question=False)

    # ------------------------------------------------------------------ Backup zurueckspielen
    def restore_dialog(self):
        if self.busy:
            self.dialog(self.g("busy"), question=False)
            return
        v = filedialog.askopenfilename(parent=self.root, initialdir=self.inst.backup_dir,
                                       filetypes=[("MK1 backup", "*.mk1backup")])
        if not v or not self.dialog(self.g("rs_confirm") % os.path.basename(v)):
            return
        self.answers = {"confirm": True}
        if self.page not in (3, 4):
            self.show(3)
        if not hasattr(self, "log") or not self.log.winfo_exists():
            self.logbox(8)

        def done(ok):
            self.answers = {}
            self.kind = None
            self.dialog(self.g("rs_ok") if ok is True else self.g("rs_bad"), question=False)
            if self.page == 3:
                self._show_kind()
        self.work(lambda: self.inst.restore(v), done)

    # ------------------------------------------------------------------ Arbeit im Hintergrund
    def work(self, fn, done, **kw):
        if self.busy:
            return
        self.busy = True
        self.b_back.configure(state="disabled")
        self.next_on("disabled")

        def run():
            try:
                r = fn(**kw)
                if r is None:
                    r = True
            except Exception as e:                  # noqa: BLE001 - jeder Fehler ins Protokoll
                print(self.zi.t("err", e))
                r = e
            self.q.put(("done", (done, r)))
        threading.Thread(target=run, daemon=True).start()

    def _pump(self):
        try:
            while True:
                kind, v = self.q.get_nowait()
                if kind == "log":
                    if hasattr(self, "log") and self.log.winfo_exists():
                        self.log.configure(state="normal")
                        self.log.insert("end", v)
                        self.log.see("end")
                        self.log.configure(state="disabled")
                elif kind == "progress":
                    if hasattr(self, "bar") and self.bar.winfo_exists():
                        self.bar["value"] = v
                elif kind == "done":
                    self.busy = False
                    self.b_back.configure(state="normal" if 0 < self.page < self.LAST else "disabled")
                    fn, r = v
                    fn(r)
        except queue.Empty:
            pass
        self.root.after(60, self._pump)

    def next(self):
        if not self.busy and self.page < self.LAST:
            self.show(self.page + 1)

    def back(self):
        if not self.busy and self.page > 0:
            self.show(self.page - 1)

    def quit(self):
        if self.busy and not self.dialog(self.g("busy") + "\n\n" + self.g("cancel") + "?"):
            return
        sys.stdout = sys.__stdout__
        self.root.destroy()


def run(zi, backup_dir, intro=True, opener=None):
    dpi_aware()
    try:
        app = App(zi, backup_dir, intro, opener)
    except zi.MK1Error as e:
        print(zi.t("err", e))
        return 1
    app.root.mainloop()
    return 0
