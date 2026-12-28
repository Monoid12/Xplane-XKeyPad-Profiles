"""Rechnet die Wege eines Standes und merkt sie sich (P_Wege_Gemerkt in Output/preferences).

Aufruf aus slm.py: rechnen(auftrag) im Faden oder, wenn ein eigenständiges Python da ist, als eigener Vorgang neben
X-Plane: python wege_rechner.py AUFTRAG.json ERGEBNIS.json. Im Simulator kommt Python nur in kurzen Stücken an die Reihe,
daneben ist dieselbe Rechnung in Sekunden fertig.

Gemerkt wird je Stand das fertige Profil. Es gilt nur, solange alles gleich ist, was die Rechnung liest: Profil, Flugzeug,
apt.dat, Kacheln, Brücken- und Betriebsdateien des Ortes, Lage (GLEICH_M, GLEICH_GRAD), geparkte Nachbarn, dieses Programm.
"""
import glob
import hashlib
import json
import math
import os
import sys
import time

try:                                    # im Simulator Teil des Pakets, als eigener Vorgang allein
    from . import hindernisse as H, wege as W
except ImportError:
    import hindernisse as H
    import wege as W

GLEICH_M, GLEICH_GRAD = 1.0, 1.0        # so genau muss das Flugzeug wieder stehen
MERKEN_HOECHSTENS = 300                 # Stände; die am längsten nicht benutzten fallen heraus
HIER = os.path.dirname(os.path.abspath(__file__))


def _stat(pfad):
    try:
        s = os.stat(pfad)
        return f"{pfad}|{s.st_size}|{int(s.st_mtime)}"
    except OSError:
        return ""


