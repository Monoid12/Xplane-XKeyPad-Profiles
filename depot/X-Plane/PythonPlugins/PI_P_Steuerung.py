"""P_Settings – XPPython3-Plugin der P_-Profile (Stream Deck mit X-KeyPad, SimLoad Manager).

Liegt in Resources/plugins/PythonPlugins (diese Datei und der Ordner p_steuerung). Menü: Plugins → P_Settings.
Sichtbar heißt es P_Settings; Dateien, Befehle und Datarefs heißen weiter P_Steuerung (siehe p_steuerung/kern.py).
Fenster und Menü auf Englisch (Grundwert) oder Deutsch, umschaltbar im Fenster.
Bausteine:
  p_steuerung/kern.py        Pfade, Protokoll, Sprache, gemerkte Einstellungen (Output/preferences/P_Steuerung.json)
  p_steuerung/slm.py         SimLoad ohne SimLoad-Fenster bedienen (Befehle und Datarefs P_SLM/…)
  p_steuerung/tueren.py      Türen für SimLoad je Flugzeug (Tabellen p_steuerung/tueren/*.json)
  p_steuerung/verwaltung.py  Profile und Skripte an/aus, Admin-Bereich P_Admin
  p_steuerung/profilwechsel.py  Profilkürzel des geladenen Flugzeugs für den automatischen Stream-Deck-Profilwechsel
  p_steuerung/fenster.py     Einstellungsfenster
  p_steuerung/pushback.py    nötiger Schritt bei BetterPushback als Dataref P_BP/hinweis (Taste „STD BP Hinweis“)
  p_steuerung/sbstudio.py    Mac: Absturz durch das Plugin SBStudio Audio Suite erkennen, melden, auf Knopfdruck beheben
Alle Befehle und Datarefs entstehen in XPluginStart, also bevor ein Flugzeug lädt (X-KeyPad braucht sie beim Laden).
Änderungen am Plugin wirken nach einem X-Plane-Neustart.
"""
from XPPython3 import xp

from p_steuerung import kern, slm, tueren, fenster, profilwechsel, pushback, sbstudio

TAKT_S = 0.1                                            # Flugschleife alle 0,1 s


class PythonInterface:
    def __init__(self):
        self.slm = self.tueren = self.fenster = self.profil = self.pushback = self.sbstudio = None
        self.menue = None
        self.schleife = None
        self.flugzeug = None

    def XPluginStart(self):
        self.slm = slm.Steuerung()
        self.tueren = tueren.Tueren(lambda: self.slm.d["gpu/angeschlossen"].wert)
        self.profil = profilwechsel.Profilwechsel()
        self.pushback = pushback.Hinweis()
        self.fenster = fenster.Fenster(self.slm, self.profil, self.menue_texte)
        self.slm.hinweis_zeigen = self.fenster.zeigen
        self.sbstudio = self.fenster.sbstudio = sbstudio.Pruefung(self.fenster.zeigen)
        kern.befehl("P_Steuerung/fenster", f"{kern.NAME}: open the settings window", self.fenster.zeigen)
        self.menue = xp.createMenu(kern.NAME, None, 0, self.menue_wahl, None)
        xp.appendMenuItem(self.menue, "", "fenster")                 # Text setzt menue_texte (Sprache)
        self.menue_texte()
        xp.appendMenuSeparator(self.menue)
        xp.appendMenuItem(self.menue, f"Version {kern.VERSION}", None)
        self.schleife = xp.createFlightLoop(self.takt)
        xp.scheduleFlightLoop(self.schleife, -1)
        kern.meldung(f"Version {kern.VERSION} gestartet")
        return kern.NAME, "p.steuerung.profile", "P_ Profiles: SimLoad control, doors, profiles and scripts"

    def XPluginStop(self):
        if self.schleife:
            xp.destroyFlightLoop(self.schleife)
        if self.slm:
            self.slm.ende()
        if self.fenster:
            self.fenster.ende()
        if self.menue:
            xp.destroyMenu(self.menue)
        kern.befehle_abmelden()
        kern.werte_abmelden()

    def XPluginEnable(self):
        return 1

    def XPluginDisable(self):
        pass

    def XPluginReceiveMessage(self, _von, nachricht, param):
        # Flugzeug 0 (das eigene) neu geladen
        if nachricht == xp.MSG_PLANE_LOADED and param == 0:
            kern.refs_vergessen()
            self.slm.flugzeug_gewechselt()
            self.tueren.flugzeug_gewechselt()
            self.profil.flugzeug_gewechselt()
            self.pushback.flugzeug_gewechselt()
            self.sbstudio.flugzeug_gewechselt()

    def menue_texte(self):
        """Menüeintrag in der gewählten Sprache (beim Start und nach dem Umschalten im Fenster)."""
        xp.setMenuItemName(self.menue, 0, kern.t("Settings …", "Einstellungen …"))

    def menue_wahl(self, _menue, wahl):
        if wahl == "fenster":
            self.fenster.zeigen()

    def takt(self, _seit, _seit_schleife, _zaehler, _ref):
        try:
            self.slm.takt()
            self.tueren.takt()
            self.pushback.takt()
            self.sbstudio.takt()
        except Exception as e:
            kern.meldung(f"Fehler im Takt: {e!r}")
        return TAKT_S
