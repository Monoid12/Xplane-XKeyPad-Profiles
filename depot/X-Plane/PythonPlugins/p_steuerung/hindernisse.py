"""Hindernisse rund um den Stand für die Wege-Brücke (wege.py): was SimLoad-Fahrzeuge nicht durchfahren sollen.

Fünf Quellen, alles in Profil-Koordinaten (x quer, z längs ab der Nase, siehe wege.Rahmen):
  * Szenerie: Objekte und Fassaden aus den DSF-Kacheln der eingeschalteten Pakete (Reihenfolge und Ausschlusszonen wie
    in X-Plane). Ein Modell zählt nur dort, wo es in Fahrzeughöhe (BODEN_M bis FAHRZEUG_M) etwas hat: Dächer, Brücken
    und Vordächer lassen sich also unterfahren, aufgemalte Flächen stören nicht.
  * Fluggastbrücken, in Ruhelage und voller Länge und bis BRUECKE_M Höhe: X-Planes eigene (Fassade aus Drehturm …
    Kabine), SAM-Brücken (Ruhelage aus sam.xml) und als Modell gebaute (bewegte Teile in Ruhelage). Die eigene Brücke
    zählt bei der Abfertigung mit Brücke („jetway“) zusätzlich angedockt, vom Drehturm bis an die Tür. Eigene ist
    die, deren nächste Stelle den Türen des eigenen Flugzeugs näher liegt als den Türen auf jedem anderen Stand.
  * Andere Flugzeuge am Boden (VATSIM, KI): Ort, Richtung und Spannweite aus X-Planes TCAS-Zielen (liefert slm.py).
  * Zusatzleben umgebauter Flughäfen (betrieb.txt im Paket, aufgestellt von PI_P_Betrieb): alle Einträge außer den
    fahrenden. Die Fläche ums stehende eigene Flugzeug räumt PI_P_Betrieb selbst (BETRIEB_FREI), dort zählt nichts.
  * Andere Stände der apt.dat (1300, Größe aus 1301): „weich“, sie werden nur gemieden, wenn es anders geht.

Ergebnis: Karte mit zwei Mengen gesperrter Rasterfelder (hart, weich), schon um die halbe Fahrzeugbreite verbreitert.
Läuft ohne X-Plane und nur im Hintergrundfaden: PAUSE_S gibt X-Plane zwischendurch die Rechenzeit zurück.
Modelle liegen vermessen in einem Zwischenspeicher (Ordner), dessen Einträge an Größe und Änderungszeit hängen.
"""
import glob
import hashlib
import json
import math
import os
import re
import struct
import subprocess
import time

UMKREIS_M = 170.0            # weiter führt SimLoad kein Fahrzeug (wege.GRENZE_*)
BODEN_M, FAHRZEUG_M = 0.4, 3.2   # Höhenband, in dem ein Teil im Weg steht
BRUECKE_M = 6.5              # so weit hinauf zählen Fluggastbrücken
BRUECKE_BREIT_M = 3.5        # Breite der Brücken, von denen nur die Mittellinie bekannt ist
EIGENE_BIS_M = 35.0          # weiter von den eigenen Türen entfernt ist keine Brücke die eigene
FELD_M = 0.5                 # Rasterweite
HALB_M = 1.8                 # halbe Fahrzeugbreite samt Abstand
DSF_MAX = 80 * 1024 * 1024   # größere Kacheln sind Gelände, keine Flughäfen
OBJ_MAX = 60 * 1024 * 1024
ARBEIT_S, PAUSE_S = 0.004, 0.002   # Rechenzeit am Stück, danach Pause
ZEIT_MAX_S = 60.0            # eigene Rechenzeit (im Sim vergeht dabei ein Vielfaches an Uhrzeit); danach mit dem weiterrechnen, was bis dahin gelesen ist
# Fassaden ohne Wand in Fahrzeughöhe oder beweglich (die Brücke fährt SimLoad bzw. X-Plane selbst)
BRUECKE = re.compile(r"(?i)jet_?way|jetbridge|airbridge|pasarela|SAM_Library/jetways/")
KEINE_BRUECKE = re.compile(r"(?i)marking|_pos_|detail|detalles|pillar|sign|vdgs|agds|light|decal|shadow|airstairs")
KEINE_WAND = re.compile(r"(?i)marking|pavement|asphalt|concrete|grass|ground|roof|bridge|canopy|cable|wire")
# Beweglich, durchfahrbar oder nur Licht/Boden
KEIN_HINDERNIS = re.compile(r"(?i)marshall|vdgs|safedock|(^|[/_])lights?[_.0-9]|grass|decal|shadow|marking|birds?[_.0-9]|smoke|/seagull")
# Freiraum von PI_P_Betrieb um das eigene Flugzeug: bis Spannweite, halbe Breite, nach vorn, nach hinten (m ab Mitte);
# je 3 m weniger als dort, damit hier nie etwas als frei gilt, was noch steht
BETRIEB_FREI = ((18, 19, 17, 17), (36.5, 45, 47, 57), (1e9, 59, 62, 72))
GROESSE = {"A": (15, 12), "B": (24, 25), "C": (36, 40), "D": (52, 55), "E": (65, 70), "F": (80, 76)}     # Spannweite, Länge


