"""Gemeinsamer Kern des Plugins P_Settings: Pfade, Protokoll, gemerkte Einstellungen, Sprache, Befehle und eigene Datarefs.

Sichtbar heißt das Plugin P_Settings (Menü, Fenster, Plugin-Verwaltung). Intern heißt es weiter P_Steuerung: Ordner
p_steuerung, Befehle und Datarefs P_Steuerung/…, Einstellungsdatei P_Steuerung.json; darauf bauen die Tasten der
Profile und das Stream-Deck-Plugin „P_Profile Profilwechsel“ auf.

Alle Bausteine (slm, tueren, verwaltung, fenster) holen sich hier, was sie mit X-Plane verbindet. Befehle und
Datarefs werden beim Start des Plugins angelegt, also bevor ein Flugzeug lädt: X-KeyPad verwirft die ganze
Konfiguration eines Flugzeugs, wenn ein dort genannter Befehl beim Laden fehlt.

Gemerkte Einstellungen: Output/preferences/P_Steuerung.json (ein JSON-Objekt, Schlüssel je Baustein).
Sprache des Fensters und Menüs: Abschnitt „fenster“, Schlüssel „sprache“ („en“ oder „de“, Grundwert „en“).
Meldungen: X-Plane-Log (Log.txt) und XPPython3Log.txt, jeweils mit „P_Steuerung:“ bzw. dem Kürzel des Bausteins.
"""
import json
import os

from XPPython3 import xp

VERSION = "5.3.1"
NAME = "P_Settings"                                           # sichtbarer Name (Menü, Fenstertitel, Plugin-Verwaltung)
SYSTEM = xp.getSystemPath()                                   # X-Plane-Hauptordner, mit Trenner am Ende
PREF = os.path.join(SYSTEM, "Output", "preferences")
EINSTELLUNGEN = os.path.join(PREF, "P_Steuerung.json")
PLUGINS = os.path.join(SYSTEM, "Resources", "plugins")
FWL_SKRIPTE = os.path.join(PLUGINS, "FlyWithLua", "Scripts")
SLM_ORDNER = os.path.join(PLUGINS, "SimLoadManager")
ADMIN = os.path.join(PLUGINS, "P_Admin")                       # eigene Hardware-Skripte; nie Teil des Release
PAKET = os.path.join(PLUGINS, "P_Profile")                     # vom Installer bzw. Updater eingespielter Paketordner


def meldung(text, kuerzel="P_Steuerung"):
    """Eine Zeile in Log.txt und XPPython3Log.txt."""
    zeile = f"{kuerzel}: {text}"
    xp.debugString(zeile + "\n")
    xp.log(zeile)


# ------------------------------------------------------------------------------------------- gemerkte Einstellungen

_merk = None


def merk():
    """Alle gemerkten Einstellungen (dict); beim ersten Aufruf aus der Datei gelesen."""
    global _merk
    if _merk is None:
        try:
            with open(EINSTELLUNGEN, encoding="utf-8") as f:
                _merk = json.load(f)
            if not isinstance(_merk, dict):
                _merk = {}
        except (OSError, ValueError):
            _merk = {}
    return _merk


def merken():
    """Schreibt die Einstellungen über eine Zwischendatei (bricht X-Plane mitten im Schreiben ab, bleibt die alte)."""
    tmp = EINSTELLUNGEN + ".neu"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(merk(), f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, EINSTELLUNGEN)
    except OSError as e:
        meldung(f"Einstellungen nicht gespeichert ({e})")


def abschnitt(name):
    """Teil der Einstellungen für einen Baustein (wird angelegt, falls er fehlt)."""
    return merk().setdefault(name, {})


# ------------------------------------------------------------------------------------------- Sprache

SPRACHEN = ("en", "de")


def sprache():
    """Gewählte Sprache des Fensters und Menüs: „en“ (Grundwert) oder „de“."""
    s = abschnitt("fenster").get("sprache")
    return s if s in SPRACHEN else "en"


def sprache_setzen(s):
    if s in SPRACHEN and s != sprache():
        abschnitt("fenster")["sprache"] = s
        merken()


def t(en, de):
    """Text in der gewählten Sprache."""
    return de if sprache() == "de" else en


# ------------------------------------------------------------------------------------------- Befehle

_befehle = []                                                  # (Befehl, Handler) für das Abmelden


def befehl(name, beschreibung, aktion, gehalten=None):
    """Legt einen X-Plane-Befehl an. aktion() läuft beim Drücken; gehalten(phase) – falls angegeben – bei jeder Phase
    (xp.CommandBegin/Continue/End), etwa für Befehle, die wie ein gehaltener Knopf wirken."""
    ref = xp.createCommand(name, beschreibung)

    def handler(_ref, phase, _refcon):
        try:
            if gehalten is not None:
                gehalten(phase)
            elif phase == xp.CommandBegin:
                aktion()
        except Exception as e:                                 # ein Fehler darf X-Plane nicht anhalten
            meldung(f"Fehler in {name}: {e!r}")
        return 1

    xp.registerCommandHandler(ref, handler, 1, None)
    _befehle.append((ref, handler))
    return ref


