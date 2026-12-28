"""Zeitliches Entzerren der SimLoad-Fahrzeuge: Wer sonst in ein anderes hineinfahren würde, wartet kurz.

SimLoad schickt die Fahrzeuge einer Phase innerhalb weniger Sekunden los (gemessen am 28.12.2026: 0 bis 7 s Unterschied,
Reihenfolge nicht verlässlich) und achtet unterwegs nicht auf die anderen. Dieser Baustein bildet die Fahrten nach (Fahrmodell des
SimLoad-Editors: 25 km/h vorwärts, 5 rückwärts, Langsamfahrt um den Halt) und legt sie zeitlich übereinander, für jeden
Schritt von Abflug und Turnaround und für die Startunterschiede VERSATZ. Berühren sich zwei Fahrzeuge, wartet eines der beiden
(„stop“, höchstens 60 s), je nachdem, was die Berührungen am stärksten verringert:
  * an einem vorhandenen Zwischenpunkt seines Weges,
  * bei der Anfahrt in einer Wartebucht SEITE_M neben seinem ersten Punkt (dort erscheint es dann auch),
  * bei der Abfahrt gleich nach dem Losrollen (VOR_M).
Standplätze, Reihenfolge und der Weg ans Flugzeug bleiben unverändert. Wird es dadurch nicht besser, bleibt alles, wie es war.
"""
import bisect
import copy
import math

try:                                    # im Simulator Teil des Pakets, im eigenen Vorgang allein
    from . import wege as W
except ImportError:
    import wege as W

VERSATZ = (-7.0, 0.0, 7.0)   # s Startunterschied zweier Fahrzeuge
SEITE_M, ZURUECK_M = 5.0, 8.0            # Wartebucht: so weit neben dem ersten Punkt, Anlauf dahinter
VOR_M = 3.0                  # Abfahrt: Halt so weit nach dem Losrollen
RUNDEN = 12                  # höchstens so viele Halte je Aufstellung
HALTE = (10, 18, 30, 45, 60) # s, mögliche Halte; mehr als 60 nimmt SimLoad nicht
SCHRITT_S = 0.5
ENGER_M = 0.2                # so viel schmaler als MASSE wird geprüft (die Maße sind großzügig)
VOR, RUECK = 25 / 3.6, 5 / 3.6           # m/s
GAS, BREMSE, QUER = 0.8, 1.0, 1.0        # m/s²
# Züge: Schlepper und drei Wagen laufen in der Spur nach; (Mitte hinter dem Bezugspunkt, halbe Länge) in m, zusammen die Länge aus MASSE
ZUG = {"bagcart": ((-.1, 1.6), (3.6, 1.5), (7.0, 1.5), (10.4, 1.5)), "uld": ((-.1, 1.6), (3.6, 1.5), (7.0, 1.5), (10.4, 1.5))}
LADUNG = ("belt", "belt_manual", "loader", "bagcart", "uld")
PARTNER = {frozenset(p) for p in (("belt", "bagcart"), ("belt_manual", "bagcart"), ("loader", "uld"), ("loader", "bagcart"))}
# Was gleichzeitig da ist, Schritt für Schritt (Phasen laut Log.txt; hinter dem Doppelpunkt SimLoads Untergruppe)
ABLAUF = (
    ({"gpu", "boarding:access", "catering"}, {"gpu", "boarding:access"}, {"gpu", "boarding:access", "refuelling"},
     {"gpu", "boarding:access"}, {"gpu", "boarding:access", "boarding:cargo", "boarding:pax"},
     {"gpu", "boarding:access", "boarding:cargo"}, {"gpu", "departure"}, set()),
    ({"gpu", "arrival"}, {"gpu", "deboarding:access", "deboarding:cargo", "deboarding:pax"}, {"gpu", "deboarding:access"},
     {"gpu", "deboarding:access", "catering", "cleaning"}))


