"""Register (was der Installer geschrieben hat) und Sicherung (was er vorher überschrieben oder entfernt hat).

Register: Zustandsordner/register.json
  version     installierte Paketversion
  xp          X-Plane-Ordner
  sprache     de | en
  wahl        letzte Auswahl (Profile, Plugins, Lua, Optionen), Vorbelegung beim nächsten Lauf
  dateien     Zielpfad → {art, hash, original}
                art neu      Datei gab es vorher nicht (Deinstallation entfernt sie)
                    ersetzt  vorher lag dort eine fremde Datei; sie liegt dauerhaft unter Original/ und kommt bei der
                             Deinstallation zurück
                    p        vorher lag dort schon eine P_-Datei (Stand vor dem Register)
                hash         Prüfsumme der zuletzt geschriebenen Fassung (werte.py); leer = unbekannt (aus v4.x)
  profile     Stream-Deck-Profil-ID → {art, hash}
  ordner      Ordner, die ganz zum Paket gehören (Stream-Deck-Plugin); die Deinstallation entfernt sie ganz
Das Register wird vor jeder Änderung geschrieben: Bricht ein Lauf ab, weiß der nächste, was schon geändert ist.

Übernahme von v4.x: dateien.txt (art|pfad), Original/ (gleicher Aufbau), installiert.txt, plugins.txt, sprache.txt.

Sicherung: <Sicherungsordner, siehe orte.sicherungen>/<Zeitstempel>_<Anlass>/ mit dem Pfad ohne Benutzerordner bzw. Laufwerk
und inhalt.txt (Zeilen „relativer Pfad|Originalpfad“). Gesichert wird Datei für Datei bzw. Profil für Profil, nie
der ganze Stream-Deck-Profilordner.
"""
import json
import os
import shutil
import time

from . import orte

FORMAT = 1


def original_pfad(pfad):
    """Dauerhafte Ablage eines Originals (gleicher Aufbau wie v4.x: Original/<voller Pfad>, Windows ohne „:“)."""
    rest = os.path.abspath(pfad).replace(":", "").lstrip("\\/")
    return os.path.join(orte.ZUSTAND, "Original", rest)


def _schreiben_atomar(pfad, text):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    tmp = pfad + ".p_tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, pfad)


class Register:
    def __init__(self):
        self.pfad = os.path.join(orte.ZUSTAND, "register.json")
        self.daten = {"format": FORMAT, "version": "", "xp": "", "sprache": "", "wahl": {}, "dateien": {},
                      "profile": {}, "ordner": []}
        self.aus_v4 = False
        if os.path.exists(self.pfad):
            with open(self.pfad, encoding="utf-8") as f:
                self.daten.update(json.load(f))
        else:
            self._v4_uebernehmen()

    def _v4_uebernehmen(self):
        z = orte.ZUSTAND
        reg = os.path.join(z, "dateien.txt")
        if os.path.exists(reg):
            self.aus_v4 = True
            for zeile in open(reg, encoding="utf-8-sig"):
                if not zeile.strip() or zeile.startswith("#") or "|" not in zeile:
                    continue
                art, pfad = zeile.rstrip("\r\n").split("|", 1)
                e = {"art": art, "hash": None, "original": None}
                if art == "ersetzt" and os.path.exists(original_pfad(pfad)):
                    e["original"] = original_pfad(pfad)
                self.daten["dateien"][pfad] = e
        for name, feld in (("installiert.txt", "version"), ("sprache.txt", "sprache")):
            p = os.path.join(z, name)
            if os.path.exists(p):
                self.aus_v4 = True
                self.daten[feld] = open(p, encoding="utf-8").read().strip()
        p = os.path.join(z, "plugins.txt")
        if os.path.exists(p):
            pl = {}
            for zeile in open(p, encoding="utf-8"):
                if "=" in zeile:
                    k, v = zeile.strip().split("=", 1)
                    pl[k] = v == "1"
            self.daten["wahl"]["plugins"] = pl

    # ------------------------------------------------------------ Zugriff

    @property
    def dateien(self):
        return self.daten["dateien"]

    @property
    def profile(self):
        return self.daten["profile"]

    def leer(self):
        return not (self.daten["dateien"] or self.daten["profile"] or self.daten["version"])

    def speichern(self):
        self.daten["format"] = FORMAT
        _schreiben_atomar(self.pfad, json.dumps(self.daten, indent=1, ensure_ascii=False))

    def datei_merken(self, pfad, art, h, original=None):
        alt = self.dateien.get(pfad) or {}
        self.dateien[pfad] = {"art": alt.get("art") or art, "hash": h, "original": alt.get("original") or original}
        self.speichern()

    def datei_vergessen(self, pfad):
        if self.dateien.pop(pfad, None) is not None:
            self.speichern()

    def profil_merken(self, pid, h):
        alt = self.profile.get(pid) or {}
        self.profile[pid] = {"art": alt.get("art") or "neu", "hash": h}
        self.speichern()

    def profil_vergessen(self, pid):
        if self.profile.pop(pid, None) is not None:
            self.speichern()

    def ordner_merken(self, pfad):
        if pfad not in self.daten["ordner"]:
            self.daten["ordner"].append(pfad)
            self.speichern()

    def v4_reste_entfernen(self):
        """Nach der Übernahme: alte Registerdateien weg (Inhalt steht in register.json; Original/ bleibt;
        installiert.txt und abgelehnt.txt lesen die Update-Helfer weiter, siehe helfer.py)."""
        for name in ("dateien.txt", "plugins.txt", "sprache.txt"):
            p = os.path.join(orte.ZUSTAND, name)
            if os.path.exists(p):
                os.remove(p)


