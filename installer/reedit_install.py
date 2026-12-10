"""Re:Edit MK1 mit dem Installer auf den Rechner bringen (kein eigenes Setup: der Firmware-Installer ist das einzige
Programm, das man herunterlaedt). Vorbild: Re:Connect F1 installer/reedit_install.py.

Der Installer traegt Re:Edit MK1 fertig in sich:
  Windows:  <RES>/reedit_app/ReEditMK1.exe                       (build_programs.py, PyInstaller --add-data)
  macOS:    Maschine MK1 - Re-Connect Installer.app/Contents/Resources/Re-Edit MK1.app   (make_mac_app.py)

Ziel:
  Windows:  %LOCALAPPDATA%\\Programs\\Maschine MK1 - Re-Connect\\ReEditMK1.exe, Verknuepfungen "Re-Edit MK1" im Startmenue
            (Ordner "Maschine MK1 - Re-Connect") und auf dem Desktop, Eintrag unter "Installierte Apps" (nur fuer den eigenen
            Benutzer, keine Adminrechte). Entfernen dort oder mit uninstall.cmd im Programmordner.
  macOS:    /Applications/Re-Edit MK1.app (wenn beschreibbar, sonst ~/Applications). Entfernen: in den Papierkorb.
"""
import os
import shutil
import subprocess
import sys

APP_DIR_NAME = "Maschine MK1 - Re-Connect"
EXE = "ReEditMK1.exe"
MAC_APP = "Re-Edit MK1.app"
LINK = "Re-Edit MK1.lnk"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\ReConnectMK1.ReEdit"
NO_WINDOW = 0x08000000

TEXT = {
    "ok": ("Re:Edit MK1 ist installiert: %s", "Re:Edit MK1 is installed: %s"),
    "links": ("Verknüpfungen: Startmenü (Maschine MK1 - Re-Connect → Re-Edit MK1) und Desktop",
              "Shortcuts: Start menu (Maschine MK1 - Re-Connect → Re-Edit MK1) and desktop"),
    "nolinks": ("Verknüpfungen konnten nicht angelegt werden (%s). Re:Edit MK1 liegt trotzdem unter %s.",
                "Could not create shortcuts (%s). Re:Edit MK1 is still in %s."),
    "busy": ("Re:Edit MK1 läuft gerade. Bitte schließen und noch einmal versuchen.",
             "Re:Edit MK1 is running. Please close it and try again."),
    "missing": ("Re:Edit MK1 ist in diesem Installer nicht enthalten (Start aus den Quellen: tools/reedit/reedit.py).",
                "Re:Edit MK1 is not included in this installer (from source: tools/reedit/reedit.py)."),
    "platform": ("Re:Edit MK1 kann hier nicht installiert werden (nur Windows und macOS). Start: tools/reedit/reedit.py",
                 "Re:Edit MK1 cannot be installed here (Windows and macOS only). Start: tools/reedit/reedit.py"),
    "fail": ("Re:Edit MK1 konnte nicht installiert werden: %s", "Re:Edit MK1 could not be installed: %s"),
}


def _t(key, lang, *a):
    s = TEXT[key][1 if lang else 0]
    return s % a if a else s


def res_dir():
    """<RES> = Ordner ueber installer/ (Quellbetrieb: der Projektordner)."""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def payload(res=None):
    """Pfad zur mitgelieferten ReEditMK1.exe bzw. Re-Edit MK1.app oder None."""
    res = res or res_dir()
    for p in (os.path.join(res, "reedit_app", EXE),
              os.path.join(os.path.dirname(res), MAC_APP)):          # macOS: Contents/Resources/Re-Edit MK1.app
        if os.path.exists(p):
            return p
    return None


# --------------------------------------------------------------------------------------------- Windows
def _known_folder(csidl, fallback):
    try:
        import ctypes
        from ctypes import wintypes
        buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
        if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf) == 0 and buf.value:
            return buf.value
    except Exception:                                      # noqa: BLE001
        pass
    return fallback