def zeitplan(v, teil):
    """Fahrt als [(t, x, z, Kurs)], etwa jeden Meter ein Punkt; leer ohne Weg."""
    k = W._kurse(v, teil)
    if k is None:
        return []
    pts, rueck, _ = k
    p, halt, null = [], {}, {0}
    for i, (rv, (_, linie)) in enumerate(zip(rueck, W.fahrlinie(v, teil))):
        for x, z in linie:
            if not p or math.hypot(x - p[-1][0], z - p[-1][1]) > 1e-6:
                p.append((x, z, rv))
        if i + 1 < len(rueck):
            if rueck[i + 1] != rv:
                null.add(len(p) - 1)
            if pts[i + 1].get("stop"):
                halt[len(p) - 1] = pts[i + 1]["stop"]
                null.add(len(p) - 1)
    n = len(p)
    if n < 2:
        return []
    if teil == "arrival":
        null.add(n - 1)
    weit = [0.0]
    for a, b in zip(p, p[1:]):
        weit.append(weit[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    kurs = [(math.degrees(math.atan2(b[0] - a[0], a[1] - b[1])) + (180 if b[2] else 0)) % 360 for a, b in zip(p, p[1:])]
    kurs.append(kurs[-1])
    langsam = v.get("slow") or {}
    um, anteil = langsam.get("radius_m", 6), max(.05, langsam.get("speed_pct", 30) / 100)
    v_ = []
    for i in range(n):
        f = 1.0
        if um > 0:
            c = max(0.0, min(1.0, ((weit[-1] - weit[i] if teil == "arrival" else weit[i]) - um) / 4 + .5))
            f = anteil + (1 - anteil) * c * c * (3 - 2 * c)
        bogen = abs((kurs[min(i + 1, n - 1)] - kurs[i] + 180) % 360 - 180)
        enge = math.sqrt(QUER / max(math.radians(bogen), 1e-6)) if bogen < 90 else 99.0
        v_.append(0.0 if i in null else min((RUECK if p[i][2] else VOR) * f, enge))
    for i in range(1, n):
        v_[i] = min(v_[i], math.sqrt(v_[i - 1] ** 2 + 2 * GAS * (weit[i] - weit[i - 1])))
    for i in range(n - 2, -1, -1):
        v_[i] = min(v_[i], math.sqrt(v_[i + 1] ** 2 + 2 * BREMSE * (weit[i + 1] - weit[i])))
    t, aus = 0.0, []
    for i in range(n):
        if i:
            t += (weit[i] - weit[i - 1]) / max((v_[i] + v_[i - 1]) / 2, .15)
        aus.append((t, p[i][0], p[i][1], kurs[i]))
        if i in halt:
            t += halt[i]
            aus.append((t, p[i][0], p[i][1], kurs[i]))
    return aus


class Fahrt:
    """Ein Fahrzeug in einem Schritt: Anfahrt, Abfahrt oder stehend; Lage und Rechteck zu jeder Zeit."""

    def __init__(self, v, teil=None):
        self.v, self.typ, self.teil = v, v.get("type"), teil
        self.plan = zeitplan(v, teil) if teil else []
        p = v["pos"]
        self.platz = (0.0, p["x"], p["z"], p.get("h", 0.0))
        self.zeiten = [q[0] for q in self.plan]
        self.spur = self._spur() if self.typ in ZUG and self.plan else None
        self.dauer = self.zeiten[-1] if self.plan else 0.0
        self.merk = {}

    def _spur(self):
        """Fahrspur eines Zuges: ([zurückgelegte Meter], [(x, z)]) mit gerader Verlängerung nach hinten; None beim Rückwärtsfahren."""
        p = self.plan
        for a, b in zip(p, p[1:]):
            h = math.radians(a[3])
            if (b[1] - a[1]) * math.sin(h) - (b[2] - a[2]) * math.cos(h) < -.01:
                return None
        h = math.radians(self.platz[3] if self.teil == "departure" else p[0][3])
        weg, orte = [-20.0, 0.0], [(p[0][1] - 20 * math.sin(h), p[0][2] + 20 * math.cos(h)), (p[0][1], p[0][2])]
        self.meter = [0.0]
        for a, b in zip(p, p[1:]):
            self.meter.append(self.meter[-1] + math.hypot(b[1] - a[1], b[2] - a[2]))
            if self.meter[-1] > weg[-1]:
                weg.append(self.meter[-1])
                orte.append((b[1], b[2]))
        return weg, orte

    def _auf_spur(self, m):
        weg, orte = self.spur
        i = min(max(bisect.bisect_right(weg, m), 1), len(weg) - 1)
        f = (m - weg[i - 1]) / (weg[i] - weg[i - 1])
        a, b = orte[i - 1], orte[i]
        return a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])

    def _flaechen(self, x, z, h, m):
        """Rechtecke des Fahrzeugs; Züge aus vier Teilen, die der Spur folgen (m = gefahrene Meter, None = steht gerade)."""
        if self.typ not in ZUG:
            return (W.fahrzeug_rechteck(x, z, h, self.typ, -ENGER_M),)
        breit, aus = W.MASSE[self.typ][2] / 2 - ENGER_M, []
        s, c = math.sin(math.radians(h)), math.cos(math.radians(h))
        for mitte, halb in ZUG[self.typ]:
            if self.spur and m is not None:
                a, b = self._auf_spur(m - mitte - halb), self._auf_spur(m - mitte + halb)
            else:
                a, b = [(x - s * (mitte + e), z + c * (mitte + e)) for e in (halb, -halb)]
            l = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
            q = -(b[1] - a[1]) / l * breit, (b[0] - a[0]) / l * breit
            aus.append([(a[0] + q[0], a[1] + q[1]), (b[0] + q[0], b[1] + q[1]), (b[0] - q[0], b[1] - q[1]), (a[0] - q[0], a[1] - q[1])])
        return tuple(aus)

    def lage(self, t):
        """(x, z, Kurs, Flächen) oder None (noch nicht da oder schon weg); auf SCHRITT_S gerundet und gemerkt."""
        n = round(t / SCHRITT_S)
        if n in self.merk:
            return self.merk[n]
        t, m = n * SCHRITT_S, None
        if not self.plan:
            q = self.platz
        elif t < 0:
            q, m = None if self.teil == "arrival" else self.plan[0], 0.0
        elif t >= self.dauer:
            q, m = self.plan[-1] if self.teil == "arrival" else None, self.meter[-1] if self.spur else None
        else:
            i = bisect.bisect_right(self.zeiten, t)
            a, b = self.plan[i - 1], self.plan[i]
            f = (t - a[0]) / max(b[0] - a[0], 1e-6)
            m = self.meter[i - 1] + f * (self.meter[i] - self.meter[i - 1]) if self.spur else None
            q = (t, a[1] + f * (b[1] - a[1]), a[2] + f * (b[2] - a[2]), a[3] + f * ((b[3] - a[3] + 180) % 360 - 180))
        z = self.merk[n] = q and (q[1], q[2], q[3], self._flaechen(q[1], q[2], q[3], m))
        return z


