"""Einstellungsfenster (imgui, dunkel) mit den Reitern SimLoad, SimLoad-Profile, Stream Deck, X-KeyPad, Skripte, Admin.

Geöffnet über Plugins → P_Settings → Settings / Einstellungen oder den Befehl P_Steuerung/fenster. Das Fenster ändert
nur, was der jeweilige Baustein erlaubt (slm.py, verwaltung.py); Hinweise unter den Schaltern sagen, wann eine Wahl wirkt.
Sprache: Englisch (Grundwert) oder Deutsch, Umschalter oben im Fenster (kern.sprache); alle Texte über kern.t(en, de).
Reiter und Rückfrage tragen feste imgui-Kennungen („###…“), damit das Umschalten der Sprache den Reiter nicht wechselt.
"""
from XPPython3 import xp
from XPPython3 import xp_imgui
import imgui

from . import kern, slm, verwaltung

T = kern.t
BREITE, HOEHE = 720, 580

# Farben (r, g, b, a): dunkler Grund, Pfirsich als Akzent wie in XPlane-Settings
GRUND = (0.11, 0.12, 0.14, 0.98)
FLAECHE = (0.17, 0.18, 0.21, 1.0)
FLAECHE_HOVER = (0.24, 0.25, 0.29, 1.0)
AKZENT = (0.98, 0.66, 0.50, 1.0)
AKZENT_DUNKEL = (0.55, 0.36, 0.27, 1.0)
TEXT = (0.92, 0.92, 0.93, 1.0)
LEISE = (0.62, 0.63, 0.67, 1.0)
WARNUNG = (1.0, 0.55, 0.45, 1.0)

FARBEN = (
    ("COLOR_WINDOW_BACKGROUND", GRUND), ("COLOR_CHILD_BACKGROUND", GRUND), ("COLOR_TEXT", TEXT),
    ("COLOR_FRAME_BACKGROUND", FLAECHE), ("COLOR_FRAME_BACKGROUND_HOVERED", FLAECHE_HOVER),
    ("COLOR_FRAME_BACKGROUND_ACTIVE", FLAECHE_HOVER), ("COLOR_BUTTON", FLAECHE), ("COLOR_BUTTON_HOVERED", AKZENT_DUNKEL),
    ("COLOR_BUTTON_ACTIVE", AKZENT), ("COLOR_CHECK_MARK", AKZENT), ("COLOR_TAB", FLAECHE),
    ("COLOR_TAB_HOVERED", AKZENT_DUNKEL), ("COLOR_TAB_ACTIVE", AKZENT_DUNKEL), ("COLOR_HEADER", FLAECHE),
    ("COLOR_HEADER_HOVERED", AKZENT_DUNKEL), ("COLOR_SEPARATOR", FLAECHE_HOVER), ("COLOR_SCROLLBAR_BACKGROUND", GRUND),
    ("COLOR_SCROLLBAR_GRAB", FLAECHE_HOVER),
)


def _min(v):
    """Minuten für die Anzeige: -1 = unbekannt („–“), 0 = unter einer halben Minute („<1 min“)."""
    if v is None or v < 0:
        return "–"
    return "<1 min" if v == 0 else f"{v} min"


