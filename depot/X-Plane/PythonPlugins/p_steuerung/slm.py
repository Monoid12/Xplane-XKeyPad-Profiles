"""SimLoad Manager ohne SimLoad-Fenster bedienen (Nachfolger von P_SLM_Steuerung.lua, gleiche Befehle und Datarefs).

Weg zu SimLoad: dessen Web-Schnittstelle (simload_settings.txt: web_port, sonst 8074), GET /api/state und
POST /api/action {"name": …, "arg": …}. Die Verbindungen laufen nacheinander in einem Hintergrundfaden; die Antworten
verarbeitet die Flugschleife im Hauptfaden (nur dort darf X-Plane angesprochen werden). Der Zustand wird alle 2 s mit
?v=<Stand> gelesen; SimLoad schickt den ganzen Zustand nur, wenn er sich geändert hat.

Befehle (X-KeyPad-Konfigurationen aller Flugzeuge nennen sie; ohne sie verwirft X-KeyPad die Konfiguration):
  P_SLM/simbrief_gepaeck   SimBrief-Plan laden, Gepäck als Fracht: Fracht = Zuladung − Pax × 80 kg, damit das ZFW dem
                           SimBrief-Plan entspricht. Ablauf: Plan holen, reset, set manual_pax/cargo/fuel/fltnum/orig/
                           dest/std/sta, load_manual. Nicht während einer laufenden Abfertigung; nur SimBrief-Einheit kg.
  P_SLM/sofort_beladen     sofort beladen (dev_force_load, braucht SimLoads Dev-Modus); startet die Abfertigung vorher,
                           falls sie noch nicht läuft. Ein Druck genügt: SimLoad beendet mit dem ersten dev_force_load
                           oft nur das Briefing; bietet es danach erneut an, wird nachgesendet (höchstens 3-mal).
  P_SLM/keile              Keile legen/entfernen (toggle_chocks; nur, wenn in SimLoad „Keile von Hand“ an ist)
  P_SLM/treppen_1|_2|_zufall   Treppen-Variante: Grundprofil, „… — 2 Treppen“, Zufall (70 % „2 Treppen“ je neuem Flug)
  P_SLM/tempo_weiter       X, N und F gemeinsam 1 → 2 → 4 → 8 → 1
  P_SLM/tempo_x_weiter | tempo_n_weiter | tempo_f_weiter   Tempo Passagiere X, Fracht N, Treibstoff F einzeln
  P_SLM/ereignis_weiter    Dauer der Zufallsereignisse 100 % → 50 % → 25 % → 10 % → 100 %
  P_SLM/paxvar_umschalten  Passagier-Schwankung (pax_variability_enabled) an/aus
  P_SLM/turnaround_umschalten  Catering und Reinigung gleichzeitig (ta_simultaneous, ab SimLoad 6.3.1) an/aus

Boarding-Taste (SimLoadManager/StartLoading): Der Befehl bleibt bei SimLoad; das Plugin hört nur mit. Läuft START_PRUEFEN_S
nach dem Druck keine Abfertigung, nennt es den Grund (Fahrzeuge nicht installiert, kein Flug geladen …) im
Einstellungsfenster, im Log und in P_SLM/start_hinweis (Text, leer = nichts zu melden).

Treppen- und Fracht-Variante: Gegenstück nach der Namensregel (Endung „ — 2 Treppen“ bzw. „ — Fracht“). Gewählt wird
nur, wenn SimLoad das Gegenstück für dieses Flugzeug anbietet (vehicles.profiles) und das Profil nicht gesperrt ist
(vehicles.locked, während der Abfertigung). Fracht-Variante ohne Taste: Hat das Flugzeug einen Schalter für seine
Frachtausführung (FRACHT_SCHALTER, z. B. Thranda-Caravan thranda/Cargo = 1 bei Cargomaster-Lackierungen wie FedEx),
gilt das Profil „… — Fracht“, sonst das ohne Endung; geprüft beim Start, bei jedem neuen Flug und bei jeder Abfrage.

Tempo (SimLoad 6.3.0): Zeitstufe „custom“ mit custom_x, custom_n, custom_f (1–8) und custom_event_duration_factor
(0,1–1). Tempo und Passagier-Schwankung nimmt SimLoad über die Web-Schnittstelle nicht an („action refused from
network“, auch vor dem Start einer Abfertigung) und liest beides nur aus Output/preferences/simload_settings.txt,
wenn SimLoad startet. Die Wahl wird deshalb in diese Datei geschrieben; danach schaltet das Plugin nur SimLoad aus
und wieder ein (XPLMDisablePlugin/XPLMEnablePlugin), SimLoad lädt dabei sein Skript neu und liest die Datei (im Sim
geprüft 2026-12-23). X-Plane läuft weiter. Ablauf:
  - Nicht während einer laufenden Abfertigung (abfertigung_laeuft(): ops_running, oder busy ohne fertiges Ladeblatt;
    im Crew-Briefing und Catering meldet SimLoad 6.3.1 nur busy) und nicht während eines Neustarts: die Taste ändert dann
    nichts und meldet es. Zum Ändern mitten in der Abfertigung erst abbrechen (SimLoadManager/Reset).
  - Mehrere Tastendrücke werden gesammelt: neu gestartet wird erst NEUSTART_RUHE_S Sekunden nach dem letzten Druck.
  - SimLoad vergisst beim Neustart den geladenen Flug. Das Plugin merkt sich vorher Standplatz, eigene Treppe und
    Flugdaten und stellt sie danach wieder her: Quelle SimBrief = Befehl SimLoadManager/ImportSimbrief, Quelle von
    Hand (auch „SimBrief + Gepäck“) = dieselben manual_*-Werte setzen und load_manual. Treppen- und Fracht-Variante
    gelten danach wie nach dem Laden eines Flugzeugs.
  - Steht SimLoad nach dem Neustart in einem anderen Modus (Abflug/Ankunft) als vorher, wird das gemeldet.
Weil SimLoad die Datei selbst neu schreibt, trägt das Plugin die Wahl außerdem beim Start, vor dem Wiedereinschalten
und beim Beenden erneut ein. Antwortet SimLoad nicht, gilt die Wahl ab dem nächsten Start.

Eigene Datarefs (Int) für die Anzeige am Stream Deck:
  P_SLM/bereit, P_SLM/simbrief/laeuft, P_SLM/keile/liegen, P_SLM/treppen/ist_1|ist_2|ist_zufall,
  P_SLM/tempo/x|n|f (Faktor; + 100 = noch nicht wirksam, Neustart von SimLoad steht aus), P_SLM/tempo/ereignis
  (Prozent; + 1000 = noch nicht wirksam), P_SLM/tempo/anzeige (X, N, F gleich: 0 = 1, 1 = 2, 2 = 4, 3 = 8; + 4 = noch
  nicht wirksam; 8 = ungleich oder anderer Wert), P_SLM/paxvar/anzeige (0 aus, 1 an; + 2 = noch nicht wirksam),
  P_SLM/neustart (1 = SimLoad wird gerade für die Tempo-Wahl neu gestartet),
  P_SLM/gpu/angeschlossen (SimLoads GPU steht angeschlossen am Flugzeug: Schritt „Ground Power“ meldet gpu.wait_apu,
  gpu.agent oder gpu.wait_off).

Dauer in Minuten (Int, -1 = unbekannt) für die Tempotasten. Läuft eine Abfertigung, gelten SimLoads eigene Schätzungen
wie im SimLoad-Fenster: je Schritt „Estimated: N minutes“ (Schritte pax, cargo, fuel; erledigt = „fertig“) und
„Total Estimated“ (total_eta, auf volle Minuten aufgerundet, Text „~N min“). Sonst:
  P_SLM/dauer/x | n | f   Einsteigen, Fracht, Tanken, gerechnet aus SimLoads Handbuch-Raten mit dem gewählten Tempo
                          (gerechnet wird mit der Wahl, auch solange der Neustart von SimLoad noch aussteht): je Tür 12 Pax/min
                          (Türen = Punkte mit Treppe im aktiven Ort des Profils, an der Fluggastbrücke zusätzlich die
                          vorderste linke Tür, mindestens 1) und danach die Passagierzählung (120 s ÷ X, mindestens 30 s),
                          je Band 180 kg/min und danach 1,5 min Schließen der Frachträume, Tanken 45 s + 1134 kg/min;
                          die Raten jeweils mal X, N, F. Ohne Flugdaten,
                          ohne Band (nur Container-Lader: Containerzahl unbekannt) oder ohne Profil: -1;
                          0 = unter einer halben Minute (Anzeige „<1“).
  P_SLM/dauer/<x|n|f|gesamt>_text   dieselben Werte als Text für die Tastenzeile („7 min“, „<1 min“, „–“)
  P_SLM/dauer/gesamt      gemessene Dauer der letzten Abfertigung (Start bis „Beladung fertig“, can_view_loadsheet)
                          mit diesem Tempo und Flugzeug; gemerkt im Abschnitt „slm“ → „dauer“; ohne Messung -1.

Wege-Brücke (p_steuerung/wege.py): Fahrzeuge kommen über die Servicestraßen des Flughafens statt vom festen
Einstiegspunkt des Profils. Ablauf (Klasse Wege unten):
  - Beim Start liest ein Hintergrundfaden den Index aller apt.dat-Dateien (zwischengespeichert in
    Output/preferences/P_Wege_Index.json; der erste Aufbau dauert einige Sekunden).
  - Steht das Flugzeug am Boden still (Geschwindigkeit unter 0,5 m/s seit WEGE_STILL_S, alle Triebwerke aus), läuft
    keine Abfertigung und ist das Profil nicht gesperrt, rechnet der Faden die Wege für das aktive Profil an dieser
    Stelle (alle drei Konfigurationen). Neu gerechnet wird, wenn sich Profil oder Lage (mehr als WEGE_NEU_M) ändern.
  - Die Wege umfahren Szenerieobjekte, Fluggastbrücken (die eigene auch angedockt) und stehende Flugzeuge anderer (VATSIM, KI) und meiden andere Stände
    (p_steuerung/hindernisse.py; vermessene Modelle liegen in Output/preferences/P_Wege_Modelle). Gerechnet
    wird als eigener Vorgang neben X-Plane (wege_rechner.py); startet kein eigenes Python, rechnet der Faden im Simulator. Fertige
    Wege merkt sich P_Steuerung je Stand (Output/preferences/P_Wege_Gemerkt); sie gelten, solange Lage, Nachbarn, Profil und
    Szenerie gleich sind. Parkt vor der
    Abfertigung ein Nachbar neu ein oder rollt ab, wird frühestens WEGE_VERKEHR_S nach der letzten Rechnung neu gerechnet.
  - Das Ergebnis wird in die Profildatei geschrieben, SimLoad liest sie neu ein (anderes angebotenes Profil wählen und
    zurück), danach kommt die Originaldatei sofort wieder an ihren Platz (Sicherung vorher in
    Output/preferences/P_Wege_Sicherung; liegt dort beim Start noch eine, wird sie zurückgespielt). Auf der Platte
    steht also immer das installierte Profil; die Wege gelten nur in SimLoads Arbeitskopie.
  - Ohne Wegedaten, ohne zweites Profil zum Neueinlesen oder ohne Nasenangabe von SimLoad im Log bleibt das
    installierte Profil; ebenso je Fahrzeug, wenn kein Weg gefunden wird.
  P_SLM/wege_umschalten   Wege-Brücke an/aus (Grundwert an); Dataref P_SLM/wege/an (1 = an),
                          P_SLM/wege/stand (0 aus, 1 an und wartet auf den Stillstand am Stand, 2 rechnet,
                          3 Wege aktiv, 4 Profil unverändert); Taste „STD SLM Wege“ (Routes) zeigt den Stand.

Gemerkt wird die Wahl im Abschnitt „slm“ von P_Steuerung.json (beim ersten Start aus P_SLM_Steuerung.txt übernommen).
"""
import glob
import json
import math
import os
import queue
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request

