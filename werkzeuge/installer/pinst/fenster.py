"""Fenster des Installers (Tk, dunkel): Start → Auswahl → Prüfen → Fortschritt → Fertig; Deinstallieren und
Wiederherstellen als eigene Seiten. Die Arbeit läuft in einem eigenen Thread; Meldungen kommen über eine Warteschlange.

Vor dem Ausführen müssen X-Plane und die Stream-Deck-Software beendet sein: X-Plane beendet der Installer nie (er
wartet), die Stream-Deck-Software beendet er ordentlich und startet sie danach wieder; klappt das nicht, bittet er den
Nutzer, sie selbst zu beenden.
"""
import os
import queue
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, ttk

from . import orte, helfer, streamdeck as sd
from .ablauf import Sitzung
from .register import sicherungen_liste
from .texte import T, setzen as sprache_setzen, sprache

BG, FLAECHE, FLAECHE2, RAND = "#16171b", "#1f2126", "#282b32", "#33363e"
TEXT, BLASS, AKZENT, AKZENT_DUNKEL = "#e8e9ec", "#9aa0aa", "#FFC8AA", "#e9a989"
GUT, WARN, FEHLER = "#86d39a", "#f2c46d", "#ef8a8a"
SCHRIFT = "Segoe UI" if orte.WIN else "Helvetica Neue"


def _stil(wurzel):
    s = ttk.Style(wurzel)
    s.theme_use("clam")
    s.configure(".", background=BG, foreground=TEXT, font=(SCHRIFT, 12), bordercolor=RAND, lightcolor=BG,
                darkcolor=BG, troughcolor=FLAECHE, focuscolor=AKZENT)
    for n, bg in (("TFrame", BG), ("Flaeche.TFrame", FLAECHE), ("Karte.TFrame", FLAECHE2)):
        s.configure(n, background=bg)
    for n, bg, fg, gr, art in (("TLabel", BG, TEXT, 12, ""), ("Blass.TLabel", BG, BLASS, 11, ""),
                               ("Titel.TLabel", BG, TEXT, 22, "bold"), ("Unter.TLabel", BG, BLASS, 12, ""),
                               ("Abschnitt.TLabel", BG, AKZENT, 13, "bold"),
                               ("F.TLabel", FLAECHE, TEXT, 12, ""), ("FBlass.TLabel", FLAECHE, BLASS, 11, ""),
                               ("FAbschnitt.TLabel", FLAECHE, AKZENT, 13, "bold"),
                               ("K.TLabel", FLAECHE2, TEXT, 12, ""), ("KBlass.TLabel", FLAECHE2, BLASS, 11, ""),
                               ("KGut.TLabel", FLAECHE2, GUT, 12, "bold"), ("KWarn.TLabel", FLAECHE2, WARN, 12, "bold"),
                               ("KFehler.TLabel", FLAECHE2, FEHLER, 12, "bold")):
        s.configure(n, background=bg, foreground=fg, font=(SCHRIFT, gr, art) if art else (SCHRIFT, gr))
    s.configure("TButton", background=FLAECHE2, foreground=TEXT, borderwidth=1, padding=(14, 7), relief="flat")
    s.map("TButton", background=[("disabled", FLAECHE), ("active", RAND)], foreground=[("disabled", BLASS)])
    s.configure("Primaer.TButton", background=AKZENT, foreground="#1b1b1b", font=(SCHRIFT, 12, "bold"))
    s.map("Primaer.TButton", background=[("disabled", RAND), ("active", AKZENT_DUNKEL)],
          foreground=[("disabled", BLASS)])
    s.configure("Karte.TButton", background=RAND, foreground=TEXT, padding=(12, 5))   # Knopf auf einer Karte
    s.map("Karte.TButton", background=[("active", "#40444d")])
    s.configure("Gefahr.TButton", background="#5a2a2a", foreground=TEXT)
    s.map("Gefahr.TButton", background=[("active", "#733434")])
    for n, bg in (("TCheckbutton", BG), ("F.TCheckbutton", FLAECHE), ("K.TCheckbutton", FLAECHE2)):
        s.configure(n, background=bg, foreground=TEXT, indicatorbackground=FLAECHE2, indicatorforeground="#1b1b1b",
                    indicatorcolor=FLAECHE2, padding=(2, 3))
        # clam zeichnet den Haken in indicatorforeground auf indicatorbackground: gewählt = Pfirsich mit dunklem Haken
        s.map(n, background=[("active", bg)],
              indicatorbackground=[("disabled", "selected", AKZENT_DUNKEL), ("disabled", FLAECHE), ("selected", AKZENT)],
              foreground=[("disabled", BLASS)])
    s.configure("TRadiobutton", background=FLAECHE, foreground=TEXT, indicatorbackground=FLAECHE2,
                indicatorforeground="#1b1b1b")
    s.map("TRadiobutton", background=[("active", FLAECHE)], indicatorbackground=[("selected", AKZENT)])
    s.configure("TProgressbar", background=AKZENT, troughcolor=FLAECHE2, bordercolor=FLAECHE2, lightcolor=AKZENT,
                darkcolor=AKZENT)
    s.configure("Vertical.TScrollbar", background=FLAECHE2, troughcolor=FLAECHE, arrowcolor=BLASS, bordercolor=FLAECHE)


