"""Türen für SimLoad Manager: je Flugzeug eine Tabelle in tueren/<name>.json (Nachfolger der P_*_SLM_Tueren.lua).

SimLoad braucht je Tür einen Befehl „auf“ und „zu“ (im Profil open_cmd/close_cmd) und liest die Stellung aus einem
Dataref (state_dref). Viele Flugzeuge bieten nur Umschalt-Befehle oder Schalter-Datarefs; dieser Baustein legt die
Befehle <praefix><Tür>_auf und <praefix><Tür>_zu an. Alle Befehle und eigenen Datarefs aller Tabellen entstehen beim
Plugin-Start (X-KeyPad-Konfigurationen nennen einige davon); wirksam sind sie nur, wenn die Tabelle zum geladenen
Flugzeug passt.

Aufbau einer Tabelle:
  name, titel, praefix              Anzeige und Befehlsanfang (z. B. "P_B738/SLM/")
  icao                              Liste der ICAO-Kennungen
  dataref_vorhanden | acf_datei | pfad_enthaelt   zusätzliche Bedingungen (alle angegebenen müssen passen;
                                    acf_datei: ein Dateiname oder eine Liste)
  tueren: {Name: {art, …}}
    art "umschalten": befehl (Umschalt-Befehl), stellung (Dataref 0 zu … 1 offen), index (bei Arrays)
        modus "rand":  nur umschalten, wenn die Tür in der Gegen-Endlage ruht (≤ 0,02 bzw. ≥ 0,98)
        modus "mitte": umschalten, wenn sie auf der anderen Hälfte steht (< 0,5 bzw. > 0,5) und kein Auftrag in
                       dieselbe Richtung läuft; der Auftrag gilt bis zur Endlage (≥ 0,99 bzw. ≤ 0,01)
    art "setzen": dataref, index (Liste, bei Arrays), auf, zu (geschriebene Werte)
        anim, tempo:          Türanimation zusätzlich je Sekunde um tempo (Anteil 0 … 1) weiterbewegen
        stellung_ausgeben:    {name, quelle, index}: eigener Float-Dataref = quelle[index] (für SimLoads state_dref)
        vorab_bei_fracht:     öffnen, sobald SimLoadManager/cargo_state auf 1 springt
    art "atr_fracht": Frachttor der ATR 72 (Öffner gehalten bis zur Endlage, siehe atr_fracht())
  winkel_stellung: {name, winkel, zu, offen}   eigener Float-Dataref 0 … 1 aus einem Winkel (FlyJSim 737-200 L2)
  catering_tuer: {tuer, vor_ankunft, nach_catering}   Tür öffnet vor_ankunft s nach Beginn des Caterings
                 (SimLoadManager/catering_active 0 → 1) und schließt nach_catering s nach dessen Ende
  gpu_an: Dataref, der SimLoads angeschlossene GPU spiegelt (P_SLM/gpu/angeschlossen; nur bei einer Änderung
          geschrieben, damit der Bodenstrom des Flugzeugs sonst unberührt bleibt)
"""
import json
import os
import time

from XPPython3 import xp

from . import kern

K = "P_Tueren"
ORDNER = os.path.join(os.path.dirname(__file__), "tueren")
SUCHEN_S = 60                       # so viele Sekunden laufender Sim wartet die Suche auf die Datarefs des Flugzeugs
SUCHEN_TAKT_MAX_S = 1               # mehr zählt ein einzelner Takt nicht: Während X-Plane Szenerie lädt, steht die
                                    # Flugschleife oft Minuten still; diese Zeit verbraucht die Suchfrist nicht


def tabellen():
    aus = {}
    for datei in sorted(os.listdir(ORDNER)):
        if datei.endswith(".json"):
            with open(os.path.join(ORDNER, datei), encoding="utf-8") as f:
                aus[datei[:-5]] = json.load(f)
    return aus