def _partner(a, b):
    """Zug am Band, Wagen am Lader: gehören zusammen und dürfen sich an ihrem Platz berühren."""
    if frozenset((a["type"], b["type"])) not in PARTNER:
        return False
    r = [W.fahrzeug_rechteck(v["pos"]["x"], v["pos"]["z"], v["pos"].get("h", 0.0), v["type"], 1.0) for v in (a, b)]
    return W._rechtecke_treffen(*r)


def _beruehrung(a, ta, b, tb):
    """Sekunden, in denen sich zwei Fahrten berühren (Startzeiten ta, tb), solange sich mindestens eine bewegt."""
    ende = max(ta + a.dauer if a.plan else 0.0, tb + b.dauer if b.plan else 0.0)
    s, t = 0.0, 0.0
    while t < ende:
        p, q = a.lage(t - ta), b.lage(t - tb)
        if p and q:
            d = math.hypot(p[0] - q[0], p[1] - q[1])
            if d > 26:                                     # weit auseinander: so lange passiert nichts
                t += max(SCHRITT_S, (d - 26) / (2 * VOR))
                continue
            if any(W._rechtecke_treffen(e, f) for e in p[3] for f in q[3]):
                s += SCHRITT_S
        t += SCHRITT_S
    return s


def _gruppe(v):
    return {"stairs": "access", "bus": "pax"}.get(v["type"], "cargo" if v["type"] in LADUNG else "")