def win_dirs():
    """(Programmordner, Startmenue-Ordner, Desktop)"""
    home = os.path.expanduser("~")
    local = os.environ.get("LOCALAPPDATA") or os.path.join(home, "AppData", "Local")
    roaming = os.environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
    programs = _known_folder(0x02, os.path.join(roaming, "Microsoft", "Windows", "Start Menu", "Programs"))
    desktop = _known_folder(0x10, os.path.join(home, "Desktop"))
    return (os.path.join(local, "Programs", APP_DIR_NAME), os.path.join(programs, APP_DIR_NAME), desktop)


PS_LINK = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:MK1_LNK); $s.TargetPath = $env:MK1_TGT; "
           "$s.WorkingDirectory = $env:MK1_WD; $s.IconLocation = $env:MK1_TGT + ',0'; "
           "$s.Description = 'Re:Edit MK1 - MIDI editor for the Maschine MK1'; $s.Save()")


def _shortcut(lnk, target):
    env = dict(os.environ, MK1_LNK=lnk, MK1_TGT=target, MK1_WD=os.path.dirname(target))
    r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                        "-Command", PS_LINK], env=env, capture_output=True, text=True, encoding="oem",
                       errors="replace", timeout=60, creationflags=NO_WINDOW)
    if r.returncode != 0 or not os.path.isfile(lnk):
        raise OSError((r.stderr or r.stdout or "PowerShell %d" % r.returncode).strip()[:300])


def _uninstall_cmd(app_dir, menu_dir, desktop):
    q = lambda p: '"%s"' % p.replace("%", "%%")                                  # noqa: E731
    return "\r\n".join([
        "@echo off",
        "chcp 65001 >nul",
        "rem Re:Edit MK1 (Maschine MK1 - Re:Connect) entfernen / remove. Backups in Dokumente\\ReConnect-MK1-Backup bleiben.",
        "taskkill /im %s /f >nul 2>&1" % EXE,
        "del /q %s >nul 2>&1" % q(os.path.join(menu_dir, LINK)),
        "rmdir %s >nul 2>&1" % q(menu_dir),
        "del /q %s >nul 2>&1" % q(os.path.join(desktop, LINK)),
        "reg delete \"HKCU\\%s\" /f >nul 2>&1" % UNINSTALL_KEY,
        "cd /d \"%TEMP%\"",
        "start \"\" /b cmd /c ping -n 3 127.0.0.1 ^>nul ^& rmdir /s /q %s" % q(app_dir),
        "",
    ])


