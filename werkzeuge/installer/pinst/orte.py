"""Ordner und Programme des Systems (macOS / Windows), Prozess-Steuerung für X-Plane und die Stream-Deck-Software.

Ordner:
  Stream Deck     macOS ~/Library/Application Support/com.elgato.StreamDeck   Windows %APPDATA%\\Elgato\\StreamDeck
                  darin ProfilesV3 (Profile) und Plugins (Plugins)
  Zustand         macOS ~/Library/Application Support/P_Profile               Windows %LOCALAPPDATA%\\P_Profile
                  Register, Originale, Sprache, Update-Helfer, Protokoll
  Sicherungen     Vorschlag Dokumente/P_Profile_Sicherungen/<Zeitstempel>, im Installer frei wählbar
                  (gemerkt in <Zustand>/einstellungen.json)
  xPilot          macOS ~/Library/Application Support/org.vatsim.xpilot       Windows %APPDATA% oder %LOCALAPPDATA%
                  \\org.vatsim.xpilot (mit XpilotConfig.json)

Testmodus (nur Entwicklung): Umgebungsvariable P_TEST_WURZEL = Ordner. Dann liegen alle Ordner darunter
(home/…, Aufbau wie macOS), es wird kein Programm beendet oder gestartet, launchctl und die Windows-Aufgabenplanung
werden nicht aufgerufen. P_TEST_XPLANE=an meldet ein laufendes X-Plane, P_TEST_SD=an eine laufende Stream-Deck-Software.
"""
import json
import os
import plistlib
import re
import subprocess
import sys
import time

TEST = os.environ.get("P_TEST_WURZEL", "")
WIN = sys.platform.startswith("win") and not TEST
MAC = not WIN
SD_BUNDLE = "com.elgato.StreamDeck"
SD_PROZESS_MAC = "Elgato Stream Deck.app/Contents/MacOS/Stream Deck"


def _home():
    return os.path.join(TEST, "home") if TEST else os.path.expanduser("~")


HOME = _home()
if WIN:
    _APPDATA = os.environ.get("APPDATA", os.path.join(HOME, "AppData", "Roaming"))
    _LOCAL = os.environ.get("LOCALAPPDATA", os.path.join(HOME, "AppData", "Local"))
    SD_DATEN = os.path.join(_APPDATA, "Elgato", "StreamDeck")
    ZUSTAND = os.path.join(_LOCAL, "P_Profile")
    XPILOT_KANDIDATEN = [os.path.join(_APPDATA, "org.vatsim.xpilot"), os.path.join(_LOCAL, "org.vatsim.xpilot")]
    XP_VORGABE = "C:\\X-Plane 12"
else:
    _AS = os.path.join(HOME, "Library", "Application Support")
    SD_DATEN = os.path.join(_AS, "com.elgato.StreamDeck")
    ZUSTAND = os.path.join(_AS, "P_Profile")
    XPILOT_KANDIDATEN = [os.path.join(_AS, "org.vatsim.xpilot")]
    XP_VORGABE = os.path.join(HOME, "X-Plane 12")
SD_PROFILE = os.path.join(SD_DATEN, "ProfilesV3")
SD_PLUGINS = os.path.join(SD_DATEN, "Plugins")
LAUNCH_AGENTS = os.path.join(HOME, "Library", "LaunchAgents")


def dokumente():
    if WIN:
        try:   # echter Ort des Ordners „Dokumente“ (kann umgeleitet sein, z. B. OneDrive)
            import ctypes.wintypes
            puffer = ctypes.create_unicode_buffer(ctypes.wintypes.MAX_PATH)
            ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, puffer)
            if puffer.value:
                return puffer.value
        except Exception:
            pass
    return os.path.join(HOME, "Documents")


def sd_geraeteliste():
    """Kennungen „@(1)[4057/<USB-Produkt>/<Seriennummer>]“ aller Geräte, die sich die Stream-Deck-Software gemerkt hat,
    auch wenn es zu ihnen noch kein Profil gibt. macOS: Einstellungsdatei, Eintrag Devices; Windows: Registry
    HKCU\\Software\\Elgato Systems GmbH\\StreamDeck\\Devices. Dort können die Schrägstriche der Kennung als Unterschlüssel
    abgelegt sein, deshalb werden die Pfade über mehrere Ebenen zusammengesetzt."""
    muster = re.compile(r"@\(\d+\)\[4057/\d+/[^\]/]+\]")
    namen = []
    if WIN:
        try:
            import winreg

            def gehe(schluessel, pfad, tiefe):
                for i in range(winreg.QueryInfoKey(schluessel)[0]):
                    name = winreg.EnumKey(schluessel, i)
                    voll = f"{pfad}/{name}" if pfad else name
                    namen.append(voll)
                    if tiefe:
                        with winreg.OpenKey(schluessel, name) as unter:
                            gehe(unter, voll, tiefe - 1)

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Elgato Systems GmbH\StreamDeck\Devices") as k:
                gehe(k, "", 3)
        except OSError:
            pass
    else:
        try:
            with open(os.path.join(HOME, "Library", "Preferences", SD_BUNDLE + ".plist"), "rb") as f:
                namen = list(plistlib.load(f).get("Devices") or {})
        except (OSError, ValueError, AttributeError, plistlib.InvalidFileException):
            pass
    aus = []
    for n in namen:
        for kennung in muster.findall(str(n)):
            if kennung not in aus:
                aus.append(kennung)
    return aus


