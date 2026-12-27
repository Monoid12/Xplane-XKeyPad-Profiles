"""Prüfsummen, an denen der Installer erkennt, ob eine Datei oder ein Stream-Deck-Profil unverändert ist.

„Unverändert“ heißt: gleich der Fassung, die der Installer selbst geschrieben hat (Register), oder gleich einer
Fassung aus einem früheren Release (Liste bekannt.json im Paket, gebaut von handbuch/paket_bauen.py mit genau
diesen Funktionen). Nur unveränderte Dateien werden ersetzt oder entfernt; alles andere gilt als vom Nutzer geändert.

Damit Unterschiede, die die Installer selbst erzeugen, nicht als Nutzer-Änderung zählen, wird vor dem Vergleich
vereinheitlicht:
  X-KeyPad-Konfiguration (.json)  JSON neu geschrieben (sortiert, ohne Leerraum), Bezüge aller optionalen Plugins
                                  und Lua-Skripte entfernt (neutralisieren), damit jede Wahl gleich aussieht.
  andere .json                    JSON neu geschrieben (sortiert, ohne Leerraum).
  sonstige Dateien                Bytes; bei Text (.lua, .py, .csv, .txt, .slmprofile) Zeilenenden vereinheitlicht.
  Stream-Deck-Profil              je Seite und Platz: Aktions-Kennung, Einstellungen (ohne Geräte- und
                                  Profil-Kennungen) und Titel, ohne Bilder (Sprache), ohne Discord-/AeroACARS-Tasten,
                                  ohne Tasten optionaler Plugins und ohne Ordner-Tasten auf Seiten, die dadurch nur
                                  noch „Zurück“ enthielten; Plugin-Versionen und Aktions-IDs zählen nicht.
"""
import hashlib
import json
import os
import re

ALT_LEER = "sim/none/none"
TEXT_ENDUNGEN = (".lua", ".py", ".csv", ".txt", ".slmprofile", ".js", ".md")
ZURUECK = "com.elgato.streamdeck.profile.backtoparent"
ORDNER = "com.elgato.streamdeck.profile.openchild"
OHNE_PLUGIN_UUID = ("com.elgato.discord", "eu.german-sky-group.aeroacars")
OHNE_EINSTELLUNG = ("DeviceUUID", "ProfileUUID")


def _h(daten):
    return hashlib.sha256(daten).hexdigest()[:24]


def neutralisieren(text, praefixe):
    """Bezüge fehlender oder abgewählter Plugins und Lua-Skripte aus einer X-KeyPad-Konfiguration entfernen
    (Groß-/Kleinschreibung egal, führender Schrägstrich mit). X-KeyPad verwirft die ganze Konfiguration, sobald es ein
    Kommando nicht findet; deshalb steht hier nie ein Ersatzkommando, sondern die Leerform, die X-KeyPad selbst schreibt:
      Kommandoliste einer Taste   Eintrag weg, Rest neu gezählt; leere Liste: „Commands“ entfällt
      Drehregler und übrige       Name leer
      Dataref                     Name leer
    „sim/none/none“ (Ersatz der Installer bis 5.3.1, nicht auf jedem System vorhanden) wird mit entfernt."""
    if not praefixe:
        return text
    weg = re.compile("/?(?:%s)" % "|".join(re.escape(p) for p in praefixe), re.I)

    def trifft(n):
        return isinstance(n, str) and (n == ALT_LEER or weg.match(n) is not None)

    def gehe(o):
        if isinstance(o, dict):
            liste = o.get("Commands")
            if isinstance(liste, dict) and any(isinstance(e, dict) and trifft(e.get("Name")) for e in liste.values()):
                rest = [e for e in liste.values() if not (isinstance(e, dict) and trifft(e.get("Name")))]
                if rest:
                    o["Commands"] = {str(i): e for i, e in enumerate(rest)}
                else:
                    del o["Commands"]
            for k in ("Dataref Name", "Name"):
                if trifft(o.get(k)):
                    o[k] = ""
            for v in o.values():
                gehe(v)
        elif isinstance(o, list):
            for v in o:
                gehe(v)

    d = json.loads(text)
    gehe(d)
    return json.dumps(d, indent=4) + "\n"


