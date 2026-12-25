"""Hinweis für BetterPushback: welcher Schritt gerade nötig ist, als Dataref P_BP/hinweis für die Taste „STD BP Hinweis“.

BetterPushback zeigt seine Aufforderungen nur im Cockpit und gibt keinen Meldungstext heraus. Der Schritt wird deshalb
aus diesen Werten abgeleitet (Ablauf gemessen am 24.12.2026, LEMD Gate 40, Mitschnitt
werkzeuge/messen/betterpushback_ablauf_2026-12-24_LEMD.txt):
  bp/started, bp/connected, bp/planner_open, bp/plan_complete, bp/anim/clear_signal (≠ 0: Pin und Klarzeichen)
  bp/anim/lift (0 = Bugrad abgesetzt), bp/anim/lift_in_transit (Aufnahme bewegt sich)
  sim/cockpit2/controls/parking_brake_ratio, sim/flightmodel/position/groundspeed
„Bremse lösen“ und „Bremse setzen“ sehen in diesen Werten gleich aus (angekoppelt, Flugzeug steht); unterschieden wird
daran, ob sich das Flugzeug seit dem Start des Pushbacks schon bewegt hat.

P_BP/hinweis (Int):
  0  kein Pushback                      4  schiebt
  1  Schlepper kommt / koppelt an       5  Parkbremse setzen        (Aufforderung)
  2  Plan bestätigen   (Aufforderung)   6  koppelt ab
  3  Parkbremse lösen  (Aufforderung)   7  Klarzeichen bestätigen   (Aufforderung; Taste sendet acknowledge_clear)
  8  Start drücken     (Aufforderung; mit „Connect“ angekoppelt, noch kein Plan: „Start“ öffnet den Planer)
  9  Trennen drücken   (Aufforderung; Bremse gesetzt, Bugrad abgesetzt, BetterPushback wartet auf „Disconnect“)
Bei 7, 8 und 9 endet die Aufforderung mit dem Tastendruck (Befehle in QUITTUNG werden mitgehört): BetterPushback ändert
seine Werte erst später, das Klarzeichen etwa 13 s nach der Bestätigung. Besteht der Schritt nach GEDULD noch, kommt die
Aufforderung wieder.
Hat „Start“ den Schlepper gerufen, öffnet sich der Planer kurz nach dem Ankoppeln von selbst; 8 wartet deshalb PLANER_VON_SELBST.
Bleibt BetterPushback nach dem Bestätigen auf „gestartet“, zeigt der Hinweis 0, bis ein neuer Pushback beginnt.
"""
import time

from p_steuerung import kern

BEWEGT = 0.3         # m/s: ab hier gilt das Flugzeug als geschoben
STEHT = 0.05         # m/s: darunter steht es
BREMSE = 0.5         # Parkbremse gilt ab diesem Anteil als gesetzt

PLANER_VON_SELBST = 3  # s nach dem Ankoppeln
ABGESETZT = 0.01     # bp/anim/lift: darunter steht das Bugrad am Boden


GEDULD = 25          # s nach dem Tastendruck
QUITTUNG = {         # Befehl: (Schritt, Anzeige nach dem Drücken)
    "BetterPushback/acknowledge_clear": (7, 0),
    "BetterPushback/start": (8, 1),
    "BetterPushback/disconnect": (9, 6),
}


class Hinweis:
    def __init__(self):
        self.wert = kern.Wert("P_BP/hinweis", int, 0)
        self.bewegt = False          # seit dem Start des Pushbacks geschoben
        self.klar_gesehen = False    # Klarzeichen kam schon
        self.fertig = False          # Klarzeichen bestätigt, BetterPushback steht aber noch auf „gestartet“
        self.ohne_plan_seit = None   # Zeitpunkt: angekoppelt, steht, kein Plan, Planer zu
        self.quittiert = None        # (Schritt, Anzeige, Zeitpunkt) des letzten passenden Tastendrucks
        self.offen = set(QUITTUNG)   # Befehle, die noch nicht mitgehört werden

    def gedrueckt(self, befehl):
        schritt, danach = QUITTUNG[befehl]
        if self.wert.wert == schritt:
            self.quittiert = (schritt, danach, time.monotonic())
            self.wert.wert = danach

    def anzeigen(self, h):
        if self.quittiert:
            schritt, danach, seit = self.quittiert
            if h == schritt and time.monotonic() - seit < GEDULD:
                h = danach
            else:
                self.quittiert = None
        self.wert.wert = h

    def flugzeug_gewechselt(self):
        self.bewegt = self.klar_gesehen = self.fertig = False
        self.ohne_plan_seit = self.quittiert = None
        self.wert.wert = 0

    def takt(self):
        lies = kern.lies
        gestartet = (lies("bp/started") or 0) > 0.5
        angekoppelt = (lies("bp/connected") or 0) > 0.5
        planer = (lies("bp/planner_open") or 0) > 0.5
        plan = (lies("bp/plan_complete") or 0) > 0.5
        klar = abs(lies("bp/anim/clear_signal") or 0) > 0.5
        bremse = (lies("sim/cockpit2/controls/parking_brake_ratio") or 0) >= BREMSE
        abgesetzt = (lies("bp/anim/lift") or 0) < ABGESETZT and (lies("bp/anim/lift_in_transit") or 0) < 0.5
        tempo = abs(lies("sim/flightmodel/position/groundspeed") or 0)

        if not gestartet and not klar:          # kein Pushback: alles zurück
            self.bewegt = self.klar_gesehen = self.fertig = False
            self.ohne_plan_seit = self.quittiert = None
            self.wert.wert = 0
            return
        for name in list(self.offen):           # BetterPushback läuft, seine Befehle sind also angelegt
            if kern.mithoeren(name, lambda n=name: self.gedrueckt(n)):
                self.offen.discard(name)
        if klar:
            self.klar_gesehen = True
        elif self.klar_gesehen:                 # Klarzeichen ist weg = bestätigt
            self.fertig = True
        if tempo > BEWEGT and gestartet:
            self.bewegt = True

        if self.fertig:
            h = 0
        elif klar:
            h = 7
        elif planer:
            self.ohne_plan_seit = None
            h = 2
        elif not self.bewegt:
            wartet = angekoppelt and not plan and tempo < STEHT
            if not wartet:
                self.ohne_plan_seit = None
            elif self.ohne_plan_seit is None:
                self.ohne_plan_seit = time.monotonic()
            if angekoppelt and plan:
                h = 3 if (bremse and tempo < STEHT) else 4    # Bremse gelöst: Schlepper fährt gleich an
            elif wartet and time.monotonic() - self.ohne_plan_seit >= PLANER_VON_SELBST:
                h = 8
            else:
                h = 1
        elif tempo >= STEHT:
            h = 4
        elif not bremse and angekoppelt:
            h = 5
        elif angekoppelt and abgesetzt:
            h = 9
        else:
            h = 6
        self.anzeigen(h)