from XPPython3 import xp

from . import kern
from . import hindernisse as H
from . import wege as W
from . import wege_rechner as R

K = "P_SLM"
SLM_EINST = os.path.join(kern.PREF, "simload_settings.txt")
ALT_MERKEN = os.path.join(kern.PREF, "P_SLM_Steuerung.txt")
ZWEI = " — 2 Treppen"
ZWILLING = " — Zweitprofil"                                # gleiche Kopie für Flugzeuge mit nur einem Profil (Wege._zwillinge)
FRACHT = " — Fracht"
FRACHT_SCHALTER = ("thranda/Cargo",)          # Int, 1 = Frachtausführung geladen; der erste vorhandene zählt
PAX_KG = 80
ZUFALL_ZWEI = 0.7
ABFRAGE_S = 2
SOFORT_MAX = 3
START_PRUEFEN_S = 4                           # so lange nach der Boarding-Taste, bis geprüft wird, ob es losging
START_HINWEIS_S = 60                          # so lange bleibt der Grund im Fenster stehen

FAKTOREN = (1, 2, 4, 8)
EREIGNIS = (1.0, 0.5, 0.25, 0.1)
PRESETS = {"realistic": (1, 1.0), "fast": (2, 0.5), "veryfast": (4, 0.25)}
TEMPO = {"x": "custom_x", "n": "custom_n", "f": "custom_f", "e": "custom_event_duration_factor"}
NAMEN = {"x": "Passagiere X", "n": "Fracht N", "f": "Treibstoff F", "e": "Ereignisdauer"}
GPU_DRAN = {"gpu.wait_apu", "gpu.agent", "gpu.wait_off"}      # agent (ab 6.3.2): Bodenpersonal kommt zurück, noch angeschlossen
SCHRITT = {"pax": "x", "cargo": "n", "fuel": "f"}         # SimLoad-Schritt-ID → Taste

SLM_SIGNATUR = "rackhamsim.simloadmanager"                # SimLoads Plugin-Signatur (Log: „Loaded: … (rackhamsim…)“)
NEUSTART_RUHE_S = 2                                       # nach dem letzten Tastendruck so lange warten
NEUSTART_AUS_S = 2                                        # SimLoad so lange ausgeschaltet lassen
NEUSTART_WARTEN_S = 40                                    # höchstens so lange auf SimLoads Antwort danach warten
ORT_BEFEHL = {"remote": "SimLoadManager/LocationRemote", "gate": "SimLoadManager/LocationGateNoJetway",
              "jetway": "SimLoadManager/LocationJetway"}  # SimLoad-Standplatz (state.location) → Befehl
WEGE_STILL_S = 10                                         # so lange stillstehen, bevor die Wege gerechnet werden
WEGE_NEU_M = 5.0                                          # ab dieser Verschiebung wird neu gerechnet
WEGE_VERKEHR_S = 120                                      # neu geparkte Nachbarn: frühestens so lange nach der letzten Rechnung
WEGE_MODELLE = os.path.join(kern.PREF, "P_Wege_Modelle")   # vermessene Szenerie-Modelle (hindernisse.py)
WEGE_INDEX = os.path.join(kern.PREF, "P_Wege_Index.json")
WEGE_SICHERUNG = os.path.join(kern.PREF, "P_Wege_Sicherung")
WEGE_GEMERKT = os.path.join(kern.PREF, "P_Wege_Gemerkt")       # fertige Wege je Stand (wege_rechner.py)
WEGE_AUFTRAG = os.path.join(kern.PREF, "P_Wege_Auftrag")       # Übergabe an den Vorgang neben X-Plane
WEGE_DANEBEN_S = 180                                      # so lange darf er brauchen, sonst rechnet der Faden im Simulator
HAND_FELDER = ("manual_pax", "manual_cargo", "manual_fuel", "manual_fltnum", "manual_orig", "manual_dest",
               "manual_std", "manual_sta", "manual_max_pax")


# ------------------------------------------------------------------------------------------- simload_settings.txt

def _lesen(pfad):
    try:
        with open(pfad, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def einstellungen():
    """schlüssel=wert-Zeilen vor dem ersten [Abschnitt] von simload_settings.txt."""
    w = {}
    for zeile in (_lesen(SLM_EINST) or "").splitlines():
        if zeile.startswith("["):
            break
        m = re.match(r"^\s*([^=]*?)\s*=\s*(.*?)\s*$", zeile)
        if m:
            w[m.group(1)] = m.group(2)
    return w


def slm_eintragen(neu):
    """Ersetzt bzw. ergänzt Schlüssel vor dem ersten [Abschnitt]; schreibt nur bei einer Änderung (über Zwischendatei)."""
    text = _lesen(SLM_EINST)
    if text is None:
        kern.meldung("simload_settings.txt nicht gefunden", K)
        return False
    offen, zeilen, vorne, geaendert = dict(neu), [], True, False
    for zeile in text.split("\n"):
        z = zeile.rstrip("\r")
        if z.startswith("[") and vorne:
            vorne = False
            for k, v in offen.items():
                zeilen.append(f"{k}={v}")
                geaendert = True
            offen = {}
        m = re.match(r"^\s*([^=]*?)\s*=\s*(.*?)\s*$", z) if vorne else None
        if m and m.group(1) in offen:
            k = m.group(1)
            if m.group(2) != offen[k]:
                geaendert = True
            z = f"{k}={offen.pop(k)}"
        zeilen.append(z)
    for k, v in offen.items():
        zeilen.append(f"{k}={v}")
        geaendert = True
    while zeilen and zeilen[-1] == "":
        zeilen.pop()
    if not geaendert:
        return True
    tmp = SLM_EINST + ".p_slm"
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(zeilen) + "\n")
        os.replace(tmp, SLM_EINST)
    except OSError as e:
        kern.meldung(f"simload_settings.txt nicht geschrieben ({e})", K)
        return False
    return True


def _zahl_text(v):
    return str(int(v)) if float(v) == int(v) else str(v)


def _zahl(text, sonst=None):
    try:
        return float(text)
    except (TypeError, ValueError):
        return sonst


def minuten_text(v):
    """Text für die Tasten: -1 = unbekannt „–“, 0 = unter einer halben Minute „<1 min“, sonst „7 min“."""
    if v < 0:
        return "–"
    return "<1 min" if v == 0 else f"{v} min"


# ------------------------------------------------------------------------------------------- Verbindung zu SimLoad

