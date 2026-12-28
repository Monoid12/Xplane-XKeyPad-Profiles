"""Wege-Brücke für SimLoad: Fahrzeuge fahren über die Servicestraßen des Flughafens zum Stand und wieder weg.

SimLoad kennt keine Flughafenwege. Jedes Fahrzeug erscheint am ersten Punkt seiner Anfahrt („E“) und verschwindet am
letzten Punkt seiner Abfahrt („S“); beide stehen im Profil fest in Metern ab der Flugzeugnase, an jedem Stand gleich.
Dieser Baustein ersetzt den weiten Teil der Wege durch Wege aus dem Wegenetz der apt.dat des Platzes:

  Wegedaten (apt.dat, Bodenverkehrsnetz):
    1201 lat lon art id           Knoten
    1206 id1 id2 oneway|twoway    Servicestraße (oneway: nur von id1 nach id2)
    1400 lat lon kurs typ …       Abstellplatz für Bodenfahrzeuge eines Typs (Depot)
    1401 lat lon kurs typ|typ …   Fahrzeugziel für einen oder mehrere Typen (zählt ebenfalls als Depot)
  Gesucht wird die apt.dat, die X-Plane für den Platz benutzt: Szenerien in der Reihenfolge von
  Custom Scenery/scenery_packs.ini (oben = Vorrang, abgeschaltete zählen nicht), danach Global Airports.

  Regeln je Fahrzeug (vom User festgelegt 2026-12-23):
    * Nahbereich: Wegpunkte des Profils, die höchstens NAH_M vom Flugzeug (Rechteck um Rumpf und Flügel) entfernt
      liegen, bleiben unverändert (dort gelten die abgenommenen Regeln: von hinten, nicht durchs Flugzeug, nicht
      ineinander). Ersetzt wird nur der Teil davor (Anfahrt) bzw. danach (Abfahrt).
    * Herkunft und Ziel: das nächste Depot des passenden Typs (TYPEN), über die Servicestraßen höchstens DEPOT_MAX_M
      entfernt; sonst ein Straßenknoten FERN_M bis FERN_BIS_M (Weglänge) vom Stand, der am weitesten vom Flugzeug
      liegt (gibt es dort keinen Knoten, weil die Straßenstücke lang sind: der erste Knoten jenseits davon).
    * Anschluss: an einen Straßenknoten oder an die nächste Stelle einer Straße, höchstens ANSCHLUSS_MAX_M vom
      ersten bzw. letzten Punkt im Nahbereich.
    * Nachbarstände (User 2026-12-23): Ein Anschluss an die Straße liegt nur direkt vor oder hinter dem eigenen
      Stand, quer höchstens BAND_M außerhalb des Flugzeug-Rechtecks; sonst bleibt der Profilweg.
    * Abgestellte Fahrzeuge: Kein Verbindungsstück führt durch den Standplatz eines anderen Fahrzeugs (Maße MASSE),
      das zu dieser Zeit dort steht. Wann ein Fahrzeug steht, folgt aus seinen Phasen (PHASE_STUFE: Ankunft,
      Aussteigen, Tanken/Catering/Reinigung/Einsteigen gleichzeitig, Abflug; ohne Phasen: immer). Ist eine Abfahrt
      nur durch ein Fahrzeug blockiert, das in derselben Stufe abfährt, wartet das Fahrzeug WARTEN_S am ersten
      Abfahrtspunkt (SimLoad kennt kein „warten, bis frei“, nur feste Halte bis 60 s); sonst bleibt der Profilweg.
    * Grenze: SimLoad nimmt keine Wege, die zu weit vom Flugzeug wegführen. Der Straßenweg wird deshalb dort
      abgeschnitten, wo er den Kreis GRENZE_NASE_M um die Nase bzw. GRENZE_MITTE_M um die Flugzeugmitte verlässt:
      Das Fahrzeug erscheint bzw. verschwindet an dieser Stelle auf der Straße (aus Richtung Depot bzw. Fernpunkt).
    * Schleifen: SimLoad fährt zwischen den Punkten Dubins-Bögen; Weg mit Schleife (Nachbau der Editor-Rechnung,
      schleifen()) → Straßenpunkt entfernen oder anderen Anschluss nehmen (VERSUCHE).
    * Ersatz: Findet ein Fahrzeug keinen schleifenfreien Weg, behält nur dieses Fahrzeug seine Wege aus dem Profil.
    * Straßen und Verbindungsstücke kommen dem Flugzeug (Umriss aus der .acf: Rumpf, Flügel, Leitwerk) nirgends
      näher als RAND_M; nur die letzten Meter zum Nahbereich dürfen ans Flugzeug heran.
    * Hindernisse (User 2026-12-26; Karte aus hindernisse.py): Straßen und Verbindungsstücke durch Szenerieobjekte
      oder andere Flugzeuge am Boden kosten STRAFE_HART je Meter zusätzlich, Wege über andere Stände STRAFE_WEICH.
      Bleibt trotzdem ein Rest, werden weitere Anschlüsse versucht und der Weg mit den wenigsten Metern durch
      Hindernisse genommen; ist der Profilweg darin besser, bleibt er.
    * Freies Vorfeld (User 2026-12-27: bei jedem Flugzeug, an jedem Platz): Gibt es keine Servicestraße oder führt über
      sie kein freier Weg und fährt das Profil durch Hindernisse, wird der Weg ohne Straße über das Vorfeld gesucht,
      zu einer freien Stelle möglichst nahe am ersten bzw. letzten Punkt des Profilwegs.
    * Auf Straßen mit Gegenverkehr fahren die Fahrzeuge SPUR_M rechts der Mittellinie (An- und Abfahrt kreuzen sich
      so nicht auf derselben Linie).

Koordinaten: SimLoad-Profile zählen x quer (rechts +) und z längs ab der Nase (nach hinten +). SimLoad meldet im
X-Plane-Log „nose N m ahead of the position“: die Nase liegt N m vor der Flugzeugposition (latitude/longitude).
Weltlage eines Profilpunkts: Position + rechts·x + vorn·(N − z), vorn = (sin Kurs, cos Kurs) in (Ost, Nord).

Der Baustein spricht X-Plane nicht an (läuft auch ohne Simulator, für Prüfwerkzeuge); das Plugin (slm.py) liefert
Position, Kurs, Nase und Profil und lädt das Ergebnis in SimLoad.
"""
import copy
import heapq
import json
import math
import os
import re
import time

ERDE_M = 6371008.8
FT = 0.3048

NAH_M = 30.0                 # Nahbereich um das Flugzeug: diese Profilpunkte bleiben
RAND_M = 3.0                 # Sicherheitsabstand zum Flugzeugumriss für Straßen und Verbindungsstücke
DEPOT_MAX_M = 800.0          # Depot nur, wenn es über die Straßen höchstens so weit entfernt ist
FERN_M = 150.0               # ohne Depot: Punkt auf der Servicestraße in etwa dieser Weglänge vom Stand
FERN_BIS_M = 250.0           # … gesucht zwischen FERN_M und FERN_BIS_M Weglänge
ANSCHLUSS_MAX_M = 80.0       # Verbindungsstück Straße ↔ Nahbereich höchstens so lang
DEPOT_ANSCHLUSS_MAX_M = 60.0 # Depot höchstens so weit neben der nächsten Straße
ABSEITS_FAKTOR = 3.0         # Meter neben der Straße zählen bei der Wahl des Anschlusses dreifach
SPUR_M = 2.0                 # Abstand rechts der Mittellinie auf Straßen mit Gegenverkehr
STUECK_MIN_M = 10.0          # freies Ende einer am Flugzeug gesperrten Straße nur ab dieser Länge
GLAETTEN_M = 1.0             # Knicke unter diesem Abstand zur Geraden entfallen (Douglas-Peucker)
ABSTAND_MIN_M = 12.0         # Wegpunkte auf der Straße mindestens so weit auseinander (sonst Schleifen in SimLoad)
GRENZE_NASE_M = 130.0        # SimLoad verwirft Wege zu weit vom Flugzeug („placement.issue.bounds“, Grenze nicht
GRENZE_MITTE_M = 140.0       # dokumentiert; EDDH 23.12.: 136 m ab Nase/149 m ab Mitte gingen, 191/188 m nicht):
                             # jeder Punkt höchstens so weit von der Nase bzw. der Flugzeugmitte
PLATZ_MAX_M = 8000.0
BAND_M = 8.0                 # Anschluss quer höchstens so weit außerhalb des Flugzeug-Rechtecks (vor/hinter dem Stand)
FAHRZEUG_RAND_M = 1.0        # Abstand der Verbindungsstücke zu abgestellten Fahrzeugen
STRAFE_HART = 40.0           # Umweg in Metern, den ein Meter durch ein Hindernis wert ist
STRAFE_WEICH = 3.0           # … ein Meter über einen anderen Stand
H_FELD_M = 0.5               # Feldgröße der Hinderniskarte (hindernisse.FELD_M)
RASTER_M = 2.0               # Zellen der Umwegsuche über das freie Vorfeld
RASTER_BIS_M = 110.0         # … so weit um den Stand
RASTER_WEG_M = 6.0           # … so weit darf ein Weg dabei noch dicht am eigenen Flugzeug liegen
KURZ = (0.75, 0.55, 0.4)     # letzter Punkt vor dem Halt so viel näher ans Flugzeug, wenn dort etwas im Weg steht
VORFELD_FREI_M = 4.0         # freies Vorfeld: so weit muss die Stelle, an der ein Fahrzeug erscheint, von Hindernissen weg sein
VORFELD_AB_M = 25.0          # … und so weit vom eigenen Flugzeug
HART_FREI_M = 1.0            # so viele Meter Berührung gelten noch als frei (Rasterfehler)
AKTIV = {}                   # gerade geltende Wege: datei, profil, lat, lon, psi, nase (slm.py trägt ein; für andere Plugins)
ENTZERRT = "entzerrt"        # Schlüssel im Bericht von profil_umbauen neben den Fahrzeugen
WARTEN_S = 60                # Halt am ersten Abfahrtspunkt, wenn ein gleichzeitig abfahrendes Fahrzeug im Weg steht
# SimLoad-Phasen → Stufe der Abfertigung. Tanken, Catering, Reinigung und Einsteigen laufen in SimLoad gleichzeitig
# (Log 2026-12-23: „phase boarding on“, „phase catering on“, „phase refuelling on“ nacheinander ohne „off“ dazwischen).
PHASE_STUFE = {"arrival": 0, "deboarding": 1, "refuelling": 2, "catering": 2, "cleaning": 2, "boarding": 2,
               "departure": 3}