def _schluessel(a, icao, apt, profil_bytes):
    """Fingerabdruck von allem, was die Rechnung außer Lage und Nachbarn liest."""
    h = hashlib.md5(profil_bytes)
    for f in ("wege.py", "hindernisse.py", "entzerren.py", "wege_rechner.py"):
        with open(os.path.join(HIER, f), "rb") as g:
            h.update(g.read())
    teile = [icao, repr(a["nase"]), _stat(a["acf"]), _stat(apt)]
    glob_ga = os.path.join(a["xp"], "Global Scenery", "Global Airports")
    cos = max(math.cos(math.radians(a["lat"])), 0.1)
    kacheln = sorted({(math.floor(a["lat"] + i * 0.003), math.floor(a["lon"] + j * 0.003 / cos)) for i in (-1, 0, 1) for j in (-1, 0, 1)})
    for o in H.pakete(a["xp"]):
        o = o or glob_ga
        da = [x for x in (_stat(os.path.join(o, "Earth nav data", "%+03d%+04d" % (la // 10 * 10, lo // 10 * 10), "%+03d%+04d.dsf" % (la, lo)))
                          for la, lo in kacheln) if x]
        if da:                                          # Reihenfolge zählt: Ausschlusszonen gelten nach unten
            teile += da + [_stat(os.path.join(o, f)) for f in ("betrieb.txt", "sam.xml", "opensam.xml")]
    h.update("\n".join(teile).encode("utf-8", "replace"))
    return h.hexdigest()


def _nachbarn(verkehr):
    return sorted([round(v[0], 4), round(v[1], 4)] for v in verkehr)


def _suchen(ordner, icao, schluessel, a):
    for pfad in glob.glob(os.path.join(glob.escape(ordner), icao + "_*.json")):
        try:
            with open(pfad, encoding="utf-8") as f:
                g = json.load(f)
            m = math.hypot((g["lat"] - a["lat"]) * 111320, (g["lon"] - a["lon"]) * 111320 * math.cos(math.radians(a["lat"])))
            if (g["schluessel"] == schluessel and m <= GLEICH_M and abs((g["psi"] - a["psi"] + 180) % 360 - 180) <= GLEICH_GRAD
                    and g["nachbarn"] == _nachbarn(a["verkehr"])):
                os.utime(pfad)
                return g
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None


def _merken(ordner, icao, eintrag):
    """Schlägt das Merken fehl, gilt das Ergebnis trotzdem."""
    try:
        os.makedirs(ordner, exist_ok=True)
        ort = hashlib.md5(json.dumps([eintrag["schluessel"], round(eintrag["lat"], 5), round(eintrag["lon"], 5), round(eintrag["psi"]),
                                      eintrag["nachbarn"]]).encode()).hexdigest()[:16]
        pfad = os.path.join(ordner, f"{icao}_{ort}.json")
        with open(pfad + ".neu", "w", encoding="utf-8") as f:
            json.dump(eintrag, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(pfad + ".neu", pfad)
        alle = sorted(glob.glob(os.path.join(glob.escape(ordner), "*_*.json")), key=os.path.getmtime)
        for p in alle[:-MERKEN_HOECHSTENS]:
            os.remove(p)
    except OSError:
        pass


def rechnen(a, szenerie=None, modelle=None):
    """a: {xp, index, modelle, gemerkt, profil, acf, lat, lon, psi, nase, verkehr}
    → {ok, text, profil (umgebaut), hinweise}. ok False: das Profil bleibt, text sagt warum."""
    start, hinweise = time.time(), []
    nein = lambda text: {"ok": False, "text": text, "hinweise": hinweise}
    with open(a["profil"], "rb") as f:
        roh = f.read()
    profil = json.loads(roh.decode("utf-8"))
    platz = (szenerie or W.Szenerie(a["xp"], a["index"]).laden()).platz(a["lat"], a["lon"])
    icao, apt, lage = platz or ("Gelände", "", 0)        # ohne Flughafen: nur um die Hindernisse herum
    schluessel = _schluessel(a, icao, apt, roh)
    g = _suchen(a["gemerkt"], icao, schluessel, a)
    if g:
        return {"ok": True, "text": g["text"] + "; gemerkt, nicht neu gerechnet", "profil": g["profil"], "hinweise": hinweise}
    zeilen = W.platz_lesen(apt, lage) if apt else []
    netz = W.Netz(zeilen)                               # ohne Servicestraßen gehen die Wege über das freie Vorfeld
    nase_ft = ((profil.get("aircraft") or {}).get("nose_offset_ft") or {}).get("z", 0.0)
    umriss = W.umriss_aus_acf(a["acf"], nase_ft)
    box = (W.rechteck_aus_umriss(umriss) if umriss else None) or W.rechteck_aus_profil(profil)
    if not box:
        return nein("Flugzeugumriss unbekannt")
    rahmen = W.Rahmen(a["lat"], a["lon"], a["psi"], a["nase"])
    try:                                                # ohne Karte fahren die Fahrzeuge wie bisher
        karte = H.karte_bauen(a["xp"], rahmen, a["lat"], a["lon"], a["psi"], box, zeilen, apt, modelle or H.Modelle(a["modelle"]), a["verkehr"])
    except Exception as e:
        karte = None
        hinweise.append(f"Hindernisse nicht gelesen ({e})")
    neu, bericht = W.profil_umbauen(profil, netz, rahmen, box, umriss, karte)
    ort = os.path.basename(os.path.dirname(os.path.dirname(apt))) if apt else "kein Flughafen in der Nähe"
    text = f"{icao} ({ort}{', keine Servicestraßen' if apt and netz.leer() else ''}) – " + "; ".join(W.bericht_text(bericht, k) for k in sorted(bericht))
    if karte:
        z = karte.zahl
        text += (f"; umfahren: {z['objekte']} Objekte, {z['fassaden']} Fassaden, {z['flugzeuge']} Flugzeuge, "
                 f"{z['bruecken']} Fluggastbrücken (davon {z['eigene']} eigene), {z['staende']} andere Stände")
        if not z.get("zeit"):                           # unvollständige Karten nicht merken
            _merken(a["gemerkt"], icao, {"schluessel": schluessel, "lat": a["lat"], "lon": a["lon"], "psi": a["psi"],
                                         "nachbarn": _nachbarn(a["verkehr"]), "text": text, "profil": neu})
    return {"ok": True, "text": f"{text}; gerechnet in {time.time() - start:.0f} s", "profil": neu, "hinweise": hinweise}


if __name__ == "__main__":
    H.PAUSE_S = 0                                       # neben X-Plane braucht niemand Vortritt
    with open(sys.argv[1], encoding="utf-8") as f:
        auftrag = json.load(f)
    try:
        aus = rechnen(auftrag)
    except Exception as e:
        aus = {"ok": False, "text": f"Fehler beim Rechnen ({type(e).__name__}: {e})", "hinweise": []}
    with open(sys.argv[2] + ".neu", "w", encoding="utf-8") as f:
        json.dump(aus, f, ensure_ascii=False)
    os.replace(sys.argv[2] + ".neu", sys.argv[2])