def mithoeren(name, aktion):
    """Ruft aktion() auf, sobald ein vorhandener Befehl eines anderen Plugins gedrückt wird; der Befehl läuft unverändert
    weiter. False, wenn es ihn (noch) nicht gibt."""
    ref = xp.findCommand(name)
    if ref is None:
        return False

    def handler(_ref, phase, _refcon):
        try:
            if phase == xp.CommandBegin:
                aktion()
        except Exception as e:                                 # ein Fehler darf X-Plane nicht anhalten
            meldung(f"Fehler beim Mithören von {name}: {e!r}")
        return 1

    xp.registerCommandHandler(ref, handler, 1, None)
    _befehle.append((ref, handler))
    return True


def befehle_abmelden():
    for ref, handler in _befehle:
        xp.unregisterCommandHandler(ref, handler, 1, None)
    _befehle.clear()


def kommando(name):
    """Führt einen vorhandenen Befehl einmal aus; False, wenn es ihn nicht gibt."""
    ref = xp.findCommand(name)
    if ref is None:
        return False
    xp.commandOnce(ref)
    return True


# ------------------------------------------------------------------------------------------- eigene Datarefs

class Wert:
    """Eigener, nur lesbarer Dataref (Int oder Float); der Wert steht in .wert."""

    def __init__(self, name, typ=int, wert=0):
        self.name, self.wert = name, wert
        if typ is int:
            self.ref = xp.registerDataAccessor(name, xp.Type_Int, 0, readInt=lambda _r: int(self.wert))
        else:
            self.ref = xp.registerDataAccessor(name, xp.Type_Float, 0, readFloat=lambda _r: float(self.wert))
        _werte.append(self)


_werte = []


class Text:
    """Eigener, nur lesbarer Text-Dataref (Bytes, UTF-8); der Text steht in .text. X-KeyPad zeigt ihn als „Substring“."""

    def __init__(self, name, text=""):
        self.name, self.text = name, text
        self.ref = xp.registerDataAccessor(name, xp.Type_Data, 0, readData=self._lesen)
        _werte.append(self)

    def _lesen(self, _ref, werte, versatz, anzahl):
        b = self.text.encode("utf-8")
        if werte is None:                                      # X-Plane fragt nach der Länge
            return len(b)
        teil = list(b[versatz:versatz + anzahl])
        werte.extend(teil)
        return len(teil)


def werte_abmelden():
    for w in _werte:
        xp.unregisterDataAccessor(w.ref)
    _werte.clear()


# ------------------------------------------------------------------------------------------- Datarefs des Sims

_refs = {}


def ref(name):
    """Dataref-Handle oder None. Gefundene werden zwischengespeichert; ein fehlender wird beim nächsten Aufruf neu
    gesucht (Flugzeug-Plugins legen ihre Datarefs teils erst nach dem Laden an)."""
    r = _refs.get(name)
    if r is None:
        r = xp.findDataRef(name)
        if r is not None:
            _refs[name] = r
    return r


def refs_vergessen():
    """Nach einem Flugzeugwechsel: Datarefs neu suchen (das neue Flugzeug legt andere an)."""
    _refs.clear()


def lies(name, index=None):
    """Zahl aus einem Dataref (Int/Float/Double, bei Arrays der Eintrag index); None, wenn es ihn nicht gibt."""
    r = ref(name)
    if r is None:
        return None
    t = xp.getDataRefTypes(r)
    if index is not None:
        werte = []
        if t & xp.Type_FloatArray:
            xp.getDatavf(r, werte, index, 1)
        elif t & xp.Type_IntArray:
            xp.getDatavi(r, werte, index, 1)
        return werte[0] if werte else None
    if t & xp.Type_Int:
        return xp.getDatai(r)
    if t & xp.Type_Float:
        return xp.getDataf(r)
    if t & xp.Type_Double:
        return xp.getDatad(r)
    return None


def schreib(name, wert, index=None):
    """Schreibt eine Zahl (bei Arrays an index); False, wenn es den Dataref nicht gibt."""
    r = ref(name)
    if r is None:
        return False
    t = xp.getDataRefTypes(r)
    if index is not None:
        if t & xp.Type_FloatArray:
            xp.setDatavf(r, [float(wert)], index, 1)
        elif t & xp.Type_IntArray:
            xp.setDatavi(r, [int(wert)], index, 1)
        return True
    if t & xp.Type_Int:
        xp.setDatai(r, int(wert))
    elif t & xp.Type_Float:
        xp.setDataf(r, float(wert))
    elif t & xp.Type_Double:
        xp.setDatad(r, float(wert))
    return True


def flugzeug():
    """(ICAO, Dateiname der .acf, voller Pfad) des geladenen Flugzeugs."""
    datei, pfad = xp.getNthAircraftModel(0)
    r = ref("sim/aircraft/view/acf_ICAO")
    icao = (xp.getDatas(r) or "").strip("\x00 ").upper() if r is not None else ""
    return icao, datei, pfad


def zeit():
    """Sekunden seit dem X-Plane-Start (sim/time/total_running_time_sec)."""
    return lies("sim/time/total_running_time_sec") or 0.0