class Rollbar(ttk.Frame):
    """Rollbarer Bereich; Inhalt in self.innen."""

    def __init__(self, eltern, stil="Flaeche.TFrame", hoehe=300):
        super().__init__(eltern, style=stil)
        bg = {"Flaeche.TFrame": FLAECHE, "Karte.TFrame": FLAECHE2}.get(stil, BG)
        self.c = tk.Canvas(self, background=bg, highlightthickness=0, height=hoehe)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.c.yview)
        self.innen = ttk.Frame(self.c, style=stil)
        self.innen.bind("<Configure>", lambda e: self.c.configure(scrollregion=self.c.bbox("all")))
        self._fenster = self.c.create_window((0, 0), window=self.innen, anchor="nw")
        self.c.bind("<Configure>", lambda e: self.c.itemconfigure(self._fenster, width=e.width))
        self.c.configure(yscrollcommand=sb.set)
        self.c.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        for w in (self.c, self.innen):
            w.bind("<Enter>", lambda e: self._rad(True))
            w.bind("<Leave>", lambda e: self._rad(False))

    def _rad(self, an):
        if an:
            self.c.bind_all("<MouseWheel>", self._drehen)
            self.c.bind_all("<Button-4>", lambda e: self.c.yview_scroll(-1, "units"))
            self.c.bind_all("<Button-5>", lambda e: self.c.yview_scroll(1, "units"))
        else:
            for k in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                self.c.unbind_all(k)

    def _drehen(self, e):
        schritt = -int(e.delta / 120) if orte.WIN else -int(e.delta)
        self.c.yview_scroll(schritt or (-1 if e.delta > 0 else 1), "units")