# Maße der SimLoad-Fahrzeuge in Metern: vor dem Bezugspunkt, dahinter, Breite (aus den vehicles/*.obj; Züge mit drei
# Wagen geschätzt; wie im Prüfwerkzeug entwicklung/wegesuche.py). fuel_small gibt es seit SimLoad 6.3.1 nicht mehr:
# SimLoad stellt dafür den großen Tankwagen hin.
MASSE = {"belt": (7.8, 3.4, 2.0), "belt_manual": (5.5, 2.4, 1.3), "loader": (4.9, 4.4, 5.1), "catering": (4.1, 3.7, 2.8),
         "stairs": (5.7, 5.2, 2.4), "bus": (7.0, 7.1, 3.6), "gpu": (1.0, 1.8, 1.6), "lav": (3.4, 3.7, 2.8),
         "water": (3.4, 3.7, 2.8), "cleaning": (4.1, 3.7, 2.8), "pmr": (4.1, 3.7, 2.8), "fuel": (4.4, 4.4, 2.9),
         "fuel_small": (4.4, 4.4, 2.9), "bagcart": (1.7, 12.0, 2.2), "uld": (1.7, 12.0, 2.6)}         # Flughafen-Bezugspunkt höchstens so weit vom Flugzeug

# SimLoad-Fahrzeugtyp → Depottypen der apt.dat (erster passender Typ zählt nicht mehr als die anderen)
TYPEN = {
    "fuel": ("fuel_jets", "fuel_liners"),
    "fuel_small": ("fuel_liners", "fuel_props", "fuel_jets"),
    "catering": ("food",),
    "belt": ("baggage_loader",), "belt_manual": ("baggage_loader",), "loader": ("baggage_loader",),
    "bagcart": ("baggage_train",), "uld": ("baggage_train",),
    "gpu": ("gpu",),
}
OHNE = {"own_stairs"}        # gehört zum Flugzeug, fährt nicht
GEGENSEITIG = {"stairs", "bus"}          # stehen gleichzeitig dicht beieinander: Wege mit ganzer Breite prüfen


# ------------------------------------------------------------------------------------------- Geometrie

def _abstand_rechteck(x, z, box):
    """Abstand eines Punkts zum Rechteck box = (xmin, xmax, zmin, zmax); 0 innerhalb."""
    dx = max(box[0] - x, 0.0, x - box[1])
    dz = max(box[2] - z, 0.0, z - box[3])
    return math.hypot(dx, dz)


def _schneidet_rechteck(a, b, box):
    """True, wenn die Strecke a–b das Rechteck box berührt (Liang-Barsky)."""
    (x0, z0), (x1, z1) = a, b
    dx, dz = x1 - x0, z1 - z0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 - box[0]), (dx, box[1] - x0), (-dz, z0 - box[2]), (dz, box[3] - z0)):
        if abs(p) < 1e-12:
            if q < 0:
                return False
            continue
        t = q / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return True


def _glaetten(pts, tol):
    """Douglas-Peucker: entfernt Punkte, die weniger als tol von der Verbindungsgeraden abweichen."""
    if len(pts) < 3:
        return list(pts)
    (ax, az), (bx, bz) = pts[0], pts[-1]
    lx, lz = bx - ax, bz - az
    l = math.hypot(lx, lz) or 1e-9
    beste, idx = -1.0, 0
    for i in range(1, len(pts) - 1):
        d = abs((pts[i][0] - ax) * lz - (pts[i][1] - az) * lx) / l
        if d > beste:
            beste, idx = d, i
    if beste < tol:
        return [pts[0], pts[-1]]
    return _glaetten(pts[:idx + 1], tol)[:-1] + _glaetten(pts[idx:], tol)


def _ausduennen(pts, mind):
    """Behält ersten und letzten Punkt; dazwischen nur Punkte mit mindestens mind Abstand zum zuletzt behaltenen
    und zum letzten Punkt."""
    if len(pts) <= 2:
        return list(pts)
    aus = [pts[0]]
    for p in pts[1:-1]:
        if math.dist(p, aus[-1]) >= mind and math.dist(p, pts[-1]) >= mind:
            aus.append(p)
    aus.append(pts[-1])
    return aus


def _rechts_versetzen(pts, gegenverkehr, spur):
    """Versetzt eine Punktfolge (Fahrtrichtung = Reihenfolge) um spur nach rechts; gegenverkehr[i] gilt für den
    Abschnitt i → i+1 (nur dort wird versetzt). Profil-Koordinaten: rechts von der Richtung (dx, dz) ist (−dz, dx)."""
    n = len(pts)
    if n < 2:
        return list(pts)
    normalen = []
    for i in range(n - 1):
        dx, dz = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
        l = math.hypot(dx, dz) or 1e-9
        s = spur if gegenverkehr[i] else 0.0
        normalen.append((-dz / l * s, dx / l * s))
    aus = []
    for i, (x, z) in enumerate(pts):
        teile = [normalen[j] for j in (i - 1, i) if 0 <= j < n - 1]
        ox = sum(t[0] for t in teile) / len(teile)
        oz = sum(t[1] for t in teile) / len(teile)
        aus.append((x + ox, z + oz))
    return aus


def _innen(p, mitte, rand=2.0):
    """Punkt innerhalb der SimLoad-Grenze (mit rand Metern Abstand, damit Runden und Glätten nicht hinausschieben)."""
    return math.hypot(p[0], p[1]) <= GRENZE_NASE_M - rand and math.dist(p, mitte) <= GRENZE_MITTE_M - rand


def _abschneiden(pts, mitte, vorne):
    """Schneidet eine Punktfolge an der Grenze (_innen) ab. vorne=True: der Anfang liegt außen (Anfahrt), sonst
    das Ende (Abfahrt). Der Schnittpunkt wird durch Halbieren der Strecke gefunden. Liegt alles innen: unverändert."""
    folge = list(pts) if vorne else list(reversed(pts))
    i = 0
    while i < len(folge) and not _innen(folge[i], mitte):
        i += 1
    if i == 0:
        return list(pts)
    if i >= len(folge):
        return None
    a, b = folge[i - 1], folge[i]                    # a außen, b innen
    lo, hi = 0.0, 1.0
    for _ in range(30):
        m = (lo + hi) / 2
        q = (a[0] + (b[0] - a[0]) * m, a[1] + (b[1] - a[1]) * m)
        if _innen(q, mitte):
            hi = m
        else:
            lo = m
    q = (a[0] + (b[0] - a[0]) * hi, a[1] + (b[1] - a[1]) * hi)
    folge = [q] + folge[i:]
    if len(folge) >= 2 and math.dist(folge[0], folge[1]) < 3.0:
        folge = folge[1:] if len(folge) > 2 else folge
    return folge if vorne else list(reversed(folge))


class Rahmen:
    """Umrechnung Welt (lat/lon) ↔ Profil (x, z ab der Nase) für ein Flugzeug an Position lat/lon mit Kurs psi."""

    def __init__(self, lat, lon, psi_grad, nase_vor_m):
        self.lat0, self.lon0 = lat, lon
        self.k = math.cos(math.radians(lat))
        p = math.radians(psi_grad)
        self.vorn = (math.sin(p), math.cos(p))          # (Ost, Nord)
        self.rechts = (math.cos(p), -math.sin(p))
        self.nase = nase_vor_m

    def profil(self, lat, lon):
        e = math.radians(lon - self.lon0) * ERDE_M * self.k
        n = math.radians(lat - self.lat0) * ERDE_M
        return (e * self.rechts[0] + n * self.rechts[1], self.nase - (e * self.vorn[0] + n * self.vorn[1]))

    def kurs_profil(self, kurs_grad, psi_grad):
        """Weltkurs → Profilkurs (SimLoad: 0 = zur Nase hin, 90 = nach rechts)."""
        return (kurs_grad - psi_grad) % 360.0


# ------------------------------------------------------------------------------------------- Szenerie (apt.dat)

def _kopf(zeile):
    """ICAO aus einer Flughafen-Kopfzeile (Zeilencode 1, 16, 17), sonst None."""
    t = zeile.split()
    if len(t) >= 5 and t[0] in ("1", "16", "17"):
        return t[4]
    return None


def aptdat_dateien(xp_ordner):
    """apt.dat-Dateien in der Vorrangfolge von X-Plane: aktive Pakete aus scenery_packs.ini von oben nach unten,
    Global Airports an der Stelle von *GLOBAL_AIRPORTS* (fehlt der Eintrag: am Ende)."""
    ini = os.path.join(xp_ordner, "Custom Scenery", "scenery_packs.ini")
    glob = os.path.join(xp_ordner, "Global Scenery", "Global Airports", "Earth nav data", "apt.dat")
    aus, global_drin = [], False
    try:
        with open(ini, encoding="utf-8", errors="replace") as f:
            zeilen = f.read().splitlines()
    except OSError:
        zeilen = []
    for z in zeilen:
        if z.startswith("SCENERY_PACK ") and not z.startswith("SCENERY_PACK_DISABLED"):
            rel = z[len("SCENERY_PACK "):].strip()
            if rel == "*GLOBAL_AIRPORTS*":
                aus.append(glob)
                global_drin = True
                continue
            pfad = rel if os.path.isabs(rel) else os.path.join(xp_ordner, rel)
            apt = os.path.join(pfad, "Earth nav data", "apt.dat")
            if os.path.isfile(apt):
                aus.append(apt)
    if not global_drin and os.path.isfile(glob):
        aus.append(glob)
    return aus


def datei_index(pfad):
    """{ICAO: [Byte-Lage der Kopfzeile, lat, lon]} einer apt.dat. Bezugspunkt: 1302 datum_lat/datum_lon, sonst das
    erste Bahnende (100/101), der erste Hubschrauberplatz (102), der erste Stand (1300) oder der erste Knoten (1201)."""
    plaetze = {}
    icao, lage, ll = None, 0, None
    datum = {}

    def abschliessen():
        if icao is None:
            return
        if "lat" in datum and "lon" in datum:
            plaetze[icao] = [lage, datum["lat"], datum["lon"]]
        elif ll:
            plaetze[icao] = [lage, ll[0], ll[1]]

    with open(pfad, "rb") as f:
        pos = 0
        for roh in f:
            start = pos
            pos += len(roh)
            code = roh[:5].split(b" ", 1)[0]
            if code in (b"1", b"16", b"17"):
                abschliessen()
                icao = _kopf(roh.decode("latin-1"))
                lage, ll, datum = start, None, {}
                continue
            if icao is None or (ll and code != b"1302"):
                if code != b"1302":
                    continue
            try:
                t = roh.decode("latin-1").split()
                if code == b"1302" and len(t) >= 3 and t[1] in ("datum_lat", "datum_lon"):
                    datum[t[1][6:]] = float(t[2])
                elif ll is None and code == b"100" and len(t) >= 11:
                    ll = (float(t[9]), float(t[10]))
                elif ll is None and code == b"101" and len(t) >= 6:
                    ll = (float(t[4]), float(t[5]))
                elif ll is None and code in (b"102", b"1300", b"1201") and len(t) >= 4:
                    ll = (float(t[2]), float(t[3])) if code == b"102" else (float(t[1]), float(t[2]))
            except ValueError:
                pass
        abschliessen()
    return plaetze