def usb_geraete():
    """Kennungen derselben Form direkt aus USB (Hersteller 4057 = 0x0FD9 Elgato): Die Stream-Deck-Software bildet sie aus
    Produktnummer und USB-Seriennummer. macOS: ioreg (angeschlossene Geräte); Windows: Registry
    HKLM\\SYSTEM\\CurrentControlSet\\Enum\\USB (auch früher angeschlossene). So wird ein Gerät erkannt, wenn die
    Stream-Deck-Software noch nichts darüber gespeichert hat."""
    aus = []

    def dazu(produkt, serie):
        if produkt and serie:
            aus.append(f"@(1)[4057/{produkt}/{serie}]")

    if TEST:
        return aus
    if WIN:
        try:
            import winreg
            wurzel = r"SYSTEM\CurrentControlSet\Enum\USB"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, wurzel) as usb:
                for i in range(winreg.QueryInfoKey(usb)[0]):
                    name = winreg.EnumKey(usb, i)
                    m = re.fullmatch(r"VID_0FD9&PID_([0-9A-F]{4})", name, re.I)
                    if not m:
                        continue
                    with winreg.OpenKey(usb, name) as geraet:
                        for j in range(winreg.QueryInfoKey(geraet)[0]):
                            serie = winreg.EnumKey(geraet, j)
                            if "&" not in serie:             # mit „&“ = von Windows vergeben, keine Seriennummer
                                dazu(int(m.group(1), 16), serie)
        except OSError:
            pass
        return aus

    def gehe(o):
        if isinstance(o, dict):
            if o.get("idVendor") == 4057:
                dazu(o.get("idProduct"), o.get("USB Serial Number") or o.get("kUSBSerialNumberString"))
            for v in o.values():
                gehe(v)
        elif isinstance(o, list):
            for v in o:
                gehe(v)

    try:
        r = subprocess.run(["ioreg", "-p", "IOUSB", "-l", "-a"], capture_output=True, timeout=15)
        gehe(plistlib.loads(r.stdout))
    except (OSError, ValueError, subprocess.SubprocessError, plistlib.InvalidFileException):
        pass
    return aus


def private_kennungen():
    """Tastennamen-Anfänge privater Funktionen (<Zustand>/privat.json, {"tasten": [...]}). Die Datei gibt es nur auf dem
    Rechner des Autors: Konfigurationen und Stream-Deck-Profile mit solchen Tasten fasst der Installer dort nicht an."""
    try:
        with open(os.path.join(ZUSTAND, "privat.json"), encoding="utf-8") as f:
            return tuple(t.encode("utf-8") for t in json.load(f).get("tasten") or [] if t)
    except (OSError, ValueError, AttributeError):
        return ()


SICHERUNGEN_VORSCHLAG = os.path.join(dokumente(), "P_Profile_Sicherungen")
EINSTELLUNGEN = os.path.join(ZUSTAND, "einstellungen.json")


