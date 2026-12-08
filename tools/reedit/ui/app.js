/* Re:Edit MK1 – grafischer MIDI-Editor für die Maschine MK1 mit eigener Firmware (ab v7).
   Läuft im Browser gegen den lokalen Server reedit.py (Standardbelegung, Vorlagen, Prüfen, Tabelle + SysEx).
   Lesen und Schreiben der Belegung: per Web MIDI (SysEx) über dieselbe USB-MIDI-Verbindung wie die Pads.
   Aussehen: Konzept 01 „Studio-Konsole“ aus Figma (Datei „Re:Edit MK1 – Oberfläche“); Gerätemaße = Figma-Rahmen 678 × 601. */
"use strict";

/* ============================================================ Gerät: Elemente (Figma-Koordinaten, Rahmen 678 × 601) */
const DEV_W = 678, DEV_H = 601;
/* LED je Tastenbit und Pad (wie firmware tast_led / pad_led und mk1cfg.TAST_LED / PAD_LED) */
const TAST_LED = [16, 17, 18, 19, 20, 21, 22, 23, null, 28, 25, 24, 26, 27, 30, 31,
  37, 36, 33, 32, 34, 35, 38, 39, 47, 45, 43, 41, 40, 42, 44, 46, 48, 49, 50, 51, 52, 53, 54, 55, 56, 29];
const PAD_LED = [3, 2, 1, 0, 7, 6, 5, 4, 11, 10, 9, 8, 15, 14, 13, 12];
const KNOBS = ["k1", "k2", "k3", "k4", "k5", "k6", "k7", "k8", "volume", "tempo", "swing"];
/* Tasten, die im Sequenzer (SHIFT + STEP) eine feste Aufgabe haben */
const SEQ_KEYS = ["shift", "step", "play", "restart", "select", "erase", "mute", "step_links", "step_rechts",
  "group_a", "group_b", "group_c", "group_d", "group_e", "group_f", "group_g", "group_h"];
const PAD_PRINT = ["UNDO", "REDO", "COMPARE", "SPLIT", "QUANTIZE", "QUANTIZE 50%", "NUDGE <", "NUDGE >",
  "CLEAR", "CLR AUTOMATION", "COPY", "PASTE", "SEMITONE −", "SEMITONE +", "OCTAVE −", "OCTAVE +"];
const LCD = [{ x: 173.9, y: 76.1 }, { x: 419.1, y: 76.1 }], LCD_W = 222.8, LCD_H = 70.5;

const ELEMENTS = [];
(function defineElements() {
  const B = (id, bit, label, x, y, w, h, extra = {}) => ELEMENTS.push(Object.assign({ id, kind: "button", bit, label, x, y, w, h, fs: 8.2 }, extra));
  /* oben links: zwei Spalten */
  const LX = [37.7, 103.4];
  B("control", 24, "CONTROL", LX[0], 43.7, 44.9, 18.4, { sec: "MIDI", capA: true, fs: 7.5 });
  B("step", 31, "STEP", LX[1], 43.7, 44.9, 18.4, { sec: "INSTANCE", capA: true, fs: 7.5 });
  B("browse", 25, "BROWSE", LX[0], 83.3, 44.9, 24, { sec: "MODULES", capA: true, fs: 7.5 });
  B("sampling", 30, "SAMPLING", LX[1], 83.3, 44.9, 24, { capA: true, fs: 7.5 });
  B("pfeil_links", 26, "◀", LX[0], 121.8, 44.9, 24, { capA: true, fs: 7.5 });
  B("pfeil_rechts", 29, "▶", LX[1], 121.8, 44.9, 24, { capA: true, fs: 7.5 });
  B("snap", 27, "SNAP", LX[0], 171.5, 44.9, 24, { sec: "SAVE", capA: true, fs: 7.5 });
  B("autowrite", 28, "AUTO\nWRITE", LX[1], 171.5, 44.9, 24, { capA: true, fs: 7.5 });
  /* Master */
  ["volume", "tempo", "swing"].forEach((id, i) => ELEMENTS.push({ id, kind: "knob", knob: 8 + i, master: true, label: id.toUpperCase(),
    x: [35.3, 85.8, 136.2][i], y: 244.4, w: 40.1, h: 40.1 }));
  B("note_repeat", 40, "NOTE\nREPEAT", 188.3, 253.2, 44.9, 30.5, { sec: "TAP TEMPO", capA: true, fs: 7.5 });
  /* Groups und Transport */
  const GX = [36.1, 87.4, 138.6, 189.9];
  "abcd".split("").forEach((g, i) => B("group_" + g, [23, 22, 21, 20][i], g.toUpperCase(), GX[i], 342.2, 43.3, 28.9, { group: true, fs: 9.8 }));
  "efgh".split("").forEach((g, i) => B("group_" + g, [16, 17, 18, 19][i], g.toUpperCase(), GX[i], 382.3, 43.3, 28.9, { group: true, fs: 9.8 }));
  [["restart", 15, "RESTART"], ["step_links", 14, "◀"], ["step_rechts", 13, "▶"], ["grid", 12, "GRID"]]
    .forEach(([id, b, l], i) => B(id, b, l, GX[i], 476.8, 43.3, 25.6, { fs: 8.5 }));
  [["play", 41, "PLAY"], ["rec", 9, "REC"], ["erase", 10, "ERASE"], ["shift", 11, "SHIFT"]]
    .forEach(([id, b, l], i) => B(id, b, l, GX[i], 516.9, 43.3, 25.6, { fs: 8.5, dark: id === "shift" }));
  /* Display-Tasten, Displays, Regler K1–K8 */
  const SK = [174.3, 235.8, 297.2, 358.7, 425, 486.5, 547.9, 609.4];
  SK.forEach((x, i) => B("display" + (i + 1), 39 - i, "", x, 43.7, 39.3, 17, { disp: i + 1 }));
  ELEMENTS.push({ id: "display", kind: "display", x: 173.9, y: 76.1, w: 468, h: 70.5 });
  const KX = [175.5, 237, 298.4, 359.9, 426.2, 487.7, 549.1, 610.6];
  KX.forEach((x, i) => ELEMENTS.push({ id: "k" + (i + 1), kind: "knob", knob: i, label: "", x, y: 170.7, w: 36.9, h: 40.1 }));
  /* Pad-Funktionen und Pads */
  [["scene", 7, "SCENE"], ["pattern", 6, "PATTERN"], ["pad_mode", 5, "PAD MODE", 7.2], ["navigate", 4, "NAVIGATE"],
    ["duplicate", 3, "DUPLICATE", 6.9], ["select", 2, "SELECT"], ["solo", 1, "SOLO"], ["mute", 0, "MUTE"]]
    .forEach(([id, b, l, fs], i) => B(id, b, l, 258.9, [254, 293, 331.9, 370.9, 409.8, 448.8, 487.7, 526.7][i], 43.9, 25.6, { fs: fs || 8.2 }));
  const PX = [329.4, 410.2, 490.9, 571.7], PY = [477.6, 399.9, 322.2, 244.4];   /* Reihen von unten */
  for (let i = 0; i < 16; i++) ELEMENTS.push({ id: "pad" + (i + 1), kind: "pad", pad: i, x: PX[i % 4], y: PY[i >> 2], w: 73.4, h: 75.8 });
})();
const EL = Object.fromEntries(ELEMENTS.map(e => [e.id, e]));
const KIND_NAME = k => t("kind." + k);