class Szenerie:
    """Index aller apt.dat-Dateien (zwischengespeichert in einer JSON-Datei; neu gelesen wird nur eine Datei, deren
    Größe oder Änderungszeit sich geändert hat). Der erste Aufbau liest Global Airports ganz (einige Sekunden): im
    Plugin deshalb nur im Hintergrundfaden aufrufen."""

    def __init__(self, xp_ordner, cache_pfad):
        self.xp = xp_ordner
        self.cache_pfad = cache_pfad
        self.dateien = []
        self.index = {}

    def laden(self):
        try:
            with open(self.cache_pfad, encoding="utf-8") as f:
                alt = json.load(f)
        except (OSError, ValueError):
            alt = {}
        self.dateien = aptdat_dateien(self.xp)
        neu, geaendert = {}, False
        for d in self.dateien:
            try:
                st = os.stat(d)
            except OSError:
                continue
            stempel = [int(st.st_mtime), st.st_size]
            if d in alt and alt[d].get("stempel") == stempel:
                neu[d] = alt[d]
            else:
                neu[d] = {"stempel": stempel, "plaetze": datei_index(d)}
                geaendert = True
        self.index = neu
        if geaendert or set(alt) != set(neu):
            tmp = self.cache_pfad + ".neu"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(neu, f)
            os.replace(tmp, self.cache_pfad)
        return self

    def platz(self, lat, lon):
        """(ICAO, apt.dat-Pfad, Byte-Lage) des nächsten Flughafens höchstens PLATZ_MAX_M entfernt; die Definition
        aus der Datei mit Vorrang. None, wenn keiner in der Nähe ist."""
        k = math.cos(math.radians(lat))
        beste = None
        for d in self.dateien:
            for icao, (lage, la, lo) in self.index.get(d, {}).get("plaetze", {}).items():
                dist = math.hypot(math.radians(la - lat) * ERDE_M, math.radians(lo - lon) * ERDE_M * k)
                if dist <= PLATZ_MAX_M and (beste is None or dist < beste[0]):
                    beste = (dist, icao)
        if beste is None:
            return None
        for d in self.dateien:                          # Vorrangfolge: erste Datei mit diesem Platz
            p = self.index.get(d, {}).get("plaetze", {}).get(beste[1])
            if p:
                return beste[1], d, p[0]
        return None


def platz_lesen(pfad, lage):
    """Zeilen eines Flughafens ab seiner Kopfzeile bis zum nächsten Flughafen."""
    zeilen = []
    with open(pfad, "rb") as f:
        f.seek(lage)
        zeilen.append(f.readline().decode("latin-1"))
        for roh in f:
            code = roh[:5].split(b" ", 1)[0]
            if code in (b"1", b"16", b"17", b"99"):
                break
            zeilen.append(roh.decode("latin-1"))
    return zeilen


class Netz:
    """Servicestraßen und Depots eines Flughafens (Weltkoordinaten)."""

    def __init__(self, zeilen):
        self.knoten = {}                                # id → (lat, lon)
        self.kanten = []                                # (id1, id2, gegenverkehr)
        self.depots = []                                # (lat, lon, {typen})
        for z in zeilen:
            t = z.split()
            if not t:
                continue
            try:
                if t[0] == "1201" and len(t) >= 5:
                    self.knoten[t[4]] = (float(t[1]), float(t[2]))
                elif t[0] == "1206" and len(t) >= 3:
                    self.kanten.append((t[1], t[2], len(t) < 4 or t[3] != "oneway"))
                elif t[0] == "1400" and len(t) >= 5:
                    self.depots.append((float(t[1]), float(t[2]), {t[4]}))
                elif t[0] == "1401" and len(t) >= 5:
                    self.depots.append((float(t[1]), float(t[2]), set(t[4].split("|"))))
            except ValueError:
                continue

    def leer(self):
        return not self.kanten


# ------------------------------------------------------------------------------------------- Flugzeug-Rechteck

def rechteck_aus_umriss(umriss):
    """(xmin, xmax, zmin, zmax) aus einem Umriss {"rumpf": [...], "fluegel": [...]} (Profil-Koordinaten)."""
    pts = [p for teil in (umriss.get("rumpf") or []) + (umriss.get("fluegel") or []) for p in teil]
    if not pts:
        return None
    return (min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts))


def umriss_aus_acf(acf, nase_ft):
    """Draufsicht des Flugzeugs aus der .acf (Rumpf-Querschnitte _body/N/_geo_xyz, Flügel _wing/N) in Profil-
    Koordinaten; Verfahren wie im Prüfwerkzeug szm_simload.umriss. nase_ft = aircraft.nose_offset_ft.z des Profils."""
    koerper, teil, fluegel = {}, {}, {}
    mb = re.compile(r"P _body/(\d+)/_geo_xyz/(\d+),(\d+),([02]) (\S+)")
    mt = re.compile(r"P _body/(\d+)/_part_([xz]) (\S+)")
    mw = re.compile(r"P _wing/(\d+)/(_Croot|_Ctip|_semilen_SEG|_sweep_design|_dihed_design|_part_x|_part_z) (\S+)")
    try:
        with open(acf, encoding="latin-1", errors="replace") as f:
            for z in f:
                if not z.startswith("P _"):
                    continue
                m = mb.match(z)
                if m:
                    koerper.setdefault(int(m[1]), {}).setdefault(int(m[2]), {}).setdefault(int(m[3]), {})[int(m[4])] = float(m[5])
                    continue
                m = mt.match(z) or mw.match(z)
                if m:
                    (teil if z.startswith("P _body") else fluegel).setdefault(int(m[1]), {})[m[2]] = float(m[3])
    except OSError:
        return None
    rumpf = []
    for k, stationen in sorted(koerper.items()):
        px, pz = teil.get(k, {}).get("x", 0.0), teil.get(k, {}).get("z", 0.0)
        reihe = []
        for i in sorted(stationen):
            pts = [p for p in stationen[i].values() if 0 in p and 2 in p]
            if pts:
                reihe.append((max(abs(p[0]) for p in pts), sum(p[2] for p in pts) / len(pts)))
        if len(reihe) < 3 or max(b for b, _ in reihe) <= 0:
            continue
        rumpf.append([[(px - b) * FT, (pz + zz - nase_ft) * FT] for b, zz in reihe] +
                     [[(px + b) * FT, (pz + zz - nase_ft) * FT] for b, zz in reversed(reihe)])
    flaechen = []
    for w in fluegel.values():
        s = w.get("_semilen_SEG", 0.0) * math.cos(math.radians(w.get("_dihed_design", 0.0)))
        if s < 0.3:
            continue
        cr, ct = w.get("_Croot", 0.0), w.get("_Ctip", 0.0)
        x0, z0 = w.get("_part_x", 0.0), w.get("_part_z", 0.0) - nase_ft
        seite = math.copysign(1, x0)
        x1, zv = x0 + seite * s, z0 + s * math.tan(math.radians(w.get("_sweep_design", 0.0)))
        flaechen.append([[x0 * FT, (z0 - cr / 4) * FT], [x1 * FT, (zv - ct / 4) * FT],
                         [x1 * FT, (zv + 3 * ct / 4) * FT], [x0 * FT, (z0 + 3 * cr / 4) * FT]])
    return {"rumpf": rumpf, "fluegel": flaechen} if rumpf or flaechen else None


def rechteck_aus_profil(profil):
    """Ersatz ohne .acf: Rechteck um die Punkte und die Standplätze aller Fahrzeuge."""
    pts = [(p["at"].get("x", 0.0), p["at"].get("z", 0.0)) for p in profil.get("points") or [] if p.get("at")]
    for cfg in (profil.get("configs") or {}).values():
        pts += [(v["pos"]["x"], v["pos"]["z"]) for v in cfg.get("vehicles") or [] if v.get("pos")]
    if not pts:
        return None
    return (min(p[0] for p in pts), max(p[0] for p in pts), min(0.0, min(p[1] for p in pts)), max(p[1] for p in pts))


# ------------------------------------------------------------------------------------------- Wegesuche

def _strecken_abstand(a, b, c, d):
    """Kleinster Abstand der Strecken a–b und c–d (0, wenn sie sich schneiden)."""
    def kreuz(o, p, q):
        return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])
    d1, d2, d3, d4 = kreuz(c, d, a), kreuz(c, d, b), kreuz(a, b, c), kreuz(a, b, d)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) and d1 and d2 and d3 and d4:
        return 0.0

    def punkt_strecke(p, s, e):
        sx, sz = e[0] - s[0], e[1] - s[1]
        l2 = sx * sx + sz * sz
        t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, ((p[0] - s[0]) * sx + (p[1] - s[1]) * sz) / l2))
        return math.hypot(p[0] - s[0] - t * sx, p[1] - s[1] - t * sz)
    return min(punkt_strecke(a, c, d), punkt_strecke(b, c, d), punkt_strecke(c, a, b), punkt_strecke(d, a, b))


def _naeher(a, b, c, d, r):
    """True, wenn die Strecken a–b und c–d einander näher als r kommen. Die Umkreisboxen sortieren das meiste vorab aus."""
    if (max(a[0], b[0]) + r < min(c[0], d[0]) or max(c[0], d[0]) + r < min(a[0], b[0]) or
            max(a[1], b[1]) + r < min(c[1], d[1]) or max(c[1], d[1]) + r < min(a[1], b[1])):
        return False
    return _strecken_abstand(a, b, c, d) < r


def _im_vieleck(p, poly):
    drin = False
    for i in range(len(poly)):
        (x1, z1), (x2, z2) = poly[i], poly[i - 1]
        if (z1 > p[1]) != (z2 > p[1]) and p[0] < (x2 - x1) * (p[1] - z1) / ((z2 - z1) or 1e-12) + x1:
            drin = not drin
    return drin


def fahrzeug_rechteck(x, z, h, typ, rand=0.0):
    """Grundfläche eines abgestellten Fahrzeugs (Profil-Koordinaten, Kurs h wie SimLoad: 0 = zur Nase)."""
    vor, hin, b = MASSE.get(typ, (4.0, 4.0, 2.6))
    vor, hin, b = vor + rand, hin + rand, b + 2 * rand
    fx, fz = math.sin(math.radians(h)), -math.cos(math.radians(h))
    qx, qz = -fz, fx
    return [(x + fx * s + qx * q, z + fz * s + qz * q) for s, q in ((vor, b / 2), (vor, -b / 2), (-hin, -b / 2), (-hin, b / 2))]