def _register(app_dir, exe, size):
    import winreg
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import mk1_installer as zi
    k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    try:
        vals = {
            "DisplayName": "Re:Edit MK1 (Maschine MK1 - Re:Connect)",
            "DisplayVersion": zi.VERSION,
            "Publisher": "AdTurntables",
            "DisplayIcon": exe,
            "InstallLocation": app_dir,
            "UninstallString": 'cmd.exe /c ""%s""' % os.path.join(app_dir, "uninstall.cmd"),
        }
        for name, v in vals.items():
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, v)
        for name in ("NoModify", "NoRepair"):
            winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, max(1, size // 1024))
    finally:
        winreg.CloseKey(k)


def _copy_licenses(res, dst):
    out = os.path.join(dst, "licenses")
    os.makedirs(out, exist_ok=True)
    p = os.path.join(res, "installer", "THIRD_PARTY_NOTICES.txt")
    if os.path.isfile(p):
        shutil.copyfile(p, os.path.join(dst, "THIRD_PARTY_NOTICES.txt"))
    lic = os.path.join(res, "installer", "licenses")
    if os.path.isdir(lic):
        for name in os.listdir(lic):
            shutil.copyfile(os.path.join(lic, name), os.path.join(out, name))


def install_windows(src, res, lang, app_dir=None, shortcuts=True):
    own = app_dir is None
    std_dir, menu_dir, desktop = win_dirs()
    app_dir = app_dir or std_dir
    os.makedirs(app_dir, exist_ok=True)
    exe = os.path.join(app_dir, EXE)
    tmp = exe + ".new"
    shutil.copyfile(src, tmp)
    try:
        os.replace(tmp, exe)
    except PermissionError:
        os.remove(tmp)
        raise OSError(_t("busy", lang))
    _copy_licenses(res, app_dir)
    lines = [_t("ok", lang, exe)]
    if own:
        with open(os.path.join(app_dir, "uninstall.cmd"), "w", encoding="utf-8", newline="") as fh:
            fh.write(_uninstall_cmd(app_dir, menu_dir, desktop))
        try:
            _register(app_dir, exe, os.path.getsize(exe))
        except OSError:
            pass
    if shortcuts:
        try:
            os.makedirs(menu_dir, exist_ok=True)
            _shortcut(os.path.join(menu_dir, LINK), exe)
            _shortcut(os.path.join(desktop, LINK), exe)
            lines.append(_t("links", lang))
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            lines.append(_t("nolinks", lang, e, app_dir))
    return exe, lines


# --------------------------------------------------------------------------------------------- macOS
MAC_DIRS = ("/Applications", os.path.join(os.path.expanduser("~"), "Applications"))


def _swap(tmp, dst):
    """Neue App an ihren Platz; die alte erst beiseite, bei einem Fehler zurueck."""
    old = dst + ".alt"
    if os.path.exists(old):
        shutil.rmtree(old, ignore_errors=True)
    if os.path.exists(dst):
        os.rename(dst, old)
    try:
        os.rename(tmp, dst)
    except OSError:
        if os.path.exists(old):
            os.rename(old, dst)
        raise
    shutil.rmtree(old, ignore_errors=True)


def _install_mac_into(src, app_dir):
    os.makedirs(app_dir, exist_ok=True)
    dst = os.path.join(app_dir, MAC_APP)
    tmp = dst + ".neu"
    if os.path.exists(tmp):
        shutil.rmtree(tmp)
    try:
        subprocess.run(["ditto", src, tmp], check=True, timeout=300)
        subprocess.run(["xattr", "-dr", "com.apple.quarantine", tmp], capture_output=True, timeout=120)
        _swap(tmp, dst)
    finally:
        if os.path.exists(tmp):
            shutil.rmtree(tmp, ignore_errors=True)
    return dst


def install_mac(src, lang, app_dir=None):
    err = None
    for d in ([app_dir] if app_dir else MAC_DIRS):
        try:
            dst = _install_mac_into(src, d)
        except (OSError, subprocess.SubprocessError) as e:
            err = e
            continue
        return dst, [_t("ok", lang, dst)]
    raise err


# --------------------------------------------------------------------------------------------- gemeinsam
def install(lang=0, target_dir=None, shortcuts=True, res=None, platform=None):
    """Rueckgabe (ok, Pfad oder None, [Textzeilen]). target_dir: anderer Ordner (Tests), dann ohne Registry-Eintrag."""
    platform = platform or sys.platform
    res = res or res_dir()
    if platform not in ("win32", "darwin"):
        return False, None, [_t("platform", lang)]
    src = payload(res)
    if not src:
        return False, None, [_t("missing", lang)]
    try:
        if platform == "win32":
            path, lines = install_windows(src, res, lang, target_dir, shortcuts and target_dir is None)
        else:
            path, lines = install_mac(src, lang, target_dir)
    except (OSError, subprocess.SubprocessError) as e:
        return False, None, [_t("fail", lang, e)]
    return True, path, lines


def launch(path):
    if sys.platform == "win32":
        os.startfile(path)                                 # noqa: S606 - eigenes Programm
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        raise OSError(path)
