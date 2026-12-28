"""Voraussetzungen prüfen: Welche Fassung von X-KeyPad, dessen Stream-Deck-Plugin, FlyWithLua und der Stream-Deck-Software
ist installiert, und ist sie mindestens so neu wie die geprüfte? Nur lesend; der Hinweis sperrt die Installation nicht.

Quellen: X-KeyPad aus skunkcrafts_updater.cfg, ersatzweise Log.txt · Stream-Deck-Plugin aus manifest.json, verglichen mit
dem Paket, das X-KeyPad mitbringt · FlyWithLua aus der Programmdatei · Stream-Deck-Software aus Info.plist (macOS) bzw.
der Liste installierter Programme (Windows). Ist eine Fassung nicht lesbar, steht das da; geraten wird nichts.
"""
import glob
import json
import os
import plistlib
import re
import zipfile

from . import orte
from .texte import T

XKEYPAD, FLYWITHLUA, STREAMDECK = "1.7.0 Beta 27", "2.8.13", "7.1"        # geprüfte Mindestfassungen
SD_PLUGIN = "com.stickandrudderstudios.x-keypad"
URL = {"xkeypad": "https://stickandrudderstudios.com/x-keypad-for-x-keys/",
       "flywithlua": "https://forums.x-plane.org/files/file/82888-flywithlua-ng-next-generation-plus-edition-for-x-plane-12-win-lin-mac/",
       "streamdeck": "https://www.elgato.com/downloads"}


def zahl(v):
    """„1.7.0 Beta 27“ → (1, 7, 0, 27); eine fertige Fassung ohne Beta zählt höher als jede Beta."""
    haupt, _, beta = re.sub(r"(?i)\s*beta\s*", "b", v.strip()).partition("b")
    n = [int(x) for x in re.findall(r"\d+", haupt)][:3]
    n += [0] * (3 - len(n))
    b = re.findall(r"\d+", beta)
    return tuple(n) + (int(b[0]) if b else 9999,)


def _lies(pfad):
    try:
        with open(pfad, encoding="utf-8-sig", errors="ignore") as f:
            return f.read()
    except OSError:
        return ""


def xkeypad(xp):
    m = re.search(r"(?m)^version\|(.+)$", _lies(f"{xp}/Resources/plugins/X-KeyPad/skunkcrafts_updater.cfg")) or \
        re.search(r"X-KeyPad: Initialization complete for version (.+)", _lies(f"{xp}/Log.txt"))
    return m[1].strip() if m else ""


def flywithlua(xp):
    ordner = "mac_x64" if orte.MAC else "win_x64"
    for f in glob.glob(f"{glob.escape(xp)}/Resources/plugins/FlyWithLua/{ordner}/*.xpl"):
        try:
            with open(f, "rb") as d:
                m = re.search(rb"(\d+\.\d+\.\d+) build [A-Z][a-z]{2} ", d.read())
        except OSError:
            continue
        if m:
            return m[1].decode()
    return ""


def streamdeck():
    if orte.MAC:
        try:
            with open("/Applications/Elgato Stream Deck.app/Contents/Info.plist", "rb") as f:
                return str(plistlib.load(f).get("CFBundleShortVersionString") or "")
        except Exception:
            return ""
    try:
        import winreg
    except ImportError:
        return ""
    pfad = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    for wurzel in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for sicht in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(wurzel, pfad, 0, winreg.KEY_READ | sicht) as liste:
                    for i in range(winreg.QueryInfoKey(liste)[0]):
                        try:
                            with winreg.OpenKey(liste, winreg.EnumKey(liste, i)) as k:
                                if str(winreg.QueryValueEx(k, "DisplayName")[0]).strip() in ("Elgato Stream Deck", "Stream Deck"):
                                    return str(winreg.QueryValueEx(k, "DisplayVersion")[0])
                        except OSError:
                            continue
            except OSError:
                continue
    return ""


def _manifest_version(text):
    try:
        return str(json.loads(text).get("Version") or "")
    except (ValueError, AttributeError):
        return ""


def sd_plugin(xp):
    """(installiert?, Fassung, mitgelieferte Fassung) des X-KeyPad-Plugins in der Stream-Deck-Software."""
    ordner = os.path.join(os.path.dirname(orte.SD_PROFILE), "Plugins", SD_PLUGIN + ".sdPlugin")
    da = _manifest_version(_lies(os.path.join(ordner, "manifest.json")))
    dabei = ""
    try:
        with zipfile.ZipFile(f"{xp}/Resources/plugins/X-KeyPad/SD-Plugin/{SD_PLUGIN}.streamDeckPlugin") as z:
            for n in z.namelist():
                if n.endswith("manifest.json"):
                    dabei = _manifest_version(z.read(n).decode("utf-8-sig"))
                    break
    except (OSError, zipfile.BadZipFile, UnicodeDecodeError):
        pass
    return os.path.isdir(ordner), da, dabei


def pruefen(xp):
    """Liste (Name, gut?, Text, Adresse oder Ordner für den Knopf). gut = None: Fassung nicht lesbar."""
    if not xp:
        return []
    aus = []

    def dazu(schluessel, name, vorhanden, version, mindest):
        if not vorhanden:
            aus.append((name, False, T(f"fehlt, benötigt wird {mindest} oder neuer", f"missing, {mindest} or newer is needed"), URL[schluessel]))
        elif not version:
            aus.append((name, None, T(f"Version nicht lesbar, benötigt wird {mindest} oder neuer",
                                      f"version not readable, {mindest} or newer is needed"), URL[schluessel]))
        elif zahl(version) < zahl(mindest):
            aus.append((name, False, T(f"{version} ist zu alt, bitte auf {mindest} oder neuer aktualisieren",
                                       f"{version} is too old, please update to {mindest} or newer"), URL[schluessel]))
        else:
            aus.append((name, True, version, None))

    plugins = f"{xp}/Resources/plugins"
    hat_xk = os.path.isdir(f"{plugins}/X-KeyPad")
    dazu("xkeypad", "X-KeyPad", hat_xk, xkeypad(xp) if hat_xk else "", XKEYPAD)
    da, v, dabei = sd_plugin(xp)
    name = T("X-KeyPad-Plugin im Stream Deck", "X-KeyPad plugin in Stream Deck")
    ordner = f"{plugins}/X-KeyPad/SD-Plugin"
    ordner = ordner if os.path.isdir(ordner) else None
    if not da:
        aus.append((name, False, T("fehlt, ohne es zeigen die Tasten „NOT CONNECTED“. Datei im Ordner SD-Plugin doppelklicken",
                                   "missing, without it the keys show “NOT CONNECTED”. Double-click the file in the SD-Plugin folder"), ordner))
    elif v and dabei and [int(x) for x in re.findall(r"\d+", v)] < [int(x) for x in re.findall(r"\d+", dabei)]:
        aus.append((name, False, T(f"{v} ist älter als das deiner X-KeyPad-Fassung ({dabei}). Datei im Ordner SD-Plugin doppelklicken",
                                   f"{v} is older than the one of your X-KeyPad ({dabei}). Double-click the file in the SD-Plugin folder"), ordner))
    else:
        aus.append((name, True, v or T("installiert", "installed"), None))
    hat_lua = os.path.isdir(f"{plugins}/FlyWithLua")
    dazu("flywithlua", "FlyWithLua NG+", hat_lua, flywithlua(xp) if hat_lua else "", FLYWITHLUA)
    dazu("streamdeck", T("Stream-Deck-Software", "Stream Deck software"), os.path.isdir(os.path.dirname(orte.SD_PROFILE)),
         streamdeck(), STREAMDECK)
    return aus