def _strecke_trifft(a, b, poly, rand=0.0):
    """True, wenn die Strecke a–b das Vieleck berührt oder ihm näher als rand kommt."""
    if _im_vieleck(a, poly) or _im_vieleck(b, poly):
        return True
    r = max(rand, 1e-9)
    return any(_naeher(a, b, poly[i - 1], poly[i], r) for i in range(len(poly)))


class Strassen:
    """Wegenetz in Profil-Koordinaten ohne die Straßenteile, die dem Flugzeug (Umriss aus Rumpf, Flügeln und Leitwerk)
    näher als RAND_M kommen; die freien Enden einer solchen Straße bleiben nutzbar (_freie_enden). Depots werden einmal an ihre nahen Straßenknoten angebunden."""

    def __init__(self, netz, rahmen, box, umriss=None, karte=None):
        self.box = box
        self.karte = karte                              # hindernisse.Karte oder None
        self.strafen = {}                               # (a, b) → Strafmeter der Straße, erst bei Bedarf gerechnet
        self.parkend = {}                               # uid → Grundfläche der abgestellten Fahrzeuge (je Konfiguration)
        self.eigen = None                               # uid des Fahrzeugs, für das gerade gesucht wird
        self.zeitpunkt = 0                              # Stufe, zu der es ankommt bzw. abfährt (PHASE_STUFE)
        self.raster = False                             # Anschluss an die Straße über das freie Vorfeld suchen
        self.raster_merk = (None, None)                 # letztes Ergebnis von anschluesse_raster()
        self.vorfeld_ziel = None                        # Weg ohne Straße: Punkt des Profils, in dessen Nähe er enden soll
        self.gesperrt = None                            # Rasterzellen am eigenen Flugzeug
        self.warten_erlaubt = False                     # Abfahrt: gleichzeitig abfahrende Fahrzeuge nicht als Hindernis
        vielecke = [list(map(tuple, t)) for t in (umriss or {}).get("rumpf", []) + (umriss or {}).get("fluegel", [])]
        if not vielecke:                                # ohne Umriss: das Rechteck selbst ist das Hindernis
            vielecke = [[(box[0], box[2]), (box[1], box[2]), (box[1], box[3]), (box[0], box[3])]]
        self.vielecke = vielecke
        self.kisten = [((min(q[0] for q in p), max(q[0] for q in p), min(q[1] for q in p), max(q[1] for q in p)), p) for p in vielecke]
        self.alt_streift = {}                           # je Fahrzeug und Weg: so oft streift das Profil selbst
        self.p = {k: rahmen.profil(*ll) for k, ll in netz.knoten.items()}
        self.vor, self.rueck = {}, {}                   # id → [(nachbar, länge, gegenverkehr)]
        weit = (box[0] - RAND_M - 1, box[1] + RAND_M + 1, box[2] - RAND_M - 1, box[3] + RAND_M + 1)
        for a, b, beide in netz.kanten:
            if a not in self.p or b not in self.p:
                continue
            if _schneidet_rechteck(self.p[a], self.p[b], weit) and not self._frei(self.p[a], self.p[b]):
                stuecke = self._freie_enden(a, b)       # die Straße führt am oder unter dem Flugzeug durch
            else:
                stuecke = [(a, b)]
            for s, e in stuecke:
                l = math.dist(self.p[s], self.p[e])
                for u, v in ((s, e), (e, s)) if beide else ((s, e),):
                    self.vor.setdefault(u, []).append((v, l, beide))
                    self.rueck.setdefault(v, []).append((u, l, beide))
        self.im_netz = [k for k in self.p if k in self.vor or k in self.rueck]
        self.zwischen = []                              # Zwischenknoten der laufenden Suche
        self.mitte = ((box[0] + box[1]) / 2, (box[2] + box[3]) / 2)
        self.depots = []                                # (punkt, typen, [(knoten, abstand)])
        for la, lo, typen in netz.depots:
            punkt = rahmen.profil(la, lo)
            if math.dist(punkt, self.mitte) > DEPOT_MAX_M + DEPOT_ANSCHLUSS_MAX_M:
                continue
            nahe = [(k, math.dist(self.p[k], punkt)) for k in self.im_netz]
            nahe = [(k, d) for k, d in nahe if d <= DEPOT_ANSCHLUSS_MAX_M and self._frei(self.p[k], punkt)]
            if nahe:
                self.depots.append((punkt, typen, nahe))

    def _freie_enden(self, a, b):
        """Straße a–b, die dem Flugzeug zu nahe kommt (z. B. hinter dem Stand unter dem Heck durch): die freien Teile
        an beiden Enden als Stücke [(a, Schnitt), (Schnitt, b)]; der Teil am Flugzeug bleibt gesperrt."""
        pa, pb = self.p[a], self.p[b]
        l = math.dist(pa, pb)
        aus = []
        for ende in (0, 1):
            fest, ziel = (pa, pb) if ende == 0 else (pb, pa)
            weit = 0.0
            while weit + 1.0 < l:                       # meterweise vom Ende bis kurz vor das Flugzeug
                f0, f1 = weit / l, (weit + 1.0) / l
                q0 = (fest[0] + (ziel[0] - fest[0]) * f0, fest[1] + (ziel[1] - fest[1]) * f0)
                q1 = (fest[0] + (ziel[0] - fest[0]) * f1, fest[1] + (ziel[1] - fest[1]) * f1)
                if not self._frei(q0, q1):
                    break
                weit += 1.0
            if weit < STUECK_MIN_M:
                continue
            kid = f"{a}|{b}|{ende}"
            self.p[kid] = (fest[0] + (ziel[0] - fest[0]) * weit / l, fest[1] + (ziel[1] - fest[1]) * weit / l)
            aus.append((a, kid) if ende == 0 else (kid, b))
        return aus

    def _frei(self, a, b, ende_frei_m=0.0):
        """True, wenn die Strecke a–b dem Flugzeug nirgends näher als RAND_M kommt. ende_frei_m: die letzten Meter
        vor b zählen nicht (b selbst darf am Flugzeug liegen, etwa der Standplatz eines Kontaktfahrzeugs)."""
        if ende_frei_m > 0:
            l = math.dist(a, b)
            if l <= ende_frei_m:
                return True
            f = (l - ende_frei_m) / l
            b = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
        for poly in self.vielecke:
            if _im_vieleck(a, poly) or _im_vieleck(b, poly):
                return False
            for i in range(len(poly)):
                if _naeher(a, b, poly[i - 1], poly[i], RAND_M):
                    return False
        return True

    def anschluesse(self, punkt):
        """Anschlussstellen, von denen ein freies Verbindungsstück (≤ ANSCHLUSS_MAX_M) zu punkt führt: {id: Kosten}.
        Neben den Straßenknoten zählt auf jeder Straße der Punkt, der punkt am nächsten liegt; er wird als
        Zwischenknoten (id „@…“) in die Straße eingefügt und von anschluesse_entfernen() wieder herausgenommen."""
        aus = {}
        for k in self.im_netz:
            p = self.p[k]
            d = math.dist(p, punkt)
            if d <= ANSCHLUSS_MAX_M and self._verbindung_ok(p, punkt):
                aus[k] = d * ABSEITS_FAKTOR + self._strafe(p, punkt)
        gesehen = set()
        for a in list(self.vor):
            for b, l, beide in list(self.vor[a]):
                schluessel = (min(a, b), max(a, b)) if beide else (a, b)
                if schluessel in gesehen or str(a).startswith("@") or str(b).startswith("@") or l < 1.0:
                    continue
                gesehen.add(schluessel)
                (ax, az), (bx, bz) = self.p[a], self.p[b]
                t = ((punkt[0] - ax) * (bx - ax) + (punkt[1] - az) * (bz - az)) / (l * l)
                t = self._ins_band(ax, bx, t)          # nächster Punkt im Band vor/hinter dem eigenen Stand
                if t is None or t <= 0.02 or t >= 0.98:  # nahe an einem Knoten: der Knoten selbst zählt schon
                    continue
                q = (ax + t * (bx - ax), az + t * (bz - az))
                d = math.dist(q, punkt)
                if d > ANSCHLUSS_MAX_M or not self._verbindung_ok(q, punkt):
                    continue
                kid = self._zwischenknoten(a, b, l, beide, t)
                aus[kid] = d * ABSEITS_FAKTOR + self._strafe(q, punkt)
        return aus

    def _zwischenknoten(self, a, b, l, beide, t):
        """Fügt auf der Straße a–b (Länge l) an der Stelle t einen Knoten „@…“ ein (bis anschluesse_entfernen)."""
        (ax, az), (bx, bz) = self.p[a], self.p[b]
        kid = f"@{len(self.zwischen)}"
        self.zwischen.append((kid, a, b, beide))
        self.p[kid] = (ax + t * (bx - ax), az + t * (bz - az))
        la, lb = l * t, l * (1 - t)
        for u, v, m in ((a, kid, la), (kid, b, lb)) + (((b, kid, lb), (kid, a, la)) if beide else ()):
            self.vor.setdefault(u, []).append((v, m, beide))
            self.rueck.setdefault(v, []).append((u, m, beide))
        return kid

    def _ins_band(self, ax, bx, t):
        """Lage t (0…1) auf der Kante ax→bx auf den Teil beschränken, der quer im Band vor/hinter dem eigenen Stand
        liegt (Flugzeug-Rechteck ± BAND_M); None, wenn die Kante das Band nicht berührt."""
        lo, hi = self.box[0] - BAND_M, self.box[1] + BAND_M
        if abs(bx - ax) < 1e-9:
            return t if lo <= ax <= hi else None
        t1, t2 = sorted(((lo - ax) / (bx - ax), (hi - ax) / (bx - ax)))
        t1, t2 = max(t1, 0.0), min(t2, 1.0)
        return None if t1 > t2 else min(max(t, t1), t2)

    def _verbindung_ok(self, q, punkt):
        """Verbindungsstück Straße q → Nahbereich punkt: frei vom Flugzeug, vor/hinter dem eigenen Stand oder ohne
        Nachbarstand dazwischen, nicht durch abgestellte Fahrzeuge (außer dem eigenen)."""
        if not self._frei(q, punkt, ende_frei_m=6.0):
            return False
        if not self.box[0] - BAND_M <= q[0] <= self.box[1] + BAND_M:
            return False
        for uid, (poly, von, bis) in self.parkend.items():
            if uid == self.eigen or not von <= self.zeitpunkt <= bis:
                continue                                # selbst, oder steht zu dieser Zeit nicht da
            if self.warten_erlaubt and bis == self.zeitpunkt:
                continue                                # fährt in derselben Stufe ab: Warten genügt
            if _strecke_trifft(q, punkt, poly, FAHRZEUG_RAND_M):
                return False
        return True

    def _am_flugzeug(self):
        """Rasterzellen, die dem eigenen Flugzeug näher als RAND_M liegen (einmal je Stand)."""
        if self.gesperrt is None:
            n = int(RASTER_BIS_M / RASTER_M)
            weit = (self.box[0] - RAND_M, self.box[1] + RAND_M, self.box[2] - RAND_M, self.box[3] + RAND_M)
            ci, cj = (round(m / RASTER_M) for m in self.mitte)
            self.gesperrt = set()
            for i in range(ci - n, ci + n + 1):
                for j in range(cj - n, cj + n + 1):
                    q = (i * RASTER_M, j * RASTER_M)
                    if weit[0] <= q[0] <= weit[1] and weit[2] <= q[1] <= weit[3] and not self._frei(q, (q[0] + 0.01, q[1])):
                        self.gesperrt.add((i, j))
        return self.gesperrt

    def _parkende(self):
        """Grundflächen der Fahrzeuge, die zu dieser Zeit im Weg stehen (wie in _verbindung_ok)."""
        return [poly for uid, (poly, von, bis) in self.parkend.items() if uid != self.eigen
                and von <= self.zeitpunkt <= bis and not (self.warten_erlaubt and bis == self.zeitpunkt)]

    def anschluesse_raster(self, punkt):
        """Wie anschluesse(), aber um Hindernisse herum: ({Straßenknoten: Kosten}, Funktion Straßenknoten → Punkte von
        punkt zum Knoten). Auf jeder Straße zählt neben den Knoten die am günstigsten erreichbare Stelle. Sucht auf einem Raster über das freie Vorfeld; Hindernisse kosten dort wie auf der Straße."""
        merk = (punkt, self.eigen, self.zeitpunkt, self.warten_erlaubt, id(self.karte.hart))
        if merk == self.raster_merk[0]:                 # weitere Versuche am selben Punkt
            return self.raster_merk[1][0](), self.raster_merk[1][1]
        z = RASTER_M
        zu = set(self._am_flugzeug())
        parkend = self._parkende()
        for poly in parkend:
            xs, zs = [q[0] for q in poly], [q[1] for q in poly]
            for i in range(int((min(xs) - 2) / z) - 1, int((max(xs) + 2) / z) + 2):
                for j in range(int((min(zs) - 2) / z) - 1, int((max(zs) + 2) / z) + 2):
                    q = (i * z, j * z)
                    if _strecke_trifft(q, (q[0] + 0.01, q[1]), poly, FAHRZEUG_RAND_M):
                        zu.add((i, j))
        hart, weich, feld = self.karte.hart, self.karte.weich, H_FELD_M
        n = RASTER_BIS_M / z
        ci, cj = self.mitte[0] / z, self.mitte[1] / z
        s = (round(punkt[0] / z), round(punkt[1] / z))
        kosten, vorg, offen, fertig = {s: 0.0}, {s: None}, [(0.0, s)], set()
        while offen:
            c, q = heapq.heappop(offen)
            if q in fertig:
                continue
            fertig.add(q)
            if len(fertig) % 400 == 0:
                time.sleep(0.002)                       # X-Plane rechnet im selben Prozess
            for di, dj, l in ((1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
                              (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)):
                e = (q[0] + di, q[1] + dj)
                if e in fertig or abs(e[0] - ci) > n or abs(e[1] - cj) > n:
                    continue
                if e in zu and (q not in zu or math.dist(e, s) * z > RASTER_WEG_M):
                    continue                            # am Flugzeug nur das kurze Stück vom Halt weg
                f = (round(e[0] * z / feld), round(e[1] * z / feld))
                nc = c + l * z * (ABSEITS_FAKTOR + (STRAFE_HART if f in hart else STRAFE_WEICH if f in weich else 0.0))
                if nc < kosten.get(e, math.inf):
                    kosten[e], vorg[e] = nc, q
                    heapq.heappush(offen, (nc, e))

        def sicht(a, b):
            return self.karte.treffer(a, b)[0] == 0 and self._frei(a, b, 6.0) and \
                not any(_strecke_trifft(a, b, poly, FAHRZEUG_RAND_M) for poly in parkend)

        def anschliessen():
            start = {}
            for k in self.im_netz:
                q = (round(self.p[k][0] / z), round(self.p[k][1] / z))
                if q in kosten:
                    start[k] = kosten[q]
            gesehen = set()
            for a in list(self.vor):
                for b, l, beide in list(self.vor[a]):
                    s = (min(a, b), max(a, b)) if beide else (a, b)
                    if s in gesehen or str(a).startswith("@") or str(b).startswith("@") or l < 2 * ABSTAND_MIN_M:
                        continue
                    gesehen.add(s)
                    (ax, az), (bx, bz) = self.p[a], self.p[b]
                    n, best = int(l / 4.0), None
                    for i in range(1, n):
                        q = (round((ax + (bx - ax) * i / n) / z), round((az + (bz - az) * i / n) / z))
                        if q in kosten and (best is None or kosten[q] < best[0]):
                            best = (kosten[q], i / n)
                    if best:
                        start[self._zwischenknoten(a, b, l, beide, best[1])] = best[0]
            return start

        def weg(k):
            return weg_zu(self.p[k])

        def weg_zu(ziel):
            q, kette = (round(ziel[0] / z), round(ziel[1] / z)), []
            while q is not None:
                kette.append((q[0] * z, q[1] * z))
                q = vorg[q]
            kette = [ziel] + kette[1:-1] + [punkt]
            kette.reverse()                             # punkt … Straßenknoten, dann Ecken abkürzen
            aus, i = [], 0
            while i < len(kette) - 1:
                j = len(kette) - 1
                while j > i + 1 and not sicht(kette[i], kette[j]):
                    j -= 1
                aus.append(kette[j])
                i = j
            return aus
        self.raster_merk = (merk, (anschliessen, weg, kosten, weg_zu))
        return anschliessen(), weg

    def _weg_vorfeld(self, punkt, anfahrt, ohne):
        """Wie _weg(), aber ohne Straße: über das freie Vorfeld zur günstigsten freien Stelle nahe vorfeld_ziel."""
        self.anschluesse_raster(punkt)
        _, _, kosten, weg_zu = self.raster_merk[1]
        z, zu, hart, r = RASTER_M, self._am_flugzeug(), self.karte.hart, int(VORFELD_FREI_M / H_FELD_M)
        folge = []
        for q, c in kosten.items():
            p = (q[0] * z, q[1] * z)
            if q not in zu and _innen(p, self.mitte) and _abstand_rechteck(p[0], p[1], self.box) >= VORFELD_AB_M:
                folge.append((c + math.dist(p, self.vorfeld_ziel) * ABSEITS_FAKTOR, p))
        for _, p in sorted(folge):
            f = (round(p[0] / H_FELD_M), round(p[1] / H_FELD_M))
            if any(k[0] == "V" and math.dist(k[1:], p) < ABSTAND_MIN_M for k in ohne if isinstance(k, tuple)):
                continue
            if any((f[0] + i, f[1] + j) in hart for i in range(-r, r + 1, 2) for j in range(-r, r + 1, 2)):
                continue
            pts = weg_zu(p)
            pts = _ausduennen(_glaetten(pts[::-1] if anfahrt else pts, GLAETTEN_M), ABSTAND_MIN_M)
            return pts, "vorfeld", ("V",) + p
        return None

    def anschluesse_entfernen(self):
        """Nimmt die Zwischenknoten aus anschluesse() wieder aus dem Netz."""
        if not self.zwischen:
            return
        weg = {kid for kid, *_ in self.zwischen}
        for tab in (self.vor, self.rueck):
            for kid in weg:
                tab.pop(kid, None)
            for k in list(tab):
                tab[k] = [e for e in tab[k] if e[0] not in weg]
        for kid in weg:
            self.p.pop(kid, None)
        self.zwischen = []

    def _strafe(self, a, b):
        """Strafmeter für die Strecke a–b durch Hindernisse und über andere Stände."""
        if self.karte is None:
            return 0.0
        hart, weich = self.karte.treffer(a, b)
        return hart * STRAFE_HART + weich * STRAFE_WEICH

    def _kante(self, a, b):
        s = (a, b) if str(a) < str(b) else (b, a)
        w = self.strafen.get(s)
        if w is None:
            w = self._strafe(self.p[a], self.p[b])
            if not (str(a).startswith("@") or str(b).startswith("@")):     # Zwischenknoten gelten nur für eine Suche
                self.strafen[s] = w
        return w

    def unterm_flugzeug(self, pts):
        """Meter einer Punktfolge im Umriss des eigenen Flugzeugs."""
        m = 0.0
        for a, b in zip(pts, pts[1:]):
            n = max(1, int(math.dist(a, b)))
            for i in range(n):
                q = (a[0] + (b[0] - a[0]) * (i + 0.5) / n, a[1] + (b[1] - a[1]) * (i + 0.5) / n)
                if any(_im_vieleck(q, poly) for poly in self.vielecke):
                    m += math.dist(a, b) / n
        return m

    def am_flugzeug(self, linie, halb):
        """Punkte einer Fahrlinie, an denen ein Fahrzeug der halben Breite halb das eigene Flugzeug streift."""
        n = 0
        for x, z in linie:
            for (x0, x1, z0, z1), poly in self.kisten:
                if x0 - halb < x < x1 + halb and z0 - halb < z < z1 + halb and _strecke_trifft((x, z), (x + 0.01, z), poly, halb):
                    n += 1
                    break
        return n

    def unsauber(self, v, probe, teil, von, bis):
        """Abschnitte von … bis (die neu gebauten), in denen das Fahrzeug auf den wirklich gefahrenen Bögen kreiselt oder
        das Flugzeug streift. Geprüft mit dem geschätzten Wenderadius und mit Reserve."""
        halb = MASSE.get(v.get("type"), (4.0, 4.0, 2.6))[2] / 2
        neu, aus = dict(v, **{teil: probe}), set()
        for f in (1.0, RADIUS_RESERVE):
            alt = self.alt_streift.get((self.eigen, teil, f))
            if alt is None:                             # so viel streift schon der Weg des Profils (Halt am Flugzeug)
                alt = self.alt_streift[(self.eigen, teil, f)] = sum(self.am_flugzeug(l, halb) for _, l in fahrlinie(v, teil, f))
            weg = fahrlinie(neu, teil, f)
            streift = [self.am_flugzeug(l, halb) for _, l in weg]
            for i in range(max(0, von), min(bis, len(weg) - 1) + 1):
                if weg[i][0] > DREHUNG_MAX or streift[i] and sum(streift) > alt + 1:
                    aus.add(i)
        return sorted(aus)

    def schaden(self, pts):
        """(Meter durch Hindernisse, Meter über andere Stände) einer Punktfolge; bis HART_FREI_M gilt als frei."""
        if self.karte is None or len(pts) < 2:
            return 0.0, 0.0
        hart, weich = self.karte.linie(pts)
        return (hart if hart > HART_FREI_M else 0.0), weich

    def _dijkstra(self, start, nachbarn):
        """({Knoten: Weglänge}, Vorgänger) des günstigsten Wegs; günstig = Länge + Strafmeter, die Länge zählt allein."""
        kosten, vorg, offen = dict(start), {k: None for k in start}, [(c, k) for k, c in start.items()]
        dist = {k: math.dist(self.p[k], self.ziel) * ABSEITS_FAKTOR for k in start}
        heapq.heapify(offen)
        while offen:
            c, k = heapq.heappop(offen)
            if c > kosten.get(k, math.inf):
                continue
            for n, l, _ in nachbarn.get(k, ()):
                nc = c + l + self._kante(k, n)
                if nc < kosten.get(n, math.inf):
                    kosten[n], dist[n], vorg[n] = nc, dist[k] + l, k
                    heapq.heappush(offen, (nc, n))
        return dist, vorg

    def _herkunft(self, dist, typ):
        """Ziel bzw. Herkunft im Netz: (Knoten, Depot-Punkt oder None, Weglänge). Depot des Typs, sonst Fernpunkt."""
        gesucht = set(TYPEN.get(typ, ()))
        beste = None
        if gesucht:
            for punkt, typen, nahe in self.depots:
                if not (typen & gesucht):
                    continue
                for k, d in nahe:
                    if k in dist and dist[k] + d <= DEPOT_MAX_M and (beste is None or dist[k] + d < beste[2]):
                        beste = (k, punkt, dist[k] + d)
        if beste:
            return beste
        fern = [(math.dist(self.p[k], self.mitte), k) for k, kd in dist.items() if FERN_M <= kd <= FERN_BIS_M]
        if not fern:                                    # lange Straßenstücke: erster Knoten jenseits von FERN_M
            weiter = [(kd, k) for k, kd in dist.items() if kd > FERN_BIS_M and not str(k).startswith("@")]
            fern = [(0.0, min(weiter)[1])] if weiter else []
        if fern:
            k = max(fern)[1]
            return k, None, dist[k]
        return None

    def weg(self, punkt, typ, anfahrt, ohne=()):
        """Weg zwischen Herkunft/Ziel und punkt (Anschluss an den Nahbereich) als Profil-Punktfolge in Fahrtrichtung:
        Anfahrt = Herkunft … punkt (ohne punkt), Abfahrt = (ohne punkt) … Ziel. Liefert (Punkte, Depot ja/nein,
        Anschlussknoten) oder None. ohne: Anschlussknoten, die nicht genommen werden dürfen."""
        try:
            return self._weg(punkt, typ, anfahrt, ohne)
        finally:
            self.anschluesse_entfernen()

    def _weg(self, punkt, typ, anfahrt, ohne):
        if self.vorfeld_ziel is not None:
            return self._weg_vorfeld(punkt, anfahrt, ohne)
        kosten, umweg = self.anschluesse_raster(punkt) if self.raster else (self.anschluesse(punkt), None)
        start = {k: c for k, c in kosten.items()
                 if k not in ohne and ("@", round(self.p[k][0], 1), round(self.p[k][1], 1)) not in ohne}
        if not start:
            return None
        self.ziel = punkt
        # Anfahrt: rückwärts vom Anschluss suchen (über die Gegenrichtung der Kanten), Abfahrt: vorwärts
        dist, vorg = self._dijkstra(start, self.rueck if anfahrt else self.vor)
        h = self._herkunft(dist, typ)
        if h is None:
            return None
        k, depot, _ = h
        kette = []                                      # vom Herkunftsknoten bis zum Anschlussknoten
        while k is not None:
            kette.append(k)
            k = vorg[k]
        if not anfahrt:
            kette.reverse()                             # Abfahrt: Anschluss … Zielknoten
        pts = [self.p[k] for k in kette]
        beide = []
        for a, b in zip(kette, kette[1:]):
            beide.append(any(n == b and g for n, _, g in self.vor.get(a, ())))
        if anfahrt:
            # kette läuft Herkunft → Anschluss; die Kanten wurden rückwärts gefunden, die Folge ist schon richtig
            pts = _rechts_versetzen(pts, beide, SPUR_M)
            if depot:
                pts = [depot] + pts
            if umweg:
                pts = pts[:-1] + umweg(kette[-1])[::-1]
        else:
            pts = _rechts_versetzen(pts, beide, SPUR_M)
            if depot:
                pts = pts + [depot]
            if umweg:
                pts = umweg(kette[0]) + pts[1:]
        pts = _abschneiden(pts, self.mitte, anfahrt)
        if not pts:
            return None
        pts = _ausduennen(_glaetten(pts, GLAETTEN_M), ABSTAND_MIN_M)
        k_an = kette[-1] if anfahrt else kette[0]
        k_an = ("@", round(self.p[k_an][0], 1), round(self.p[k_an][1], 1)) if str(k_an).startswith("@") else k_an
        return pts, (depot is not None), k_an


# ------------------------------------------------------------------------------------------- Schleifenprüfung

# Wenderadien je Fahrzeugtyp in Metern. SimLoad nennt sie nur im Editor (Katalog des Plugins); Catering 7 m ist dort
# abgelesen, die übrigen sind geschätzt (wie im Prüfwerkzeug entwicklung/pfad_engine.js).
# Bus: mehr als 10,5 m (Vagar 27.12.2026: Schleife durch die Tragfläche bei 10,5 m Platz), hier mit Reserve.
RADIUS = {"belt": 5, "belt_manual": 5, "catering": 7, "bagcart": 4, "water": 6, "lav": 6, "fuel_small": 7, "fuel": 7,
          "gpu": 3, "stairs": 6, "pmr": 6, "cleaning": 5, "bus": 14, "loader": 8, "uld": 7}
RADIUS_RESERVE = 1.35        # zweite Prüfung mit größerem Radius, weil die Werte geschätzt sind
DREHUNG_MAX = 170.0          # mehr Drehung in einem neu gebauten Abschnitt ist Kreiseln
TAU = 2 * math.pi


def _modt(a):
    return a % TAU


def _schritt(q, art, t):
    if art == "L":
        return (q[0] + math.sin(q[2] + t) - math.sin(q[2]), q[1] - math.cos(q[2] + t) + math.cos(q[2]), q[2] + t)
    if art == "R":
        return (q[0] - math.sin(q[2] - t) + math.sin(q[2]), q[1] + math.cos(q[2] - t) - math.cos(q[2]), q[2] - t)
    return (q[0] + math.cos(q[2]) * t, q[1] + math.sin(q[2]) * t, q[2])


def _dubins(q0, q1, rho):
    """Kürzester Dubins-Weg wie in SimLoads Editor: (Länge, Drehung in Bogenmaß, Bogenfolge, Bogenmaße) oder None."""
    dx, dy = q1[0] - q0[0], q1[1] - q0[1]
    D = math.hypot(dx, dy)
    d = D / rho
    th = _modt(math.atan2(dy, dx)) if D > 1e-9 else 0.0
    a, b = _modt(q0[2] - th), _modt(q1[2] - th)
    sa, sb, ca, cb, cab, d2 = math.sin(a), math.sin(b), math.cos(a), math.cos(b), math.cos(a - b), d * d
    kand = []
    ps = 2 + d2 - 2 * cab + 2 * d * (sa - sb)
    if ps >= 0:
        t1 = math.atan2(cb - ca, d + sa - sb)
        kand.append(("LSL", (_modt(t1 - a), math.sqrt(ps), _modt(b - t1))))
    ps = 2 + d2 - 2 * cab + 2 * d * (sb - sa)
    if ps >= 0:
        t2 = math.atan2(ca - cb, d - sa + sb)
        kand.append(("RSR", (_modt(a - t2), math.sqrt(ps), _modt(t2 - b))))
    ps = -2 + d2 + 2 * cab + 2 * d * (sa + sb)
    if ps >= 0:
        p3 = math.sqrt(ps)
        t3 = math.atan2(-ca - cb, d + sa + sb) - math.atan2(-2, p3)
        kand.append(("LSR", (_modt(t3 - a), p3, _modt(t3 - _modt(b)))))
    ps = -2 + d2 + 2 * cab - 2 * d * (sa + sb)
    if ps >= 0:
        p4 = math.sqrt(ps)
        t4 = math.atan2(ca + cb, d - sa - sb) - math.atan2(2, p4)
        kand.append(("RSL", (_modt(a - t4), p4, _modt(b - t4))))
    tmp = (6 - d2 + 2 * cab + 2 * d * (sa - sb)) / 8
    if abs(tmp) <= 1:
        ph = math.atan2(ca - cb, d - sa + sb)
        pp = _modt(TAU - math.acos(tmp))
        tt = _modt(a - ph + _modt(pp / 2))
        kand.append(("RLR", (tt, pp, _modt(a - b - tt + _modt(pp)))))
    tmp = (6 - d2 + 2 * cab + 2 * d * (sb - sa)) / 8
    if abs(tmp) <= 1:
        ph2 = math.atan2(ca - cb, d + sa - sb)
        pp2 = _modt(TAU - math.acos(tmp))
        tt2 = _modt(-a - ph2 + pp2 / 2)
        kand.append(("LRL", (tt2, pp2, _modt(_modt(b) - a - tt2 + _modt(pp2)))))
    beste = None
    for w, p in kand:
        q = (0.0, 0.0, q0[2])
        for k in range(3):
            q = _schritt(q, w[k], p[k])
        if math.hypot(q0[0] + q[0] * rho - q1[0], q0[1] + q[1] * rho - q1[1]) > 0.05 * max(1, rho):
            continue
        laenge = sum(p) * rho
        if beste is None or laenge < beste[0]:
            beste = (laenge, (p[0] + p[2]) if w[1] == "S" else sum(p), w, p)
    return beste


def _kurse(v, teil):
    """(Punkte, Rückwärts-Angaben, Kurse) eines Wegs; Kurs an den Punkten wie im Editor: fest am Standplatz, von Hand
    gesetzt oder Mittel aus ein- und ausgehender Richtung. None, wenn der Weg unvollständig ist."""
    r = v[teil]
    knoten, rueck = r["nodes"], [bool(s.get("reverse")) for s in r["segments"]]
    if not knoten or len(rueck) != len(knoten):
        return None
    f = {"x": v["pos"]["x"], "z": v["pos"]["z"]}
    pts = knoten + [f] if teil == "arrival" else [f] + knoten
    n, fi = len(rueck), (len(rueck) if teil == "arrival" else 0)
    kurse = []
    for k, p in enumerate(pts):
        if k == fi:
            kurse.append(v["pos"].get("h", 0.0))
            continue
        if isinstance(p.get("hdg"), (int, float)):
            kurse.append(p["hdg"])
            continue
        sx = sz = 0.0
        for (ax, az, bx, bz, rv) in ([(pts[k - 1]["x"], pts[k - 1]["z"], p["x"], p["z"], rueck[k - 1])] if k > 0 else []) + \
                ([(p["x"], p["z"], pts[k + 1]["x"], pts[k + 1]["z"], rueck[k])] if k < n else []):
            l = math.hypot(bx - ax, bz - az)
            if l > 1e-6:
                s = -1 if rv else 1
                sx += (bx - ax) / l * s
                sz += (bz - az) / l * s
        kurse.append((math.degrees(math.atan2(sx, -sz)) + 360) % 360)
    return pts, rueck, kurse


def _bogenrichtung(h, rueck):
    return math.radians(90 - (h + (180 if rueck else 0)))


def fahrlinie(v, teil, faktor=1.0):
    """Je Abschnitt (Drehung in Grad, Punkte im Meterabstand) auf den Bögen, die SimLoad wirklich fährt. faktor
    vergrößert den Wenderadius, weil die Radien geschätzt sind."""
    k = _kurse(v, teil)
    if k is None:
        return []
    pts, rueck, kurse = k
    rho, aus = RADIUS.get(v.get("type"), 6) * faktor, []
    for A, B, ka, kb, rv in zip(pts, pts[1:], kurse, kurse[1:], rueck):
        q = (A["x"], -A["z"], _bogenrichtung(ka, rv))
        db = _dubins(q, (B["x"], -B["z"], _bogenrichtung(kb, rv)), rho)
        linie = [(A["x"], A["z"])]
        if db:
            for art, t in zip(db[2], db[3]):
                n = max(1, int(t * rho))
                for _ in range(n):
                    d = _schritt((0.0, 0.0, q[2]), art, t / n)
                    q = (q[0] + d[0] * rho, q[1] + d[1] * rho, d[2])
                    linie.append((q[0], -q[1]))
        linie.append((B["x"], B["z"]))
        aus.append((math.degrees(db[1]) if db else 360.0, linie))
    return aus


def schleifen(v, teil):
    """Abschnittsnummern einer Anfahrt bzw. Abfahrt, in denen SimLoad eine Schleife fährt."""
    k = _kurse(v, teil)
    if k is None:
        return []
    pts, rueck, kurse = k
    n = len(rueck)
    rho = RADIUS.get(v.get("type"), 6)
    aus = []
    for i in range(n):
        A, B, rv = pts[i], pts[i + 1], rueck[i]
        db = _dubins((A["x"], -A["z"], _bogenrichtung(kurse[i], rv)), (B["x"], -B["z"], _bogenrichtung(kurse[i + 1], rv)), rho)
        sehne = math.hypot(B["x"] - A["x"], B["z"] - A["z"])
        if db is None or db[1] > 4.4 or db[0] > sehne + 2.6 * math.pi * rho:
            aus.append(i)
    return aus


# ------------------------------------------------------------------------------------------- Profil umbauen

VERSUCHE = 8                 # so oft wird bei Schleifen ein Punkt entfernt oder ein anderer Anschluss genommen


def _nah(x, z, box):
    return _abstand_rechteck(x, z, box) <= NAH_M


def _teil_bauen(v, teil, strassen, box):
    """Anfahrt bzw. Abfahrt bauen (siehe _teil_bauen_einmal); bei der Abfahrt, wenn nötig, ein zweiter Versuch, in
    dem gleichzeitig abfahrende Fahrzeuge nicht stören und das Fahrzeug dafür WARTEN_S am ersten Abfahrtspunkt hält."""
    von, bis = _stufen(v)
    strassen.zeitpunkt = von if teil == "arrival" else bis
    strassen.warten_erlaubt = False
    b = _teil_bauen_einmal(v, teil, strassen, box)
    if b is not None or teil == "arrival":
        return b
    strassen.warten_erlaubt = True
    try:
        b = _teil_bauen_einmal(v, teil, strassen, box)
    finally:
        strassen.warten_erlaubt = False
    if b is not None and b[0]["nodes"]:
        b[0]["nodes"][0]["stop_s"] = max(WARTEN_S, b[0]["nodes"][0].get("stop_s") or 0)
        b = (b[0], b[1], True)
    return b


def _teil_bauen_einmal(v, teil, strassen, box):
    """Neue Anfahrt bzw. Abfahrt (route-dict) ohne Schleifen oder None. Zuerst mit allen Profilpunkten im
    Nahbereich; führt das zu Schleifen (etwa weil der Profilweg seitlich wegführt, die Straße aber vor dem Stand
    liegt), wird früher angeschlossen (steht dort noch etwas im Weg, zusätzlich mit kürzerem letztem Stück, KURZ): bei der Abfahrt nach weniger Nahbereichspunkten (mindestens dem ersten, dem
    Wegsetzen vom Flugzeug), bei der Anfahrt an einen späteren (mindestens den letzten vor dem Halt)."""
    r = v.get(teil) or {}
    knoten, abschnitte = list(r.get("nodes") or []), list(r.get("segments") or [])
    if len(abschnitte) != len(knoten) or not v.get("pos"):
        return None
    if teil == "arrival":
        k = 0                                           # erster Punkt im Nahbereich
        while k < len(knoten) and not _nah(knoten[k]["x"], knoten[k]["z"], box):
            k += 1
        schnitte = range(k, max(len(knoten) - 1, k) + 1)
    else:
        k = 0                                           # Punkte im Nahbereich am Anfang der Abfahrt
        while k < len(knoten) and _nah(knoten[k]["x"], knoten[k]["z"], box):
            k += 1
        schnitte = range(k, min(k, 1) - 1, -1)
    beste = None
    versuche = [(knoten, abschnitte, kk) for kk in schnitte]
    if strassen.karte is not None and knoten:           # nur der Punkt am Halt, näher herangerückt
        i = len(knoten) - 1 if teil == "arrival" else 0
        for f in KURZ:
            n = dict(knoten[i], x=round(v["pos"]["x"] + (knoten[i]["x"] - v["pos"]["x"]) * f, 2),
                     z=round(v["pos"]["z"] + (knoten[i]["z"] - v["pos"]["z"]) * f, 2))
            versuche.append(([n], [abschnitte[i]], 0 if teil == "arrival" else 1))
    for kn, ab, kk in versuche:
        b = _teil_bauen_ab(v, teil, strassen, kn, ab, kk)
        if b is None:
            continue
        s = strassen.schaden(_punkte(v, b[0], teil))
        if beste is None or s[0] < beste[0]:
            beste = (s[0], b)
        if s[0] == 0:
            break
    if strassen.karte is not None and (beste is None or beste[0]) and strassen.schaden(_punkte(v, r, teil))[0]:
        rumpf = strassen.unterm_flugzeug(_punkte(v, r, teil)) + 1       # nicht mehr als im Profil unterm Flugzeug durch
        weit = knoten[0 if teil == "arrival" else -1] if knoten else v["pos"]
        # um die Hindernisse herum: erst zur Straße, sonst ohne Straße über das freie Vorfeld
        for ziel in (None, (weit["x"], weit["z"])):
            strassen.raster, strassen.vorfeld_ziel = True, ziel
            try:
                for kn, ab, kk in versuche:
                    b = _teil_bauen_ab(v, teil, strassen, kn, ab, kk)
                    if b and strassen.unterm_flugzeug(_punkte(v, b[0], teil)) > rumpf:
                        b = None
                    s = strassen.schaden(_punkte(v, b[0], teil))[0] if b else math.inf
                    if b and (beste is None or s < beste[0]):
                        beste = (s, b)
                    if s == 0:
                        break
            finally:
                strassen.raster, strassen.vorfeld_ziel = False, None
            if beste and beste[0] == 0:
                break
    if beste is None or beste[0] and strassen.schaden(_punkte(v, r, teil))[0] <= beste[0]:
        return None                                     # kein Weg, oder der Profilweg streift weniger
    return beste[1]


def _punkte(v, r, teil):
    """Fahrlinie eines Wegs als Punktfolge ohne die Punkte dicht am Flugzeug, die ohnehin feststehen."""
    pts = [(n["x"], n["z"]) for n in r.get("nodes") or []]
    ende = (v["pos"]["x"], v["pos"]["z"])
    return pts + [ende] if teil == "arrival" else [ende] + pts


def _teil_bauen_ab(v, teil, strassen, knoten, abschnitte, k):
    """Wie _teil_bauen_einmal, Anschluss an Profilpunkt k: Anfahrt = Straße … knoten[k:], Abfahrt = knoten[:k] …
    Straße. Bei einer Schleife im neuen Teil wird der Straßenpunkt daran entfernt; liegt sie am Anschluss, wird ein
    anderer Anschlussknoten versucht."""
    ende = (v["pos"]["x"], v["pos"]["z"])
    anfahrt = teil == "arrival"
    if anfahrt:
        anschluss = (knoten[k]["x"], knoten[k]["z"]) if k < len(knoten) else ende
    else:
        anschluss = (knoten[k - 1]["x"], knoten[k - 1]["z"]) if k else ende
    ohne, beste = set(), None
    for _ in range(VERSUCHE):
        w = strassen.weg(anschluss, v.get("type"), anfahrt, ohne)
        if not w:
            break
        pts, depot, knoten_an = w
        weg_pts = list(pts)
        for _ in range(VERSUCHE):
            neu = [{"x": round(x, 2), "z": round(z, 2)} for x, z in weg_pts]
            if anfahrt:
                if knoten and knoten[0].get("stop_s"):  # Wartezeit am Einstieg bleibt
                    neu[0]["stop_s"] = knoten[0]["stop_s"]
                probe = {"nodes": neu + knoten[k:], "segments": [{"reverse": False} for _ in neu] + abschnitte[k:]}
                erste_neue, letzte_neue = 0, len(neu) - 1      # Abschnitt i führt von Punkt i nach i+1
            else:
                probe = {"nodes": knoten[:k] + neu, "segments": abschnitte[:k] + [{"reverse": False} for _ in neu]}
                erste_neue, letzte_neue = k + 1, k + len(neu) - 1   # Abschnitt i führt zu Punkt i
            m = len(neu)
            von, bis = (0, m) if anfahrt else (k - 1, k + m - 1)
            fehler = schleifen(dict(v, **{teil: probe}), teil) or strassen.unsauber(v, probe, teil, von, bis)
            j = m if anfahrt else k - 1                  # Profilpunkt am Anschluss: sein Kurs passte zum alten Nachbarpunkt
            if fehler and 0 <= j < len(probe["nodes"]) and "hdg" in probe["nodes"][j]:
                frei = dict(probe, nodes=[{a: b for a, b in q.items() if a != "hdg"} if i == j else q for i, q in enumerate(probe["nodes"])])
                f2 = schleifen(dict(v, **{teil: frei}), teil) or strassen.unsauber(v, frei, teil, von, bis)
                if not f2 or len(f2) < len(fehler):
                    probe, fehler = frei, f2
            if not fehler:
                s = strassen.schaden(_punkte(v, probe, teil))
                s = s[0] * STRAFE_HART + s[1] * STRAFE_WEICH, s[0]
                if beste is None or s[0] < beste[0]:
                    beste = (s[0], (probe, depot))
                if s[1] == 0:                           # frei von Hindernissen
                    return beste[1]
                break
            i = fehler[0]
            # Punkt, der entfernt werden darf: Straßenpunkte, nicht Einstieg/Ausstieg (Depot oder Fernpunkt)
            if anfahrt:
                kandidat = i + 1 if 0 < i + 1 <= letzte_neue else (i if 0 < i <= letzte_neue else None)
            else:
                j = i - k                                # Index in neu für den Zielpunkt von Abschnitt i
                kandidat = j if 0 <= j < len(neu) - 1 else None
            if kandidat is None or len(weg_pts) <= 2:
                break
            del weg_pts[kandidat]
        ohne.add(knoten_an)
    return beste[1] if beste else None


def _rechtecke_treffen(a, b):
    """True, wenn sich zwei Rechtecke überdecken (Trennachsen)."""
    for poly in (a, b):
        for i in range(4):
            nx, nz = poly[i][1] - poly[i - 1][1], poly[i - 1][0] - poly[i][0]
            pa, pb = [x * nx + z * nz for x, z in a], [x * nx + z * nz for x, z in b]
            if max(pa) <= min(pb) or max(pb) <= min(pa):
                return False
    return True


def _streift_nachbarn(v, teil, flaechen):
    """Zahl der Lagen (etwa jeden Meter), in denen das Fahrzeug mit seiner ganzen Breite eine der Flächen berührt."""
    k = _kurse(v, teil)
    if k is None:
        return 0
    zahl = 0
    for rueck, (_, linie) in zip(k[1], fahrlinie(v, teil)):
        for p, q in zip(linie, linie[1:]):
            dx, dz = q[0] - p[0], q[1] - p[1]
            l = math.hypot(dx, dz)
            if l < 1e-3:
                continue
            h = math.degrees(math.atan2(dx, -dz)) + (180 if rueck else 0)
            n = max(1, int(l))
            for t in range(n + 1):
                r = fahrzeug_rechteck(p[0] + dx * t / n, p[1] + dz * t / n, h, v.get("type"))
                zahl += any(_rechtecke_treffen(r, f) for f in flaechen)
    return zahl


def fahrzeug_umbauen(v, strassen, box):
    """Neue Anfahrt und Abfahrt für ein Fahrzeug (dict aus dem Profil, wird verändert). Liefert (anfahrt, abfahrt)
    mit je "depot", "strasse", "vorfeld" oder "profil" (unverändert: schon frei, oder kein besserer Weg gefunden)."""
    ergebnis = []
    for teil in ("arrival", "departure"):
        b = _teil_bauen(v, teil, strassen, box)
        if b is not None and v.get("type") in GEGENSEITIG:       # Treppen und Busse nicht durcheinander hindurch
            fl = [f for uid, f in getattr(strassen, "treppen_busse", {}).items() if uid != v.get("uid")]
            if fl and _streift_nachbarn(dict(v, **{teil: b[0]}), teil, fl) > _streift_nachbarn(v, teil, fl):
                b = None
        if b is None:
            ergebnis.append("profil")
            continue
        v[teil], depot = b[0], b[1]
        ergebnis.append((depot if depot == "vorfeld" else "depot" if depot else "strasse") + ("+warten" if len(b) > 2 else ""))
    return tuple(ergebnis)


def _stufen(v):
    """(erste, letzte) Stufe, in der das Fahrzeug am Stand steht; ohne bekannte Phasen die ganze Abfertigung."""
    s = [PHASE_STUFE[p] for p in v.get("phases") or [] if p in PHASE_STUFE]
    return (min(s), max(s)) if s else (0, 3)


def weg_erlaubt(strassen):
    """Prüfung für entzerren(): Ein neuer Wartepunkt darf nicht aus SimLoads Reichweite führen und den Weg weder näher ans
    eigene Flugzeug noch durch Hindernisse oder über andere Stände bringen, als er vorher schon ging."""
    def werte(v, teil):
        linie = [p for _, l in fahrlinie(v, teil) for p in l]
        halb = MASSE.get(v.get("type"), (4.0, 4.0, 2.6))[2] / 2
        return (strassen.am_flugzeug(linie, halb), strassen.unterm_flugzeug(linie)) + strassen.schaden(linie)

    def erlaubt(v, teil, weg):
        if not all(_innen((n["x"], n["z"]), strassen.mitte) for n in weg["nodes"]):
            return False
        alt, neu = werte(v, teil), werte(dict(v, **{teil: weg}), teil)
        return neu[0] <= alt[0] and all(n <= a + HART_FREI_M for a, n in zip(alt[1:], neu[1:]))
    return erlaubt


def _entzerrt(cfg, strassen):
    """Aufstellung mit Wartezeiten gegen Berührungen der Fahrzeuge untereinander und (Sekunden vorher, nachher);
    geht dabei etwas schief, bleibt die Aufstellung, wie sie ist."""
    try:
        try:
            from . import entzerren as E
        except ImportError:
            import entzerren as E
        neu = copy.deepcopy(cfg)
        vorher, nachher = E.entzerren(neu, weg_erlaubt(strassen))
        return (neu if nachher < vorher else cfg), (vorher, min(vorher, nachher))
    except Exception as e:
        return cfg, f"nicht gerechnet ({type(e).__name__}: {e})"


def profil_umbauen(profil, netz, rahmen, box, umriss=None, karte=None):
    """Kopie des Profils mit Wegen aus dem Netz für alle Konfigurationen (remote, gate, jetway) und ein Bericht
    {konfig: {uid: (typ, anfahrt, abfahrt), ENTZERRT: (Sekunden Berührung vorher, nachher)}}."""
    neu = copy.deepcopy(profil)
    strassen = Strassen(netz, rahmen, box, umriss, karte)
    bericht = {}
    for name in list(neu.get("configs") or {}):
        cfg = neu["configs"][name]
        bericht[name] = {}
        if karte is not None:                           # eigene Brücke je nach Abfertigungsart
            karte.konfig(name)
            strassen.strafen = {}
        strassen.alt_streift = {}
        strassen.parkend = {v.get("uid"): (fahrzeug_rechteck(v["pos"]["x"], v["pos"]["z"], v["pos"].get("h", 0.0),
                                                             v.get("type")),) + _stufen(v)
                            for v in cfg.get("vehicles") or [] if v.get("pos") and not v.get("hidden")}
        strassen.treppen_busse = {v.get("uid"): strassen.parkend[v.get("uid")][0] for v in cfg.get("vehicles") or []
                                  if v.get("type") in GEGENSEITIG and v.get("uid") in strassen.parkend}
        for v in cfg.get("vehicles") or []:
            if v.get("type") in OHNE or v.get("hidden"):
                continue
            strassen.eigen = v.get("uid")
            bericht[name][v.get("uid")] = (v.get("type"),) + fahrzeug_umbauen(v, strassen, box)
        neu["configs"][name], bericht[name][ENTZERRT] = _entzerrt(cfg, strassen)
    return neu, bericht


def hindernis_meter(profil, konfig, karte):
    """Meter aller Wege einer Konfiguration durch Hindernisse (für Log und Prüfwerkzeug)."""
    summe = 0.0
    karte.konfig(konfig)
    for v in ((profil.get("configs") or {}).get(konfig) or {}).get("vehicles") or []:
        if v.get("hidden") or v.get("type") in OHNE or not v.get("pos"):
            continue
        for teil in ("arrival", "departure"):
            summe += karte.linie(_punkte(v, v.get(teil) or {}, teil))[0]
    return summe


def bericht_text(bericht, konfig):
    """Kurzfassung für das Log: „gate: 9 Depot, 2 Straße, 1 Profil“ (je Anfahrt und Abfahrt gezählt)."""
    z = {"depot": 0, "strasse": 0, "vorfeld": 0, "profil": 0}
    warten = 0
    fahrzeuge = dict(bericht.get(konfig) or {})
    entzerrt = fahrzeuge.pop(ENTZERRT, None)
    for _typ, an, ab in fahrzeuge.values():
        for e in (an, ab):
            z[e.split("+")[0]] += 1
            warten += e.endswith("+warten")
    text = f"{konfig}: {z['depot']} Depot, {z['strasse']} Straße, {z['vorfeld']} freies Vorfeld, {z['profil']} wie im Profil"
    text += f", {warten} mit {WARTEN_S} s Warten" if warten else ""
    if isinstance(entzerrt, str):
        return text + ", Entzerren " + entzerrt
    return text + (f", Berührungen untereinander {entzerrt[0]:.0f} → {entzerrt[1]:.0f} s" if entzerrt and entzerrt[0] else "")


def nase_aus_log(log_text, acf_datei):
    """Letzte SimLoad-Angabe „Aircraft: <acf> … nose N m ahead of the position“ für diese .acf, sonst None."""
    m = None
    for m in re.finditer(r"\[SLM\] Aircraft: " + re.escape(acf_datei) + r" .*?nose (-?[\d.]+) m ahead", log_text):
        pass
    return float(m.group(1)) if m else None


def nase_aus_acf(acf, nase_ft):
    """Dieselbe Angabe aus der .acf: Schwerpunkt minus Nase (stimmt mit SimLoads Meldung für 757-200, A320, A321, Zibo
    und E145 überein, geprüft 2026-12-27). None, wenn die Datei keinen Schwerpunkt nennt."""
    try:
        with open(acf, encoding="latin-1", errors="replace") as f:
            m = re.search(r"^P acf/_cgZ (\S+)", f.read(), re.M)
        return (float(m.group(1)) - nase_ft) * FT if m else None
    except (OSError, ValueError):
        return None