def _da(v, jetzt):
    if v["type"] == "gpu":
        return "gpu" in jetzt
    for p in jetzt:
        phase, _, gruppe = p.partition(":")
        if phase in (v.get("phases") or []) and (not gruppe or _gruppe(v) in (gruppe, "")):
            return True
    return False


def schritte(cfg):
    """[(anfahrend, abfahrend, stehend)] für alle Schritte, in denen sich etwas bewegt; jedes gleiche Bild nur einmal."""
    alle = [v for v in cfg.get("vehicles") or [] if v.get("pos") and not v.get("hidden") and v.get("type") not in W.OHNE]
    gesehen = set()
    for ablauf in ABLAUF:
        alt = []
        for jetzt in ablauf:
            neu = [v for v in alle if _da(v, jetzt)]
            an, ab = [v for v in neu if v not in alt], [v for v in alt if v not in neu]
            steht = [v for v in neu if v in alt]
            alt = neu
            merkmal = tuple(tuple(id(v) for v in g) for g in (an, ab, steht))
            if (an or ab) and merkmal not in gesehen:
                gesehen.add(merkmal)
                yield an, ab, steht


def _paare(cfg):
    """[(Fahrzeug, Teil, Fahrzeug, Teil)] aller Paare, von denen sich mindestens eines bewegt, je Schritt; ohne Wiederholung."""
    aus = {}
    for an, ab, steht in schritte(cfg):
        f = [(v, "arrival") for v in an] + [(v, "departure") for v in ab] + [(v, None) for v in steht]
        for i, a in enumerate(f):
            for b in f[:i]:
                if (a[1] or b[1]) and not _partner(a[0], b[0]):
                    aus[(id(b[0]), b[1], id(a[0]), a[1])] = (*b, *a)
    return list(aus.values())


class _Rechnung:
    """Fahrten und Berührungen einer Aufstellung; nur Geändertes wird neu gerechnet."""

    def __init__(self, cfg):
        self.paare = _paare(cfg)
        self.fahrten = {}
        self.sek = [self.paar(*p) for p in self.paare]

    def fahrt(self, v, teil):
        k = id(v), teil
        if k not in self.fahrten:
            self.fahrten[k] = Fahrt(v, teil)
        return self.fahrten[k]

    def paar(self, a, ta, b, tb):
        f, g = self.fahrt(a, ta), self.fahrt(b, tb)
        return sum(_beruehrung(f, max(0.0, -d), g, max(0.0, d)) for d in (VERSATZ if ta and tb else (0.0,)))

    def summe(self):
        return sum(self.sek)

    def beteiligt(self, v, teil):
        return [i for i, p in enumerate(self.paare) if (p[0] is v and p[1] == teil) or (p[2] is v and p[3] == teil)]

    def probe(self, v, teil, grenze):
        """Sekunden aller Paare dieses Fahrzeugs mit seinem gerade eingetragenen Weg; bricht ab, wenn es nicht besser wird."""
        self.fahrten.pop((id(v), teil), None)
        s, aus = 0.0, {}
        for i in self.beteiligt(v, teil):
            aus[i] = self.paar(*self.paare[i])
            s += aus[i]
            if s >= grenze:
                break
        return s, aus


def beruehrungen(cfg):
    """[(Sekunden, Fahrzeug, Fahrzeug)] aller Paare, die sich berühren, Summe über die Startunterschiede."""
    r = _Rechnung(cfg)
    return [(s, p[0], p[2]) for s, p in zip(r.sek, r.paare) if s]


