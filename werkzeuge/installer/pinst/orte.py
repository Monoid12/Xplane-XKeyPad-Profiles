"""Ordner und Programme des Systems (macOS / Windows), Prozess-Steuerung für X-Plane und die Stream-Deck-Software.

Ordner:
  Stream Deck     macOS ~/Library/Application Support/com.elgato.StreamDeck   Windows %APPDATA%\\Elgato\\StreamDeck
                  darin ProfilesV3 (Profile) und Plugins (Plugins)
  Zustand         macOS ~/Library/Application Support/P_Profile               Windows %LOCALAPPDATA%\\P_Profile
                  Register, Originale, Sprache, Update-Helfer, Protokoll
  Sicherungen     Dokumente/P_Profile_Sicherungen/<Zeitstempel>
  xPilot          macOS ~/Library/Application Support/org.vatsim.xpilot       Windows %APPDATA% oder %LOCALAPPDATA%
                  \\org.vatsim.xpilot (mit XpilotConfig.json)

Testmodus (nur Entwicklung): Umgebungsvariable P_TEST_WURZEL = Ordner. Dann liegen alle Ordner darunter
(home/…, Aufbau wie macOS), es wird kein Programm beendet oder gestartet, launchctl und die Windows-Aufgabenplanung
werden nicht aufgerufen. P_TEST_XPLANE=an meldet ein laufendes X-Plane, P_TEST_SD=an eine laufende Stream-Deck-Software.
"""
import json
import os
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


def private_kennungen():
    """Tastennamen-Anfänge privater Funktionen (<Zustand>/privat.json, {"tasten": [...]}). Die Datei gibt es nur auf dem
    Rechner des Autors: Konfigurationen und Stream-Deck-Profile mit solchen Tasten fasst der Installer dort nicht an."""
    try:
        with open(os.path.join(ZUSTAND, "privat.json"), encoding="utf-8") as f:
            return tuple(t.encode("utf-8") for t in json.load(f).get("tasten") or [] if t)
    except (OSError, ValueError, AttributeError):
        return ()


SICHERUNGEN = os.path.join(dokumente(), "P_Profile_Sicherungen")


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