def _json_kanon(text):
    return json.dumps(json.loads(text), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def daten_hash(daten, name, alle_praefixe=()):
    """Prüfsumme der vereinheitlichten Fassung (daten = Bytes, name = Dateiname für die Art; „<Name>.p_neu“ zählt
    wie <Name>)."""
    unten = name.lower()
    if unten.endswith(".p_neu"):
        unten = unten[:-len(".p_neu")]
    if unten.endswith(".json"):
        try:
            text = daten.decode("utf-8-sig")
            if os.path.basename(unten).startswith("x-keypad-sd_"):
                text = neutralisieren(text, alle_praefixe)
            return _h(_json_kanon(text).encode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return _h(daten)
    if unten.endswith(TEXT_ENDUNGEN):
        return _h(daten.replace(b"\r\n", b"\n"))
    return _h(daten)


def datei_hash(pfad, alle_praefixe=()):
    try:
        with open(pfad, "rb") as f:
            return daten_hash(f.read(), pfad, alle_praefixe)
    except OSError:
        return None


# ---------------------------------------------------------------- Stream-Deck-Profile

def _aktion(a):
    """Vereinheitlichte Fassung einer Aktion (rekursiv für Mehrfachaktionen)."""
    einst = {k: v for k, v in (a.get("Settings") or {}).items() if k not in OHNE_EINSTELLUNG}
    titel = [s.get("Title", "") for s in a.get("States") or []]
    innen = [_aktion(x) for x in a.get("Actions") or [] if isinstance(x, dict)]
    return [a.get("UUID", ""), einst, titel, innen]


def _schluessel(a):
    return (a.get("Settings") or {}).get("KeyName")


def _trifft(a, tasten):
    if _schluessel(a) in tasten:
        return True
    return any(_trifft(x, tasten) for x in a.get("Actions") or [] if isinstance(x, dict))


def seiten_lesen(ordner):
    """{Seiten-ID (groß): Seiten-JSON} eines Profilordners."""
    seiten = {}
    wurzel = os.path.join(ordner, "Profiles")
    for sid in sorted(os.listdir(wurzel)) if os.path.isdir(wurzel) else []:
        mf = os.path.join(wurzel, sid, "manifest.json")
        try:
            with open(mf, encoding="utf-8-sig") as f:
                seiten[sid.upper()] = json.load(f)
        except (OSError, ValueError):
            continue
    return seiten


def _aktionen(seite):
    for c in seite.get("Controllers") or []:
        for pos, a in (c.get("Actions") or {}).items():
            yield c.get("Type", ""), pos, a


def profil_hash(ordner, plugin_tasten=()):
    """Prüfsumme eines Stream-Deck-Profils (siehe Kopf). plugin_tasten = Tastennamen aller optionalen Plugins dieses
    Profils; None, wenn der Ordner nicht lesbar ist."""
    seiten = seiten_lesen(ordner)
    if not seiten:
        return None
    tasten = set(plugin_tasten)
    # Seiten, die ohne Plugin-Tasten nur noch „Zurück“ (oder nichts) enthielten
    leer = set()
    for sid, s in seiten.items():
        rest = [a for _t, _p, a in _aktionen(s) if not _trifft(a, tasten) and a.get("UUID") != ZURUECK]
        if not rest:
            leer.add(sid)
    teile = []
    for sid in sorted(seiten):
        for typ, pos, a in sorted(_aktionen(seiten[sid]), key=lambda x: (x[0], x[1])):
            if _trifft(a, tasten) or (a.get("Plugin") or {}).get("UUID") in OHNE_PLUGIN_UUID:
                continue
            ziel = str((a.get("Settings") or {}).get("ProfileUUID", "")).upper()
            if a.get("UUID") == ORDNER and ziel in leer:
                continue
            teile.append([sid, typ, pos, _aktion(a)])
    return _h(json.dumps(teile, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