class Fenster:
    def __init__(self, paket_ordner, aktualisieren=False, wiederherstellen=False):
        self.w = tk.Tk()
        self.w.title("P_Profile Installer")
        self.w.configure(background=BG)
        self.w.geometry("1060x760")
        self.w.minsize(900, 640)
        _stil(self.w)
        self.aktualisieren = aktualisieren
        self.s = Sitzung(paket_ordner, aktualisieren)
        sprache_setzen(self.s.reg.daten.get("sprache") or _system_sprache())
        self.warte = queue.Queue()
        self.kopf = ttk.Frame(self.w, padding=(28, 22, 28, 8))
        self.kopf.pack(fill="x")
        self.inhalt = ttk.Frame(self.w, padding=(28, 8, 28, 8))
        self.inhalt.pack(fill="both", expand=True)
        self.fuss = ttk.Frame(self.w, padding=(28, 10, 28, 22))
        self.fuss.pack(fill="x")
        self.w.after(100, self._pumpe)
        self.w.protocol("WM_DELETE_WINDOW", self._schliessen)
        self.laeuft = False
        if wiederherstellen:
            self.seite_wiederherstellen()
        else:
            self.seite_start()

    # ------------------------------------------------------------ Grundgerüst

    def _leeren(self, titel, unter=""):
        for f in (self.kopf, self.inhalt, self.fuss):
            for c in f.winfo_children():
                c.destroy()
        links = ttk.Frame(self.kopf)
        links.pack(side="left", fill="x", expand=True)
        self.titel = ttk.Label(links, text=titel, style="Titel.TLabel")
        self.titel.pack(anchor="w")
        if unter:
            ttk.Label(links, text=unter, style="Unter.TLabel", wraplength=760, justify="left").pack(anchor="w", pady=(4, 0))
        rechts = ttk.Frame(self.kopf)
        rechts.pack(side="right", anchor="n")
        ttk.Label(rechts, text="P_Profile " + self.s.paket.version, style="Blass.TLabel").pack(anchor="e")
        spr = ttk.Frame(rechts)
        spr.pack(anchor="e", pady=(6, 0))
        for code, name in (("de", "Deutsch"), ("en", "English")):
            b = ttk.Button(spr, text=name, command=lambda c=code: self._sprache(c),
                           style="Primaer.TButton" if sprache() == code else "TButton")
            b.pack(side="left", padx=(6, 0))
        tk.Frame(self.w, background=RAND, height=1).place(in_=self.kopf, relx=0, rely=1.0, relwidth=1, y=-1)

    def _sprache(self, code):
        sprache_setzen(code)
        self.s.reg.daten["sprache"] = code
        self._neu_zeichnen()

    def _neu_zeichnen(self):
        getattr(self, "_seite", self.seite_start)()

    def _knopf(self, text, befehl, stil="TButton", seite="right", aktiv=True):
        b = ttk.Button(self.fuss, text=text, command=befehl, style=stil)
        b.pack(side=seite, padx=(10, 0) if seite == "right" else (0, 10))
        if not aktiv:
            b.state(["disabled"])
        return b

    def _karte(self, eltern, titel, wert, stil="K.TLabel", knopf=None):
        k = ttk.Frame(eltern, style="Karte.TFrame", padding=(16, 12))
        ttk.Label(k, text=titel, style="KBlass.TLabel").pack(anchor="w")
        ttk.Label(k, text=wert, style=stil, wraplength=420, justify="left").pack(anchor="w", pady=(2, 0))
        if knopf:
            ttk.Button(k, text=knopf[0], command=knopf[1], style="Karte.TButton").pack(anchor="w", pady=(8, 0))
        return k

    def _voraussetzungen(self, eltern, liste):
        """Karte mit einer Zeile je Programm: Fassung, sonst Hinweis und Knopf zur Bezugsquelle."""
        k = ttk.Frame(eltern, style="Karte.TFrame", padding=(16, 12))
        k.columnconfigure(1, weight=1)
        ttk.Label(k, text=T("Benötigte Programme", "Required software"), style="KBlass.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        for i, (name, gut, text, ziel) in enumerate(liste, 1):
            ttk.Label(k, text=name, style="K.TLabel").grid(row=i, column=0, sticky="nw", padx=(0, 16), pady=(4, 0))
            ttk.Label(k, text=("✓ " if gut else "! ") + text, style="KGut.TLabel" if gut else "KWarn.TLabel", wraplength=500,
                      justify="left").grid(row=i, column=1, sticky="w", pady=(4, 0))
            if ziel:
                netz = ziel.startswith("https://")
                ttk.Button(k, text=T("Zur Webseite", "Open website") if netz else T("Ordner öffnen", "Open folder"),
                           command=lambda z=ziel, n=netz: webbrowser.open(z) if n else orte.ordner_zeigen(z),
                           style="Karte.TButton").grid(row=i, column=2, sticky="e", pady=(4, 0))
        return k

    def _schliessen(self):
        if self.laeuft:
            return                                           # während der Arbeit nicht schließbar
        self.w.destroy()

    def _pumpe(self):
        try:
            while True:
                art, wert = self.warte.get_nowait()
                if art == "log" and hasattr(self, "log"):
                    self.log.configure(state="normal")
                    self.log.insert("end", wert + "\n")
                    self.log.see("end")
                    self.log.configure(state="disabled")
                elif art == "fertig":
                    wert()
        except queue.Empty:
            pass
        self.w.after(100, self._pumpe)

    # ------------------------------------------------------------ Start

    def seite_start(self):
        self._seite = self.seite_start
        st = self.s.erkennen()
        alt = st["version"]
        neu = self.s.paket.version
        if self.aktualisieren:
            titel = T(f"Update auf P_Profile {neu}", f"Update to P_Profile {neu}")
            unter = T(f"Installiert ist {alt or '–'}. Eigene Änderungen an Profilen und Dateien bleiben erhalten; alles, "
                      "was ersetzt wird, kommt vorher in die Sicherung.",
                      f"Installed: {alt or '–'}. Your own changes to profiles and files are kept; everything that is "
                      "replaced is backed up first.")
        else:
            titel = T("P_-Profile für X-Plane 12", "P_ Profiles for X-Plane 12")
            unter = T("Stream-Deck-Profile, X-KeyPad-Konfigurationen, SimLoad-Profile und das Plugin P_Settings. "
                      "Eigene Dateien und Profile werden nie ungefragt überschrieben.",
                      "Stream Deck profiles, X-KeyPad configurations, SimLoad profiles and the P_Settings plugin. "
                      "Your own files and profiles are never overwritten without asking.")
        self._leeren(titel, unter)
        raster = ttk.Frame(self.inhalt)
        raster.pack(fill="both", expand=True, pady=(12, 0))
        for i in range(2):
            raster.columnconfigure(i, weight=1, uniform="a")
        g = st["geraete"]
        sd_text = ", ".join(v[1] for k, v in sd.pk.GERAETE.items() if k in g)
        neu_geraet = st["geraete_unbekannt"][0] if st["geraete_unbekannt"] else ""
        if not sd_text and st["geraete_andere"]:
            sd_fehlt = T("kein Stream Deck XL, + oder + XL erkannt, nur: ", "no Stream Deck XL, + or + XL found, only: ") + \
                ", ".join(st["geraete_andere"])
        elif sd_text and neu_geraet:
            sd_text += T(". Dazu ein unbekanntes Gerät: ", ". Also an unknown device: ") + neu_geraet
        elif st["sd_ordner"]:
            sd_fehlt = T("kein Gerät erkannt (Stream-Deck-Software einmal mit angeschlossenem Gerät starten)",
                         "no device found (start the Stream Deck software once with the device connected)")
        else:
            sd_fehlt = T("Stream-Deck-Software nicht gefunden", "Stream Deck software not found")
        karten = [
            (T("X-Plane-Ordner", "X-Plane folder"), st["xp"] or T("nicht gefunden – bitte wählen", "not found – please choose"),
             "K.TLabel" if st["xp"] else "KFehler.TLabel", (T("Ändern …", "Change …"), self._xp_waehlen)),
            ("Stream Deck", sd_text or sd_fehlt, "KGut.TLabel" if sd_text else "KWarn.TLabel",
             (T("Gerät zuordnen …", "Assign device …"), lambda: self._geraet_waehlen(neu_geraet)) if neu_geraet
             else None if sd_text else (T("Erneut suchen", "Search again"), self.seite_start)),
            ("XPPython3", T("installiert – Plugin P_Settings wird eingerichtet", "installed – P_Settings plugin will be set up")
             if st["xpython"] else T("fehlt: SimLoad-Tasten, Türen und automatischer Profilwechsel gehen nur mit "
                                     "XPPython3 (xppython3.readthedocs.io)", "missing: SimLoad keys, doors and automatic "
                                     "profile switching need XPPython3 (xppython3.readthedocs.io)"),
             "KGut.TLabel" if st["xpython"] else "KWarn.TLabel", None),
            (T("Installiert", "Installed"),
             (alt + (T(" (wird übernommen)", " (will be taken over)") if st["aus_v4"] else "")) if alt else T("noch nichts", "nothing yet"),
             "K.TLabel", None),
            (T("Sicherungen", "Backups"), self._sicherung_text(),
             "K.TLabel" if orte.sicherungen() == orte.sicherungen_wahl() else "KWarn.TLabel",
             (T("Ändern …", "Change …"), self._sicherung_waehlen)),
        ]
        for i, (t, w, stil, kn) in enumerate(karten):
            self._karte(raster, t, w, stil, kn).grid(row=i // 2, column=i % 2, columnspan=2 if i == 4 else 1, sticky="nsew", padx=6, pady=6)
        if st["voraussetzungen"]:
            self._voraussetzungen(raster, st["voraussetzungen"]).grid(row=3, column=0, columnspan=2, sticky="nsew", padx=6, pady=6)
        if st["vormerken"]:
            ttk.Label(self.inhalt, text=T("Im Plugin P_Settings vorgemerkte Änderungen werden übernommen.",
                                          "Changes queued in the P_Settings plugin will be applied."),
                      style="Blass.TLabel").pack(anchor="w", pady=(10, 0))
        if self.aktualisieren:
            self._knopf(T("Jetzt aktualisieren", "Update now"), self.seite_auswahl, "Primaer.TButton", aktiv=bool(st["xp"]))
            self._knopf(T("Später", "Later"), self._spaeter, seite="left")
        else:
            self._knopf(T("Weiter", "Next") if not alt else T("Aktualisieren / ändern", "Update / change"),
                        self.seite_auswahl, "Primaer.TButton", aktiv=bool(st["xp"]))
            self._knopf(T("Wiederherstellen …", "Restore …"), self.seite_wiederherstellen, seite="left")
            self._knopf(T("Deinstallieren …", "Uninstall …"), self.seite_deinstallieren, "Gefahr.TButton", seite="left",
                        aktiv=not self.s.reg.leer())

    def _geraet_waehlen(self, modell):
        """Unbekanntes Stream Deck: Nutzer wählt die Profile, deren Tasten und Regler am besten passen."""
        f = tk.Toplevel(self.w, background=FLAECHE)
        f.title("P_Profile")
        f.transient(self.w)
        ttk.Label(f, text=T(f"Der Installer kennt das Gerät „{modell}“ noch nicht. Welche Profile sollen darauf installiert werden? "
                            "Nimm die, deren Tasten und Regler dein Gerät mindestens hat.",
                            f"The installer does not know the device “{modell}” yet. Which profiles should be installed on it? "
                            "Choose the ones whose keys and dials your device has at least."),
                  style="F.TLabel", wraplength=460, justify="left", padding=20).pack()
        for art, text in (("xl", T("Stream Deck XL: 8 × 4 Tasten", "Stream Deck XL: 8 × 4 keys")),
                          ("plus", T("Stream Deck +: 4 × 2 Tasten, 4 Regler", "Stream Deck +: 4 × 2 keys, 4 dials")),
                          ("plusxl", T("Stream Deck + XL: 9 × 4 Tasten, 6 Regler", "Stream Deck + XL: 9 × 4 keys, 6 dials"))):
            ttk.Button(f, text=text, command=lambda a=art: (f.destroy(), self.s.geraet_zuordnen(modell, a), self.seite_start()),
                       style="Karte.TButton").pack(fill="x", padx=20, pady=4)
        ttk.Button(f, text=T("Abbrechen", "Cancel"), command=f.destroy).pack(pady=(8, 16))
        f.grab_set()

    def _xp_waehlen(self):
        o = filedialog.askdirectory(title=T("X-Plane-12-Ordner wählen", "Choose the X-Plane 12 folder"))
        if o and not self.s.xp_setzen(o):
            self._hinweis(T("In diesem Ordner fehlen Aircraft und Resources.", "This folder has no Aircraft and Resources."))
        self.seite_start()

    def _sicherung_text(self):
        wahl, gilt = orte.sicherungen_wahl(), orte.sicherungen()
        if wahl == gilt:
            return gilt
        return T(f"{wahl} ist nicht erreichbar. Gesichert wird deshalb nach {gilt}.",
                 f"{wahl} is not available. Backups go to {gilt} instead.")

    def _sicherung_waehlen(self):
        start = orte.sicherungen()
        while not os.path.isdir(start) and os.path.dirname(start) != start:
            start = os.path.dirname(start)
        o = filedialog.askdirectory(title=T("Ordner für die Sicherungen wählen", "Choose the backup folder"), initialdir=start)
        if o:
            grund = orte.sicherungen_setzen(o, self.s.stand["xp"] if getattr(self.s, "stand", None) else None)
            self.seite_start()
            if grund:
                self._hinweis(T("Dieser Ordner liegt in X-Plane oder bei Stream Deck. Bitte einen Ordner außerhalb wählen.",
                                "This folder is inside X-Plane or Stream Deck. Please choose a folder outside.") if grund == "innen"
                              else T("In diesen Ordner kann nicht geschrieben werden.", "This folder is not writable."))

    def _spaeter(self):
        helfer.spaeter(self.s.paket.version)
        self.w.destroy()

    def _hinweis(self, text):
        f = tk.Toplevel(self.w, background=FLAECHE)
        f.title("P_Profile")
        f.transient(self.w)
        ttk.Label(f, text=text, style="F.TLabel", wraplength=460, justify="left", padding=20).pack()
        ttk.Button(f, text="OK", command=f.destroy, style="Primaer.TButton").pack(pady=(0, 16))
        f.grab_set()

    # ------------------------------------------------------------ Auswahl

    def seite_auswahl(self):
        self._seite = self.seite_auswahl
        if not hasattr(self, "wahl"):
            self.wahl = self.s.vorschlag()
        st = self.s.stand
        pk = self.s.paket
        self._leeren(T("Auswahl", "Selection"),
                     T("Vorbelegt sind die installierten Profile bzw. die Flugzeuge, die auf diesem Rechner gefunden "
                       "wurden.", "Preselected: the installed profiles or the aircraft found on this computer."))
        zwei = ttk.Frame(self.inhalt)
        zwei.pack(fill="both", expand=True)
        zwei.columnconfigure(0, weight=3)
        zwei.columnconfigure(1, weight=2)
        zwei.rowconfigure(0, weight=1)
        # Profile
        links = ttk.Frame(zwei, style="Flaeche.TFrame", padding=(14, 12))
        links.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        kopf = ttk.Frame(links, style="Flaeche.TFrame")
        kopf.pack(fill="x")
        ttk.Label(kopf, text=T("Profile", "Profiles"), style="FAbschnitt.TLabel").pack(side="left")
        for text, art in ((T("Keine", "None"), "keine"), (T("Nur installierte", "Installed only"), "inst"),
                          (T("Alle vorhandenen", "All present"), "alle")):
            ttk.Button(kopf, text=text, command=lambda a=art: self._profile_setzen(a)).pack(side="right", padx=(6, 0))
        rb = Rollbar(links, hoehe=420)
        rb.pack(fill="both", expand=True, pady=(10, 0))
        self.pvar = {}
        installiert = self.s.installierte_profile()
        for x in pk.profile:
            zeile = ttk.Frame(rb.innen, style="Flaeche.TFrame")
            zeile.pack(fill="x")
            v = tk.BooleanVar(value=x.kurz in self.wahl["profile"])
            v.trace_add("write", lambda *_a, k=x.kurz: self._profil_geklickt(k))
            self.pvar[x.kurz] = v
            ttk.Checkbutton(zeile, text=f"{x.name}", variable=v, style="F.TCheckbutton").pack(side="left")
            if x.kurz in installiert:
                status, stil = T("installiert", "installed"), "FAbschnitt.TLabel"
            elif x.kurz in st["flugzeuge"]:
                status, stil = T("Flugzeug gefunden", "aircraft found"), "F.TLabel"
            else:
                status, stil = T("Flugzeug nicht gefunden", "aircraft not found"), "FBlass.TLabel"
            teil = self.wahl["teil"].get(x.kurz)
            if teil:
                status += " · " + (T("nur X-KeyPad (vorgemerkt)", "X-KeyPad only (queued)") if not teil["sd"]
                                   else T("nur Stream Deck (vorgemerkt)", "Stream Deck only (queued)"))
            ttk.Label(zeile, text=status, style=stil).pack(side="right", padx=(0, 8))
        # rechte Spalte
        rechts = Rollbar(zwei, hoehe=460)
        rechts.grid(row=0, column=1, sticky="nsew")
        r = rechts.innen
        r.configure(padding=(14, 12))
        ttk.Label(r, text=T("Plugins in X-Plane", "Plugins in X-Plane"), style="FAbschnitt.TLabel").pack(anchor="w")
        ttk.Label(r, text=T("Abgewählt oder nicht vorhanden: die zugehörigen Tasten werden abgeschaltet.",
                            "Deselected or missing: the matching keys are switched off."),
                  style="FBlass.TLabel", wraplength=340, justify="left").pack(anchor="w", pady=(0, 4))
        self.plvar = {}
        for k, _o, _p, name in pk.plugins:
            if k == "fwx":
                continue
            vorh = st["plugins"].get(k, False)
            v = tk.BooleanVar(value=self.wahl["plugins"].get(k, vorh) and vorh)
            self.plvar[k] = v
            if k in st["mitgeliefert"]:
                zusatz = T(" (liegt bei, optional)", " (included, optional)")
            elif k == "bf":
                zusatz = T(" (nur macOS)", " (macOS only)")
            else:
                zusatz = "" if vorh else T(" (nicht installiert)", " (not installed)")
            if k == "xc":                                        # Haken gilt für Tasten und Sichten
                zusatz = T(" (Tasten und Kamerasichten)", " (keys and camera views)") + zusatz
            cb = ttk.Checkbutton(r, text=name + zusatz,
                                 variable=v, style="F.TCheckbutton")
            cb.pack(anchor="w")
            if not vorh or k == "xpp":
                cb.state(["disabled"])
            if k in st["mitgeliefert"]:
                ttk.Label(r, text=T("Fenster in X-Plane mit German Sky Group, AeroACARS, VATSIM Radar, SimBrief und Navigraph Charts; "
                                    "ab X-Plane 12.4", "Window in X-Plane with German Sky Group, AeroACARS, VATSIM Radar, "
                                                       "SimBrief and Navigraph Charts; X-Plane 12.4 or later"),
                          style="FBlass.TLabel", wraplength=330, justify="left").pack(anchor="w", padx=(26, 0))
        ttk.Label(r, text=T("Lua-Skripte (FlyWithLua)", "Lua scripts (FlyWithLua)"), style="FAbschnitt.TLabel").pack(anchor="w", pady=(14, 0))
        if not st["flywithlua"]:
            ttk.Label(r, text=T("FlyWithLua ist nicht installiert.", "FlyWithLua is not installed."),
                      style="FBlass.TLabel").pack(anchor="w")
        self.lvar = {}
        for datei, de, en, _f in pk.lua:
            v = tk.BooleanVar(value=datei in self.wahl["lua"])
            self.lvar[datei] = v
            cb = ttk.Checkbutton(r, text=datei, variable=v, style="F.TCheckbutton")
            cb.pack(anchor="w")
            if not st["flywithlua"]:
                cb.state(["disabled"])
            ttk.Label(r, text=T(de, en), style="FBlass.TLabel", wraplength=330, justify="left").pack(anchor="w", padx=(26, 0))
        ttk.Label(r, text=T("Optionen", "Options"), style="FAbschnitt.TLabel").pack(anchor="w", pady=(14, 0))
        self.ovar = {}
        for k, text, hinweis in (
                ("profilwechsel", T("Profil automatisch wechseln", "Switch profile automatically"),
                 T("Stream-Deck-Plugin; braucht XPPython3", "Stream Deck plugin; needs XPPython3")),
                ("discord", T("Discord-Tasten STUMM/TAUB", "Discord keys MUTE/DEAF"), ""),
                ("aero", T("AeroACARS-Taste", "AeroACARS key"), ""),
                ("helfer", T("Automatische Updates", "Automatic updates"),
                 T("Neue Fassungen kommen über den SkunkCrafts Updater", "New versions arrive via the SkunkCrafts Updater"))):
            v = tk.BooleanVar(value=self.wahl[k])
            self.ovar[k] = v
            ttk.Checkbutton(r, text=text, variable=v, style="F.TCheckbutton").pack(anchor="w")
            if hinweis:
                ttk.Label(r, text=hinweis, style="FBlass.TLabel", wraplength=330, justify="left").pack(anchor="w", padx=(26, 0))
        self._knopf(T("Weiter", "Next"), self._zu_pruefen, "Primaer.TButton")
        self._knopf(T("Zurück", "Back"), self._zurueck_start, seite="left")

    def _zurueck_start(self):
        self._wahl_lesen()
        self.seite_start()

    def _profil_geklickt(self, kurz):
        if self.pvar[kurz].get():
            for datei in self.s.paket.nach_kurz[kurz].lua:
                if datei in self.lvar:
                    self.lvar[datei].set(True)

    def _profile_setzen(self, art):
        inst = self.s.installierte_profile()
        for k, v in self.pvar.items():
            v.set(art == "alle" and k in self.s.stand["flugzeuge"] or art == "inst" and k in inst or
                  art == "alle" and k in inst)

    def _wahl_lesen(self):
        if not hasattr(self, "pvar"):
            return
        self.wahl["profile"] = {k for k, v in self.pvar.items() if v.get()}
        for k, v in self.plvar.items():
            self.wahl["plugins"][k] = v.get()
        self.wahl["lua"] = {d for d, v in self.lvar.items() if v.get()}
        for k, v in self.ovar.items():
            self.wahl[k] = v.get()
        self.wahl["sprache"] = sprache()

    # ------------------------------------------------------------ Prüfen

    def _zu_pruefen(self):
        self._wahl_lesen()
        self.plan = self.s.planen(self.wahl)
        self.seite_pruefen()

    def seite_pruefen(self):
        self._seite = self.seite_pruefen
        self._leeren(T("Prüfen", "Review"), T("Das geschieht beim Installieren. Alles, was ersetzt oder entfernt wird, "
                                              "kommt vorher in die Sicherung: ",
                                              "This is what the installation does. Everything replaced or removed is "
                                              "backed up first: ") + orte.sicherungen())
        self._planliste(self.plan)
        self._knopf(T("Installieren", "Install"), lambda: self._starten("installieren"), "Primaer.TButton")
        self._knopf(T("Zurück", "Back"), self.seite_auswahl, seite="left")

    def _planliste(self, plan):
        zahl = {}
        for s in plan:
            zahl[s.fall] = zahl.get(s.fall, 0) + 1
        namen = {"neu": T("neu", "new"), "gleich": T("schon aktuell", "already current"),
                 "ersetzen": T("aktualisiert", "updated"), "geaendert": T("von dir geändert", "changed by you"),
                 "fremd": T("eigene Datei am Ziel", "your own file at target"),
                 "privat": T("private Fassung, bleibt", "private version, kept"),
                 "weg": T("nicht mehr gebraucht, wird entfernt", "no longer needed, removed"),
                 "weg_geaendert": T("nicht mehr gebraucht, aber geändert", "no longer needed, but changed"),
                 "kopie": T("Kopien früherer Probeläufe", "copies from earlier trials"),
                 "weitere": T("weitere P_-Profile", "other P_ profiles")}
        oben = ttk.Frame(self.inhalt, style="Flaeche.TFrame", padding=(16, 12))
        oben.pack(fill="x")
        ttk.Label(oben, text="  ·  ".join(f"{zahl[f]} {namen[f]}" for f in namen if zahl.get(f)),
                  style="F.TLabel", wraplength=960, justify="left").pack(anchor="w")
        fragen = [s for s in plan if s.frage]
        ttk.Label(self.inhalt, text=T("Entscheidungen", "Decisions") if fragen else
                  T("Keine Entscheidungen nötig.", "No decisions needed."), style="Abschnitt.TLabel").pack(anchor="w", pady=(14, 4))
        if not fragen:
            return
        rb = Rollbar(self.inhalt, hoehe=380)
        rb.pack(fill="both", expand=True)
        self.fvar = []
        for s in fragen:
            z = ttk.Frame(rb.innen, style="Flaeche.TFrame", padding=(6, 4))
            z.pack(fill="x")
            v = tk.BooleanVar(value=s.tun)
            self.fvar.append((s, v))
            ttk.Checkbutton(z, text=_frage_text(s), variable=v, style="F.TCheckbutton").pack(anchor="w")
            ttk.Label(z, text=_frage_hinweis(s), style="FBlass.TLabel", wraplength=900, justify="left").pack(anchor="w", padx=(26, 0))

    def _fragen_lesen(self):
        for s, v in getattr(self, "fvar", []):
            s.tun = v.get()

    # ------------------------------------------------------------ Ausführen

    def _starten(self, art, ordner=None):
        self._fragen_lesen()
        self._leeren(T("Bitte warten …", "Please wait …"))
        self.status = ttk.Label(self.inhalt, text="", style="TLabel")
        self.status.pack(anchor="w")
        self.balken = ttk.Progressbar(self.inhalt, mode="indeterminate")
        self.balken.pack(fill="x", pady=(10, 10))
        self.balken.start(12)
        self.log = tk.Text(self.inhalt, background=FLAECHE, foreground=TEXT, insertbackground=TEXT, relief="flat",
                           font=(SCHRIFT, 11), height=22, highlightthickness=0, padx=12, pady=10, state="disabled")
        self.log.pack(fill="both", expand=True)
        self.knopf_sd = None
        self.laeuft = True
        threading.Thread(target=self._arbeit, args=(art, ordner), daemon=True).start()

    def _meld(self, text):
        self.warte.put(("log", text))

    def _status(self, text):
        self.warte.put(("fertig", lambda: self.status.configure(text=text)))

    def _arbeit(self, art, ordner):
        try:
            # X-Plane beenden lässt der Installer den Nutzer selbst
            if orte.xplane_laeuft():
                self._status(T("X-Plane läuft – bitte X-Plane beenden. Der Installer wartet.",
                               "X-Plane is running – please quit X-Plane. The installer is waiting."))
                while orte.xplane_laeuft():
                    time.sleep(3)
                time.sleep(5)
            self._status(T("Stream-Deck-Software wird beendet …", "Quitting the Stream Deck software …"))
            war_an = orte.sd_laeuft()
            while not orte.sd_beenden(hintergrund=self.aktualisieren):
                self._status(T("Bitte die Stream-Deck-Software selbst beenden (Symbol in der Menüleiste bzw. "
                               "Taskleiste › Beenden). Der Installer wartet.",
                               "Please quit the Stream Deck software yourself (menu bar / taskbar icon › Quit). "
                               "The installer is waiting."))
                while orte.sd_laeuft():
                    time.sleep(2)
            self._status(T("Arbeite …", "Working …"))
            if art == "installieren":
                erg = self.s.ausfuehren(self.plan, self.wahl, self._meld)
            elif art == "deinstallieren":
                erg = self.s.deinstallieren(self.plan, self._meld)
            else:
                erg = self.s.wiederherstellen(ordner, self._meld)
            if war_an or art == "installieren":
                if not (art == "deinstallieren" and not war_an):
                    orte.sd_starten()
            self.warte.put(("fertig", lambda: self._fertig(art, erg, None)))
        except Exception as e:                               # Fehler anzeigen; Register/Sicherung sind bis hier aktuell
            import traceback
            text = traceback.format_exc()
            self._meld(text)
            self.warte.put(("fertig", lambda: self._fertig(art, None, e)))

    def _fertig(self, art, erg, fehler):
        self.laeuft = False
        self.balken.stop()
        self.balken.destroy()
        self.titel.configure(text=T("Abgebrochen", "Aborted") if fehler else T("Fertig", "Done"))
        if fehler:
            self.status.configure(text=T("Abgebrochen: ", "Aborted: ") + str(fehler), foreground=FEHLER)
            self._knopf(T("Schließen", "Close"), self.w.destroy, "Primaer.TButton")
            return
        z = erg.get("zahlen", {})
        if art == "installieren":
            text = T(f"Fertig: {z.get('neu', 0)} neu, {z.get('ersetzt', 0)} aktualisiert, {z.get('entfernt', 0)} "
                     f"entfernt, {z.get('behalten', 0)} eigene Fassungen behalten.",
                     f"Done: {z.get('neu', 0)} new, {z.get('ersetzt', 0)} updated, {z.get('entfernt', 0)} removed, "
                     f"{z.get('behalten', 0)} own versions kept.")
        elif art == "deinstallieren":
            text = T(f"Deinstalliert: {z.get('entfernt', 0)} entfernt, {z.get('zurueck', 0)} Originale zurück.",
                     f"Uninstalled: {z.get('entfernt', 0)} removed, {z.get('zurueck', 0)} originals restored.")
        else:
            text = T(f"Wiederhergestellt: {erg.get('anzahl', 0)} Einträge.", f"Restored: {erg.get('anzahl', 0)} entries.")
        self.status.configure(text=text, foreground=GUT)
        if erg.get("behalten"):
            self._meld(T("Behalten (neue Fassung liegt daneben als .p_neu, bei Profilen gar nicht):",
                         "Kept (new version next to it as .p_neu, none for profiles):"))
            for s in erg["behalten"]:
                self._meld("  • " + s.text)
        if art == "installieren":
            self._meld(T("Neu in X-Plane: Menü Plugins › P_Settings (Einstellungen, Profile an/aus).",
                         "New in X-Plane: menu Plugins › P_Settings (settings, profiles on/off)."))
            for name, gut, hinweis, _ziel in self.s.stand.get("voraussetzungen", []):
                if gut is False:
                    self._meld(T("Achtung – ", "Attention – ") + f"{name}: {hinweis}")
        if erg.get("sicherung"):
            self._knopf(T("Sicherung zeigen", "Show backup"), lambda: orte.ordner_zeigen(erg["sicherung"]), seite="left")
        self._knopf(T("Schließen", "Close"), self.w.destroy, "Primaer.TButton")

    # ------------------------------------------------------------ Deinstallieren

    def seite_deinstallieren(self):
        self._seite = self.seite_deinstallieren
        self.s.erkennen()
        self.plan = self.s.plan_deinstallieren()
        self._leeren(T("Deinstallieren", "Uninstall"),
                     T("Entfernt alles, was der Installer eingerichtet hat, und holt ersetzte Originale zurück. Eigene "
                       "Stream-Deck-Profile und fremde Dateien bleiben unberührt. Alles Entfernte kommt in die Sicherung.",
                       "Removes everything the installer set up and restores replaced originals. Your own Stream Deck "
                       "profiles and other files are not touched. Everything removed goes into the backup."))
        self._planliste(self.plan)
        self._knopf(T("Deinstallieren", "Uninstall"), lambda: self._starten("deinstallieren"), "Gefahr.TButton")
        self._knopf(T("Zurück", "Back"), self.seite_start, seite="left")

    # ------------------------------------------------------------ Wiederherstellen

    def seite_wiederherstellen(self):
        self._seite = self.seite_wiederherstellen
        self._leeren(T("Wiederherstellen", "Restore"),
                     T("Holt den Stand einer Sicherung zurück. Der aktuelle Stand wird vorher gesichert. "
                       "Stream-Deck-Profile werden nur einzeln ersetzt, nie der ganze Profilordner.",
                       "Brings back the state of a backup. The current state is backed up first. Stream Deck profiles "
                       "are replaced one by one, never the whole profile folder."))
        liste = sicherungen_liste()
        if not liste:
            ttk.Label(self.inhalt, text=T("Keine Sicherung gefunden.", "No backup found."), style="TLabel").pack(anchor="w")
            self._knopf(T("Zurück", "Back"), self.seite_start, seite="left")
            return
        rb = Rollbar(self.inhalt, hoehe=440)
        rb.pack(fill="both", expand=True)
        self.svar = tk.StringVar(value=liste[0][0])
        for o, name in liste:
            ttk.Radiobutton(rb.innen, text=name, value=o, variable=self.svar).pack(anchor="w", padx=12, pady=3)
        self._knopf(T("Wiederherstellen", "Restore"), lambda: self._starten("wiederherstellen", self.svar.get()),
                    "Primaer.TButton")
        self._knopf(T("Zurück", "Back"), self.seite_start, seite="left")

    def los(self):
        self.w.mainloop()


def _frage_text(s):
    if s.bereich in ("sd", "sd_alt") and s.fall == "geaendert":
        return T(f"{s.text}: durch die neue Fassung ersetzen", f"{s.text}: replace with the new version")
    if s.fall == "geaendert":
        return T(f"{s.text}: durch die neue Fassung ersetzen", f"{s.text}: replace with the new version")
    if s.fall == "fremd":
        return T(f"{s.text}: eigene Datei ersetzen", f"{s.text}: replace your own file")
    if s.fall == "weitere":
        return T(f"{s.text}: in die Sicherung verschieben", f"{s.text}: move to backup")
    return T(f"{s.text}: entfernen", f"{s.text}: remove")


def _frage_hinweis(s):
    if s.fall == "geaendert" and s.bereich == "sd":
        return T("Du hast dieses Profil geändert. Ohne Haken bleibt deine Fassung (sie wird nur beim Profilwechsel "
                 "angemeldet).", "You changed this profile. Unticked, your version stays (it is only registered for "
                 "profile switching).")
    if s.fall == "geaendert":
        return T("Du hast diese Datei geändert. Ohne Haken bleibt sie; die neue Fassung liegt daneben (.p_neu).",
                 "You changed this file. Unticked, it stays; the new version is placed next to it (.p_neu).")
    if s.fall == "fremd":
        return T("Hier liegt eine Datei, die nicht von den P_-Profilen stammt. Mit Haken wird sie ersetzt und bleibt "
                 "als Original aufgehoben (kommt bei der Deinstallation zurück).", "A file that is not from the P_ "
                 "profiles is here. Ticked, it is replaced and kept as original (restored on uninstall).")
    if s.fall == "weitere":
        return T("Profil mit P_-Namen, aber nicht vom Installer (z. B. per Doppelklick importiert).",
                 "Profile with a P_ name, not from the installer (e.g. imported by double-click).")
    return T("Vom Installer, aber von dir geändert. Mit Haken kommt es in die Sicherung.",
             "From the installer, but changed by you. Ticked, it goes into the backup.")


def _system_sprache():
    from .texte import system_sprache
    return system_sprache()