class Verbindung:
    """Ein Hintergrundfaden arbeitet die Aufträge nacheinander ab; fertige Antworten holt abholen() im Hauptfaden."""

    def __init__(self, port):
        self.basis = f"http://127.0.0.1:{port}"
        self.auftraege, self.fertig = queue.Queue(), queue.Queue()
        self.offen = 0                                        # Aufträge, deren Antwort noch nicht abgeholt ist
        self.laeuft = True
        threading.Thread(target=self._faden, name="P_SLM", daemon=True).start()

    def _faden(self):
        while self.laeuft:
            try:
                a = self.auftraege.get(timeout=0.5)
            except queue.Empty:
                continue
            art, ziel, body, danach = a
            antwort = None
            try:
                if art == "warte":
                    time.sleep(ziel)
                    antwort = ""
                else:
                    daten = body.encode("utf-8") if body is not None else None
                    url = ziel if ziel.startswith("http") else self.basis + ziel
                    req = urllib.request.Request(url, data=daten, method=art)
                    if daten is not None:
                        req.add_header("Content-Type", "application/json")
                    with urllib.request.urlopen(req, timeout=3 if not ziel.startswith("http") else 20) as r:
                        antwort = r.read().decode("utf-8", errors="replace")
            except Exception:
                antwort = None
            self.fertig.put((art, ziel, antwort, danach))

    def senden(self, art, ziel, body=None, danach=None):
        self.offen += 1
        self.auftraege.put((art, ziel, body, danach))

    def aktion(self, name, arg=None, danach=None):
        b = {"name": name}
        if arg is not None:
            b["arg"] = arg
        self.senden("POST", "/api/action", json.dumps(b, ensure_ascii=False), danach)

    def warte(self, s):
        self.senden("warte", s)

    def abholen(self):
        """Liste (art, ziel, antwort, danach) der fertigen Aufträge; antwort None = SimLoad nicht erreicht."""
        aus = []
        while True:
            try:
                aus.append(self.fertig.get_nowait())
            except queue.Empty:
                return aus
            self.offen -= 1

    def ende(self):
        self.laeuft = False


# ------------------------------------------------------------------------------------------- Steuerung

