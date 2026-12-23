"""Automatischer Stream-Deck-Profilwechsel: welches P_-Profil gehört zum geladenen Flugzeug.

Das Plugin selbst kann die Stream-Deck-Software nicht umschalten. Es stellt das Profilkürzel des geladenen Flugzeugs
als Text-Dataref P_Steuerung/profil bereit (z. B. „B738“); das Stream-Deck-Plugin „P_Profile Profilwechsel“
(werkzeuge/streamdeck_plugin/) liest den Wert über die X-Plane-Web-API und wechselt XL und Stream Deck + auf
„P_<Kürzel>“. Leer = nicht wechseln: Schalter in den Einstellungen aus oder kein P_-Profil für dieses Flugzeug.

Zuordnung: P_Profile/X-Plane/zuordnung.txt (Kürzel | acf-Name ohne .acf | Wert „P acf/_name“ | …). Haben zwei
Flugzeuge denselben acf-Namen (Rotate MD-11 und MD-11F), entscheidet der Eintrag „P acf/_name“ in der .acf-Datei.
Gemerkt: Abschnitt „profilwechsel“ in P_Steuerung.json, Schlüssel „an“ (Grundwert an).
"""
import os

from . import kern

K = "P_Profilwechsel"
ZUORDNUNG = os.path.join(kern.PAKET, "X-Plane", "zuordnung.txt")


def _acf_name(pfad):
    """Wert der Zeile „P acf/_name …“ der .acf-Datei oder ""."""
    try:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            for zeile in f:
                if zeile.startswith("P acf/_name "):
                    return zeile[len("P acf/_name "):].strip()
    except OSError:
        pass
    return ""


def kuerzel(datei, pfad):
    """Profilkürzel zur .acf-Datei oder ""."""
    acf = datei[:-4] if datei.lower().endswith(".acf") else datei
    treffer = []
    try:
        with open(ZUORDNUNG, encoding="utf-8") as f:
            for z in f:
                if z.strip() and not z.startswith("#"):
                    t = z.rstrip("\n").split("|")
                    if len(t) > 2 and t[1] == acf:
                        treffer.append(t)
    except OSError:
        return ""
    if len(treffer) > 1:
        name = _acf_name(pfad)
        treffer = [t for t in treffer if t[2] == name] or treffer[:0]
    return treffer[0][0] if treffer else ""


class Profilwechsel:
    def __init__(self):
        self.m = kern.abschnitt("profilwechsel")
        self.text = kern.Text("P_Steuerung/profil", "")
        self.aktuell = ""

    def an(self):
        return self.m.get("an", True)

    def schalten(self, an):
        self.m["an"] = bool(an)
        kern.merken()
        self.text.text = self.aktuell if an else ""
        kern.meldung(f"Profil automatisch wechseln {'an' if an else 'aus'}", K)

    def flugzeug_gewechselt(self):
        _icao, datei, pfad = kern.flugzeug()
        self.aktuell = kuerzel(datei, pfad)
        self.text.text = self.aktuell if self.an() else ""
        kern.meldung(f"{datei}: Profil {('P_' + self.aktuell) if self.aktuell else 'keins'}"
                     f"{'' if self.an() else ' (Wechsel aus)'}", K)