def _wartewege(v, teil, erlaubt):
    """Wege mit einem Halt: [(Weg, Nummer des Halts)]. erlaubt(v, teil, Weg) prüft Wege mit neuem Punkt."""
    weg, aus = v.get(teil) or {}, []
    n, seg = weg.get("nodes") or [], weg.get("segments") or []
    if not n or len(seg) != len(n):
        return aus
    for j in (range(1, len(n)) if teil == "arrival" else range(len(n) - 1)):
        aus.append((weg, j))
    linie = W.fahrlinie(v, teil)
    p = [q for _, l in linie for q in l]
    if len(p) < 6 or seg[0].get("reverse"):
        return aus
    if teil == "arrival":
        dx, dz = p[3][0] - p[0][0], p[3][1] - p[0][1]
        l = math.hypot(dx, dz) or 1.0
        dx, dz = dx / l, dz / l
        for seite in (SEITE_M, -SEITE_M):
            x, z = n[0]["x"] - dz * seite, n[0]["z"] + dx * seite
            neu = [{"x": round(x - dx * ZURUECK_M, 2), "z": round(z - dz * ZURUECK_M, 2)}, {"x": round(x, 2), "z": round(z, 2)}]
            neu = dict(weg, nodes=neu + n[1:], segments=[dict(seg[0], reverse=False)] + seg)
            if erlaubt(v, teil, neu):
                aus.append((neu, 1))
    elif len(n) == 1 or math.hypot(n[0]["x"] - p[0][0], n[0]["z"] - p[0][1]) > 2 * VOR_M:
        q = next((q for q in p if math.hypot(q[0] - p[0][0], q[1] - p[0][1]) >= VOR_M), None)
        if q:
            neu = dict(weg, nodes=[{"x": round(q[0], 2), "z": round(q[1], 2)}] + n, segments=[dict(seg[0])] + seg)
            if erlaubt(v, teil, neu):
                aus.append((neu, 0))
    return aus


def entzerren(cfg, erlaubt=lambda v, teil, weg: True):
    """Halte in eine Aufstellung eintragen (cfg wird verändert). Liefert (Berührungen vorher, nachher) in Sekunden."""
    r = _Rechnung(cfg)
    vorher = r.summe()
    fertig = set()
    for _ in range(RUNDEN):
        offen = sorted((-s, i) for i, s in enumerate(r.sek) if s)
        kandidaten = []
        for _, i in offen:
            a, ta, b, tb = r.paare[i]
            for v, teil in ((b, tb), (a, ta)):
                if teil and (id(v), teil) not in fertig:
                    kandidaten.append((v, teil))
            if kandidaten:
                break
        if not kandidaten:
            break
        bester = None
        for v, teil in kandidaten:
            alt, bisher = v[teil], sum(r.sek[i] for i in r.beteiligt(v, teil))
            schleifen = len(W.schleifen(v, teil))
            for weg, j in _wartewege(v, teil, erlaubt):
                for sek in HALTE:
                    if (weg["nodes"][j].get("stop") or 0) >= sek:
                        continue
                    v[teil] = dict(weg, nodes=[dict(n, stop=sek) if k == j else n for k, n in enumerate(weg["nodes"])])
                    if len(W.schleifen(v, teil)) > schleifen:
                        break
                    s, werte = r.probe(v, teil, bisher - (bester[0] if bester else 0.0))
                    if bisher - s > (bester[0] if bester else 0.0):
                        bester = (bisher - s, v, teil, v[teil], werte)
                    if s == 0:
                        break
            v[teil] = alt
            r.fahrten.pop((id(v), teil), None)
        if bester is None:                                 # an diesem Paar hilft Warten nicht
            fertig.update((id(v), teil) for v, teil in kandidaten)
            continue
        _, v, teil, weg, werte = bester
        v[teil] = weg
        r.fahrten.pop((id(v), teil), None)
        fertig.add((id(v), teil))
        for i, s in werte.items():
            r.sek[i] = s
    return vorher, r.summe()