class Steuerung:
    def __init__(self):
        self.d = {n: kern.Wert("P_SLM/" + n) for n in (
            "bereit", "simbrief/laeuft", "keile/liegen", "treppen/ist_1", "treppen/ist_2", "treppen/ist_zufall",
            "tempo/anzeige", "tempo/x", "tempo/n", "tempo/f", "tempo/ereignis", "paxvar/anzeige", "gpu/angeschlossen",
            "neustart", "turnaround/anzeige")}
        self.start_hinweis = kern.Text("P_SLM/start_hinweis", "")
        self.start_pruefen, self.start_hinweis_bis, self.start_mithoeren = None, 0.0, False
        self.hinweis_zeigen = None                              # setzt das Plugin: öffnet das Einstellungsfenster
        for n in ("dauer/x", "dauer/n", "dauer/f", "dauer/gesamt"):
            self.d[n] = kern.Wert("P_SLM/" + n, int, -1)
            self.d[n + "_text"] = kern.Text("P_SLM/" + n + "_text", "–")
        self.mess_start, self.profil_cache = None, (None, None)
        self.m = kern.abschnitt("slm")
        self._alt_uebernehmen()
        self.zustand, self.stand, self.flug_vorher, self.erster = None, None, None, True
        self.fracht_vorher = None
        self.naechste_abfrage = 0.0
        self.sofort_bis, self.sofort_ab, self.sofort_gesendet = None, 0.0, 0
        self.simbrief_laeuft = False
        self.neustart = None                                    # laufender SimLoad-Neustart (dict) oder None
        self.generation = 0                                     # zählt Neustarts; ältere Zustandsantworten zählen nicht
        self.v = Verbindung(int(_zahl(einstellungen().get("web_port"), 8074)))
        random.seed()
        self._sitzung_beginnen()
        self.treppen_anzeigen()
        self.anzeige_tempo_paxvar()
        B = kern.befehl
        B("P_SLM/simbrief_gepaeck", "SimLoad: SimBrief-Plan laden, Gepäck als Fracht (ZFW wie SimBrief)", self.simbrief_gepaeck)
        B("P_SLM/sofort_beladen", "SimLoad: sofort beladen (Dev-Modus)", self.sofort)
        B("P_SLM/keile", "SimLoad: Keile legen/entfernen", self.keile)
        B("P_SLM/treppen_1", "SimLoad: Treppen-Variante 1 Treppe", lambda: self.treppen("1"))
        B("P_SLM/treppen_2", "SimLoad: Treppen-Variante 2 Treppen", lambda: self.treppen("2"))
        B("P_SLM/treppen_zufall", "SimLoad: Treppen-Variante Zufall (70 % 2 Treppen)", lambda: self.treppen("zufall"))
        B("P_SLM/tempo_weiter", "SimLoad: Tempo X, N, F gemeinsam 1/2/4/8 (SimLoad startet kurz neu)", self.tempo_weiter)
        B("P_SLM/tempo_x_weiter", "SimLoad: Tempo Passagiere X 1/2/4/8 (SimLoad startet kurz neu)",
          lambda: self.tempo_faktor("x"))
        B("P_SLM/tempo_n_weiter", "SimLoad: Tempo Fracht N 1/2/4/8 (SimLoad startet kurz neu)",
          lambda: self.tempo_faktor("n"))
        B("P_SLM/tempo_f_weiter", "SimLoad: Tempo Treibstoff F 1/2/4/8 (SimLoad startet kurz neu)",
          lambda: self.tempo_faktor("f"))
        B("P_SLM/ereignis_weiter", "SimLoad: Ereignisdauer 100/50/25/10 % (SimLoad startet kurz neu)",
          lambda: self.tempo_faktor("e"))
        B("P_SLM/paxvar_umschalten", "SimLoad: Passagier-Schwankung an/aus (SimLoad startet kurz neu)",
          self.paxvar_umschalten)
        B("P_SLM/turnaround_umschalten", "SimLoad: Catering und Reinigung gleichzeitig an/aus (SimLoad startet kurz neu)",
          self.turnaround_umschalten)
        self.wege = Wege(self)
        B("P_SLM/wege_umschalten", "SimLoad: Wege über die Servicestraßen an/aus", self.wege.umschalten)

    # ---------------------------------------------------------------- gemerkte Wahl

    def _alt_uebernehmen(self):
        """Einmalig die Wahl aus P_SLM_Steuerung.txt (Lua-Fassung) übernehmen."""
        if self.m.get("uebernommen") or not os.path.exists(ALT_MERKEN):
            return
        for zeile in (_lesen(ALT_MERKEN) or "").splitlines():
            m = re.match(r"^\s*([^=]*?)\s*=\s*(.*?)\s*$", zeile)
            if m and m.group(1) in ("treppen", "x", "n", "f", "e", "paxvar"):
                self.m.setdefault(m.group(1), m.group(2))
        self.m["uebernommen"] = True
        kern.merken()

    def tempo_von(self, w):
        p = PRESETS.get(w.get("timing_preset", ""))
        if p:
            return {"x": p[0], "n": p[0], "f": p[0], "e": p[1]}
        return {k: _zahl(w.get(s), 0.7 if k == "e" else 1) for k, s in TEMPO.items()}

    def tempo_wunsch(self, w):
        t = self.tempo_von(w)
        for k in TEMPO:
            t[k] = _zahl(self.m.get(k), t[k])
        return t

    def wunsch_eintragen(self):
        neu = {}
        if any(k in self.m for k in TEMPO):
            t = self.tempo_wunsch(einstellungen())
            neu["timing_preset"] = "custom"
            for k, s in TEMPO.items():
                neu[s] = _zahl_text(t[k])
        if self.m.get("paxvar") in ("true", "false"):
            neu["pax_variability_enabled"] = self.m["paxvar"]
        if self.m.get("turnaround") in ("true", "false"):
            neu["ta_simultaneous"] = self.m["turnaround"]
        if neu:
            slm_eintragen(neu)

    def _sitzung_beginnen(self):
        """Beim Plugin-Start (X-Plane-Start, vor dem ersten Flugzeug): Wahl eintragen und festhalten, mit welchen Werten
        SimLoad in dieser Sitzung arbeitet."""
        self.wunsch_eintragen()
        self._geladen_festhalten()

    def _geladen_festhalten(self):
        """Merkt, mit welchen Werten SimLoad gerade arbeitet: die der Datei zum Zeitpunkt seines (Neu-)Starts."""
        w = einstellungen()
        t = self.tempo_von(w)
        self.geladen = {k: t[k] for k in TEMPO}
        self.geladen["paxvar"] = w.get("pax_variability_enabled", "")
        self.geladen["turnaround"] = w.get("ta_simultaneous", "false")

    def anzeige_tempo_paxvar(self):
        w = einstellungen()
        t = self.tempo_wunsch(w)
        offen = {k: abs(t[k] - self.geladen[k]) > 1e-6 for k in TEMPO}
        for k in ("x", "n", "f"):
            self.d["tempo/" + k].wert = int(math.floor(t[k] + 0.5)) + (100 if offen[k] else 0)
        self.d["tempo/ereignis"].wert = int(math.floor(t["e"] * 100 + 0.5)) + (1000 if offen["e"] else 0)
        if t["x"] in FAKTOREN and t["n"] == t["x"] and t["f"] == t["x"]:
            self.d["tempo/anzeige"].wert = FAKTOREN.index(t["x"]) + (4 if (offen["x"] or offen["n"] or offen["f"]) else 0)
        else:
            self.d["tempo/anzeige"].wert = 8
        p = self.m.get("paxvar") or w.get("pax_variability_enabled") or "true"
        self.d["paxvar/anzeige"].wert = (1 if p == "true" else 0) + (2 if p != self.geladen["paxvar"] else 0)
        g = "true" if self.turnaround() else "false"
        self.d["turnaround/anzeige"].wert = (1 if g == "true" else 0) + (2 if g != self.geladen["turnaround"] else 0)

    def abfertigung_laeuft(self):
        """Läuft eine Abfertigung? Im Crew-Briefing und Catering meldet SimLoad 6.3.1 nur busy, ops_running erst später."""
        z = self.zustand or {}
        return bool(z.get("ops_running") or (z.get("busy") and not z.get("can_view_loadsheet")))

    def gesperrt(self):
        """Grund, warum Tempo und Passagier-Schwankung gerade nicht geändert werden, oder None."""
        if self.neustart and self.neustart["phase"] != "ruhe":
            return "SimLoad startet gerade neu – gleich noch einmal drücken"
        if self.abfertigung_laeuft():
            return "Abfertigung läuft – erst abbrechen (Reset), dann wählen"
        return None

    def tempo_setzen(self, werte):
        grund = self.gesperrt()
        if grund:
            return kern.meldung(f"Tempo nicht geändert: {grund}", K)
        for k, v in werte.items():
            self.m[k] = _zahl_text(v)
        kern.merken()
        self.wunsch_eintragen()
        self.anzeige_tempo_paxvar()
        teile = [f"{NAMEN[k]} {_zahl_text(werte[k])}" for k in ("x", "n", "f", "e") if k in werte]
        kern.meldung(f"Tempo {', '.join(teile)} eingetragen (SimLoad startet gleich kurz neu)", K)
        self.dauer_rechnen()
        self.neustart_vormerken()

    @staticmethod
    def naechster(liste, v):
        return liste[(liste.index(v) + 1) % len(liste)] if v in liste else liste[0]

    def tempo_faktor(self, k):
        if self.gesperrt():                                     # nicht weiterschalten, nur melden
            return self.tempo_setzen({})
        t = self.tempo_wunsch(einstellungen())
        self.tempo_setzen({k: self.naechster(EREIGNIS if k == "e" else FAKTOREN, t[k])})

    def tempo_weiter(self):
        if self.gesperrt():
            return self.tempo_setzen({})
        t = self.tempo_wunsch(einstellungen())
        gleich = t["n"] == t["x"] and t["f"] == t["x"]
        v = self.naechster(FAKTOREN, t["x"]) if gleich else FAKTOREN[0]
        self.tempo_setzen({"x": v, "n": v, "f": v})

    def tempo_wahl(self, werte):
        """Für das Einstellungsfenster: Faktoren direkt setzen (dict mit x/n/f/e)."""
        self.tempo_setzen(werte)

    def paxvar(self):
        return (self.m.get("paxvar") or einstellungen().get("pax_variability_enabled") or "true") == "true"

    def paxvar_umschalten(self):
        grund = self.gesperrt()
        if grund:
            return kern.meldung(f"Passagier-Schwankung nicht geändert: {grund}", K)
        self.m["paxvar"] = "false" if self.paxvar() else "true"
        kern.merken()
        self.wunsch_eintragen()
        self.anzeige_tempo_paxvar()
        kern.meldung(f"Passagier-Schwankung {'an' if self.m['paxvar'] == 'true' else 'aus'} eingetragen "
                     "(SimLoad startet gleich kurz neu)", K)
        self.neustart_vormerken()

    def turnaround(self):
        return (self.m.get("turnaround") or einstellungen().get("ta_simultaneous") or "false") == "true"

    def turnaround_umschalten(self):
        grund = self.gesperrt()
        if grund:
            return kern.meldung(f"Catering und Reinigung gleichzeitig nicht geändert: {grund}", K)
        self.m["turnaround"] = "false" if self.turnaround() else "true"
        kern.merken()
        self.wunsch_eintragen()
        self.anzeige_tempo_paxvar()
        kern.meldung(f"Catering und Reinigung gleichzeitig {'an' if self.m['turnaround'] == 'true' else 'aus'} "
                     "eingetragen (SimLoad startet gleich kurz neu)", K)
        self.neustart_vormerken()

    # ---------------------------------------------------------------- Boarding-Taste: Grund nennen, wenn nichts passiert

    def _start_gedrueckt(self):
        self.start_hinweis.text = ""
        if self.abfertigung_laeuft():                           # läuft schon: SimLoad ignoriert den Druck zu Recht
            return
        self.start_pruefen, self.stand = time.monotonic() + START_PRUEFEN_S, None

    def start_grund(self):
        """Grund (englisch, deutsch), warum SimLoad die Abfertigung nicht startet, oder None."""
        z = self.zustand
        if not z:
            return "SimLoad is not responding.", "SimLoad antwortet nicht."
        if self.abfertigung_laeuft():
            return None
        if z.get("packs_required"):
            return ("SimLoad’s ground vehicles are not installed yet. Open the SimLoad window, install them there "
                    "(banner at the top) and wait until the download has finished.",
                    "Die Bodenfahrzeuge von SimLoad sind noch nicht installiert. SimLoad-Fenster öffnen, dort "
                    "installieren (Banner oben) und warten, bis der Download fertig ist.")
        if not z.get("has_data"):
            return ("No flight loaded in SimLoad. Load the SimBrief plan first.",
                    "In SimLoad ist kein Flug geladen. Zuerst den SimBrief-Plan laden.")
        if z.get("can_view_loadsheet"):
            return ("This flight is already loaded.", "Dieser Flug ist schon beladen.")
        if not z.get("can_start"):
            return ("SimLoad does not allow the start at the moment. The SimLoad window shows why.",
                    "SimLoad lässt den Start gerade nicht zu. Den Grund zeigt das SimLoad-Fenster.")
        return None

    def _start_takt(self, jetzt):
        if self.start_hinweis.text and jetzt > self.start_hinweis_bis:
            self.start_hinweis.text = ""
        if self.start_pruefen is None or jetzt < self.start_pruefen:
            return
        self.start_pruefen = None
        grund = self.start_grund()
        if grund:
            self.start_hinweis.text, self.start_hinweis_bis = kern.t(*grund), jetzt + START_HINWEIS_S
            kern.meldung(f"Boarding nicht gestartet: {grund[1]}", K)
            if self.hinweis_zeigen:
                self.hinweis_zeigen()

    # ---------------------------------------------------------------- SimLoad neu starten (Tempo, Passagier-Schwankung)

    def neustart_vormerken(self):
        """Neustart NEUSTART_RUHE_S nach dem letzten Tastendruck; weitere Drücke schieben ihn hinaus."""
        if not self.zustand:                                    # SimLoad antwortet nicht: Wahl gilt ab nächstem Start
            return kern.meldung("SimLoad antwortet nicht – Wahl gilt ab dem nächsten Start", K)
        self.neustart = {"phase": "ruhe", "ab": time.monotonic() + NEUSTART_RUHE_S}

    def _neustart_takt(self, jetzt):
        """Schritte des Neustarts im Hauptfaden: ruhe → aus (SimLoad aus) → warten (SimLoad an, auf Zustand warten)."""
        n = self.neustart
        if jetzt < n["ab"] and n["phase"] != "warten":
            return
        pid = xp.findPluginBySignature(SLM_SIGNATUR)
        if n["phase"] == "ruhe":
            z = self.zustand or {}
            if self.abfertigung_laeuft() or pid < 0:
                self.neustart = None
                return kern.meldung("SimLoad nicht neu gestartet (Abfertigung läuft oder SimLoad fehlt) – Wahl gilt "
                                    "ab dem nächsten Start", K)
            st = z.get("settings") or {}
            n["vorher"] = {"mode": z.get("mode"), "location": z.get("location"), "own_stairs": z.get("own_stairs"),
                           "has_data": z.get("has_data"), "quelle": st.get("data_source"),
                           "hand": {k: st[k] for k in HAND_FELDER if k in st}}
            kern.meldung("SimLoad wird für die neue Wahl kurz neu gestartet", K)
            self.d["neustart"].wert = 1
            xp.disablePlugin(pid)
            n["phase"], n["ab"] = "aus", jetzt + NEUSTART_AUS_S
        elif n["phase"] == "aus":
            self.wunsch_eintragen()                             # falls SimLoad beim Ausschalten die Datei schrieb
            self.generation += 1
            self.zustand, self.stand, self.mess_start = None, None, None
            self.erster = True                                  # Treppen-/Fracht-Variante wie nach dem Flugzeugladen
            xp.enablePlugin(pid)
            n["phase"], n["ab"] = "warten", jetzt + NEUSTART_WARTEN_S
        elif self.zustand:                                      # SimLoad antwortet wieder
            self.neustart = None
            self.d["neustart"].wert = 0
            self._geladen_festhalten()
            self.anzeige_tempo_paxvar()
            self._wiederherstellen(n["vorher"])
        elif jetzt > n["ab"]:
            self.neustart = None
            self.d["neustart"].wert = 0
            kern.meldung("SimLoad antwortet nach dem Neustart nicht", K)

    def _wiederherstellen(self, vorher):
        """Standplatz, eigene Treppe und Flugdaten wie vor dem Neustart."""
        z = self.zustand
        ort = vorher.get("location")
        if ort in ORT_BEFEHL and z.get("location") != ort:
            kern.kommando(ORT_BEFEHL[ort])
        if vorher.get("own_stairs") is not None and bool(z.get("own_stairs")) != bool(vorher["own_stairs"]):
            kern.kommando("SimLoadManager/ToggleOwnStairs")
        daten = "keine Flugdaten"
        if vorher.get("has_data"):
            if vorher.get("quelle") == "simbrief":
                kern.kommando("SimLoadManager/ImportSimbrief")
                daten = "SimBrief neu geladen"
            else:
                for k, w in vorher["hand"].items():
                    self.v.aktion("set", {"key": k, "value": w})
                    self.v.warte(0.3)
                self.v.aktion("load_manual")
                daten = "Flugdaten von Hand neu geladen"
        if vorher.get("mode") and z.get("mode") != vorher["mode"]:
            kern.meldung(f"Achtung: SimLoad steht nach dem Neustart auf „{z.get('mode')}“ statt „{vorher['mode']}“", K)
        self.stand = None
        t = self.geladen
        kern.meldung(f"SimLoad neu gestartet: Tempo {_zahl_text(t['x'])}-{_zahl_text(t['n'])}-{_zahl_text(t['f'])}, "
                     f"Ereignisse {int(t['e'] * 100 + 0.5)} %, {daten}", K)

    # ---------------------------------------------------------------- Varianten

    def _variante(self, endung, soll, grund, art):
        """Wechselt zwischen Profil und Gegenstück mit endung; soll = True: Gegenstück mit Endung."""
        v = (self.zustand or {}).get("vehicles") or {}
        datei = v.get("file") or ""
        if not datei:
            return
        basis = datei[:-len(".slmprofile")] if datei.endswith(".slmprofile") else datei
        ist = basis.endswith(endung)
        if ist == soll:
            return
        ziel = (basis[:-len(endung)] if ist else basis + endung) + ".slmprofile"
        if ziel not in [p.get("file") for p in v.get("profiles") or []]:
            if soll and art == "Treppen":
                kern.meldung(f"Treppen-Variante „{ziel}“ gibt es für dieses Flugzeug nicht – Profil bleibt", K)
            return
        if v.get("locked"):
            kern.meldung(f"Profil gesperrt (Abfertigung läuft) – {art}-Variante nicht gewechselt", K)
            return
        self.v.aktion("select_vehicle_profile", ziel)
        self.stand = None
        kern.meldung(f"{art}-Variante ({grund}): {ziel}", K)

    def treppen_wahl(self):
        return self.m.get("treppen", "zufall")

    def treppen_anzeigen(self):
        m = self.treppen_wahl()
        self.d["treppen/ist_1"].wert = int(m == "1")
        self.d["treppen/ist_2"].wert = int(m == "2")
        self.d["treppen/ist_zufall"].wert = int(m == "zufall")

    def treppen_anwenden(self, grund):
        m = self.treppen_wahl()
        if m == "1":
            self._variante(ZWEI, False, grund, "Treppen")
        elif m == "2":
            self._variante(ZWEI, True, grund, "Treppen")
        elif grund == "neuer Flug":
            self._variante(ZWEI, random.random() < ZUFALL_ZWEI, "Zufall", "Treppen")

    def treppen(self, m):
        self.m["treppen"] = m
        kern.merken()
        self.treppen_anzeigen()
        if m == "zufall":
            kern.meldung("Treppen-Variante Zufall (beim nächsten Flug)", K)
        else:
            self.treppen_anwenden("Taste")

    def fracht_soll(self):
        for name in FRACHT_SCHALTER:
            w = kern.lies(name)
            if w is not None:
                return int(w) == 1
        return None

    def fracht_waehlen(self, grund):
        soll = self.fracht_soll()
        self.fracht_vorher = soll
        if soll is not None:
            self._variante(FRACHT, soll, grund, "Fracht" if soll else "Passagier")

    # ---------------------------------------------------------------- Zustand

    @staticmethod
    def flug_kennung(s):
        if not s or not s.get("has_data"):
            return None
        f = s.get("flight") or {}
        return "|".join(str(f.get(k)) for k in ("callsign", "orig", "dest", "pax_total", "cargo_total", "fuel_total"))

    @staticmethod
    def gpu_angeschlossen(s):
        for st in s.get("steps") or []:
            if isinstance(st, dict) and (st.get("name_tr") or {}).get("key") == "step.gpu":
                for b in st.get("blocks") or []:
                    for t in b.get("tr") or []:
                        if t.get("key") in GPU_DRAN:
                            return True
        return False

    def zustand_neu(self, rumpf):
        try:
            r = json.loads(rumpf)
        except (TypeError, ValueError):
            return
        if not isinstance(r, dict):
            return
        self.stand = r.get("v", self.stand)
        if not isinstance(r.get("state"), dict):                # unverändert; nur der Fracht-Schalter kann gewechselt haben
            if self.zustand and self.fracht_soll() != self.fracht_vorher:
                self.fracht_waehlen("Schalter")
            return
        self.zustand = r["state"]
        self.d["keile/liegen"].wert = int(bool(self.zustand.get("chocks_on")))
        self.d["gpu/angeschlossen"].wert = int(self.gpu_angeschlossen(self.zustand))
        k = self.flug_kennung(self.zustand)
        if self.erster:                                         # schon geladener Flug: nicht würfeln, feste Wahl anwenden
            self.erster = False
            self.fracht_waehlen("Start")
            self.treppen_anwenden("Start")
        elif k and k != self.flug_vorher:
            self.fracht_waehlen("neuer Flug")
            self.treppen_anwenden("neuer Flug")
        elif self.fracht_soll() != self.fracht_vorher:
            self.fracht_waehlen("Schalter")
        self.flug_vorher = k
        self.dauer_messen()
        self.dauer_rechnen()

    def flugzeug_gewechselt(self):
        """Nach dem Laden eines Flugzeugs: wie beim Start die feste Wahl anwenden."""
        self.erster, self.stand, self.mess_start = True, None, None
        self.wege.flugzeug_gewechselt()

    # ---------------------------------------------------------------- Dauer

    def _profil(self, datei):
        """Profil als dict (zwischengespeichert, neu gelesen, wenn sich Name oder Änderungszeit ändert)."""
        pfad = os.path.join(kern.SLM_ORDNER, "profiles", datei)
        try:
            stempel = (datei, os.path.getmtime(pfad))
        except OSError:
            return None
        if self.profil_cache[0] != stempel:
            try:
                with open(pfad, encoding="utf-8") as f:
                    self.profil_cache = (stempel, json.load(f))
            except (OSError, ValueError):
                self.profil_cache = (stempel, None)
        return self.profil_cache[1]

    def dauer_rechnen(self):
        z = self.zustand or {}
        f = z.get("flight") or {}
        t = self.tempo_wunsch(einstellungen())
        aus = {"x": -1, "n": -1, "f": -1}
        v = z.get("vehicles") or {}
        prof = self._profil(v.get("file") or "") if z.get("has_data") else None
        cfg = ((prof or {}).get("configs") or {}).get(v.get("config") or z.get("location") or "") or {}
        fz = cfg.get("vehicles") or []
        if prof is not None:
            tueren = self._tueren(prof, fz, z)
            pax = f.get("pax_total") or 0
            aus["x"] = round(pax / (12.0 * tueren * t["x"]) + max(0.5, 2.0 / t["x"])) if pax else 0
            baender = sum(1 for x in fz if x.get("type") in ("belt", "belt_manual"))
            if baender:
                fracht = f.get("cargo_total") or 0
                aus["n"] = round(fracht / (180.0 * baender * t["n"]) + 1.5) if fracht else 0
            sprit = max(0.0, (f.get("fuel_total") or 0) - ((z.get("topup") or {}).get("current") or 0))
            aus["f"] = round(0.75 + sprit / (1134.0 * t["f"])) if sprit > 0 else 0
        texte = {k: minuten_text(int(w)) for k, w in aus.items()}
        # Laufende Abfertigung: SimLoads eigene Schätzung (wie im SimLoad-Fenster) statt der Rechnung
        for st in z.get("steps") or []:
            k = SCHRITT.get(st.get("id")) if isinstance(st, dict) else None
            if not k:
                continue
            if st.get("status") == "done":
                aus[k], texte[k] = 0, "fertig"
                continue
            for b in st.get("blocks") or []:
                for tr in b.get("tr") or []:
                    if tr.get("key") == "eta.minutes" and isinstance((tr.get("vars") or {}).get("min"), (int, float)):
                        aus[k] = int(tr["vars"]["min"])
                        texte[k] = minuten_text(aus[k])
                    elif tr.get("key") == "eta.lt_minute":
                        aus[k], texte[k] = 0, minuten_text(0)
        eta = z.get("total_eta")
        if self.abfertigung_laeuft() and isinstance(eta, (int, float)) and eta > 0:
            aus["gesamt"] = int(math.ceil(eta / 60.0))
            texte["gesamt"] = f"~{aus['gesamt']} min"
        else:
            gemessen = self.m.get("dauer", {}).get(self._dauer_schluessel())
            aus["gesamt"] = gemessen if gemessen is not None else -1
            texte["gesamt"] = minuten_text(int(aus["gesamt"]))
        for k, w in aus.items():
            self.d["dauer/" + k].wert = int(w)
            self.d["dauer/" + k + "_text"].text = texte[k]

    @staticmethod
    def _tueren(prof, fz, z):
        """Türen, durch die eingestiegen wird: Treppen; an der Fluggastbrücke zusätzlich die vorderste linke Tür."""
        punkte = {x.get("point") for x in fz if x.get("type") in ("stairs", "own_stairs") and not x.get("hidden")}
        if z.get("location") == "jetway" and not z.get("own_stairs"):
            links = []
            for p in prof.get("points") or []:
                o = p.get("override") or p.get("at") or p
                if p.get("kind") == "door" and (o.get("x") or 0) < 0 and o.get("z") is not None:
                    links.append((o["z"], p.get("id")))
            punkte.add(min(links)[1] if links else "L1")
        return max(1, len(punkte))

    def _dauer_schluessel(self):
        t = self.tempo_wunsch(einstellungen())
        return f"{kern.flugzeug()[1]}|{_zahl_text(t['x'])}-{_zahl_text(t['n'])}-{_zahl_text(t['f'])}"

    def dauer_messen(self):
        """Start: Abfertigung läuft (ops_running); Ende: Ladeblatt verfügbar (can_view_loadsheet). Gemessen wird mit den
        Werten, mit denen SimLoad in dieser Sitzung arbeitet (self.geladen), damit der Wert zur Tempostufe passt."""
        z = self.zustand or {}
        if self.abfertigung_laeuft() and not z.get("can_view_loadsheet") and self.mess_start is None:
            self.mess_start = time.monotonic()
        elif self.mess_start is not None and z.get("can_view_loadsheet"):
            minuten = round((time.monotonic() - self.mess_start) / 60.0)
            self.mess_start = None
            g = self.geladen
            schluessel = f"{kern.flugzeug()[1]}|{_zahl_text(g['x'])}-{_zahl_text(g['n'])}-{_zahl_text(g['f'])}"
            self.m.setdefault("dauer", {})[schluessel] = minuten
            kern.merken()
            kern.meldung(f"Abfertigung in {minuten} min (Tempo {schluessel.split('|')[1]})", K)
        elif not self.abfertigung_laeuft():
            self.mess_start = None

    # ---------------------------------------------------------------- Tasten

    def keile(self):
        if not self.zustand:
            return kern.meldung("SimLoad antwortet nicht", K)
        if not self.zustand.get("manual_chocks"):
            return kern.meldung("Keile von Hand ist in SimLoad aus (Einstellungen) – Taste ohne Wirkung", K)
        self.v.aktion("toggle_chocks")
        self.stand = None

    def _sofort_senden(self):
        self.v.aktion("dev_force_load")
        self.sofort_gesendet += 1
        self.sofort_ab = time.monotonic() + 2
        self.stand = None
        self.sofort_bis = time.monotonic() + 30 if self.sofort_gesendet < SOFORT_MAX else None
        kern.meldung(f"sofort beladen ({self.sofort_gesendet})", K)

    def sofort(self):
        z = self.zustand
        if not z:
            return kern.meldung("SimLoad antwortet nicht", K)
        if not z.get("dev_mode"):
            return kern.meldung("Sofort beladen braucht SimLoads Dev-Modus", K)
        self.sofort_gesendet = 0
        if z.get("can_force_load"):
            self._sofort_senden()
        elif z.get("can_start"):
            self.v.aktion("start_loading")
            self.sofort_bis, self.sofort_ab = time.monotonic() + 30, time.monotonic() + 2
            kern.meldung("Abfertigung gestartet, sofort beladen folgt", K)
        else:
            kern.meldung("gerade nichts zu laden", K)
        self.stand = None

    def simbrief_gepaeck(self):
        if self.simbrief_laeuft:
            return
        if self.abfertigung_laeuft():
            return kern.meldung("Abfertigung läuft – SimBrief + Gepäck nicht geladen", K)
        sid = einstellungen().get("simbrief_id")
        if not sid:
            return kern.meldung("keine SimBrief-ID in SimLoad eingetragen", K)
        self.simbrief_laeuft = True
        self.d["simbrief/laeuft"].wert = 1
        self.v.senden("GET", "https://www.simbrief.com/api/xml.fetcher.php?userid=" + urllib.request.quote(sid),
                      danach=self._simbrief_auswerten)

    def _simbrief_auswerten(self, t):
        self.simbrief_laeuft = False
        if t is None:
            self.d["simbrief/laeuft"].wert = 0
            return kern.meldung("SimBrief antwortet nicht – nichts geladen", K)

        def xml(abschnitt, feld):
            teil = re.search(f"<{abschnitt}>(.*?)</{abschnitt}>", t, re.S) if abschnitt else None
            teil = teil.group(1) if teil else (t if not abschnitt else "")
            m = re.search(f"<{feld}>(.*?)</{feld}>", teil, re.S)
            return m.group(1) if m else None

        einheit = xml("params", "units")
        pax = _zahl(xml("weights", "pax_count_actual"))
        zuladung = _zahl(xml("weights", "payload"))
        sprit = _zahl(xml("fuel", "plan_ramp"))
        if einheit != "kgs" or pax is None or zuladung is None or sprit is None:
            self.d["simbrief/laeuft"].wert = 0
            return kern.meldung(f"SimBrief-Plan unbrauchbar (Einheit {einheit}, nur kg) – nichts geladen", K)

        def uhr(feld):
            s = _zahl(xml("times", feld))
            return time.strftime("%H:%M", time.gmtime(s)) if s is not None else ""

        pax = int(pax)
        fracht = max(0, zuladung - pax * PAX_KG)
        werte = [("manual_pax", pax), ("manual_cargo", fracht), ("manual_fuel", sprit),
                 ("manual_fltnum", (xml("general", "icao_airline") or "") + (xml("general", "flight_number") or "")),
                 ("manual_orig", xml("origin", "icao_code") or ""), ("manual_dest", xml("destination", "icao_code") or ""),
                 ("manual_std", uhr("sched_out")), ("manual_sta", uhr("sched_in"))]
        self.v.aktion("reset")
        self.v.warte(4)
        for k, w in werte:
            self.v.aktion("set", {"key": k, "value": w})
            self.v.warte(0.3)

        def fertig(_a):
            self.d["simbrief/laeuft"].wert = 0
            self.stand = None
            kern.meldung(f"SimBrief + Gepäck geladen: {pax} Pax, Fracht {fracht:.0f} kg (Zuladung {zuladung:.0f} − "
                         f"{pax} × {PAX_KG}), Sprit {sprit:.0f} kg", K)
        self.v.aktion("load_manual", danach=fertig)

    # ---------------------------------------------------------------- Takt (Flugschleife, Hauptfaden)

    def takt(self):
        for art, ziel, antwort, danach in self.v.abholen():
            if art != "warte" and not ziel.startswith("http"):
                self.d["bereit"].wert = int(antwort is not None)
            if danach:
                danach(antwort)
        jetzt = time.monotonic()
        if not self.start_mithoeren:                            # SimLoads Befehl gibt es erst, wenn SimLoad geladen ist
            self.start_mithoeren = kern.mithoeren("SimLoadManager/StartLoading", self._start_gedrueckt)
        self._start_takt(jetzt)
        if self.neustart:                                       # läuft auch, während Anfragen offen sind
            self._neustart_takt(jetzt)
        if self.v.offen:                                        # eine Sache zur Zeit, wie bisher
            return
        self.wege.takt(jetzt)
        if self.sofort_bis and self.zustand:
            if self.zustand.get("can_force_load") and jetzt >= self.sofort_ab:
                return self._sofort_senden()
            if jetzt > self.sofort_bis:
                self.sofort_bis = None
                if self.sofort_gesendet == 0:
                    kern.meldung("sofort beladen nicht möglich (SimLoad bietet es nicht an)", K)
        if jetzt >= self.naechste_abfrage:
            self.naechste_abfrage = jetzt + (1 if self.sofort_bis else ABFRAGE_S)
            pfad = "/api/state" + (f"?v={self.stand}" if self.stand is not None else "")
            g = self.generation                                 # Antwort von vor einem Neustart verwerfen
            self.v.senden("GET", pfad, danach=lambda r: r is not None and g == self.generation and self.zustand_neu(r))

    def ende(self):
        self.wunsch_eintragen()
        self.wege.ende()
        self.v.ende()

    # ---------------------------------------------------------------- für das Fenster

    def profil_neu_einlesen(self):
        """Aktives Profil frisch von der Platte lesen lassen: auf ein anderes angebotenes Profil und zurück wählen
        (im Sim geprüft 2026-12-23). Gibt False zurück, wenn es kein zweites Profil gibt oder das Profil gesperrt ist."""
        v = (self.zustand or {}).get("vehicles") or {}
        datei = v.get("file")
        andere = [p.get("file") for p in v.get("profiles") or [] if p.get("file") != datei]
        if not datei or not andere or v.get("locked"):
            return False
        self.v.aktion("select_vehicle_profile", andere[0])
        self.v.warte(2)
        self.v.aktion("select_vehicle_profile", datei)
        self.stand = None
        return True