/* ============================================================ Zustand */
const S = {
  map: null, def: null, sel: null, mode: "einfach", vorlagen: [], dirty: false, imMk1: null,
  live: { kv: Array(11).fill(64), pressed: new Map(), act: new Set(), pad: null, note: null, vel: null, taste: null, midiIn: null },
  midi: null, sxWait: null, busy: false, warnedUnknown: false, folds: new Set()
};
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
const noteName = n => NOTE_NAMES[n % 12] + (Math.floor(n / 12) - 2);
const hex2 = n => n.toString(16).toUpperCase().padStart(2, "0");
const r1 = v => Math.round(v * 10) / 10;
const store = {
  get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* privat */ } }
};
function toast(msg, ms = 2600) {
  const el = $("#toast");
  el.textContent = msg; el.classList.add("show");
  clearTimeout(toast.t); toast.t = setTimeout(() => el.classList.remove("show"), ms);
}
async function api(path, opt = {}) {
  opt.headers = Object.assign({ "X-ReEdit": "1", "X-ReEdit-Lang": LANG }, opt.headers || {});
  return fetch(path, opt);
}
async function apiJson(path, body) {
  const r = await api(path, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const j = await r.json().catch(() => ({ fehler: t("api.unreadable") }));
  if (!r.ok && !j.fehler) j.fehler = "HTTP " + r.status;
  return j;
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
function clamp(v, lo, hi) { v = parseInt(v, 10); if (isNaN(v)) v = lo; return Math.max(lo, Math.min(hi, v)); }

/* ============================================================ Zugriff auf die Belegung */
function entryOf(id, map = S.map) {
  const el = EL[id];
  if (!el || !map) return null;
  if (el.kind === "pad") return map.pads[id];
  if (el.kind === "button") return map.tasten[id];
  if (el.kind === "knob") return map.regler[id];
  return null;
}
function entryLabel(e) {
  if (!e) return "";
  if (e.art !== undefined) return e.art === "aus" ? "–" : "CC" + e.cc + (e.kanal !== 1 ? "·" + e.kanal : "");
  if (e.typ === "aus") return "–";
  const ch = e.kanal !== 1 ? "·" + e.kanal : "";
  if (e.typ === "note") return noteName(e.nummer) + ch;
  if (e.typ === "cc") return "CC" + e.nummer + ch;
  return "PC" + e.nummer + ch;
}
/* Kennung oben rechts im Inspektor: NOTE 36, CC 20, PC 5, AUS */
function entryTag(e) {
  if (!e) return "";
  if (e.art !== undefined) return e.art === "aus" ? t("tag.off") : "CC " + e.cc;
  if (e.typ === "aus") return t("tag.off");
  return (e.typ === "note" ? "NOTE " : e.typ === "cc" ? "CC " : "PC ") + e.nummer;
}
const isOff = e => !e || e.typ === "aus" || e.art === "aus";
function elName(id) {
  const el = EL[id];
  if (!el) return id;
  if (el.kind === "pad") return t("el.pad", String(el.pad + 1).padStart(2, "0"));
  if (el.kind === "knob") return el.knob < 8 ? t("el.knob", el.knob + 1) : el.label.charAt(0) + el.label.slice(1).toLowerCase();
  if (el.kind === "display") return t("el.display");
  if (el.disp) return t("el.dispBtn", el.disp);
  if (el.group) return "Group " + el.label;
  if (el.id === "pfeil_links") return t("el.arrowL");
  if (el.id === "pfeil_rechts") return t("el.arrowR");
  if (el.id === "step_links") return "STEP ◀";
  if (el.id === "step_rechts") return "STEP ▶";
  return el.label.replace("\n", " ");
}

function changed(rerenderInsp = true) {
  S.dirty = true;
  store.set("reedit-mk1.map", JSON.stringify(S.map));
  renderDevice();
  if (rerenderInsp) renderInsp(); else renderStatus();
}

/* Doppelte Belegung (wie mk1cfg.doppelte): gleiche Nachricht von mehreren Elementen */
function conflicts() {
  const seen = new Map();
  const add = (key, id) => { if (!seen.has(key)) seen.set(key, []); seen.get(key).push(id); };
  for (const el of ELEMENTS) {
    const e = entryOf(el.id);
    if (!e) continue;
    if (el.kind === "knob") { if (e.art !== "aus") add("cc/" + e.kanal + "/" + e.cc, el.id); }
    else if (e.typ !== "aus") add(e.typ + "/" + e.kanal + "/" + e.nummer, el.id);
  }
  return [...seen.entries()].filter(([, v]) => v.length > 1).map(([k, ids]) => {
    const [typ, ch, n] = k.split("/");
    const what = typ === "note" ? "Note " + n + " (" + noteName(+n) + ")" : typ === "cc" ? "CC " + n : t("entry.pc") + " " + n;
    return { ids, text: t("dup.line", what, ch, ids.map(elName).join(", ")) };
  });
}
function conflictIds() { const s = new Set(); conflicts().forEach(c => c.ids.forEach(i => s.add(i))); return s; }

/* ============================================================ Licht (einfarbig, Helligkeit 0..63) */
const lvA = v => Math.pow(Math.max(0, Math.min(63, v)) / 63, 0.55);
function mix(base, top, v) {          /* v 0..63 */
  const a = lvA(v);
  const p = h => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
  const b = p(base), c = p(top);
  return `rgb(${b.map((x, i) => Math.round(x * (1 - a) + c[i] * a)).join(",")})`;
}
/* Helligkeit eines Elements in der Vorschau: gedrückt/an = "LED an" (Pads: Velocity/2), sonst Ruhe */
function ledLevel(id) {
  const p = S.live.pressed.get(id);
  if (p !== undefined) return EL[id].kind === "pad" ? p >> 1 : S.map.led_an;
  return S.map.led_ruhe;
}

/* ============================================================ SVG zeichnen */
const grad = (id, stops, x2 = 0, y2 = 1) => `<linearGradient id="${id}" x1="0" y1="0" x2="${x2}" y2="${y2}">` +
  stops.map((c, i) => `<stop offset="${(i / (stops.length - 1)).toFixed(3)}" stop-color="${c}"/>`).join("") + `</linearGradient>`;
const DEFS = `<defs>
  ${grad("gEdge", ["#6b7980", "#4e5a60"])}
  ${grad("gCapA", ["#b4bcc0", "#a0abaf", "#859297"])}
  ${grad("gCapB", ["#b6c2c7", "#a6b3b9", "#8d9da4"])}
  ${grad("gBar", ["#adb6ba", "#89979d"])}
  ${grad("gMSock", ["#899198", "#545d62", "#2a3034", "#111518"])}
  ${grad("gMRing", ["#5c6368", "#1d2226", "#171a1d"])}
  ${grad("gMFlank", ["#555b60", "#2f3438", "#111416", "#0b0e10"])}
  ${grad("gMTop", ["#53595e", "#363b3e", "#24272a"])}
  ${grad("gPSock", ["#768087", "#474f53", "#111619"])}
  ${grad("gPRing", ["#576168", "#242a2d", "#171a1c"])}
  ${grad("gPMantel", ["#4a5258", "#373f45", "#20282d", "#11171a"], 1, 0)}
  ${grad("gPUnder", ["#353d42", "#181c1e"])}
  ${grad("gPTop", ["#525c62", "#3b444a", "#252c31"])}
  ${grad("gLcdBezel", ["#191d20", "#242b2e", "#5e6567"])}
  ${grad("gLcdGlass", ["#39454a", "#52646a", "#637479", "#718482", "#7d8c86"])}
  ${grad("gPadFlank", ["#a8adaa", "#767d7d"])}
  ${grad("gPadTop", ["#d3d7d3", "#c9ceca", "#b3b9b6"])}
  <filter id="fBtn" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="0" dy="1.76" stdDeviation="1.24" flood-color="#040405" flood-opacity=".69"/></filter>
  <filter id="fKnob" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="0" dy="2.7" stdDeviation="1.5" flood-color="#040405" flood-opacity=".74"/></filter>
  <filter id="fPad" x="-15%" y="-15%" width="130%" height="140%"><feDropShadow dx="0" dy="2.6" stdDeviation="1.7" flood-color="#040405" flood-opacity=".61"/></filter>
  <filter id="fLcd" x="-5%" y="-5%" width="110%" height="115%"><feDropShadow dx="0" dy=".8" stdDeviation=".6" flood-color="#040405" flood-opacity=".36"/></filter>
  <filter id="fGlow" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="5"/></filter>
  <filter id="fDot" x="-200%" y="-200%" width="500%" height="500%"><feDropShadow dx="0" dy="0" stdDeviation="4.5" flood-color="#2bb2ed" flood-opacity=".76"/></filter>
</defs>`;

/* Aufdruck, der zu keinem Element gehört */
function drawPrint() {
  const bar = (x, y, w, txt) => `<rect x="${x}" y="${y}" width="${w}" height="11.2" rx=".9" fill="url(#gBar)"/><text class="bar-lbl" x="${x + 3.2}" y="${y + 5.8}">${txt}</text>`;
  const sec = (x, y, txt, fs = 7.37, fill = "#d5dbdc") => `<text class="sec-lbl" x="${x}" y="${y}" font-size="${fs}" fill="${fill}">${txt}</text>`;
  return bar(36.1, 225.2, 197.1, "MASTER") + bar(36.1, 319.8, 197.1, "GROUPS") + bar(36.1, 451.2, 197.1, "TRANSPORT") + bar(258.9, 225.2, 387.9, "PADS")
    + sec(109.05, 473.2, "◀ STEP") + sec(160.25, 473.2, "STEP ▶")
    + sec(57.35, 511.4, "METRONOME", 6.6) + sec(109.05, 511.4, "COUNT IN", 7.2)
    + sec(136.25, 551.9, "REPLACE", 7.3)
    + `<g fill="#c1cbcf"><rect x="106.6" y="548.7" width="9.6" height=".9"/><rect x="155.6" y="548.7" width="9.6" height=".9"/>
       <rect x="106.6" y="543.8" width=".9" height="4.8"/><rect x="164.3" y="543.8" width=".9" height="4.8"/></g>`;
}

function renderDevice() {
  if (!S.map) return;
  const showMap = $("#showMap").checked, showLed = $("#showLed").checked, warn = conflictIds();
  let s = DEFS + `<image href="mk1_gehaeuse.webp" x="0" y="0" width="${DEV_W}" height="${DEV_H}" preserveAspectRatio="none"/>` + drawPrint();
  for (const el of ELEMENTS) {
    const cls = ["el"];
    if (S.sel === el.id) cls.push("sel");
    if (S.live.act.has(el.id)) cls.push("act");
    if (warn.has(el.id)) cls.push("warn");
    s += `<g class="${cls.join(" ")}" data-id="${el.id}">` + drawEl(el, showLed) + `</g>`;
  }
  if (showMap && S.sel && EL[S.sel] && EL[S.sel].kind !== "display") s += drawBadge(EL[S.sel]);
  $("#device").innerHTML = s;
}

function warnMark(x, y) {
  return `<g class="warnmark"><circle cx="${x}" cy="${y}" r="5" fill="#ffcc4d" stroke="#15171b" stroke-width="1"/><text x="${x}" y="${y + 3}" text-anchor="middle" font-size="8" font-weight="800" fill="#222" font-family="Arial">!</text></g>`;
}
/* Rechteck der sichtbaren Kappe (für Auswahl, Licht, Impuls) */
function capBox(el) {
  if (el.kind === "pad") return { x: el.x + .9, y: el.y + 10.3, w: 71.6, h: 62.7, r: 2.7 };
  if (el.kind === "knob") return el.master ? { x: el.x, y: el.y, w: el.w, h: el.h + 1.6, r: 20 } : { x: el.x, y: el.y + 1.3, w: el.w, h: el.h - 1.3, r: 18 };
  if (el.kind === "display") return { x: el.x, y: el.y, w: el.w, h: el.h, r: 4.2 };
  return { x: el.x + .5, y: el.y + .2, w: el.w - 1.1, h: el.h - 2, r: 2.2 };
}
/* MIDI-Impuls (Live-Test): abgedunkelt + blauer Punkt, wie im Konzept */
function impulse(b, big) {
  return `<rect x="${b.x}" y="${b.y}" width="${b.w}" height="${b.h}" rx="${Math.min(5, b.r)}" fill="#000" opacity=".37"/>
    <circle cx="${b.x + b.w / 2}" cy="${b.y + b.h / 2}" r="${big ? 6.5 : 4}" fill="#2bb3ee" filter="url(#fDot)"/>`;
}
function outline(b) {
  const p = 1.6;
  return `<rect class="outline" x="${r1(b.x - p)}" y="${r1(b.y - p)}" width="${r1(b.w + 2 * p)}" height="${r1(b.h + 2 * p)}" rx="${Math.min(b.r + 1.6, 6)}"/>`;
}
function capText(x, y, label, fs, fill) {
  const lines = label.split("\n");
  if (lines.length === 1) return `<text class="cap-lbl" x="${x}" y="${y}" font-size="${fs}" fill="${fill}">${esc(label)}</text>`;
  const lh = fs * 1.12, y0 = y - lh * (lines.length - 1) / 2;
  return lines.map((l, i) => `<text class="cap-lbl" x="${x}" y="${r1(y0 + i * lh)}" font-size="${fs}" fill="${fill}">${esc(l)}</text>`).join("");
}

function drawEl(el, showLed) {
  if (el.kind === "knob") return drawKnob(el);
  if (el.kind === "display") return drawDisplays(showLed);
  const act = S.live.act.has(el.id), b = capBox(el);
  let glow = "", lit = "";
  if (showLed) {
    const lv = ledLevel(el.id);
    if (lv > 0) {
      const a = lvA(lv);
      lit = `<rect x="${b.x}" y="${b.y}" width="${b.w}" height="${b.h}" rx="${b.r}" fill="#fff8ea" opacity="${(a * .8).toFixed(2)}"/>`;
      if (lv > 8) glow = `<rect x="${b.x - 2}" y="${b.y - 2}" width="${b.w + 4}" height="${b.h + 4}" rx="${b.r + 2}" fill="#ffe9c4" filter="url(#fGlow)" opacity="${(a * .85).toFixed(2)}"/>`;
    }
  }
  if (el.kind === "pad") {
    const lbl = (el.pad + 1) + " " + PAD_PRINT[el.pad];
    return `<rect class="hit" x="${el.x - 2}" y="${el.y - 2}" width="${el.w + 4}" height="${el.h + 4}"/>
      <text class="pad-lbl" x="${el.x}" y="${r1(el.y + 7.4)}" font-size="${el.pad === 9 ? 6.7 : 7.7}">${esc(lbl)}</text>${glow}
      <rect x="${el.x}" y="${r1(el.y + 10.3)}" width="${el.w}" height="65.6" rx="3.3" fill="url(#gPadFlank)" filter="url(#fPad)"/>
      <rect x="${b.x}" y="${b.y}" width="${b.w}" height="${b.h}" rx="${b.r}" fill="url(#gPadTop)" stroke="#e4e8e5" stroke-opacity=".68" stroke-width=".6"/>
      ${lit}${act ? impulse(b, true) : ""}${outline(b)}
      ${warnMark(b.x + b.w - 6, b.y + 6)}`;
  }
  /* Taste */
  const cx = r1(el.x + el.w / 2), cy = r1(b.y + b.h / 2);
  const label = el.label ? (el.dark
    ? `<rect x="${r1(el.x + 3.5)}" y="${r1(el.y + 2.7)}" width="${r1(el.w - 7.4)}" height="${r1(el.h - 6.4)}" rx="1" fill="#2c3236"/>` + capText(cx, cy, el.label, el.fs, "#e2e8e9")
    : capText(cx, cy, el.label, el.fs, el.group ? "#182329" : "#1b2227")) : "";
  const sec = el.sec ? `<text class="sec-lbl" x="${cx}" y="${r1(el.y - 3.7)}" font-size="7">${esc(el.sec)}</text>` : "";
  return `<rect class="hit" x="${el.x - 2}" y="${el.y - (el.sec ? 11 : 2)}" width="${el.w + 4}" height="${el.h + (el.sec ? 13 : 4)}"/>${sec}${glow}
    <rect x="${el.x}" y="${el.y}" width="${el.w}" height="${el.h}" rx="${el.capA ? 2.7 : 2.5}" fill="url(#gEdge)" filter="url(#fBtn)"/>
    <rect x="${b.x}" y="${b.y}" width="${b.w}" height="${b.h}" rx="${b.r}" fill="url(#${el.capA ? "gCapA" : "gCapB"})" stroke="#d4dcde" stroke-opacity=".36" stroke-width=".5"/>
    ${lit}${label}${act ? impulse(b, false) : ""}${outline(b)}
    ${warnMark(el.x + el.w - 1, el.y + 1)}`;
}

/* Endlosregler: Wert 0..127 der Vorschau als Zeiger auf der Oberseite */
function knobPointer(cx, cy, rx, ry, v) {
  const a = (-135 + v / 127 * 270) * Math.PI / 180;
  return `<line x1="${r1(cx + Math.sin(a) * rx * .25)}" y1="${r1(cy - Math.cos(a) * ry * .25)}" x2="${r1(cx + Math.sin(a) * rx * .82)}" y2="${r1(cy - Math.cos(a) * ry * .82)}" stroke="#e8ebf0" stroke-opacity=".85" stroke-width="1.6" stroke-linecap="round"/>`;
}
function drawKnob(el) {
  const v = S.live.kv[el.knob], act = S.live.act.has(el.id), x = el.x, y = el.y, b = capBox(el);
  let s;
  if (el.master) {
    const cx = r1(x + 20.05);
    s = `<rect class="hit" x="${x - 6}" y="${y - 3}" width="${el.w + 12}" height="${el.h + 22}"/>
      <ellipse cx="${cx}" cy="${r1(y + 20.85)}" rx="20.05" ry="19.25" fill="url(#gMSock)" filter="url(#fKnob)"/>
      <ellipse cx="${cx}" cy="${r1(y + 20.45)}" rx="18.45" ry="17.85" fill="url(#gMRing)"/>
      <ellipse cx="${cx}" cy="${r1(y + 19.25)}" rx="14.9" ry="17.25" fill="url(#gMFlank)"/>
      <ellipse cx="${cx}" cy="${r1(y + 14.35)}" rx="13.85" ry="13.55" fill="url(#gMTop)" stroke="#7c858b" stroke-opacity=".34" stroke-width=".5"/>
      ${knobPointer(cx, y + 14.35, 13.85, 13.55, v)}
      <text class="sec-lbl" x="${cx}" y="${r1(y + 55.4)}" font-size="7.3">${el.label}</text>`;
  } else {
    const cx = r1(x + 18.45), mx = x + 5.5;
    let ridges = "";
    [2.4, 6.9, 11.3, 15.8, 20.3].forEach((o, i) => { ridges += `<rect x="${r1(mx + o)}" y="${r1(y + 13.9)}" width="1.6" height="${i % 2 ? 15.5 : 14.6}" rx=".8" fill="#090e11" opacity=".32"/>`; });
    s = `<rect class="hit" x="${x - 4}" y="${y - 2}" width="${el.w + 8}" height="${el.h + 4}"/>
      <ellipse cx="${cx}" cy="${r1(y + 22.95)}" rx="18.45" ry="16.25" fill="url(#gPSock)" filter="url(#fKnob)"/>
      <ellipse cx="${cx}" cy="${r1(y + 22.65)}" rx="16.65" ry="14.95" fill="url(#gPRing)"/>
      <rect x="${r1(mx)}" y="${r1(y + 10.3)}" width="26" height="18" rx="4.3" fill="url(#gPMantel)"/>
      <ellipse cx="${r1(mx + 13)}" cy="${r1(y + 25.6)}" rx="13" ry="7.6" fill="url(#gPUnder)"/>${ridges}
      <ellipse cx="${cx}" cy="${r1(y + 13.1)}" rx="12.65" ry="11.8" fill="url(#gPTop)" stroke="#829099" stroke-opacity=".39" stroke-width=".67"/>
      ${knobPointer(cx, y + 13.1, 12.65, 11.8, v)}`;
  }
  const ob = { x: x - 2, y: y - 1, w: el.w + 4, h: (el.master ? el.h + 3 : el.h + 1), r: 18 };
  return s + (act ? `<circle cx="${r1(x + el.w / 2)}" cy="${r1(y + (el.master ? 14.4 : 13.1))}" r="4" fill="#2bb3ee" filter="url(#fDot)"/>` : "")
    + `<ellipse class="outline" cx="${r1(ob.x + ob.w / 2)}" cy="${r1(ob.y + ob.h / 2)}" rx="${r1(ob.w / 2)}" ry="${r1(ob.h / 2)}"/>`
    + warnMark(x + el.w - 2, y + 2);
}

/* Displays: Glas hellt mit dem Display-Licht auf, Inhalt wie die Live-Anzeige der Firmware */
function drawDisplays(showLed) {
  const lv = showLed ? S.map.display_licht : 0, a = lvA(lv);
  const fg = "#121a20";
  const L = S.live, f3 = v => v === null || v === undefined ? " --" : String(v).padStart(3, " ");
  const lines = [
    "PAD " + f3(L.pad) + "  NOTE " + f3(L.note),
    "VEL " + f3(L.vel) + "  " + t("lcd.key") + " " + f3(L.taste),
    "VOL " + f3(L.kv[8]) + " TMP " + f3(L.kv[9]) + " SW" + f3(L.kv[10]),
    L.midiIn || t("lcd.midiIn")
  ];
  let s = `<rect class="hit" x="${LCD[0].x - 2}" y="${LCD[0].y - 2}" width="${LCD[1].x + LCD_W - LCD[0].x + 4}" height="${LCD_H + 4}"/>`;
  for (const p of LCD) {
    const gx = p.x + 3.2, gy = p.y + 3.2;
    s += `<rect x="${p.x}" y="${p.y}" width="${LCD_W}" height="${LCD_H}" rx="4.2" fill="url(#gLcdBezel)" stroke="#15181a" stroke-opacity=".67" stroke-width=".96" filter="url(#fLcd)"/>
      <rect x="${r1(gx)}" y="${r1(gy)}" width="216.4" height="63.6" rx="3" fill="url(#gLcdGlass)"/>
      <rect x="${r1(gx)}" y="${r1(gy)}" width="216.4" height="63.6" rx="3" fill="#d6ecf6" opacity="${(a * .62).toFixed(2)}"/>
      <rect x="${r1(gx + .6)}" y="${r1(gy + .6)}" width="215.2" height="62.4" rx="2.6" fill="none" stroke="#040405" stroke-opacity=".45" stroke-width="1.6"/>`;
  }
  const lx = LCD[0].x + 11, ly = LCD[0].y + 21;
  lines.forEach((l, i) => { s += `<text class="lcd" x="${r1(lx)}" y="${r1(ly + i * 14)}" font-size="11.2" fill="${fg}">${esc(l)}</text>`; });
  const gx = LCD[1].x + 3.2, cw = 216.4 / 8;
  for (let i = 0; i < 8; i++) {
    const x = gx + i * cw + cw / 2, v = L.kv[i], h = v / 127 * 30;
    s += `<text class="lcd" x="${r1(x)}" y="${r1(LCD[1].y + 15)}" font-size="7.6" fill="${fg}" text-anchor="middle">${v}</text>
      <rect x="${r1(x - 6)}" y="${r1(LCD[1].y + 50 - h)}" width="12" height="${r1(h)}" fill="${fg}" opacity=".8"/>
      <rect x="${r1(x - 6)}" y="${r1(LCD[1].y + 20)}" width="12" height="30" fill="none" stroke="${fg}" stroke-width=".6"/>
      <text class="lcd" x="${r1(x)}" y="${r1(LCD[1].y + 60)}" font-size="6.6" fill="${fg}" text-anchor="middle">K${i + 1}</text>`;
  }
  s += `<rect class="outline" x="${LCD[0].x - 2}" y="${LCD[0].y - 2}" width="${r1(LCD[1].x + LCD_W - LCD[0].x + 4)}" height="${LCD_H + 4}" rx="6"/>`;
  return s;
}

/* Belegung des gewählten Elements als dunkles Schild (Schalter „Note der Auswahl“) */
function drawBadge(el) {
  const e = entryOf(el.id), txt = entryLabel(e) + (e && e.umschalter && !isOff(e) && e.typ !== "pc" ? " ⇄" : "");
  const b = capBox(el), big = el.kind === "pad", fs = big ? 15.4 : 10.5;
  const w = Math.max(big ? 32.2 : 26, txt.length * fs * .62 + (big ? 13 : 10)), h = big ? 24.4 : 17;
  const cx = b.x + b.w / 2;
  let cy = b.y + b.h / 2;
  if (el.kind === "knob") cy = el.y + el.h + (el.master ? 26 : 9);
  else if (el.kind === "button" && !el.disp) cy = el.y + el.h + 10;
  else if (el.disp) cy = el.y - 10;
  return `<g pointer-events="none"><rect x="${r1(cx - w / 2)}" y="${r1(cy - h / 2)}" width="${r1(w)}" height="${h}" rx="4.4" fill="#15171b" stroke="#ff7a1a" stroke-opacity="${big ? 0 : .7}" stroke-width="1"/>
    <text class="badge-txt" x="${r1(cx)}" y="${r1(cy + .5)}" font-size="${fs}" ${isOff(e) ? 'fill="#9aa3b0"' : ""}>${esc(txt)}</text></g>`;
}

/* Hinweis beim Überfahren: Name und Belegung */
function showTip(g) {
  const tip = $("#tip");
  if (!g) { tip.classList.add("hidden"); return; }
  const id = g.dataset.id, e = entryOf(id), wrap = $(".device-wrap").getBoundingClientRect(), r = g.getBoundingClientRect();
  tip.innerHTML = esc(elName(id)) + (e ? `<span class="mono">${esc(entryLabel(e))}</span>` : "");
  tip.style.left = (r.left + r.width / 2 - wrap.left) + "px";
  tip.style.top = (r.top - wrap.top - 6) + "px";
  tip.classList.remove("hidden");
}

/* ============================================================ Inspektor */
function seg(name, options, value) {
  return `<div class="seg" data-seg="${name}">` + options.map(([v, txt]) =>
    `<button data-v="${v}" class="${String(v) === String(value) ? "on" : ""}">${txt}</button>`).join("") + `</div>`;
}
const opts = (list, value) => list.map(([v, txt]) => `<option value="${v}" ${String(v) === String(value) ? "selected" : ""}>${esc(txt)}</option>`).join("");
const chanOpts = (value, withOff = false) => opts((withOff ? [[0, t("chan.off")]] : []).concat([...Array(16)].map((_, i) => [i + 1, String(i + 1)])), value);
const numOpts = (value, note) => opts([...Array(128)].map((_, i) => [i, note ? noteName(i) + " · " + i : String(i)]), value);
const fld = (label, inner) => `<div class="fld"><label>${label}</label>${inner}</div>`;
function expert() { return S.mode === "experte"; }
function head(eyebrow, title, tag, tagOff = false) {
  return `<div class="insp-head"><div style="flex:1;min-width:0"><div class="eyebrow">${esc(eyebrow)}</div><h2>${esc(title)}</h2></div>
    ${tag ? `<span class="tag ${tagOff ? "off" : ""}">${esc(tag)}</span>` : ""}</div>`;
}
/* Helligkeit 0..63 als Schieber mit Farbprobe */
function level(g, v, base = "#a6b3b9", top = "#fff8ea") {
  return `<div class="lvl"><span class="swatch" style="background:${mix(base, top, v)}"></span><input type="range" data-g="${g}" min="0" max="63" value="${v}"><output>${v}</output></div>`;
}
function fold(key, title, summary, body, warnSum = false) {
  return `<details class="fold" data-fold="${key}" ${S.folds.has(key) ? "open" : ""}><summary><h3>${title}</h3><span class="mono ${warnSum ? "warn" : ""}">${esc(summary)}</span></summary><div class="fold-b">${body}</div></details>`;
}
function lightBody(extra = "") {
  return extra + `<div class="row"><label>${t("g.ledOn")}</label>${level("led_an", S.map.led_an)}</div>
    <div class="row"><label>${t("g.ledIdle")}</label>${level("led_ruhe", S.map.led_ruhe)}</div>
    <div class="row"><label>${t("g.dispLight")}</label>${level("display_licht", S.map.display_licht, "#52646a", "#d6ecf6")}</div>
    <p class="help">${t("g.lightHelp")}</p>`;
}
const lightFold = (extra = "") => fold("light", t("g.light"), t("sum.light", S.map.led_an, S.map.display_licht), lightBody(extra));
function tplFold() {
  return fold("tpl", t("g.templates"), S.map.name || t("g.untitled"), `<div class="tpl">` + S.vorlagen.filter(x => x.belegung).map((x, i) =>
    `<button data-tpl="${i}"><b>${esc(tplName(x))}</b><span>${esc(tplDesc(x))}</span></button>`).join("") + `</div>`);
}
/* Gerätestand: stimmt die Belegung hier mit der in der MK1 überein? */
function statusCard() {
  let pill, text, btn = "";
  if (!S.imMk1) { pill = `<span class="pill dim">${t("st.unknown")}</span>`; text = t("st.unknownText"); }
  else {
    const same = JSON.stringify(canon(S.imMk1.belegung)) === JSON.stringify(canon(S.map));
    const when = t(S.imMk1.wie === "gelesen" ? "g.readAt" : "g.writtenAt", S.imMk1.zeit);
    pill = same ? `<span class="pill ok">${t("st.same")}</span>` : `<span class="pill warn">${t("st.diff")}</span>`;
    text = esc(when) + " " + (same ? t("g.sameText") : t("g.diffText"));
    if (!same) btn = `<div><button class="btn small" data-act="load-mk1">${t("g.takeMk1")}</button></div>`;
  }
  return `<div class="status"><div class="st-h"><strong>${t("st.title")}</strong>${pill}</div><p class="help">${text}</p>${btn}</div>`;
}

function renderInsp() {
  const box = $("#insp");
  if (!S.map) { box.innerHTML = `<p class="help">${t("insp.loading")}</p>`; return; }
  const el = S.sel && EL[S.sel];
  box.innerHTML = el ? elementPanel(el) : globalPanel();
  bindInsp();
  renderStatus();
}

function elementPanel(el) {
  if (el.kind === "display") return displayPanel();
  if (el.kind === "knob") return knobPanel(el);
  return buttonPanel(el);
}
/* „STANDARD“ oder „GEÄNDERT“ je Element (Vergleich mit der Standardbelegung) */
function stdMark(id) {
  const same = JSON.stringify(entryOf(id)) === JSON.stringify(entryOf(id, S.def));
  return `<span class="mono ${same ? "" : "acc"}">${same ? t("insp.std") : t("insp.changed")}</span>`;
}
function workCopyBox(id) {
  const same = JSON.stringify(entryOf(id)) === JSON.stringify(entryOf(id, S.def));
  return `<div class="box"><p class="help">${t("wc.text")}</p>${same ? "" : `<button class="btn small" data-act="reset-el">${t("wc.reset")}</button>`}</div>`;
}

function buttonPanel(el) {
  const e = entryOf(el.id), pad = el.kind === "pad", off = e.typ === "aus";
  const led = pad ? PAD_LED[el.pad] : TAST_LED[el.bit];
  const velTxt = S.map.velocity_fest ? t("det.velFix", S.map.velocity_fest) : t("g.velDyn");
  const beh = e.typ === "pc" ? t("det.onPress") : e.umschalter ? t("beh.toggle") : t("beh.momentary");
  const det = off ? t("typ.offHelp")
    : (e.typ === "note" ? noteName(e.nummer) : e.typ === "cc" ? "CC " + e.nummer : t("entry.pc") + " " + e.nummer)
      + " · " + t("chan.opt", e.kanal) + " · " + (pad && e.typ === "note" ? velTxt : beh);
  let h = head(t("insp.selected"), elName(el.id), entryTag(e), off);
  h += `<div class="details"><strong>${esc(det)}</strong><span>${t(pad ? "insp.hint.pad" : "insp.hint.button")}${expert() ? " · " + (pad ? "" : t("btn.bit", el.bit) + " · ") + "LED " + led : ""}</span></div>
    <div class="rule"></div>
    <div class="sec-head"><h3>${t("insp.assign")}</h3>${stdMark(el.id)}</div>
    <div class="grid2">
      ${fld(t("f.type"), `<select data-k="typ">${opts([["note", t("typ.note")], ["cc", t("typ.cc")], ["pc", t("typ.pc")], ["aus", t("typ.off")]], e.typ)}</select>`)}
      ${fld(t("lbl.channel"), `<select data-k="kanal" ${off ? "disabled" : ""}>${chanOpts(e.kanal)}</select>`)}`;
  if (!off) {
    h += fld(e.typ === "note" ? t("lbl.note") : e.typ === "cc" ? t("lbl.controller") : t("lbl.program"), `<select data-k="nummer">${numOpts(e.nummer, e.typ === "note")}</select>`);
    h += fld(t("f.behavior"), e.typ === "pc" ? `<select disabled><option>${t("det.onPress")}</option></select>`
      : `<select data-k="umschalter">${opts([["false", t("beh.momentary")], ["true", t("beh.toggle")]], String(!!e.umschalter))}</select>`);
  }
  if (pad) {
    const v = S.map.velocity_fest;
    h += fld(t("f.velocity"), `<select data-vel="1">${opts([["dyn", t("g.velDyn")], ["fest", t("g.velFix")]], v ? "fest" : "dyn")}</select>`);
    h += v ? fld(t("f.velValue"), `<input type="number" data-g="velocity_fest" min="1" max="127" value="${v}">`) : `<div></div>`;
  }
  h += `</div>`;
  if (pad && !S.map.velocity_fest) h += sensRow();
  if (!off) h += `<p class="help">${e.typ === "pc" ? t("beh.pcHelp") : t((e.umschalter ? "beh.toggleHelp." : "beh.momentaryHelp.") + e.typ + (pad ? ".pad" : ""))}${pad ? " " + t("f.velAll") : ""}</p>`;
  h += workCopyBox(el.id) + `<div class="rule"></div>`;
  const lightExtra = `<p class="help">${pad ? t("light.pad") : t("light.button")}${!off && e.typ !== "pc" ? " " + t("light.host", e.typ === "note" ? "Note " + e.nummer : "CC " + e.nummer, e.kanal) : ""}</p>`
    + (expert() ? `<p class="help">${S.map.roh_led_kanal ? t("light.raw", led, S.map.roh_led_kanal) : t("light.rawOff", led)}</p>` : "");
  h += lightFold(lightExtra) + tplFold();
  if (SEQ_KEYS.includes(el.id) || pad) h += fold("seq", t("card.seq"), "SHIFT + STEP", `<p class="help">${pad ? t("seq.pad") : el.id === "shift" || el.id === "step" ? t("seq.shiftStep") : el.group ? t("seq.group") : t("seq.key")}</p>`);
  if (pad) h += fold("quick", t("card.quick"), t("sum.pads"), `<div class="quick"><button class="btn small" data-act="pads-seq">${t("pads.seq")}</button><button class="btn small" data-act="pads-chan">${t("pads.chan")}</button></div><p class="help">${t("pads.help")}</p>`);
  return h + statusCard();
}
function sensRow() {
  return `<div class="row"><label>${t("g.sens")}</label><div class="lvl"><input type="range" data-g="empfindlichkeit" min="20" max="255" value="${S.map.empfindlichkeit}" style="direction:rtl"><output>${S.map.empfindlichkeit}</output></div></div>
    <div class="scale"><span>${t("g.sensHard")}</span><span>${t("g.sensSoft")}</span></div>`;
}

function knobPanel(el) {
  const e = entryOf(el.id), off = e.art === "aus";
  const arten = [["relativ", t("art.relativ")], ["absolut", t("art.absolut")]];
  if (expert() || e.art === "relativ2") arten.push(["relativ2", t("art.relativ2")]);
  arten.push(["aus", t("typ.off")]);
  const det = off ? t("typ.offHelp") : "CC " + e.cc + " · " + t("chan.opt", e.kanal) + " · " + t("art." + e.art);
  let h = head(t("insp.selected"), elName(el.id), entryTag(e), off);
  h += `<div class="details"><strong>${esc(det)}</strong><span>${el.knob < 8 ? t("kind.knob") : t("kind.master")} · ${t("insp.hint.knob")}</span></div>
    <div class="rule"></div>
    <div class="sec-head"><h3>${t("insp.assign")}</h3>${stdMark(el.id)}</div>
    <div class="grid2">
      ${fld(t("f.mode"), `<select data-k="art">${opts(arten, e.art)}</select>`)}
      ${fld(t("lbl.channel"), `<select data-k="kanal" ${off ? "disabled" : ""}>${chanOpts(e.kanal)}</select>`)}
      ${off ? "" : fld(t("lbl.controller"), `<select data-k="cc">${numOpts(e.cc, false)}</select>`)}
    </div>
    <p class="help">${t("art.help." + e.art)}</p>` + workCopyBox(el.id) + `<div class="rule"></div>`;
  h += lightFold() + tplFold();
  if (el.knob >= 9) h += fold("seq", t("card.seq"), "SHIFT + STEP", `<p class="help">${t("seq.knob")}</p>`);
  if (expert()) h += fold("quick", t("card.quick"), t("sum.knobs"), `<div class="quick"><button class="btn small" data-act="knobs-same">${t("knobs.same")}</button><button class="btn small" data-act="knobs-seq">${t("knobs.seq")}</button></div><p class="help">${t("knobs.help")}</p>`);
  return h + statusCard();
}

function displayPanel() {
  let h = head(t("insp.selected"), t("el.display"), "LCD", true);
  h += `<div class="details"><strong>${t("kind.display")}</strong><span>${t("insp.hint.display")}</span></div><div class="rule"></div>
    <div class="row"><label>${t("g.dispLight")}</label>${level("display_licht", S.map.display_licht, "#52646a", "#d6ecf6")}</div>
    <p class="help">${t("g.replugHelp")}</p><div class="rule"></div>`;
  h += fold("disp", t("disp.how"), "", `<p class="help">${t("disp.text")}</p>`) + lightFold() + tplFold();
  return h + statusCard();
}

function globalPanel() {
  const cf = conflicts();
  let h = head(t("insp.mapping"), S.map.name || t("g.untitled"), S.dirty ? t("insp.changed") : t("insp.std2"), !S.dirty);
  h += `<div class="details"><strong>${t("ov.sum", ELEMENTS.length - 1, cf.length)}</strong><span>${t("stage.hint")}</span></div><div class="rule"></div>`;
  h += fld(t("g.name"), `<input type="text" data-g="name" maxlength="60" value="${esc(S.map.name || "")}" placeholder="${esc(t("g.namePh"))}">`) + `<p class="help">${t("g.nameHelp")}</p>`;
  const v = S.map.velocity_fest;
  h += `<div class="sec-head"><h3>${t("g.pads")}</h3></div>
    <div class="row"><label>${t("g.velocity")}</label>${seg("velmode", [["dyn", t("g.velDyn")], ["fest", t("g.velFix")]], v ? "fest" : "dyn")}
    ${v ? `<input type="number" data-g="velocity_fest" min="1" max="127" value="${v}" style="width:80px">` : ""}</div>
    ${v ? `<p class="help">${t("g.velFixHelp", v)}</p>` : sensRow() + `<p class="help">${t("g.sensHelp")}</p>`}<div class="rule"></div>`;
  h += lightFold() + tplFold();
  if (cf.length) h += fold("dupes", t("g.dupes"), cf.length + "×", `<ul class="warnlist">${cf.map(c => `<li>${esc(c.text)}</li>`).join("")}</ul><p class="help">${t("g.dupesHelp")}</p>`, true);
  if (expert()) {
    h += fold("sp", t("sp.title"), t("sp.rawLed") + " " + (S.map.roh_led_kanal || t("chan.off")), `<div class="row"><label>${t("sp.rawLed")}</label><select data-gn="roh_led_kanal">${chanOpts(S.map.roh_led_kanal, true)}</select></div><p class="help">${t("sp.rawHelp")}</p>`);
    h += fold("ov", t("ov.title"), ELEMENTS.length - 1 + "", overviewTable());
    h += fold("hex", t("g.hexTitle"), "0x1F60 · 160 BYTE", `<div class="hex" id="hexView">…</div><p class="help">${t("g.hexHelp")}</p>`);
  }
  return h + statusCard();
}

function overviewTable() {
  let rows = "";
  const typ = e => e.art !== undefined ? (e.art === "aus" ? "–" : t("art.short." + e.art)) : e.typ === "aus" ? "–" : e.typ === "note" ? "Note" : e.typ === "cc" ? "CC" : t("typ.pcShort");
  for (const el of ELEMENTS.filter(x => x.kind !== "display")) {
    const e = entryOf(el.id), off = isOff(e);
    const n = e.art !== undefined ? e.cc : e.nummer;
    rows += `<tr data-goto="${el.id}" class="${S.sel === el.id ? "sel" : ""}"><td>${esc(elName(el.id))}</td><td>${typ(e)}</td>
      <td>${off ? "" : n + (e.typ === "note" ? " <span style='color:var(--dim)'>" + noteName(n) + "</span>" : "")}</td><td>${off ? "" : e.kanal}</td><td>${e.umschalter && !off ? t("ov.toggle") : ""}</td></tr>`;
  }
  return `<div style="max-height:340px;overflow:auto"><table class="ov"><thead><tr><th>${t("ov.element")}</th><th>${t("ov.type")}</th><th>${t("ov.nr")}</th><th>${t("ov.channel")}</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>`;
}

/* Statusleiste: Name der Belegung / Arbeitskopie */
function renderStatus() {
  if (!S.map) return;
  $("#sMap").textContent = (S.map.name || t("g.untitled")).toUpperCase() + " / " + (S.dirty ? t("status.changed") : t("status.unchanged"));
}

function bindInsp() {
  const box = $("#insp");
  box.querySelectorAll("[data-seg]").forEach(sg => sg.querySelectorAll("button").forEach(b => b.onclick = () => {
    if (sg.dataset.seg === "velmode") { S.map.velocity_fest = b.dataset.v === "fest" ? (S.map.velocity_fest || 100) : 0; changed(); }
  }));
  box.querySelectorAll("[data-vel]").forEach(sel => sel.onchange = () => { S.map.velocity_fest = sel.value === "fest" ? (S.map.velocity_fest || 100) : 0; changed(); });
  box.querySelectorAll("[data-k]").forEach(sel => sel.addEventListener("change", () => {
    const e = entryOf(S.sel); if (!e) return;
    const k = sel.dataset.k, v = sel.value;
    if (k === "typ") { e.typ = v; if (v === "pc") e.umschalter = false; }
    else if (k === "art") e.art = v;
    else if (k === "umschalter") e.umschalter = v === "true";
    else if (k === "kanal") e.kanal = clamp(v, 1, 16);
    else e[k] = clamp(v, 0, 127);
    changed();
  }));
  box.querySelectorAll("[data-g]").forEach(inp => {
    const g = inp.dataset.g;
    if (inp.type === "range") {
      inp.addEventListener("input", () => {
        S.map[g] = clamp(inp.value, +inp.min, +inp.max);
        inp.nextElementSibling.textContent = S.map[g];
        const sw = inp.parentElement.querySelector(".swatch");
        if (sw) sw.style.background = g === "display_licht" ? mix("#52646a", "#d6ecf6", S.map[g]) : mix("#a6b3b9", "#fff8ea", S.map[g]);
        changed(false);
      });
      inp.addEventListener("change", () => renderInsp());
    } else inp.addEventListener("change", () => {
      if (g === "name") S.map.name = inp.value.slice(0, 60);
      else S.map[g] = clamp(inp.value, +inp.min, +inp.max);
      changed();
    });
  });
  box.querySelectorAll("[data-gn]").forEach(inp => inp.addEventListener("change", () => { S.map[inp.dataset.gn] = clamp(inp.value, 0, 16); changed(); }));
  box.querySelectorAll("details[data-fold]").forEach(d => d.addEventListener("toggle", () => {
    if (d.open) S.folds.add(d.dataset.fold); else S.folds.delete(d.dataset.fold);
    if (d.open && d.dataset.fold === "hex") refreshHex();
  }));
  box.querySelectorAll("[data-tpl]").forEach(b => b.onclick = () => {
    const v = S.vorlagen.filter(x => x.belegung)[+b.dataset.tpl];
    confirmDlg(t("tpl.confirmTitle"), t("tpl.confirmText", esc(tplName(v))), t("tpl.load")).then(ok => {
      if (!ok) return;
      const m = structuredClone(v.belegung);
      m.name = tplName(v);
      loadMapping(m); toast(t("tpl.loaded", tplName(v)));
    });
  });
  box.querySelectorAll("[data-goto]").forEach(tr => tr.onclick = () => select(tr.dataset.goto));
  box.querySelectorAll("[data-act]").forEach(b => b.onclick = () => action(b.dataset.act));
  if ($("#hexView") && S.folds.has("hex")) refreshHex();
}

/* Vergleich zweier Belegungen ohne Name/Beschreibung */
function canon(m) {
  const { velocity_fest, empfindlichkeit, led_an, led_ruhe, display_licht, roh_led_kanal, tasten, pads, regler } = m;
  const sort = o => Object.fromEntries(Object.keys(o).sort().map(k => [k, o[k]]));
  return { velocity_fest, empfindlichkeit, led_an, led_ruhe, display_licht, roh_led_kanal, tasten: sort(tasten), pads: sort(pads), regler: sort(regler) };
}

function action(a) {
  if (a === "back" || a === "global") return select(null);
  if (a === "reset-el") {
    const e = entryOf(S.sel), d = entryOf(S.sel, S.def);
    if (!e || !d) return;
    Object.keys(e).forEach(k => delete e[k]); Object.assign(e, structuredClone(d));
    changed(); return toast(t("act.reset", elName(S.sel)));
  }
  if (a === "load-mk1") { loadMapping(structuredClone(S.imMk1.belegung)); S.dirty = false; renderInsp(); return toast(t("act.fromMk1")); }
  if (a === "pads-seq") {
    const src = entryOf(S.sel), base = Math.max(0, src.nummer - EL[S.sel].pad);
    for (let i = 0; i < 16; i++) Object.assign(S.map.pads["pad" + (i + 1)], structuredClone(src), { nummer: Math.min(127, base + i) });
    changed(); return toast(t("act.padsSeq", entryLabel(S.map.pads.pad1), entryLabel(S.map.pads.pad16)));
  }
  if (a === "pads-chan") {
    const ch = entryOf(S.sel).kanal;
    for (let i = 1; i <= 16; i++) S.map.pads["pad" + i].kanal = ch;
    changed(); return toast(t("act.padsChan", ch));
  }
  if (a === "knobs-same") {
    const src = entryOf(S.sel);
    for (const k of KNOBS) { S.map.regler[k].art = src.art; S.map.regler[k].kanal = src.kanal; }
    changed(); return toast(t("act.knobsSame"));
  }
  if (a === "knobs-seq") {
    const src = entryOf(S.sel), base = Math.max(0, src.cc - EL[S.sel].knob);
    KNOBS.forEach((k, i) => { S.map.regler[k].cc = Math.min(127, base + i); });
    changed(); return toast(t("act.knobsSeq", S.map.regler.k1.cc, S.map.regler.swing.cc));
  }
}

async function refreshHex() {
  const j = await apiJson("/api/pruefen", S.map);
  const box = $("#hexView"); if (!box) return;
  if (!j.ok) { box.textContent = t("hex.invalid", j.fehler || "?"); return; }
  const b = j.tabelle.match(/../g);
  let out = "";
  for (let i = 0; i < b.length; i += 16) out += (0x1F60 + i).toString(16).toUpperCase() + "  " + b.slice(i, i + 16).join(" ") + "\n";
  box.textContent = out;
}

/* ============================================================ Auswahl / Modus / Laden */
function select(id) {
  S.sel = id && EL[id] ? id : null;
  renderDevice(); renderInsp();
  $("#stageHint").classList.toggle("hidden", !!S.sel);
}
function setMode(m) {
  S.mode = m; store.set("reedit-mk1.mode", m);
  $("#modeSeg").querySelectorAll("button").forEach(b => b.classList.toggle("on", b.dataset.mode === m));
  renderInsp();
}
function mergeDefault(m) {             /* fehlende Teile mit der Standardbelegung auffüllen */
  const d = structuredClone(S.def);
  const out = Object.assign(d, m);
  for (const k of ["tasten", "pads", "regler"]) out[k] = Object.assign(structuredClone(S.def[k]), (m && m[k]) || {});
  return out;
}
function loadMapping(m) {
  S.map = mergeDefault(m); S.dirty = true;
  store.set("reedit-mk1.map", JSON.stringify(S.map));
  renderDevice(); renderInsp();
}

/* ============================================================ Dateien */
function download(blob, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}
const fileBase = () => (S.map.name || t("file.base")).replace(/[^A-Za-z0-9_-]+/g, "_").replace(/^_|_$/g, "") || t("file.base");
async function saveJson() {
  const j = await apiJson("/api/pruefen", S.map);
  if (!j.ok) return toast(t("save.failed", j.fehler), 5000);
  download(new Blob([JSON.stringify(S.map, null, 1)], { type: "application/json" }), fileBase() + ".mk1.reedit.json");
  S.dirty = false; renderInsp();
}
async function openFile(f) {
  let m;
  try { m = JSON.parse(await f.text()); } catch (e) { return toast(t("open.noJson"), 4000); }
  if (m && m.belegung && !m.tasten) m = m.belegung;          /* Vorlagen-Datei */
  if (!m || (m.format && m.format !== "mk1-reedit")) return toast(t("open.wrongDevice"), 6000);
  const j = await apiJson("/api/normalisieren", m);
  if (!j.ok) return toast(t("open.invalid", j.fehler), 6000);
  loadMapping(j.belegung); toast(t("open.done", j.belegung.name || f.name));
}

/* ============================================================ Dialoge */
function confirmDlg(title, html, yes = t("dlg.ok")) {
  const d = $("#dlgConfirm");
  $("#cfTitle").textContent = title; $("#cfBody").innerHTML = html; $("#cfYes").textContent = yes; $("#cfNo").textContent = t("dlg.cancel");
  d.showModal();
  return new Promise(res => {
    $("#cfYes").onclick = () => { d.close(); res(true); };
    $("#cfNo").onclick = () => { d.close(); res(false); };
    d.oncancel = () => res(false);
  });
}

/* ============================================================ MIDI (Web MIDI, mit SysEx zum Lesen/Schreiben) */
async function connectMidi() {
  if (!navigator.requestMIDIAccess) { toast(t("midi.noWebMidi"), 6000); return false; }
  let acc, sysex = true;
  try { acc = await navigator.requestMIDIAccess({ sysex: true }); }
  catch (e) {
    sysex = false;
    try { acc = await navigator.requestMIDIAccess(); } catch (e2) { toast(t("midi.denied", e2.message), 6000); return false; }
  }
  S.midi = { acc, sysex, inp: null, out: null, all: [] };
  const pick = list => list.find(p => /maschine\s*mk\s*1/i.test(p.name)) || list.find(p => /maschine/i.test(p.name)) || null;
  const attach = () => {
    const ins = [], outs = [];
    acc.inputs.forEach(i => { i.onmidimessage = null; ins.push(i); });
    acc.outputs.forEach(o => outs.push(o));
    S.midi.inp = pick(ins); S.midi.out = pick(outs);
    if (S.midi.inp) S.midi.inp.onmidimessage = onMidi;
    S.midi.all = ins.map(i => i.name);
    renderMidiTexts();
  };
  acc.onstatechange = attach; attach();
  return true;
}
function renderMidiTexts() {
  const chip = $("#midiChip"), dot = $("#sDot"), m = S.midi;
  chip.classList.remove("live", "nodev"); dot.classList.remove("live", "nodev");
  if (!m) {
    $("#midiTxt").textContent = t("midi.connect"); $("#sState").textContent = t("status.offline");
    $("#monTxt").textContent = t("mon.idle"); return;
  }
  if (m.inp) {
    chip.classList.add("live"); dot.classList.add("live"); $("#midiTxt").textContent = t("midi.live");
    $("#sState").textContent = t("status.live");
    $("#monTxt").textContent = t("mon.connected", m.inp.name) + (m.sysex ? "" : " " + t("mon.noSysex"));
  } else {
    chip.classList.add("nodev"); dot.classList.add("nodev"); $("#midiTxt").textContent = t("midi.noDev");
    $("#sState").textContent = t("status.nodev");
    $("#monTxt").textContent = t("mon.noDev", m.all.join(", ") || t("mon.none"));
  }
}
function logMidi(txt, who) {
  const box = $("#mlog");
  const div = document.createElement("div");
  div.innerHTML = `<span class="t">${new Date().toTimeString().slice(0, 8)}</span>  ${esc(txt)}${who ? `  <span class="who">→ ${esc(who)}</span>` : ""}`;
  box.appendChild(div);
  while (box.childNodes.length > 300) box.firstChild.remove();
  box.scrollTop = 1e9;
}
let rafPending = false;
function liveRender() { if (rafPending) return; rafPending = true; requestAnimationFrame(() => { rafPending = false; renderDevice(); }); }
function flash(id) { S.live.act.add(id); setTimeout(() => { S.live.act.delete(id); liveRender(); }, 260); }

function onMidi(ev) {
  const d = ev.data;
  if (d[0] === 0xF0) return onSysex(d);
  const [st, d1, d2 = 0] = d;
  const typ = st >> 4, ch = (st & 15) + 1;
  let kind, on = false;
  if (typ === 9) { kind = "note"; on = d2 > 0; }
  else if (typ === 8) kind = "note";
  else if (typ === 11) { kind = "cc"; on = d2 > 0; }
  else if (typ === 12) { kind = "pc"; on = true; }
  else return;
  const txt = (kind === "note" ? (on ? t("midi.noteOn") : t("midi.noteOff")) + " " + d1 + " " + noteName(d1) + (on ? " " + t("midi.vel") + " " + d2 : "")
    : kind === "cc" ? "CC " + d1 + " = " + d2 : t("midi.prog") + " " + d1) + " · " + t("midi.chan") + " " + ch;
  const hits = [];
  for (const el of ELEMENTS) {
    const e = entryOf(el.id);
    if (!e) continue;
    if (el.kind === "knob") {
      if (kind !== "cc" || e.art === "aus" || e.kanal !== ch || e.cc !== d1) continue;
      const k = el.knob, kv = S.live.kv;
      if (e.art === "absolut") kv[k] = d2;
      else kv[k] = Math.max(0, Math.min(127, kv[k] + (e.art === "relativ" ? d2 - 64 : (d2 > 63 ? d2 - 128 : d2))));
      hits.push(el.id);
    } else if (e.typ === kind && e.kanal === ch && e.nummer === d1) {
      if (kind === "pc") { S.live.pressed.set(el.id, 127); setTimeout(() => { S.live.pressed.delete(el.id); liveRender(); }, 200); }
      else if (on) S.live.pressed.set(el.id, el.kind === "pad" ? d2 : 127);
      else S.live.pressed.delete(el.id);
      if (on) {
        if (el.kind === "pad") { S.live.pad = el.pad + 1; S.live.note = d1; S.live.vel = d2; }
        else S.live.taste = el.bit;
      }
      hits.push(el.id);
    }
  }
  hits.forEach(flash);
  if (!hits.length) {
    if (on || kind === "cc") {
      logMidi(txt, t("midi.noMatch"));
      if (!S.warnedUnknown) { S.warnedUnknown = true; toast(t("midi.unknownToast"), 8000); }
    }
    return;
  }
  logMidi(txt, hits.map(elName).join(", "));
  liveRender();
}

/* ---- SysEx: F0 7D 4D 31 <Befehl> <Seite> [64 Halbbytes] F7 (siehe mk1cfg.py) */
const SX_HEAD = [0xF0, 0x7D, 0x4D, 0x31];
function onSysex(d) {
  if (d.length !== 71 || SX_HEAD.some((x, i) => d[i] !== x) || d[4] !== 2 || d[5] > 4 || d[70] !== 0xF7) return;
  const bytes = [];
  for (let i = 0; i < 32; i++) bytes.push((d[6 + 2 * i] << 4) | (d[7 + 2 * i] & 15));
  logMidi("SysEx " + t("sx.reply", d[5] + 1));
  if (S.sxWait && S.sxWait.page === d[5]) { const w = S.sxWait; S.sxWait = null; clearTimeout(w.timer); w.resolve(bytes); }
}
function sysexRequest(msg, page, ms = 2500) {
  return new Promise(resolve => {
    if (S.sxWait) { clearTimeout(S.sxWait.timer); S.sxWait.resolve(null); }
    S.sxWait = { page, resolve, timer: setTimeout(() => { S.sxWait = null; resolve(null); }, ms) };
    S.midi.out.send(msg);
  });
}
async function ensureMidi() {
  if (!S.midi && !(await connectMidi())) return false;
  if (!S.midi.inp || !S.midi.out) { toast(t("rw.noDev"), 6000); return false; }
  if (!S.midi.sysex) { toast(t("rw.noSysex"), 8000); return false; }
  return true;
}
const now = () => new Date().toLocaleString(LANG === "de" ? "de-DE" : "en-GB", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });

async function readFromMk1() {
  if (S.busy || !(await ensureMidi())) return;
  if (S.dirty && !(await confirmDlg(t("rd.title"), t("rd.dirty"), t("rd.go")))) return;
  S.busy = true; toast(t("rd.running"), 4000);
  try {
    const all = [];
    for (let p = 0; p < 5; p++) {
      const b = await sysexRequest([...SX_HEAD, 2, p, 0xF7], p);
      if (!b) return toast(t("rw.noReply"), 9000);
      all.push(...b);
    }
    const j = await apiJson("/api/aus_bytes", { tabelle: all.map(hex2).join("") });
    if (!j.ok) {
      if (j.leer) {
        S.imMk1 = { belegung: structuredClone(S.def), zeit: now(), wie: "gelesen" };
        renderInsp();
        return toast(t("rd.empty"), 8000);
      }
      return toast(t("rd.invalid", j.fehler), 8000);
    }
    S.imMk1 = { belegung: structuredClone(j.belegung), zeit: now(), wie: "gelesen" };
    j.belegung.name = t("rd.name");
    loadMapping(j.belegung); S.dirty = false; renderInsp();
    toast(t("rd.done"), 4000);
  } finally { S.busy = false; }
}

/* Schreiben: 5 Seiten zu 32 Byte; die Firmware antwortet je Seite mit dem, was danach im EEPROM steht */
async function openWrite() {
  if (S.busy) return;
  const j = await apiJson("/api/pruefen", S.map);
  if (!j.ok) return toast(t("save.failed", j.fehler), 6000);
  const d = $("#dlgWrite");
  $("#wrTitle").textContent = t("wr.title");
  const cf = conflicts();
  $("#wrBody").innerHTML = `<p>${t("wr.text", esc(S.map.name || t("g.untitled")))}</p>
    <div class="msg ok">${t("wr.safe")}</div>
    ${cf.length ? `<div class="msg warn">${t("wr.dupes", cf.length)}</div>` : ""}
    <ul class="steps" id="wrSteps">${[1, 2, 3, 4, 5].map(p => `<li data-p="${p - 1}"><span class="st"></span>${t("wr.page", p)}</li>`).join("")}</ul>
    <div id="wrMsg"></div>`;
  $("#wrFoot").innerHTML = `<button class="btn ghost" id="wrNo">${t("dlg.cancel")}</button><button class="btn primary" id="wrYes">${t("wr.go")}</button>`;
  d.showModal();
  $("#wrNo").onclick = () => d.close();
  d.oncancel = e => { if (S.busy) e.preventDefault(); };
  $("#wrYes").onclick = () => doWrite(j);
}
async function doWrite(j) {
  if (!(await ensureMidi())) return;
  const want = j.tabelle.match(/../g).map(x => parseInt(x, 16));
  const snapshot = structuredClone(S.map);
  S.busy = true;
  $("#wrYes").disabled = true; $("#wrNo").disabled = true;
  const li = p => $(`#wrSteps li[data-p="${p}"]`);
  let ok = true;
  try {
    for (let p = 0; p < 5; p++) {
      li(p).className = "doing";
      const b = await sysexRequest(j.sysex[p], p);
      const same = b && b.every((x, i) => x === want[p * 32 + i]);
      li(p).className = same ? "done" : "bad";
      if (!same) {
        ok = false;
        $("#wrMsg").innerHTML = `<div class="msg err">${b ? t("wr.mismatch", p + 1) : t("rw.noReply")}</div>`;
        break;
      }
    }
  } finally { S.busy = false; }
  $("#wrNo").disabled = false; $("#wrNo").textContent = t("dlg.close");
  $("#wrYes").remove();
  if (ok) {
    $("#wrMsg").innerHTML = `<div class="msg ok">${t("wr.done")}</div>`;
    S.imMk1 = { belegung: snapshot, zeit: now(), wie: "geschrieben" };
    S.dirty = false; renderInsp();
  }
}

/* ============================================================ Start */
function setLang(l) {
  if (l === LANG) return;
  setLangStore(l);
  applyI18n(); renderMidiTexts();
  if (S.map) renderDevice();
  renderInsp();
}
function tplName(v) { return (LANG === "en" && v.name_en) || v.name; }
function tplDesc(v) { return (LANG === "en" && v.beschreibung_en) || v.beschreibung || ""; }

async function init() {
  applyI18n(); renderMidiTexts();
  $("#langSeg").querySelectorAll("button").forEach(b => b.onclick = () => setLang(b.dataset.lang));
  $("#device").addEventListener("click", ev => { const g = ev.target.closest(".el"); select(g ? g.dataset.id : null); });
  $("#modeSeg").querySelectorAll("button").forEach(b => b.onclick = () => setMode(b.dataset.mode));
  $("#showMap").onchange = () => { store.set("reedit-mk1.showMap", $("#showMap").checked ? "1" : "0"); renderDevice(); };
  $("#showLed").onchange = () => { store.set("reedit-mk1.showLed", $("#showLed").checked ? "1" : "0"); renderDevice(); };
  $("#btnSave").onclick = saveJson;
  $("#btnOpen").onclick = () => $("#fileIn").click();
  $("#btnRead").onclick = readFromMk1;
  $("#btnWrite").onclick = openWrite;
  $("#fileIn").onchange = e => { const f = e.target.files[0]; e.target.value = ""; if (f) openFile(f); };
  $("#btnMon").onclick = () => $("#monitor").classList.toggle("hidden");
  $("#btnMonClose").onclick = () => $("#monitor").classList.add("hidden");
  $("#device").addEventListener("mouseover", ev => showTip(ev.target.closest(".el")));
  $("#device").addEventListener("mouseleave", () => showTip(null));
  $("#midiChip").onclick = connectMidi;
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && !document.querySelector("dialog[open]")) select(null);
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); saveJson(); }
  });
  if (store.get("reedit-mk1.showMap") === "0") $("#showMap").checked = false;
  if (store.get("reedit-mk1.showLed") === "0") $("#showLed").checked = false;

  const [def, vor] = await Promise.all([apiJson("/api/default"), apiJson("/api/vorlagen")]);
  S.def = def; S.vorlagen = Array.isArray(vor) ? vor : [];
  let m = null;
  try { m = JSON.parse(store.get("reedit-mk1.map") || "null"); } catch (e) { m = null; }
  if (m) { const j = await apiJson("/api/normalisieren", m); m = j.ok ? j.belegung : null; }
  if (!m) { m = structuredClone(def); if (LANG === "en") { const v = S.vorlagen.find(x => x.name === def.name); if (v) m.name = tplName(v); } }
  S.map = mergeDefault(m);
  S.dirty = false;
  const ping = () => fetch("/api/ping", { headers: { "X-ReEdit": "1" } }).catch(() => {});
  ping(); setInterval(ping, 5000);
  /* Test-Hilfen per URL (werden nicht gespeichert): ?mode=experte, ?sel=<Element-ID>, ?lang=en */
  const qp = new URLSearchParams(location.search);
  const qMode = qp.get("mode");
  if (qMode === "experte" || qMode === "einfach") { S.mode = qMode; $("#modeSeg").querySelectorAll("button").forEach(b => b.classList.toggle("on", b.dataset.mode === qMode)); }
  else setMode(store.get("reedit-mk1.mode") === "experte" ? "experte" : "einfach");
  renderDevice(); renderInsp();
  const qSel = qp.get("sel");
  if (qSel && EL[qSel]) select(qSel);
}
init();