class Sicherung:
    """Ein Sicherungsordner je Lauf, erst beim ersten gesicherten Eintrag angelegt."""

    def __init__(self, anlass):
        self.ordner = os.path.join(orte.sicherungen(), time.strftime("%Y-%m-%d_%H%M%S") + "_" + anlass)
        self.anzahl = 0

    def _rel(self, pfad):
        pfad = os.path.abspath(pfad)
        home = os.path.abspath(orte.HOME)
        if pfad.startswith(home + os.sep):
            return pfad[len(home) + 1:]
        return pfad.replace(":", "").lstrip("\\/")

    def sichern(self, pfad, verschieben=False):
        """Datei oder Ordner in die Sicherung kopieren (verschieben=True: verschieben). Gibt den Zielpfad zurück."""
        if not os.path.lexists(pfad):
            return None
        ziel = os.path.join(self.ordner, self._rel(pfad))
        if os.path.exists(ziel):                             # zweimal im selben Lauf: erste Fassung behalten
            if verschieben:
                _entfernen(pfad)
            return ziel
        os.makedirs(os.path.dirname(ziel), exist_ok=True)
        if verschieben:
            shutil.move(pfad, ziel)
        elif os.path.isdir(pfad):
            shutil.copytree(pfad, ziel, symlinks=True)
        else:
            shutil.copy2(pfad, ziel)
        with open(os.path.join(self.ordner, "inhalt.txt"), "a", encoding="utf-8") as f:
            f.write(self._rel(pfad) + "|" + os.path.abspath(pfad) + "\n")
        self.anzahl += 1
        return ziel

    def vorhanden(self):
        return self.anzahl > 0


def _entfernen(pfad):
    if os.path.isdir(pfad) and not os.path.islink(pfad):
        shutil.rmtree(pfad)
    elif os.path.lexists(pfad):
        os.remove(pfad)


def entfernen(pfad):
    _entfernen(pfad)


def sicherungen_liste():
    """[(Ordner, Anzeigename)] aller Sicherungen, neueste zuerst (v5 und v4.x)."""
    aus = []
    for wurzel in orte.sicherungen_alle():
        for d in os.listdir(wurzel) if os.path.isdir(wurzel) else ():
            o = os.path.join(wurzel, d)
            if os.path.exists(os.path.join(o, "inhalt.txt")):
                aus.append((o, d))
    doku = orte.dokumente()
    if os.path.isdir(doku):                                  # v4.x: Dokumente/P_Profile_Sicherung_<Stempel>
        for d in os.listdir(doku):
            if d.startswith("P_Profile_Sicherung_"):
                aus.append((os.path.join(doku, d), d[len("P_Profile_Sicherung_"):] + " (v4)"))
    alt = os.path.join(orte.ZUSTAND, "Sicherungen")          # v4.x: Sicherungen der Updates
    if os.path.isdir(alt):
        for d in os.listdir(alt):
            aus.append((os.path.join(alt, d), d + " (v4, Update)"))
    return sorted(aus, key=lambda x: x[1][:17], reverse=True)


def inhalt(ordner):
    """[(Pfad in der Sicherung, Originalpfad)] einer Sicherung."""
    aus, gesehen = [], set()
    p = os.path.join(ordner, "inhalt.txt")
    if os.path.exists(p):
        for zeile in open(p, encoding="utf-8-sig"):
            if "|" in zeile:
                rel, orig = zeile.rstrip("\r\n").split("|", 1)
                if orig not in gesehen:
                    gesehen.add(orig)
                    aus.append((os.path.join(ordner, rel), orig))
    return aus