# ------------------------------------------------------------------------------------------- Wege-Brücke

class Wege:
    """Wege über die Servicestraßen in SimLoads Arbeitskopie des Profils bringen (siehe Kopf dieser Datei)."""

    def __init__(self, st):
        self.st = st
        self.m = st.m
        self.d_an = kern.Wert("P_SLM/wege/an")
        self.d_stand = kern.Wert("P_SLM/wege/stand")
        self.szenerie = None                                    # wird im Hintergrund geladen
        self.ergebnisse = queue.Queue()                         # fertige Rechnungen aus dem Faden
        self.laeuft = False                                     # eine Rechnung zur Zeit
        self.vorgang, self.schluss = None, False                # Rechnung neben X-Plane; X-Plane wird beendet
        self.still_seit = None
        self.zuletzt = None                                     # (Profildatei, lat, lon, Kurs) der letzten Rechnung
        self.nachbarn, self.gerechnet, self.geschaut = set(), 0.0, 0.0      # geparkte Flugzeuge dabei; Zeitpunkte
        self.modelle = H.Modelle(WEGE_MODELLE)
        self.anzeigen()
        self._sicherungen_zurueck()
        self._zwillinge()
        threading.Thread(target=self._index_laden, name="P_SLM_Wege", daemon=True).start()

    def _zwillinge(self):
        """SimLoad liest ein Profil nur beim Wechsel neu von der Platte. Hat ein Flugzeug nur ein Profil, bekommt es deshalb
        eine gleiche Kopie („… — Zweitprofil“). Läuft beim Start vor SimLoad; veraltete Kopien werden erneuert, Kopien ohne
        Original und Kopien neben mehreren echten Profilen entfernt."""
        try:
            ordner, gruppen, kopien = os.path.dirname(self._profilpfad("x")), {}, set()
            for n in sorted(os.listdir(ordner)):
                if not n.endswith(".slmprofile") or n.startswith("."):
                    continue
                if n.endswith(ZWILLING + ".slmprofile"):
                    kopien.add(n)
                    continue
                try:
                    with open(os.path.join(ordner, n), "rb") as f:
                        roh = f.read()
                    a = json.loads(roh.decode("utf-8")).get("aircraft") or {}
                except (OSError, ValueError, AttributeError):
                    continue
                gruppen.setdefault((a.get("acf_file"), a.get("icao"), a.get("author")), []).append((n, roh))
            soll = {g[0][0][:-len(".slmprofile")] + ZWILLING + ".slmprofile": g[0][1] for g in gruppen.values() if len(g) == 1}
            for n in kopien - set(soll):
                os.remove(os.path.join(ordner, n))
            neu = 0
            for n, roh in soll.items():
                pfad = os.path.join(ordner, n)
                if n in kopien:
                    with open(pfad, "rb") as f:
                        if f.read() == roh:
                            continue
                with open(pfad + ".neu", "wb") as f:
                    f.write(roh)
                os.replace(pfad + ".neu", pfad)
                neu += 1
            if neu:
                kern.meldung(f"Wege: {neu} Zweitprofile angelegt oder erneuert", K)
        except OSError as e:                                    # ohne Kopie bleibt es beim festen Weg
            kern.meldung(f"Wege: Zweitprofile nicht angelegt ({e})", K)

    # ---------------------------------------------------------------- an/aus

    def an(self):
        return self.m.get("wege", True) is not False

    def anzeigen(self):
        self.d_an.wert = int(self.an())
        self.d_stand.wert = 1 if self.an() else 0

    def umschalten(self):
        self.m["wege"] = not self.an()
        kern.merken()
        self.anzeigen()
        self.zuletzt = None
        if self.an():
            kern.meldung("Wege über die Servicestraßen an (gilt ab dem nächsten Stillstand)", K)
        else:
            kern.meldung("Wege über die Servicestraßen aus (Profil wird beim nächsten Neueinlesen wieder wie "
                         "installiert; sofort: Flugzeug neu laden oder Profil im SimLoad-Fenster neu wählen)", K)

    def flugzeug_gewechselt(self):
        self.zuletzt, self.still_seit = None, None
        W.AKTIV.clear()
        self.anzeigen()

    # ---------------------------------------------------------------- Sicherung der Profildatei

    @staticmethod
    def _profilpfad(datei):
        return os.path.join(kern.SLM_ORDNER, "profiles", datei)

    @staticmethod
    def _lesbar(pfad):
        """Wahr, wenn die Datei ein vollständiges Profil enthält."""
        try:
            with open(pfad, encoding="utf-8") as f:
                d = json.load(f)
            return isinstance(d, dict) and bool(d.get("points")) and bool(d.get("configs"))
        except (OSError, ValueError):
            return False

    def _sicherungen_zurueck(self):
        """Liegt noch eine Sicherung (X-Plane brach zwischen Schreiben und Zurückspielen ab), zurückspielen."""
        if not os.path.isdir(WEGE_SICHERUNG):
            return
        for datei in os.listdir(WEGE_SICHERUNG):
            if datei.endswith(".slmprofile"):
                quelle = os.path.join(WEGE_SICHERUNG, datei)
                try:
                    if not self._lesbar(quelle):            # beim Absturz unvollständig: das Profil bleibt, wie es ist
                        os.remove(quelle)
                        kern.meldung(f"Wege: Sicherung „{datei}“ ist unvollständig und wird nicht zurückgespielt", K)
                        continue
                    os.replace(quelle, self._profilpfad(datei))
                    kern.meldung(f"Wege: Profil „{datei}“ aus der Sicherung zurückgespielt", K)
                except OSError as e:
                    kern.meldung(f"Wege: Sicherung „{datei}“ nicht zurückgespielt ({e})", K)

    def _zurueck(self, datei):
        quelle = os.path.join(WEGE_SICHERUNG, datei)
        try:
            os.replace(quelle, self._profilpfad(datei))
        except OSError as e:
            kern.meldung(f"Wege: Originalprofil „{datei}“ nicht zurückgespielt ({e})", K)

    # ---------------------------------------------------------------- Hintergrund

    def _index_laden(self):
        try:
            self.szenerie = W.Szenerie(kern.SYSTEM, WEGE_INDEX).laden()
            self.ergebnisse.put(("meldung", f"Wege: Index von {len(self.szenerie.dateien)} apt.dat-Dateien bereit"))
        except Exception as e:                                  # Faden darf X-Plane nie stören
            self.ergebnisse.put(("meldung", f"Wege: apt.dat-Index nicht gelesen ({e})"))

    @staticmethod
    def _pythons():
        """Eigenständig startbare Pythons ab 3.9. Das von XPPython3 mitgelieferte steht hinten: unsigniert startet es macOS
        auf Apple-Prozessoren nicht. /usr/bin/python3 bleibt weg, es öffnet ohne Entwicklerwerkzeuge ein Installationsfenster."""
        eigen = os.path.join(glob.escape(kern.SYSTEM), "Resources", "plugins", "XPPython3")
        if sys.platform == "darwin":
            muster = ["/Library/Frameworks/Python.framework/Versions/3.*/bin/python3", "/opt/homebrew/bin/python3", "/usr/local/bin/python3",
                      "/Library/Developer/CommandLineTools/usr/bin/python3", os.path.join(eigen, "mac_x64/python3.*/bin/python3.*")]
        elif os.name == "nt":
            muster = [os.path.join(eigen, "win_x64", "python3*", "pythonw.exe"),
                      os.path.join(glob.escape(os.environ.get("LOCALAPPDATA", "")), "Programs", "Python", "Python3*", "pythonw.exe")]
        else:
            muster = ["/usr/bin/python3", os.path.join(eigen, "lin_x64/python3.*/bin/python3.*")]
        return [p for m in muster for p in sorted(glob.glob(m), reverse=True) if os.path.isfile(p) and not p.endswith("._pth")]

    def _daneben(self, a):
        """Rechnung als eigener Vorgang neben X-Plane → Ergebnis oder None (kein Python startet, zu lange)."""
        ein, aus = WEGE_AUFTRAG + ".json", WEGE_AUFTRAG + "_ergebnis.json"
        skript = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wege_rechner.py")
        extra = {"creationflags": 0x08004000} if os.name == "nt" else {}         # kein Fenster, niedrige Priorität
        vorn = ["/usr/bin/nice", "-n", "10"] if os.path.exists("/usr/bin/nice") else []
        for py in self._pythons():
            vorgang = None
            try:
                if os.path.exists(aus):
                    os.remove(aus)
                with open(ein, "w", encoding="utf-8") as f:
                    json.dump(a, f)
                self.vorgang = vorgang = subprocess.Popen(vorn + [py, "-B", "-s", "-E", skript, ein, aus], stdin=subprocess.DEVNULL,
                                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **extra)
                vorgang.wait(WEGE_DANEBEN_S)
                if self.schluss:
                    return None
                with open(aus, encoding="utf-8") as f:
                    return json.load(f)
            except subprocess.TimeoutExpired:
                vorgang.kill()
                return None
            except (OSError, ValueError):
                continue                                        # startet nicht: das nächste
            finally:
                self.vorgang = None
        return None

    def _rechnen(self, auftrag):
        """Im Faden: Wege rechnen lassen und die Profildatei (nach Sicherung) mit dem Ergebnis überschreiben."""
        datei = auftrag["datei"]
        try:
            pfad = self._profilpfad(datei)
            a = {"xp": kern.SYSTEM, "index": WEGE_INDEX, "modelle": WEGE_MODELLE, "gemerkt": WEGE_GEMERKT, "profil": pfad,
                 "verkehr": [list(v) for v in auftrag["verkehr"]], **{k: auftrag[k] for k in ("acf", "lat", "lon", "psi", "nase")}}
            e = self._daneben(a)
            if self.schluss:
                return
            if e is None:
                e = R.rechnen(a, self.szenerie, self.modelle)
            for h in e["hinweise"]:
                self.ergebnisse.put(("meldung", "Wege: " + h))
            if not e["ok"]:
                return self.ergebnisse.put(("fertig", auftrag, None, e["text"]))
            os.makedirs(WEGE_SICHERUNG, exist_ok=True)
            sicher = os.path.join(WEGE_SICHERUNG, datei)
            shutil.copy2(pfad, sicher + ".neu")             # gilt erst, wenn sie vollständig auf der Platte liegt
            os.replace(sicher + ".neu", sicher)
            tmp = pfad + ".p_wege"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(e["profil"], f, ensure_ascii=False, indent=1)
            os.replace(tmp, pfad)
            auftrag["profil"] = e["profil"]
            self.ergebnisse.put(("fertig", auftrag, True, e["text"]))
        except Exception as e:
            self.ergebnisse.put(("fertig", auftrag, None, f"Fehler beim Rechnen ({e})"))

    # ---------------------------------------------------------------- Takt (Hauptfaden)

    def _nase(self, acf_datei):
        """SimLoads Angabe „nose N m ahead of the position“ aus den letzten 4 MB von Log.txt."""
        try:
            with open(os.path.join(kern.SYSTEM, "Log.txt"), "rb") as f:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - 4 * 1024 * 1024))
                return W.nase_aus_log(f.read().decode("utf-8", errors="replace"), acf_datei)
        except OSError:
            return None

    def _verkehr(self, lat, lon):
        """[(lat, lon, Kurs, Spannweite)] stehender Flugzeuge am Boden in der Nähe (VATSIM, KI): X-Planes TCAS-Ziele.
        Platz 0 ist das eigene Flugzeug. Als „am Boden“ gilt auch, wer auf Höhe des eigenen Flugzeugs steht."""
        aus, b = [], "sim/cockpit2/tcas/targets/"
        n = int(kern.lies("sim/cockpit2/tcas/indicators/tcas_num_acf") or 0)
        hoehe = kern.lies(b + "position/ele", 0) or 0.0
        for i in range(1, min(n, 64)):
            la, lo = kern.lies(b + "position/lat", i), kern.lies(b + "position/lon", i)
            if la is None or lo is None or la != la or lo != lo:
                continue
            if math.hypot((la - lat) * 111320, (lo - lon) * 111320 * math.cos(math.radians(lat))) > H.UMKREIS_M + 40:
                continue
            boden = kern.lies(b + "position/weight_on_wheels", i) or abs((kern.lies(b + "position/ele", i) or 0.0) - hoehe) < 12
            if boden and (kern.lies(b + "position/V_msc", i) or 0.0) < 0.5:
                aus.append((la, lo, kern.lies(b + "position/psi", i) or 0.0, kern.lies(b + "wake/wing_span_m", i) or 36.0))
        return aus

    @staticmethod
    def _merkmal(verkehr):
        """Lage der Nachbarn auf etwa 10 m genau, um neu geparkte oder abgerollte zu erkennen."""
        return {(round(la, 4), round(lo, 4)) for la, lo, *_ in verkehr}

    def _still(self, jetzt):
        """True, wenn das Flugzeug seit WEGE_STILL_S am Boden steht und kein Triebwerk läuft."""
        boden = kern.lies("sim/flightmodel/failures/onground_any")
        gs = kern.lies("sim/flightmodel/position/groundspeed")
        n = int(kern.lies("sim/aircraft/engine/acf_num_engines") or 0)
        laufen = any((kern.lies("sim/flightmodel/engine/ENGN_running", i) or 0) for i in range(min(n, 8)))
        if not boden or gs is None or gs > 0.5 or laufen:
            self.still_seit = None
            return False
        if self.still_seit is None:
            self.still_seit = jetzt
        return jetzt - self.still_seit >= WEGE_STILL_S

    def _weggefahren(self):
        """True, wenn das Flugzeug mehr als WEGE_NEU_M von der Lage der letzten Rechnung entfernt steht."""
        if not self.zuletzt:
            return False
        lat = kern.lies("sim/flightmodel/position/latitude")
        lon = kern.lies("sim/flightmodel/position/longitude")
        if lat is None or lon is None:
            return False
        _d, la, lo, _ps = self.zuletzt
        return math.hypot(math.radians(lat - la) * W.ERDE_M,
                          math.radians(lon - lo) * W.ERDE_M * math.cos(math.radians(lat))) >= WEGE_NEU_M

    def takt(self, jetzt):
        while True:
            try:
                e = self.ergebnisse.get_nowait()
            except queue.Empty:
                break
            if e[0] == "meldung":
                kern.meldung(e[1], K)
            else:
                self._fertig(*e[1:])
        if not self.an() or self.laeuft or self.szenerie is None or self.st.neustart:
            return
        z = self.st.zustand or {}
        v = z.get("vehicles") or {}
        datei = v.get("file")
        if self.d_stand.wert in (3, 4) and not self.st.abfertigung_laeuft() and (
                self._weggefahren() or (self.zuletzt and datei and datei != self.zuletzt[0])):
            self.d_stand.wert = 1                               # Wege gelten nur für den alten Platz und dieses Profil
        if not datei or self.st.abfertigung_laeuft() or v.get("locked") or not self._still(jetzt):
            return
        lat = kern.lies("sim/flightmodel/position/latitude")
        lon = kern.lies("sim/flightmodel/position/longitude")
        psi = kern.lies("sim/flightmodel/position/true_psi")
        if lat is None or lon is None or psi is None:
            return
        if self.zuletzt:
            d, la, lo, ps = self.zuletzt
            weg = math.hypot(math.radians(lat - la) * W.ERDE_M,
                             math.radians(lon - lo) * W.ERDE_M * math.cos(math.radians(lat)))
            if d == datei and weg < WEGE_NEU_M and abs((psi - ps + 180) % 360 - 180) < 3:
                if self.d_stand.wert != 3 or jetzt - max(self.gerechnet + WEGE_VERKEHR_S, self.geschaut + 10) < 0:
                    return
                self.geschaut = jetzt
                if self._merkmal(self._verkehr(lat, lon)) == self.nachbarn:
                    return
                kern.meldung("Wege: Nachbarflugzeuge haben sich geändert, Wege werden neu gerechnet", K)
        self.zuletzt = (datei, lat, lon, psi)
        _icao, acf_datei, acf_pfad = kern.flugzeug()
        nase = self._nase(acf_datei)
        if nase is None:                                    # nicht im Log: aus der .acf und dem Profil
            try:
                with open(self._profilpfad(datei), encoding="utf-8") as f:
                    ft = ((json.load(f).get("aircraft") or {}).get("nose_offset_ft") or {}).get("z", 0.0)
                nase = W.nase_aus_acf(acf_pfad, ft)
            except (OSError, ValueError, AttributeError):
                nase = None
        if nase is None:
            self.d_stand.wert = 4
            return kern.meldung(f"Wege: Nasenlage von {acf_datei} unbekannt – Profil bleibt", K)
        if not [p for p in v.get("profiles") or [] if p.get("file") != datei]:
            self.d_stand.wert = 4
            return kern.meldung("Wege: kein zweites Profil zum Neueinlesen – Profil bleibt wie installiert", K)
        self.laeuft = True
        self.d_stand.wert = 2
        verkehr = self._verkehr(lat, lon)
        self.nachbarn, self.gerechnet = self._merkmal(verkehr), jetzt
        auftrag = {"verkehr": verkehr, "datei": datei, "lat": lat, "lon": lon, "psi": psi, "nase": nase, "acf": acf_pfad}
        threading.Thread(target=self._rechnen, args=(auftrag,), name="P_SLM_Wege", daemon=True).start()

    def _fertig(self, auftrag, ok, text):
        """Hauptfaden: Ergebnis in SimLoad einlesen lassen und das Original zurückspielen."""
        datei = auftrag["datei"]
        if not ok:
            self.laeuft = False
            self.d_stand.wert = 4
            return kern.meldung(f"Wege: {text} – Profil bleibt wie installiert", K)
        v = (self.st.zustand or {}).get("vehicles") or {}
        if v.get("file") != datei or not self.st.profil_neu_einlesen():
            self._zurueck(datei)
            self.laeuft = False
            self.zuletzt = None                                 # später noch einmal versuchen
            self.d_stand.wert = 4
            return kern.meldung("Wege: Profil gerade nicht neu einlesbar (gewechselt oder gesperrt) – später erneut", K)

        def zurueck(_a):
            self._zurueck(datei)
            self.laeuft = False
            self.d_stand.wert = 3
            W.AKTIV.clear()
            W.AKTIV.update({k: auftrag[k] for k in ("datei", "profil", "lat", "lon", "psi", "nase")})
            kern.meldung(f"Wege aktiv: {text}", K)
        self.st.v.senden("warte", 3, danach=zurueck)            # SimLoad hat die Datei dann gelesen

    def ende(self):
        """Beim Beenden: laufende Rechnung abbrechen, eine noch liegende Sicherung zurückspielen."""
        self.schluss, v = True, self.vorgang
        if v and v.poll() is None:
            v.kill()
        self._sicherungen_zurueck()