_letzte_pause = [0.0]


def _pause():
    """Gibt X-Plane nach je ARBEIT_S eigener Rechenzeit für PAUSE_S den Vortritt."""
    if time.perf_counter() - _letzte_pause[0] >= ARBEIT_S:
        time.sleep(PAUSE_S)
        _letzte_pause[0] = time.perf_counter()


# ------------------------------------------------------------------------------------------- DSF lesen

_FEST = {1: 2, 2: 4, 3: 1, 4: 2, 5: 4, 6: 1, 7: 2, 8: 4, 10: 4, 13: 6, 16: 0, 17: 1, 18: 9, 25: 4, 28: 4, 31: 4}
_JE_PUNKT = {9: 2, 11: 4, 23: 2, 24: 4, 26: 2, 27: 4, 29: 2, 30: 4}


def _dsf_bytes(pfad):
    with open(pfad, "rb") as f:
        b = f.read()
    if b[:2] == b"7z":                                  # gepackt: bsdtar gehört zu macOS und (als tar.exe) zu Windows
        tar = "/usr/bin/bsdtar" if os.path.exists("/usr/bin/bsdtar") else "tar"
        extra = {"creationflags": 0x08000000} if os.name == "nt" else {}      # kein Konsolenfenster
        b = subprocess.run([tar, "-xOf", pfad], capture_output=True, timeout=60, **extra).stdout
    return b if b.startswith(b"XPLNEDSF") else None


def _bloecke(b, von, bis):
    while von + 8 <= bis:
        k, n = struct.unpack_from("<4sI", b, von)
        if n < 8 or von + n > bis:
            raise ValueError("DSF-Blocklänge")
        yield k[::-1], von + 8, von + n
        von += n


def _texte(b, von, bis):
    return [s.decode("utf-8", "replace") for s in b[von:bis].split(b"\0")][:-1]


def _pool(b, von):
    n, ebenen = struct.unpack_from("<IB", b, von)
    p, aus = von + 5, []
    for _ in range(ebenen):
        art = b[p]
        p += 1
        if art in (0, 1):
            w = list(struct.unpack_from("<%dH" % n, b, p))
            p += n * 2
        else:
            w = []
            while len(w) < n:
                k = b[p]
                p += 1
                if k & 128:
                    w += struct.unpack_from("<H", b, p) * (k & 127)
                    p += 2
                else:
                    w += struct.unpack_from("<%dH" % k, b, p)
                    p += k * 2
        if art in (1, 3):
            s = 0
            for i, x in enumerate(w):
                s = (s + x) & 0xFFFF
                w[i] = s
        aus.append(w)
    return aus