def _einstellungen():
    try:
        with open(EINSTELLUNGEN, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def sicherungen_wahl():
    """Gewählter Sicherungsordner, sonst der Vorschlag. Er kann gerade fehlen (Laufwerk nicht verbunden)."""
    p = _einstellungen().get("sicherungen")
    return p if isinstance(p, str) and os.path.isabs(p) else SICHERUNGEN_VORSCHLAG


def _beschreibbar(ordner):
    probe = os.path.join(ordner, ".p_probe_%d" % os.getpid())
    try:
        with open(probe, "w") as f:
            f.write("x")
        os.remove(probe)
        return True
    except OSError:
        return False


def sicherungen():
    """Ordner, in den gesichert wird. Ein selbst gewählter Ordner gilt nur, solange es ihn gibt und er beschreibbar ist;
    sonst gilt der Vorschlag. So gibt es immer eine Sicherung, und ein fehlendes Laufwerk wird nie als Ordner angelegt."""
    p = sicherungen_wahl()
    return p if p == SICHERUNGEN_VORSCHLAG or os.path.isdir(p) and _beschreibbar(p) else SICHERUNGEN_VORSCHLAG


def sicherungen_alle():
    """Alle Ordner, in denen Sicherungen liegen können: jetzige Wahl, frühere Wahlen, Vorschlag."""
    frueher = _einstellungen().get("sicherungen_frueher")
    aus = []
    for p in [sicherungen_wahl(), *(frueher if isinstance(frueher, list) else []), SICHERUNGEN_VORSCHLAG]:
        if isinstance(p, str) and p not in aus:
            aus.append(p)
    return aus


def sicherungen_setzen(pfad, xplane=None):
    """Sicherungsordner merken; None = zurück zum Vorschlag. Gibt "" zurück, sonst den Grund: "schreiben" oder "innen"
    (der Ordner liegt in X-Plane, bei Stream Deck oder im Zustandsordner und würde sich selbst mitsichern)."""
    d = _einstellungen()
    if pfad:
        pfad = os.path.abspath(pfad)
        echt = lambda p: os.path.normcase(os.path.realpath(p))
        if any(echt(pfad) == echt(o) or echt(pfad).startswith(echt(o) + os.sep) for o in (xplane, SD_DATEN, ZUSTAND) if o):
            return "innen"
        if not os.path.isdir(pfad) or not _beschreibbar(pfad):
            return "schreiben"
    alt = sicherungen_wahl()
    neu = pfad or SICHERUNGEN_VORSCHLAG
    if alt != neu:
        d["sicherungen_frueher"] = [p for p in dict.fromkeys([alt, *(d.get("sicherungen_frueher") or [])]) if p != neu]
    d["sicherungen"] = neu
    try:
        os.makedirs(ZUSTAND, exist_ok=True)
        with open(EINSTELLUNGEN + ".neu", "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(EINSTELLUNGEN + ".neu", EINSTELLUNGEN)
    except OSError:
        return "schreiben"
    return ""


def xpilot_ordner():
    """Einstellungsordner des xPilot-Clients oder None."""
    for o in XPILOT_KANDIDATEN:
        if os.path.isdir(o) and (MAC or os.path.exists(os.path.join(o, "XpilotConfig.json"))):
            return o
    return None


def _lauf(befehl, **kw):
    kw.setdefault("capture_output", True)
    kw.setdefault("text", True)
    if WIN:
        kw.setdefault("creationflags", 0x08000000)          # CREATE_NO_WINDOW: kein Konsolenfenster
    return subprocess.run(befehl, **kw)


# ---------------------------------------------------------------- Prozesse

def xplane_laeuft():
    if TEST:
        return os.environ.get("P_TEST_XPLANE") == "an"
    if WIN:
        r = _lauf(["tasklist", "/FI", "IMAGENAME eq X-Plane.exe", "/NH"])
        return "X-Plane.exe" in r.stdout
    return _lauf(["pgrep", "-x", "X-Plane"]).returncode == 0


def sd_laeuft():
    if TEST:
        return os.environ.get("P_TEST_SD") == "an"
    if WIN:
        r = _lauf(["tasklist", "/FI", "IMAGENAME eq StreamDeck.exe", "/NH"])
        return "StreamDeck.exe" in r.stdout
    return _lauf(["pgrep", "-f", SD_PROZESS_MAC]).returncode == 0


_sd_exe = None


def sd_beenden(hintergrund=False, warten=20):
    """Stream-Deck-Software ordentlich beenden (macOS: Beenden-Befehl, im Hintergrund per Signal TERM ohne
    Automations-Rückfrage; Windows: taskkill ohne /F). Nie hart abschießen: Schreibt Stream Deck beim Beenden nicht
    fertig, wären Profile beschädigt. True = beendet; False = läuft noch (der User beendet sie dann selbst)."""
    global _sd_exe
    if not sd_laeuft():
        return True
    if TEST:
        return False
    if WIN:
        r = _lauf(["powershell", "-NoProfile", "-Command",
                   "(Get-Process StreamDeck -ErrorAction SilentlyContinue | Select-Object -First 1).Path"])
        _sd_exe = r.stdout.strip() or _sd_exe
        _lauf(["taskkill", "/IM", "StreamDeck.exe"])
    elif hintergrund:
        _lauf(["pkill", "-TERM", "-f", SD_PROZESS_MAC])
    else:
        _lauf(["osascript", "-e", f'tell application id "{SD_BUNDLE}" to quit'])
    for _ in range(warten * 2):
        if not sd_laeuft():
            time.sleep(2)                                    # Stream Deck schreibt noch Dateien weg
            return True
        time.sleep(0.5)
    return False


def sd_starten():
    if TEST or sd_laeuft():
        return
    if WIN:
        exe = _sd_exe or os.path.join(os.environ.get("ProgramFiles", "C:\\Program Files"), "Elgato", "StreamDeck",
                                      "StreamDeck.exe")
        if os.path.exists(exe):
            subprocess.Popen([exe], creationflags=0x00000008)  # DETACHED_PROCESS
    else:
        _lauf(["open", "-b", SD_BUNDLE])


def ordner_zeigen(pfad):
    if TEST:
        return
    if WIN:
        os.startfile(pfad)                                   # noqa: Windows
    else:
        _lauf(["open", pfad])


def lauf(befehl, **kw):
    """Externes Programm ohne Konsolenfenster (für Helfer-Einrichtung)."""
    return _lauf(befehl, **kw)