class Tueren:
    def __init__(self, gpu_quelle):
        self.tab = tabellen()
        self.gpu_quelle = gpu_quelle                    # Funktion: 1 = SimLoads GPU angeschlossen
        self.aktiv, self.aktiv_name = None, None
        self.suchen_rest = 0.0                          # verbleibende Suchzeit nach dem Laden
        self.suchen_letzt = None                        # Uhrzeit des vorigen Such-Takts
        self.ziel = {}                                  # modus „mitte“: laufender Auftrag je Tür (1 / -1)
        self.richtung = {}                              # art „setzen“ mit anim: +1 / -1 / 0
        self.eigen = {}                                 # eigene Datarefs (Name → kern.Wert)
        self.catering_vorher, self.auf_um, self.zu_um = 0, None, None
        self.fracht_vorher = None
        self.gpu_vorher = None
        self.atr = {"richtung": 0, "start": 0.0}
        self.t_letzt = None
        for name, t in self.tab.items():
            for tuer, d in t["tueren"].items():
                kern.befehl(f"{t['praefix']}{tuer}_auf", f"{t['titel']}: {tuer} öffnen (SimLoad)",
                            lambda n=name, d=tuer: self.tuer(n, d, 1))
                kern.befehl(f"{t['praefix']}{tuer}_zu", f"{t['titel']}: {tuer} schließen (SimLoad)",
                            lambda n=name, d=tuer: self.tuer(n, d, -1))
                s = d.get("stellung_ausgeben")
                if s:
                    self.eigen[s["name"]] = kern.Wert(s["name"], float, 0.0)
            w = t.get("winkel_stellung")
            if w:
                self.eigen[w["name"]] = kern.Wert(w["name"], float, 0.0)

    # ---------------------------------------------------------------- welches Flugzeug

    def flugzeug_gewechselt(self):
        self.aktiv, self.aktiv_name = None, None
        self.ziel, self.richtung = {}, {}
        self.catering_vorher, self.auf_um, self.zu_um = 0, None, None
        self.fracht_vorher, self.gpu_vorher = None, None
        self.atr = {"richtung": 0, "start": 0.0}
        self.suchen_rest, self.suchen_letzt = float(SUCHEN_S), None

    def _passt(self, t, icao, datei, pfad):
        if icao not in t["icao"]:
            return False
        a = t.get("acf_datei")
        if a and datei not in (a if isinstance(a, list) else [a]):
            return False
        if "pfad_enthaelt" in t and t["pfad_enthaelt"] not in pfad:
            return False
        if "dataref_vorhanden" in t and kern.ref(t["dataref_vorhanden"]) is None:
            return False
        return True

    def _suchen(self):
        icao, datei, pfad = kern.flugzeug()
        for name, t in self.tab.items():
            if self._passt(t, icao, datei, pfad):
                self.aktiv, self.aktiv_name = t, name
                self.catering_vorher = kern.lies("SimLoadManager/catering_active") or 0
                self.fracht_vorher = kern.lies("SimLoadManager/cargo_state")
                kern.meldung(f"Türen für {t['name']} aktiv", K)
                return

    # ---------------------------------------------------------------- eine Tür bewegen

    def tuer(self, tab_name, tuer, richtung):
        if self.aktiv_name != tab_name:
            return
        d = self.aktiv["tueren"][tuer]
        art = d["art"]
        if art == "umschalten":
            s = self._stellung(d)
            if s is None:
                return
            if d["modus"] == "rand":
                if (richtung > 0 and s <= 0.02) or (richtung < 0 and s >= 0.98):
                    kern.kommando(d["befehl"])
            else:
                if richtung > 0 and s < 0.5 and self.ziel.get(tuer) != 1:
                    kern.kommando(d["befehl"])
                    self.ziel[tuer] = 1
                elif richtung < 0 and s > 0.5 and self.ziel.get(tuer) != -1:
                    kern.kommando(d["befehl"])
                    self.ziel[tuer] = -1
        elif art == "setzen":
            wert = d["auf"] if richtung > 0 else d["zu"]
            for i in d.get("index") or [None]:
                kern.schreib(d["dataref"], wert, i)
            if d.get("anim"):
                self.richtung[tuer] = richtung
        elif art == "atr_fracht":
            self.atr_fracht(richtung)

    def _stellung(self, d):
        if d["stellung"] in self.eigen:
            return self.eigen[d["stellung"]].wert
        return kern.lies(d["stellung"], d.get("index"))

    # ---------------------------------------------------------------- ATR 72: Frachttor

    D_ATR = "DWSim/ATR_Series/datarefs/misc/"
    C_ATR = "DWSim/ATR_Series/commands/misc/"

    def atr_fracht(self, richtung):
        """Öffner (doorOpener/left = auf, right = zu) gehalten bis zur Endlage (movement 2,0 offen, 1,0 zu). Vor dem
        Öffnen entriegeln, Bedienklappe öffnen; nach dem Schließen verriegeln und Klappe schließen (takt)."""
        C, D = self.C_ATR, self.D_ATR
        auf, zu, klappe_bef = C + "cargo/door/controlPanel/doorOpener/left", C + "cargo/door/controlPanel/doorOpener/right", \
            C + "cargo/door/controlPanel/movement/toggle"
        if self.atr["richtung"]:
            self._ende(auf if self.atr["richtung"] > 0 else zu)
        tor = kern.lies(D + "cargo/door/movement") or 0
        if (richtung > 0 and tor >= 1.985) or (richtung < 0 and tor <= 1.01):
            self.atr["richtung"] = 0
            return
        if richtung > 0 and tor < 0.5:
            kern.kommando(C + "cargo/door/unlock")
        if (kern.lies(D + "cargo/door/controlPanel/movement") or 0) < 0.5:
            kern.kommando(klappe_bef)
        r = xp.findCommand(auf if richtung > 0 else zu)
        if r is not None:
            xp.commandBegin(r)
        self.atr = {"richtung": richtung, "start": time.monotonic()}

    @staticmethod
    def _ende(name):
        r = xp.findCommand(name)
        if r is not None:
            xp.commandEnd(r)

    def _atr_takt(self):
        r = self.atr["richtung"]
        if not r:
            return
        C, D = self.C_ATR, self.D_ATR
        tor = kern.lies(D + "cargo/door/movement") or 0
        fertig = (r > 0 and tor >= 1.985) or (r < 0 and tor <= 1.01)
        if fertig or time.monotonic() - self.atr["start"] > 20:
            self._ende(C + ("cargo/door/controlPanel/doorOpener/left" if r > 0 else "cargo/door/controlPanel/doorOpener/right"))
            if r < 0 and fertig:
                kern.kommando(C + "cargo/door/unlock")                                  # verriegeln (1 → 0)
                if (kern.lies(D + "cargo/door/controlPanel/movement") or 0) > 0.5:
                    kern.kommando(C + "cargo/door/controlPanel/movement/toggle")
            self.atr["richtung"] = 0

    # ---------------------------------------------------------------- jedes Bild

    def takt(self):
        jetzt = time.monotonic()
        sim = kern.zeit()                                       # Simzeit: steht in der Pause still
        dt = 0.0 if self.t_letzt is None else sim - self.t_letzt
        self.t_letzt = sim
        if self.aktiv is None:
            if self.suchen_rest > 0:
                if self.suchen_letzt is not None:
                    self.suchen_rest -= min(jetzt - self.suchen_letzt, SUCHEN_TAKT_MAX_S)
                self.suchen_letzt = jetzt
                self._suchen()
            return
        t = self.aktiv
        for tuer, d in t["tueren"].items():
            if d["art"] == "umschalten" and d["modus"] == "mitte" and tuer in self.ziel:
                s = self._stellung(d)
                if s is not None and ((self.ziel[tuer] == 1 and s >= 0.99) or (self.ziel[tuer] == -1 and s <= 0.01)):
                    del self.ziel[tuer]
            r = self.richtung.get(tuer, 0)
            if r and 0 < dt <= 1:                                   # Pause oder Sprung: nichts tun
                v = (kern.lies(d["anim"]) or 0) + r * d["tempo"] * dt
                if v >= 1 or v <= 0:
                    v, self.richtung[tuer] = (1.0 if v >= 1 else 0.0), 0
                kern.schreib(d["anim"], v)
            s = d.get("stellung_ausgeben")
            if s:
                self.eigen[s["name"]].wert = kern.lies(s["quelle"], s["index"]) or 0.0
        w = t.get("winkel_stellung")
        if w:
            winkel = kern.lies(w["winkel"])
            if winkel is not None:
                self.eigen[w["name"]].wert = max(0.0, min(1.0, (w["zu"] - winkel) / (w["zu"] - w["offen"])))
        self._vorab()
        self._catering()
        self._gpu()
        if self.aktiv_name == "atr72":
            self._atr_takt()

    def _vorab(self):
        fracht = kern.lies("SimLoadManager/cargo_state")
        if fracht is None:
            return
        if fracht == 1 and self.fracht_vorher != 1:
            for tuer, d in self.aktiv["tueren"].items():
                if d.get("vorab_bei_fracht"):
                    self.tuer(self.aktiv_name, tuer, 1)
        self.fracht_vorher = fracht

    def _catering(self):
        c = self.aktiv.get("catering_tuer")
        jetzt_c = kern.lies("SimLoadManager/catering_active")
        if not c or jetzt_c is None:
            return
        z = kern.zeit()
        if jetzt_c == 1 and self.catering_vorher != 1:
            self.auf_um, self.zu_um = z + c["vor_ankunft"], None
        elif jetzt_c != 1 and self.catering_vorher == 1:
            self.auf_um, self.zu_um = None, z + c["nach_catering"]
        if self.auf_um is not None and z >= self.auf_um:
            self.tuer(self.aktiv_name, c["tuer"], 1)
            self.auf_um = None
        if self.zu_um is not None and z >= self.zu_um:
            self.tuer(self.aktiv_name, c["tuer"], -1)
            self.zu_um = None
        self.catering_vorher = jetzt_c

    def _gpu(self):
        ziel = self.aktiv.get("gpu_an")
        if not ziel:
            return
        jetzt_g = self.gpu_quelle()
        if jetzt_g != self.gpu_vorher:
            kern.schreib(ziel, 1 if jetzt_g == 1 else 0)
            self.gpu_vorher = jetzt_g