def dsf_lesen(pfad, nah):
    """(objekte, fassaden, ausschluss) im Umkreis: objekte [(Definition, lat, lon, Kurs)], fassaden [(Definition,
    [(lat, lon) …], geschlossen)], ausschluss {"obj"|"fac": [(west, süd, ost, nord)]}. nah(lat, lon) → True im Umkreis.
    None bei Geländekacheln (kein sim/overlay)."""
    b = _dsf_bytes(pfad)
    if b is None:
        return None
    objt, poly, pools, skalen, cmds, props = [], [], [], [], None, []
    for k, v, e in _bloecke(b, 12, len(b) - 16):
        if k == b"CMDS":
            cmds = (v, e)
        elif k in (b"HEAD", b"DEFN", b"GEOD"):
            for k2, v2, e2 in _bloecke(b, v, e):
                if k2 == b"PROP":
                    t = _texte(b, v2, e2)
                    props = list(zip(t[0::2], t[1::2]))
                elif k2 == b"OBJT":
                    objt = _texte(b, v2, e2)
                elif k2 == b"POLY":
                    poly = _texte(b, v2, e2)
                elif k2 == b"POOL":
                    pools.append(v2)
                elif k2 == b"SCAL":
                    w = struct.unpack_from("<%df" % ((e2 - v2) // 4), b, v2)
                    skalen.append(list(zip(w[0::2], w[1::2])))
    if ("sim/overlay", "1") not in props or not cmds:
        return None
    aus = {"obj": [], "fac": []}
    for k, w in props:
        if k in ("sim/exclude_obj", "sim/exclude_fac"):
            try:
                aus[k[-3:]].append(tuple(float(x) for x in w.split("/")))
            except ValueError:
                pass
    werte = {}

    def ebenen(i):
        if i not in werte:
            werte[i] = [([x * s / 65535.0 + o for x in w] if s else [x + o for x in w])
                        for w, (s, o) in zip(_pool(b, pools[i]), skalen[i])]
            _pause()
        return werte[i]

    objekte, fassaden, pool, d = [], [], 0, 0
    p, ende, zahl = cmds[0], cmds[1], 0
    while p < ende:
        c, a = b[p], p + 1
        if c in _FEST:
            n = _FEST[c]
        elif c in _JE_PUNKT:
            n = 1 + b[a] * _JE_PUNKT[c]
        elif c == 12:
            n = 3 + b[a + 2] * 2
        elif c == 14:
            q = a + 3
            for _ in range(b[a + 2]):
                q += 1 + b[q] * 2
            n = q - a
        elif c == 15:
            n = 3 + (b[a + 2] + 1) * 2
        elif c == 32:
            n = 1 + b[a]
        elif c == 33:
            n = 2 + struct.unpack_from("<H", b, a)[0]
        elif c == 34:
            n = 4 + struct.unpack_from("<I", b, a)[0]
        else:
            raise ValueError(f"DSF-Befehl {c}")
        if c == 1:
            pool = struct.unpack_from("<H", b, a)[0]
        elif c in (3, 4, 5):
            d = struct.unpack_from({3: "<B", 4: "<H", 5: "<I"}[c], b, a)[0]
        elif c in (7, 8):
            von, bis = (struct.unpack_from("<H", b, a)[0],) * 2 if c == 7 else struct.unpack_from("<HH", b, a)
            e = ebenen(pool)
            for i in range(von, bis + (c == 7)):
                if nah(e[1][i], e[0][i]):
                    objekte.append((objt[d], e[1][i], e[0][i], e[2][i]))
        elif c in (12, 13, 14, 15) and d < len(poly) and poly[d].lower().endswith(".fac"):
            if c == 12:
                idx = struct.unpack_from("<%dH" % b[a + 2], b, a + 3)
            elif c == 13:
                idx = range(*struct.unpack_from("<HH", b, a + 2))
            elif c == 14:
                idx = struct.unpack_from("<%dH" % b[a + 3], b, a + 4) if b[a + 2] else ()
            else:
                idx = range(*struct.unpack_from("<HH", b, a + 3)) if b[a + 2] else ()
            e = ebenen(pool)
            pts = [(e[1][i], e[0][i]) for i in idx]
            if any(nah(*q) for q in pts):
                fassaden.append((poly[d], pts, True))
        p = a + n
        zahl += 1
        if zahl % 5000 == 0:
            _pause()
    return objekte, fassaden, aus


# ------------------------------------------------------------------------------------------- Pakete und Bibliotheken

def pakete(xp):
    """Eingeschaltete Pakete von oben nach unten (Ordner); None steht für *GLOBAL_AIRPORTS*."""
    aus = []
    try:
        with open(os.path.join(xp, "Custom Scenery", "scenery_packs.ini"), encoding="utf-8", errors="replace") as f:
            for z in f:
                if z.startswith("SCENERY_PACK "):
                    rel = z[13:].strip()
                    aus.append(None if rel == "*GLOBAL_AIRPORTS*" else rel if os.path.isabs(rel) else os.path.join(xp, rel))
    except OSError:
        pass
    return aus


def bibliothek(xp, ordner, gesucht):
    """{Bibliothekspfad: Datei} für die gesuchten Pfade; das oberste Paket gewinnt, danach X-Planes eigene Bibliotheken."""
    aus, reserve, fern, offen = {}, {}, {}, {g.lower().replace("\\", "/"): g for g in gesucht}
    texte = [os.path.join(o, "library.txt") for o in ordner if o]
    texte += sorted(glob.glob(os.path.join(xp, "Resources", "default scenery", "*", "library.txt")), reverse=True)
    for t in texte:
        if not offen:
            break
        try:
            with open(t, encoding="utf-8", errors="replace") as f:
                region = False                    # nach „REGION name“ gilt alles nur in dieser Gegend: letzte Wahl
                for z in f:
                    if z[:6] != "EXPORT":
                        if z.split()[:1] == ["REGION"]:
                            region = z.split()[1:2] not in (["all"], ["default"], ["world"], ["XWP_WORLD"])
                        continue
                    w = z.split(None, 1)
                    if len(w) < 2:
                        continue
                    rest = w[1].split(None, 1)
                    if ("SEASON" in w[0] or w[0].startswith("EXPORT_RATIO")) and len(rest) == 2:
                        rest = rest[1].split(None, 1)
                    if len(rest) < 2:
                        continue
                    g = offen.get(rest[0].lower())
                    # Andere Gegend zählt zuletzt; EXTEND und BACKUP gelten nur, wenn kein Paket den Pfad mit EXPORT oder EXPORT_EXCLUDE anbietet
                    ziel = fern if region else reserve if w[0].startswith(("EXPORT_EXTEND", "EXPORT_BACKUP")) else aus
                    if g and g not in aus and g not in ziel:
                        q = os.path.join(os.path.dirname(t), rest[1].strip().replace("\\", "/").replace(":", "/"))
                        if os.path.isfile(q):
                            ziel[g] = q
        except OSError:
            continue
        for g in aus:
            offen.pop(g.lower().replace("\\", "/"), None)
        _pause()
    return {**fern, **reserve, **aus}


# ------------------------------------------------------------------------------------------- Modelle

def _band(tri, hoch):
    """Dreieck auf das Höhenband BODEN_M … hoch beschnitten: [(x, z)] oder ()."""
    pts = tri
    for grenze, oben in ((BODEN_M, False), (hoch, True)):
        neu = []
        for i, q in enumerate(pts):
            p = pts[i - 1]
            pi = p[1] <= grenze if oben else p[1] >= grenze
            qi = q[1] <= grenze if oben else q[1] >= grenze
            if pi != qi:
                t = (grenze - p[1]) / (q[1] - p[1])
                neu.append((p[0] + (q[0] - p[0]) * t, grenze, p[2] + (q[2] - p[2]) * t))
            if qi:
                neu.append(q)
        pts = neu
        if not pts:
            return ()
    return [(p[0], p[2]) for p in pts]


def _strecke_felder(a, b, felder):
    n = int(math.dist(a, b) / FELD_M) + 1
    for i in range(n + 1):
        felder.add((round((a[0] + (b[0] - a[0]) * i / n) / FELD_M), round((a[1] + (b[1] - a[1]) * i / n) / FELD_M)))


def _bei_null(paare):
    """Wert einer Bewegung bei Dataref 0 aus [(Dataref-Wert, Werte …)], außerhalb der Stützstellen der nächste."""
    paare = sorted(paare)
    if paare[0][0] >= 0:
        return paare[0][1:]
    for (v1, *a), (v2, *b) in zip(paare, paare[1:]):
        if v1 <= 0 <= v2:
            f = -v1 / ((v2 - v1) or 1.0)
            return tuple(x + (y - x) * f for x, y in zip(a, b))
    return paare[-1][1:]


def _drehen(m, achse, grad):
    """Lage m = (3×3 zeilenweise, Verschiebung), danach um achse gedreht (rechtshändig, wie im OBJ8-Format)."""
    x, y, z = achse
    n = math.sqrt(x * x + y * y + z * z) or 1.0
    x, y, z = x / n, y / n, z / n
    s, c = math.sin(math.radians(grad)), math.cos(math.radians(grad))
    d = 1 - c
    r = ((x * x * d + c, x * y * d - z * s, x * z * d + y * s), (y * x * d + z * s, y * y * d + c, y * z * d - x * s),
         (z * x * d - y * s, z * y * d + x * s, z * z * d + c))
    a, v = m
    return tuple(tuple(sum(a[i][k] * r[k][j] for k in range(3)) for j in range(3)) for i in range(3)), v


def _legen(m, p):
    a, v = m
    return tuple(a[i][0] * p[0] + a[i][1] * p[1] + a[i][2] * p[2] + v[i] for i in range(3))


def obj_felder(pfad, hoch=FAHRZEUG_M, bewegt=False):
    """Rasterfelder (Modellachsen) der Teile zwischen BODEN_M und hoch; nur die nächste Detailstufe. Bewegte Teile
    zählen nur mit bewegt=True, dann in der Lage bei Dataref 0."""
    null = (((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), (0.0, 0.0, 0.0))
    ecken, idx, tris, stufen, lage, stapel, schluessel = [], [], [], 0, null, [], None
    with open(pfad, encoding="latin-1") as f:
        for nr, z in enumerate(f):
            if nr % 2000 == 0:
                _pause()
            k = z[:4]
            if k[:2] == "VT":
                t = z.split(None, 4)
                try:
                    ecken.append((float(t[1]), float(t[2]), float(t[3])))
                except (ValueError, IndexError):
                    ecken.append((0.0, 0.0, 0.0))
            elif k == "IDX1":
                idx += map(int, z.split()[1:11])
            elif k == "IDX ":
                idx.append(int(z.split()[1]))
            elif k == "TRIS" or z.lstrip()[:4] == "TRIS":
                if stufen <= 1 and (bewegt or not stapel):
                    t = z.split()
                    tris.append((int(t[1]), int(t[2]), lage))
            elif "ATTR_LOD" in z:
                stufen += 1
            elif "ANIM_" in z:
                t = z.split()
                if t[0] == "ANIM_begin":
                    stapel.append(lage)
                elif t[0] == "ANIM_end":
                    lage = stapel.pop() if stapel else null
                elif bewegt:
                    w = []
                    for x in t[1:]:
                        try:
                            w.append(float(x))
                        except ValueError:
                            break
                    if t[0] == "ANIM_trans" and len(w) >= 6:
                        v = _bei_null([(w[6], *w[:3]), (w[7], *w[3:6])]) if len(w) >= 8 else w[:3]
                        lage = (lage[0], _legen(lage, v))
                    elif t[0] == "ANIM_rotate" and len(w) >= 5:
                        lage = _drehen(lage, w[:3], _bei_null([(w[5], w[3]), (w[6], w[4])])[0] if len(w) >= 7 else w[3])
                    elif t[0] in ("ANIM_trans_begin", "ANIM_rotate_begin"):
                        schluessel = (w[:3], [])
                    elif t[0] in ("ANIM_trans_key", "ANIM_rotate_key") and schluessel:
                        schluessel[1].append(tuple(w))
                    elif t[0] in ("ANIM_trans_end", "ANIM_rotate_end") and schluessel and schluessel[1]:
                        v = _bei_null(schluessel[1])
                        lage = (lage[0], _legen(lage, v)) if t[0] == "ANIM_trans_end" else _drehen(lage, schluessel[0], v[0])
                        schluessel = None
    felder, n, zahl = set(), len(ecken), 0
    for a, m, lage in tris:
        fest = lage is null
        for i in range(a, min(a + m, len(idx)) - 2, 3):
            zahl += 1
            if zahl % 500 == 0:
                _pause()
            d = idx[i:i + 3]
            if max(d) >= n:
                continue
            tri = [ecken[j] if fest else _legen(lage, ecken[j]) for j in d]
            if max(q[1] for q in tri) < BODEN_M or min(q[1] for q in tri) > hoch:
                continue
            pts = _band(tri, hoch)
            for j in range(len(pts)):
                _strecke_felder(pts[j - 1], pts[j], felder)
    return felder


def agp_teile(pfad):
    """[(Datei, x, z, Kurs)] der Modelle einer .agp, Lage in Metern ab dem Ankerpunkt."""
    defs, teile, anker, skala = [], [], (0.0, 0.0), (1.0, 1.0)
    breite = None
    with open(pfad, encoding="latin-1") as f:
        for z in f:
            t = z.split()
            if len(t) < 2:
                continue
            if t[0] == "OBJECT":
                defs.append(z.split(None, 1)[1].strip())
            elif t[0] == "TEXTURE_SCALE" and len(t) > 2:
                skala = (float(t[1]), float(t[2]))
            elif t[0] == "TEXTURE_WIDTH":
                breite = float(t[1])
            elif t[0] == "ANCHOR_PT" and len(t) > 2:
                anker = (float(t[1]), float(t[2]))
            elif t[0] in ("OBJ_GRADED", "OBJ_DRAPED", "OBJ_DELTA") and len(t) >= 5:
                i = int(float(t[5 if t[0] == "OBJ_DELTA" and len(t) > 5 else 4]))
                if 0 <= i < len(defs):
                    teile.append((defs[i], float(t[1]), float(t[2]), float(t[3])))
    m = breite / skala[0] if breite else 1.0            # Bildpunkte → Meter; t zählt nach oben (Norden)
    return [(d, (x - anker[0]) * m, -(y - anker[1]) * m, h) for d, x, y, h in teile]


class Modelle:
    """Vermessene Modelle, auf der Platte gemerkt (je Datei ein Eintrag nach Pfad, Größe und Änderungszeit)."""

    def __init__(self, ordner):
        self.ordner = ordner
        self.merk = {}

    def felder(self, pfad, bruecke=False):
        if (pfad, bruecke) in self.merk:
            return self.merk[pfad, bruecke]
        st = os.stat(pfad)
        name = hashlib.md5(f"{pfad}|{st.st_size}|{int(st.st_mtime)}|{BODEN_M}|{BRUECKE_M if bruecke else FAHRZEUG_M}|{FELD_M}|{bruecke}".encode()).hexdigest()
        datei = os.path.join(self.ordner, name + ".json")
        try:
            with open(datei, encoding="ascii") as f:
                w = json.load(f)
            aus = list(zip(w[0::2], w[1::2]))
        except (OSError, ValueError):
            aus = sorted(obj_felder(pfad, BRUECKE_M, True) if bruecke else obj_felder(pfad)) if st.st_size <= OBJ_MAX else []
            os.makedirs(self.ordner, exist_ok=True)
            with open(datei + ".neu", "w", encoding="ascii") as f:
                json.dump([x for p in aus for x in p], f, separators=(",", ":"))
            os.replace(datei + ".neu", datei)
        self.merk[pfad, bruecke] = aus
        return aus


# ------------------------------------------------------------------------------------------- Karte

class Karte:
    """Gesperrte Felder rund um den Stand. treffer(a, b) → (Meter durch Hindernisse, Meter durch andere Stände)."""

    def __init__(self):
        self.punkte = {}                                # Rasterpunkt → Herkunft, noch ohne Breite
        self.hart, self.weich = set(), set()
        self.ruhe, self.dock = set(), set()             # hart ohne bzw. nur die angedockte eigene Brücke
        self.zahl = {"objekte": 0, "fassaden": 0, "flugzeuge": 0, "staende": 0, "bruecken": 0, "eigene": 0}

    def punkt(self, x, z, was):
        if abs(x) < UMKREIS_M + 20 and abs(z) < UMKREIS_M + 60:
            self.punkte.setdefault((round(x / FELD_M), round(z / FELD_M)), was)

    def strecke(self, a, b, was):
        n = int(math.dist(a, b) / FELD_M) + 1
        for i in range(n + 1):
            self.punkt(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n, was)

    @staticmethod
    def _flaeche(x, z, h, vor, hin, breite):
        """Felder eines gedrehten Rechtecks: Bezugspunkt, Kurs in Profilachsen (0 = zur Nase des eigenen Flugzeugs)."""
        s, c = math.sin(math.radians(h)), math.cos(math.radians(h))
        i = -hin
        while i <= vor:
            j = -breite / 2
            while j <= breite / 2:
                yield round((x + s * i + c * j) / FELD_M), round((z - c * i + s * j) / FELD_M)
                j += FELD_M * 0.9
            i += FELD_M * 0.9

    def flugzeug(self, x, z, h, spannweite):
        """Fremdes Flugzeug, Bezugspunkt etwa in der Mitte: Rumpf und Flügel als Rechtecke, Länge aus der Spannweite."""
        l = spannweite * 1.1
        for vor, hin, b in ((l / 2, l / 2, max(2.0, spannweite * 0.12)), (l * 0.12, l * 0.18, spannweite)):
            for f in self._flaeche(x, z, h, vor + 1, hin + 1, b + 2):
                self.punkte.setdefault(f, "flugzeug")
        self.zahl["flugzeuge"] += 1

    def stand(self, x, z, h, spannweite, laenge):
        self.weich.update(self._flaeche(x, z, h, 4.0, laenge, spannweite))
        self.zahl["staende"] += 1

    def fertig(self):
        """Hindernisse um die halbe Fahrzeugbreite verbreitern."""
        r = int(HALB_M / FELD_M) + 1
        kreis = [(i, j) for i in range(-r, r + 1) for j in range(-r, r + 1) if math.hypot(i, j) * FELD_M <= HALB_M]
        dock = {(i + a, j + b) for i, j in self.dock for a, b in kreis}
        for n, (i, j) in enumerate(self.punkte):
            self.ruhe.update([(i + a, j + b) for a, b in kreis])
            if n % 1000 == 0:
                _pause()
        self.dock = dock | self.ruhe
        self.hart = self.ruhe
        return self

    def konfig(self, name):
        """Abfertigungsart wählen: bei „jetway“ steht die eigene Brücke am Flugzeug."""
        self.hart = self.dock if name == "jetway" else self.ruhe

    def treffer(self, a, b):
        l = math.dist(a, b)
        n = max(1, int(l / FELD_M))
        hart = weich = 0
        for i in range(n + 1):
            f = (round((a[0] + (b[0] - a[0]) * i / n) / FELD_M), round((a[1] + (b[1] - a[1]) * i / n) / FELD_M))
            if f in self.hart:
                hart += 1
            elif f in self.weich:
                weich += 1
        s = l / (n + 1)
        return hart * s, weich * s

    def linie(self, pts):
        """treffer() über eine Punktfolge."""
        h = w = 0.0
        for a, b in zip(pts, pts[1:]):
            x, y = self.treffer(a, b)
            h, w = h + x, w + y
        return h, w


def staende_lesen(zeilen):
    """[(lat, lon, Kurs, Spannweite, Länge)] der Stände eines Flughafens (1300 mit Größe aus der folgenden 1301)."""
    aus = []
    for z in zeilen:
        t = z.split()
        try:
            if t[:1] == ["1300"]:
                aus.append([float(t[1]), float(t[2]), float(t[3]), *GROESSE["C"]])
            elif t[:1] == ["1301"] and aus and t[1] in GROESSE:
                aus[-1][3:] = GROESSE[t[1]]
        except (ValueError, IndexError):
            continue
    return aus


def sam_bruecken(ordner, nah):
    """[(lat, lon, Kurs der Brücke, Länge bis zur Kabine)] aus den sam.xml der Pakete, Ruhelage. SAM baut Brücken
    entlang der +x-Achse des Modells (Kurs + 90°) und dreht sie um initialRot1 im Uhrzeigersinn."""
    aus = []
    for o in ordner:
        try:
            with open(os.path.join(o, "sam.xml"), encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        for m in re.finditer(r"<jetway\b([^>]*)>", text):
            w = dict(re.findall(r'(\w+)\s*=\s*"([^"]*)"', m[1]))
            try:
                la, lo = float(w["latitude"]), float(w["longitude"])
                if nah(la, lo):
                    aus.append((la, lo, float(w["heading"]) + 90 + float(w.get("initialRot1") or 0),
                                float(w["cabinPos"]) + float(w.get("initialExtent") or 0) + float(w.get("cabinLength") or 3)))
            except (KeyError, ValueError):
                continue
        _pause()
    return aus


def tueren(x, z, h):
    """Türen links vorn eines Flugzeugs mit der Nase bei (x, z), Kurs h in Profilachsen (0 = wie das eigene)."""
    s, c = math.sin(math.radians(h)), math.cos(math.radians(h))
    return [(x + s * -d + c * -2.5, z - c * -d + s * -2.5) for d in (5.0, 12.0, 18.0)]


def betrieb_lesen(pfad, nah):
    """[(Modell, lat, lon, Kurs)] einer betrieb.txt im Umkreis, ohne fahrende Fahrzeuge (Kurs….obj) und Kopfzeile."""
    aus = []
    with open(pfad, encoding="utf-8", errors="replace") as f:
        if not f.readline().startswith("BETRIEB 1\t"):
            return aus
        for z in f:
            t = z.split("\t")
            try:
                if not os.path.basename(t[0]).startswith("Kurs") and float(t[4]) < 1.5 and nah(float(t[1]), float(t[2])):
                    aus.append((t[0], float(t[1]), float(t[2]), float(t[3])))
            except (ValueError, IndexError):
                continue
    return aus


def karte_bauen(xp, rahmen, lat, lon, psi, box, zeilen, apt, modelle, flugzeuge=()):
    """Karte für den Stand. zeilen/apt: Flughafen und seine apt.dat (wege.platz_lesen); flugzeuge: [(lat, lon, Kurs,
    Spannweite)] anderer Flugzeuge am Boden. Einzelne unlesbare Dateien werden übergangen."""
    start, uhr = time.thread_time(), time.time()
    k = Karte()
    cos = math.cos(math.radians(lat))

    def nah(la, lo, r=UMKREIS_M + 150):                 # Bezugspunkte großer Modelle liegen oft abseits
        return abs(la - lat) * 111320 < r and abs(lo - lon) * 111320 * cos < r

    mitte = ((box[0] + box[1]) / 2, (box[2] + box[3]) / 2)
    # Pakete mit Kacheln an diesem Ort. Global Airports zählt nur, wenn X-Plane den Platz von dort nimmt.
    ordner = pakete(xp)
    glob_ga = os.path.join(xp, "Global Scenery", "Global Airports")
    ordner = [o or glob_ga for o in ordner if o or apt.startswith(glob_ga)]
    kacheln = {(math.floor(lat + i * 0.003), math.floor(lon + j * 0.003 / max(cos, 0.1))) for i in (-1, 0, 1) for j in (-1, 0, 1)}
    funde, zonen = [], {"obj": [], "fac": []}
    for o in ordner:
        eigene = {"obj": [], "fac": []}
        for la, lo in kacheln:
            q = os.path.join(o, "Earth nav data", "%+03d%+04d" % (la // 10 * 10, lo // 10 * 10), "%+03d%+04d.dsf" % (la, lo))
            try:
                if not os.path.isfile(q) or os.path.getsize(q) > DSF_MAX:
                    continue
                r = dsf_lesen(q, nah)
            except (OSError, ValueError, struct.error, IndexError, subprocess.SubprocessError):
                continue
            if not r:
                continue
            frei = lambda art, a, b: not any(w <= b <= e and s <= a <= n for w, s, e, n in zonen[art])
            funde += [(o, "obj", d, a, b, h) for d, a, b, h in r[0] if frei("obj", a, b)]
            funde += [(o, "fac", d, p, None, None) for d, p, _ in r[1] if frei("fac", *p[0])]
            for art in eigene:
                eigene[art] += [z for z in r[2][art] if len(z) == 4]
        for art in zonen:                               # Ausschlusszonen gelten nur für die Pakete darunter
            zonen[art] += eigene[art]
    if os.path.isfile(os.path.join(xp, "Resources", "plugins", "PythonPlugins", "PI_P_Betrieb.py")):
        halb, vorn, hinten = next(b[1:] for b in BETRIEB_FREI if box[1] - box[0] <= b[0])
        for o in ordner:
            try:
                for d, a, b, h in betrieb_lesen(os.path.join(o, "betrieb.txt"), lambda la, lo: nah(la, lo, UMKREIS_M)):
                    x, z = rahmen.profil(a, b)
                    if abs(x - mitte[0]) > halb or not -vorn < z - mitte[1] < hinten:
                        funde.append((o, "obj", d, a, b, h))
            except OSError:
                continue
    # Fassaden: die Wände, nicht die Fläche (Hallen und Durchfahrten haben offene Seiten nur selten im Umriss)
    offen, bruecken = {}, []                            # bruecken: [(Felder, Drehturm)]

    def _breit(pts):
        f = set()
        for p, q in zip(pts, pts[1:]):
            l = math.dist(p, q) or 1.0
            qx, qz = (q[1] - p[1]) / l, (p[0] - q[0]) / l
            for i in range(-3, 4):
                v = BRUECKE_BREIT_M / 6 * i
                _strecke_felder((p[0] + qx * v, p[1] + qz * v), (q[0] + qx * v, q[1] + qz * v), f)
        return f

    sam = sam_bruecken(ordner, nah)
    for la, lo, h, l in sam:
        x, z = rahmen.profil(la, lo)
        s, c = math.sin(math.radians(h - psi)), math.cos(math.radians(h - psi))
        bruecken.append((_breit([(x, z), (x + s * l, z - c * l)]), (x, z)))
    for o, art, d, a, b, h in funde:
        if art == "fac":
            if KEINE_WAND.search(d) and not BRUECKE.search(d):
                continue
            pts = [rahmen.profil(*q) for q in a]
            if BRUECKE.search(d):                       # offene Linie Drehturm … Kabine
                bruecken.append((_breit(pts), pts[0]))
                continue
            if len(pts) > 2:
                pts.append(pts[0])
            for p, q in zip(pts, pts[1:]):
                k.strecke(p, q, d)
            k.zahl["fassaden"] += 1
        elif not KEIN_HINDERNIS.search(d):
            offen.setdefault((o, d), []).append((a, b, h))
    gesucht = {d for o, d in offen if not os.path.isfile(os.path.join(o, d))}
    lib = bibliothek(xp, ordner, gesucht) if gesucht else {}

    def setzen(pfad, x, z, h, bruecke):
        s, c = math.sin(math.radians(h)), math.cos(math.radians(h))
        f = {(round((x + (i * c - j * s) * FELD_M) / FELD_M), round((z + (i * s + j * c) * FELD_M) / FELD_M))
             for i, j in modelle.felder(pfad, bruecke)}
        if bruecke:
            return bruecken.append((f, (x, z)))        # Bezugspunkt der Brückenmodelle ist der Drehturm
        for i, j in f:
            k.punkt(i * FELD_M, j * FELD_M, pfad)

    for (o, d), orte in sorted(offen.items(), key=lambda e: min(abs(a - lat) + abs(b - lon) for a, b, _ in e[1])):
        if time.thread_time() - start > ZEIT_MAX_S:
            k.zahl["zeit"] = 1
            break
        pfad = os.path.join(o, d) if d not in lib else lib[d]
        bruecke = bool(BRUECKE.search(d)) and not KEINE_BRUECKE.search(d)
        try:
            if d.lower().endswith(".agp"):
                teile = [(os.path.join(os.path.dirname(pfad), t.replace("\\", "/")), x, z, h) for t, x, z, h in agp_teile(pfad)
                         if not KEIN_HINDERNIS.search(t)]
            else:
                teile = [(pfad, 0.0, 0.0, 0.0)]
            for a, b, h in orte:
                if bruecke and any(abs(a - q[0]) < 5e-5 and abs(b - q[1]) < 8e-5 for q in sam):
                    continue                            # steht schon mit ihrer Ruhelage aus sam.xml da
                x, z = rahmen.profil(a, b)
                hr = h - psi
                s, c = math.sin(math.radians(hr)), math.cos(math.radians(hr))
                for t, tx, tz, th in teile:
                    if os.path.isfile(t):
                        setzen(t, x + tx * c - tz * s, z + tx * s + tz * c, hr + th, bruecke)
                k.zahl["objekte"] += 1
        except (OSError, ValueError, IndexError):
            continue
        _pause()
    # Was unter dem eigenen Flugzeug und an seinem Rand steht, ist kein Hindernis für die Wege (Bremsklötze, Kegel)
    k.punkte = {f: w for f, w in k.punkte.items()
                if not (box[0] <= f[0] * FELD_M <= box[1] and box[2] <= f[1] * FELD_M <= box[3])}
    for a, b, h, sp in flugzeuge:
        x, z = rahmen.profil(a, b)
        if math.dist((x, z), mitte) < UMKREIS_M + 40 and math.dist((x, z), mitte) > 8:
            k.flugzeug(x, z, h - psi, sp or 36.0)
    fremde = []                                         # Türen auf den anderen Ständen
    for a, b, h, sp, l in staende_lesen(zeilen):
        if not nah(a, b, UMKREIS_M + 60):
            continue
        x, z = rahmen.profil(a, b)
        s, c = math.sin(math.radians(h - psi)), math.cos(math.radians(h - psi))
        laengs = (mitte[0] - x) * s - (mitte[1] - z) * c      # eigene Flugzeugmitte, vom Stand aus gesehen
        quer = (mitte[0] - x) * c + (mitte[1] - z) * s
        if math.hypot(x, z) < 20 or (-l <= laengs <= 4 and abs(quer) < sp / 2):
            continue                                    # der eigene Stand oder einer, den das eigene Flugzeug mitbelegt
        k.stand(x, z, h - psi, sp, l)
        if abs(quer) >= (sp + box[1] - box[0]) / 2 * 0.95:   # sonst Teilbelegung desselben Platzes, kein Nachbar
            fremde += tueren(x, z, h - psi)
    eigene = tueren(0.0, 0.0, 0.0)
    abstand = lambda f, orte: min((math.dist((i * FELD_M, j * FELD_M), q) for i, j in f for q in orte), default=math.inf)
    for f, turm in bruecken:
        if not f:
            continue
        d = abstand(f, eigene)
        for i, j in f:
            k.punkt(i * FELD_M, j * FELD_M, "bruecke")
        k.zahl["bruecken"] += 1
        if abstand(f, [turm]) > 4:                      # Bezugspunkt abseits: das vom Flugzeug entfernte Ende
            turm = max(f, key=lambda p: min(math.dist((p[0] * FELD_M, p[1] * FELD_M), q) for q in eigene))
            turm = (turm[0] * FELD_M, turm[1] * FELD_M)
        if d <= EIGENE_BIS_M and d <= abstand(f, fremde) and turm[0] < 3:      # Brücken kommen von links
            for q in eigene[::2] if box[1] - box[0] > 45 else eigene[:1]:       # Großraum: Tür 1 oder 2
                k.dock |= _breit([turm, q])
            k.zahl["eigene"] += 1
    k.zahl["sekunden"] = round(time.time() - uhr, 1)
    return k.fertig()