class Fenster:
    def __init__(self, steuerung, profil, sprache_geaendert):
        self.slm = steuerung
        self.profil = profil
        self.sprache_geaendert = sprache_geaendert   # Rückruf: Menütext neu setzen
        self.sbstudio = None                    # sbstudio.Pruefung, setzt PI_P_Steuerung
        self.win = None
        self.filter = ""
        self.frage = None                       # (Text, Aktion) für die Rückfrage bei Pflicht-Skripten

    def zeigen(self):
        if self.win is None:
            l, t, _r, _b = xp.getScreenBoundsGlobal()
            self.win = xp_imgui.Window(left=l + 120, top=t - 120, right=l + 120 + BREITE, bottom=t - 120 - HOEHE,
                                       visible=1, draw=self.zeichnen, refCon=None)
            self.win.setTitle(f"{kern.NAME} {kern.VERSION}")
        else:
            xp.setWindowIsVisible(self.win.windowID, 1)
            xp.bringWindowToFront(self.win.windowID)

    def ende(self):
        if self.win is not None:
            self.win.delete()
            self.win = None

    # ---------------------------------------------------------------- Zeichnen

    def zeichnen(self, _wid, _ref):
        n = 0
        for name, farbe in FARBEN:
            c = getattr(imgui, name, None)
            if c is not None:
                imgui.push_style_color(c, *farbe)
                n += 1
        try:
            self._sprache()
            self._sbstudio()
            if self.slm.start_hinweis.text:
                imgui.push_text_wrap_pos(BREITE - 30)
                imgui.text_colored(T("Boarding not started: ", "Boarding nicht gestartet: ") + self.slm.start_hinweis.text,
                                   *WARNUNG)
                imgui.pop_text_wrap_pos()
            if self.frage:
                self._frage()
            with imgui.begin_tab_bar("reiter") as leiste:
                if leiste.opened:
                    reiter = (("SimLoad", "simload", self._simload),
                              (T("SimLoad profiles", "SimLoad-Profile"), "slm_profile", self._slm_profile),
                              ("Stream Deck", "stream_deck", self._stream_deck), ("X-KeyPad", "xkeypad", self._xkeypad),
                              (T("Scripts", "Skripte"), "skripte", self._skripte))
                    if verwaltung.admin_da():
                        reiter += (("Admin", "admin", self._admin),)
                    for titel, kennung, teil in reiter:
                        with imgui.begin_tab_item(f"{titel}###{kennung}") as r:
                            if r.selected:
                                teil()
        except Exception as e:                  # nie das ganze Fenster verlieren
            imgui.text_colored(f"{T('Error', 'Fehler')}: {e}", *WARNUNG)
        finally:
            imgui.pop_style_color(n)

    def _sprache(self):
        """Umschalter English / Deutsch; die Wahl wird gemerkt und gilt auch für das Menü."""
        s = kern.sprache()
        imgui.text_colored("Language / Sprache:", *LEISE)
        for kurz, titel in (("en", "English"), ("de", "Deutsch")):
            imgui.same_line()
            if imgui.radio_button(f"{titel}##sprache", s == kurz) and s != kurz:
                kern.sprache_setzen(kurz)
                self.sprache_geaendert()
        imgui.separator()

    def _sbstudio(self):
        """Hinweis über den Reitern, wenn das Soundpaket des Flugzeugs X-Plane zum Absturz bringen kann (nur Mac)."""
        p = self.sbstudio
        if p is None or not p.stand:
            return
        imgui.push_text_wrap_pos(BREITE - 30)
        if p.stand == "betroffen":
            imgui.text_colored(T("Sound pack “SBStudio Audio Suite”: do NOT open its window yet, X-Plane would crash.",
                                 "Soundpaket „SBStudio Audio Suite“: dessen Fenster noch NICHT öffnen, X-Plane würde "
                                 "abstürzen."), *WARNUNG)
            imgui.text_colored(T("Its Mac plugin conflicts with XPPython3. The button corrects your installed file "
                                 "SBStudioAudioSuite.xpl and signs it locally; the original stays next to it "
                                 "(.original). Not an official fix by the manufacturer. Then restart X-Plane.",
                                 "Sein Mac-Plugin verträgt sich nicht mit XPPython3. Der Knopf korrigiert deine "
                                 "installierte Datei SBStudioAudioSuite.xpl und signiert sie lokal; das Original bleibt "
                                 "daneben (.original). Keine offizielle Korrektur des Herstellers. Danach X-Plane neu "
                                 "starten."), *LEISE)
        elif p.stand == "behoben":
            imgui.text_colored(T("SBStudio Audio Suite corrected. Restart X-Plane before opening its window.",
                                 "SBStudio Audio Suite korrigiert. X-Plane neu starten, bevor du dessen Fenster öffnest."),
                               *AKZENT)
        else:
            imgui.text_colored(T("SBStudio Audio Suite could not be corrected; the file is unchanged. Do not open its "
                                 "window. Reason: ",
                                 "SBStudio Audio Suite ließ sich nicht korrigieren; die Datei ist unverändert. Dessen "
                                 "Fenster nicht öffnen. Grund: ") + p.grund, *WARNUNG)
        imgui.pop_text_wrap_pos()
        if p.stand == "betroffen" and imgui.button(T("Correct now", "Jetzt korrigieren") + "##sbstudio"):
            p.jetzt_beheben()
        imgui.separator()

    @staticmethod
    def _hinweis(text):
        imgui.push_text_wrap_pos(BREITE - 30)
        imgui.text_colored(text, *LEISE)
        imgui.pop_text_wrap_pos()

    @staticmethod
    def _ueberschrift(text):
        imgui.dummy(0, 4)
        imgui.text_colored(text, *AKZENT)
        imgui.separator()

    # ---------------------------------------------------------------- SimLoad

    def _simload(self):
        s, d = self.slm, self.slm.d
        bereit = d["bereit"].wert == 1
        imgui.text_colored(T("SimLoad connected", "SimLoad verbunden") if bereit
                           else T("SimLoad is not responding", "SimLoad antwortet nicht"), *(TEXT if bereit else WARNUNG))
        z = s.zustand or {}
        v = z.get("vehicles") or {}
        if v.get("file"):
            imgui.text_colored(f"{T('Profile', 'Profil')}: {v['file']}", *LEISE)

        self._ueberschrift(T("Speed (SimLoad restarts briefly to apply it)", "Tempo (SimLoad startet dafür kurz neu)"))
        if d["neustart"].wert == 1:
            imgui.text_colored(T("SimLoad is restarting …", "SimLoad startet neu …"), *WARNUNG)
        elif s.abfertigung_laeuft():
            imgui.text_colored(T("Ground operation running: abort it first (Reset), then choose.",
                                 "Abfertigung läuft: erst abbrechen (Reset), dann wählen."), *WARNUNG)
        t = s.tempo_wunsch(slm.einstellungen())
        for k, titel in (("x", T("Passengers X", "Passagiere X")), ("n", T("Cargo N", "Fracht N")),
                         ("f", T("Fuel F", "Treibstoff F"))):
            imgui.text(f"{titel}:")
            imgui.same_line(150)
            for f in slm.FAKTOREN:
                aktiv = t[k] == f
                if imgui.radio_button(f"{f}##{k}", aktiv) and not aktiv:
                    s.tempo_wahl({k: f})
                imgui.same_line()
            imgui.text_colored(f"   {_min(d['dauer/' + k].wert)}", *LEISE)
        imgui.text(T("Event duration:", "Ereignisdauer:"))
        imgui.same_line(150)
        for e in slm.EREIGNIS:
            aktiv = abs(t["e"] - e) < 1e-6
            if imgui.radio_button(f"{int(e * 100)} %##e", aktiv) and not aktiv:
                s.tempo_wahl({"e": e})
            imgui.same_line()
        imgui.new_line()
        g = d["dauer/gesamt"].wert
        imgui.text_colored(T(f"Last measured turnaround at this speed: {_min(g)}",
                             f"Zuletzt gemessene Abfertigung mit diesem Tempo: {_min(g)}"), *LEISE)
        self._hinweis(T("Minutes per part: calculated from SimLoad's rates (12 pax/min per door, 180 kg/min per belt, "
                        "1134 kg/min refuelling) incl. passenger count and closing the holds, with the loaded flight; “–” = no flight loaded or container loader only.",
                        "Minuten je Teil: aus SimLoads Raten (12 Pax/min je Tür, 180 kg/min je Band, 1134 kg/min Tanken) "
                        "samt Passagierzählung und Schließen der Frachträume, "
                        "mit dem geladenen Flug gerechnet; „–“ = kein Flug geladen oder nur Container-Lader."))
        an = s.paxvar()
        geaendert, neu = imgui.checkbox(T("Passenger variation (no-shows and standbys)",
                                          "Passagier-Schwankung (No-Shows und Standbys)") + "##paxvar", an)
        if geaendert and neu != an:
            s.paxvar_umschalten()
        an = s.turnaround()
        geaendert, neu = imgui.checkbox(T("Turnaround: catering and cleaning at the same time",
                                          "Turnaround: Catering und Reinigung gleichzeitig") + "##turnaround", an)
        if geaendert and neu != an:
            s.turnaround_umschalten()

        self._ueberschrift(T("Stairs", "Treppen"))
        wahl = s.treppen_wahl()
        for m, titel in (("1", T("1 stair", "1 Treppe")), ("2", T("2 stairs", "2 Treppen")),
                         ("zufall", T("Random (70 % 2 stairs)", "Zufall (70 % 2 Treppen)"))):
            if imgui.radio_button(f"{titel}##treppe{m}", wahl == m) and wahl != m:
                s.treppen(m)
            imgui.same_line()
        imgui.new_line()

        self._ueberschrift(T("Profile", "Profil"))
        if imgui.button(T("Reload active profile", "Aktives Profil neu einlesen") + "##neu_einlesen"):
            if not s.profil_neu_einlesen():
                kern.meldung("Profil nicht neu eingelesen (kein zweites Profil oder Abfertigung läuft)", "P_SLM")
        self._hinweis(T("Needed after changing the profile file; a newly created profile only appears after reloading "
                        "the aircraft.",
                        "Nötig nach einer Änderung an der Profildatei; ein neu angelegtes Profil erscheint erst nach dem "
                        "Neuladen des Flugzeugs."))

    # ---------------------------------------------------------------- SimLoad-Profile

    def _slm_profile(self):
        self._hinweis(T("Off = file is moved to profiles/deaktiviert (nothing is deleted). Takes effect the next time "
                        "the aircraft is loaded.",
                        "Aus = Datei kommt nach profiles/deaktiviert (nichts wird gelöscht). Wirkt beim nächsten Laden "
                        "des Flugzeugs."))
        _g, self.filter = imgui.input_text(T("Search", "Suche") + "##suche", self.filter, 64)
        imgui.begin_child("slm_liste", 0, 0, border=True)
        such = self.filter.lower()
        for datei, an in verwaltung.slm_profile():
            if such and such not in datei.lower():
                continue
            g, neu = imgui.checkbox(datei[:-len(".slmprofile")] + "##" + datei, an)
            if g and neu != an:
                verwaltung.slm_schalten(datei, neu)
        imgui.end_child()

    # ---------------------------------------------------------------- Stream Deck / X-KeyPad (vorgemerkt)

    def _vorgemerkt_liste(self, art, eintraege):
        imgui.begin_child(art, 0, 0, border=True)
        for kuerzel, titel in eintraege:
            v = verwaltung.vorgemerkt(art, kuerzel)
            an = True if v is None else v
            g, neu = imgui.checkbox(f"{titel}##{art}{kuerzel}", an)
            if g:
                verwaltung.vormerken(art, kuerzel, neu)
            if v is not None:
                imgui.same_line()
                imgui.text_colored(T("queued", "vorgemerkt"), *AKZENT)
        imgui.end_child()

    def _stream_deck(self):
        an = self.profil.an()
        g, neu = imgui.checkbox(T("Switch profile automatically (when an aircraft loads)",
                                  "Profil automatisch wechseln (beim Laden eines Flugzeugs)") + "##profilwechsel", an)
        if g and neu != an:
            self.profil.schalten(neu)
        self._hinweis(T("Needs the Stream Deck plugin “P_Profile Profilwechsel”. Current aircraft: ",
                        "Braucht das Stream-Deck-Plugin „P_Profile Profilwechsel“. Aktuelles Flugzeug: ")
                      + (f"P_{self.profil.aktuell}" if self.profil.aktuell else T("no P_ profile", "kein P_-Profil")))
        imgui.separator()
        self._hinweis(T("Stream Deck profiles may only be changed while the Stream Deck software is closed. Your choice "
                        "is queued here and applied the next time the installer runs (also with an update).",
                        "Stream-Deck-Profile dürfen nur bei beendeter Stream-Deck-Software geändert werden. Die Wahl wird "
                        "hier vorgemerkt und beim nächsten Lauf des Installers übernommen (auch bei einem Update)."))
        self._vorgemerkt_liste("streamdeck", verwaltung.stream_deck_profile())

    def _xkeypad(self):
        self._hinweis(T("X-KeyPad configurations may only be changed while X-Plane is closed. Your choice is queued here "
                        "and applied the next time the installer runs (also with an update).",
                        "X-KeyPad-Konfigurationen dürfen nur bei beendetem X-Plane geändert werden. Die Wahl wird hier "
                        "vorgemerkt und beim nächsten Lauf des Installers übernommen (auch bei einem Update)."))
        self._vorgemerkt_liste("xkeypad", [(k, f"{k}  ({p.split('/')[-1]})") for k, p in verwaltung.xkeypad_konfigurationen()])

    # ---------------------------------------------------------------- Skripte

    def _skripte(self):
        self._hinweis(T("Off = file is moved to FlyWithLua/P_Skripte_aus. Takes effect after reloading the FlyWithLua "
                        "scripts.",
                        "Aus = Datei kommt nach FlyWithLua/P_Skripte_aus. Wirkt nach dem Neuladen der FlyWithLua-Skripte."))
        if imgui.button(T("Reload FlyWithLua scripts", "FlyWithLua-Skripte neu laden") + "##lua_neu"):
            verwaltung.flywithlua_neu_laden()
        imgui.begin_child("lua", 0, 0, border=True)
        for datei, zweck, pflicht, an in verwaltung.paket_skripte():
            g, neu = imgui.checkbox(f"{datei}##lua", an)
            if zweck:
                imgui.same_line(260)
                imgui.text_colored(zweck, *LEISE)
            if g and neu != an:
                if not neu and verwaltung.pflicht_jetzt(pflicht):
                    self.frage = (T(f"{datei} is needed by the X-KeyPad configuration of this aircraft. Without the "
                                    "script X-KeyPad discards the whole configuration. Switch it off anyway?",
                                    f"{datei} braucht die X-KeyPad-Konfiguration dieses Flugzeugs. Ohne das Skript "
                                    "verwirft X-KeyPad die ganze Konfiguration. Trotzdem abschalten?"),
                                  lambda d=datei: verwaltung.lua_schalten(d, False))
                else:
                    verwaltung.lua_schalten(datei, neu)
        imgui.end_child()

    def _frage(self):
        text, aktion = self.frage
        titel = T("Please confirm", "Rückfrage") + "###rueckfrage"
        imgui.open_popup(titel)
        with imgui.begin_popup_modal(titel) as p:
            if p.opened:
                imgui.push_text_wrap_pos(420)
                imgui.text_colored(text, *WARNUNG)
                imgui.pop_text_wrap_pos()
                if imgui.button(T("Switch off", "Abschalten") + "##ja"):
                    aktion()
                    self.frage = None
                    imgui.close_current_popup()
                imgui.same_line()
                if imgui.button(T("Cancel", "Abbrechen") + "##nein"):
                    self.frage = None
                    imgui.close_current_popup()

    # ---------------------------------------------------------------- Admin

    def _admin(self):
        self._hinweis(T("Own scripts from Resources/plugins/P_Admin (never part of the release). On = copy to "
                        "FlyWithLua/Scripts; Off only removes an unchanged copy.",
                        "Eigene Skripte aus Resources/plugins/P_Admin (nie im Release). An = Kopie nach FlyWithLua/Scripts; "
                        "Aus entfernt nur eine unveränderte Kopie."))
        if imgui.button(T("Reload FlyWithLua scripts", "FlyWithLua-Skripte neu laden") + "##admin"):
            verwaltung.flywithlua_neu_laden()
        imgui.begin_child("admin", 0, 0, border=True)
        for datei, an, veraendert in verwaltung.admin_skripte():
            g, neu = imgui.checkbox(f"{datei}##admin", an)
            if veraendert:
                imgui.same_line()
                imgui.text_colored(T("copy differs", "Kopie weicht ab"), *WARNUNG)
            if g and neu != an:
                verwaltung.admin_schalten(datei, neu)
        imgui.end_child()
