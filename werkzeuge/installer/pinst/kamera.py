"""Kameradateien von X-Camera (X-Camera_<acf>.csv) Sicht für Sicht zusammenführen.

X-Camera hält feste Sichten der P_Profile und eigene Sichten des Nutzers in derselben Datei. Beim Installieren und
Aktualisieren gilt je Sicht:
  Nummer gehört nicht zum Paket                    eigene Sicht → bleibt (auch die freien Kameratasten 41–48)
  Nummer gehört zum Paket, Sicht wie ausgeliefert  neue Fassung des Pakets
  Nummer gehört zum Paket, vom Nutzer geändert     Fassung des Nutzers bleibt
  frühere Sicht des Pakets, die es nicht mehr gibt entfällt
„Wie ausgeliefert“ heißt: gleiche Nummer, gleicher Name, und Lage, Blickrichtung und Zoom stimmen bis auf TOLERANZ
überein (X-Camera schreibt die Datei beim Speichern neu und rundet dabei). Die Kennungen aller früheren Releases stehen in bekannt.json unter „sichten“.
"""
import csv
import io

FELDER = ("X", "Y", "Z", "heading", "pitch", "Zoom")
TOLERANZ = {"X": 0.002, "Y": 0.002, "Z": 0.002, "heading": 0.1, "pitch": 0.1, "Zoom": 0.005}   # Meter, Grad, Faktor


def lesen(daten):
    """Bytes → (Spaltennamen, Kopfzeile, Zeilen); None, wenn es keine Kameradatei ist."""
    zeilen = [z for z in csv.reader(io.StringIO(daten.decode("utf-8-sig", "replace"))) if any(t.strip() for t in z)]
    if not zeilen or zeilen[0][0].strip() != "Category Name":
        return None
    namen = [t.strip() for t in zeilen[0]]
    if "View ID" not in namen or "Camera Name" not in namen:
        return None
    return namen, zeilen[0], [z for z in zeilen[1:] if len(z) > namen.index("View ID")]


def nummer(namen, z):
    return z[namen.index("View ID")].strip()


def kennung(namen, z):
    def wert(feld):
        try:
            return f"{float(z[namen.index(feld)]):.4f}"
        except (ValueError, IndexError):
            return ""
    return "|".join([nummer(namen, z), z[namen.index("Camera Name")].strip().replace("|", "/")] + [wert(f) for f in FELDER])


def kennungen(daten):
    k = lesen(daten)
    return {kennung(k[0], z) for z in k[2]} if k else set()


def ausgeliefert(namen, z, bekannt):
    """Entspricht die Sicht einer der bekannten Kennungen?"""
    eigen = kennung(namen, z)
    if eigen in bekannt:
        return True
    nr, name, *werte = eigen.split("|")
    for b in bekannt:
        b_nr, b_name, *b_werte = b.split("|")
        if (b_nr, b_name) == (nr, name) and all(map(_nah, FELDER, werte, b_werte)):
            return True
    return False


def _nah(feld, a, b):
    if not a or not b:
        return a == b
    d = abs(float(a) - float(b))
    if feld in ("heading", "pitch"):
        d = min(d % 360, 360 - d % 360)
    return d <= TOLERANZ[feld]


def eigene(daten, bekannt):
    """Zeilen des Nutzers: alles, was nicht wie ausgeliefert ist."""
    k = lesen(daten)
    return [z for z in k[2] if not ausgeliefert(k[0], z, bekannt)] if k else []


def von_uns(daten, bekannt):
    """Enthält die Datei mindestens eine ausgelieferte Sicht?"""
    k = lesen(daten)
    return bool(k) and any(ausgeliefert(k[0], z, bekannt) for z in k[2])


def _angleichen(namen_alt, z, namen_neu, vorlage):
    """Zeile auf die Spalten der neuen Datei bringen (X-Camera ergänzt mit der Zeit Spalten)."""
    if namen_alt == namen_neu:
        return z
    alt = {n: z[i] for i, n in enumerate(namen_alt) if i < len(z)}
    return [alt.get(n, vorlage[i] if i < len(vorlage) else "") for i, n in enumerate(namen_neu)]


def _schreiben(kopf, zeilen, ende):
    f = io.StringIO()
    csv.writer(f, lineterminator=ende).writerows([kopf] + zeilen)
    return f.getvalue().encode("utf-8")


def zusammenfuehren(neu, alt, bekannt):
    """(Bytes, Anzahl übernommener Sichten). neu = Fassung des Pakets, alt = Datei des Nutzers."""
    n, a = lesen(neu), lesen(alt)
    if not n or not a:
        return neu, 0
    bleibt = eigene(alt, bekannt)
    if not bleibt:
        return neu, 0
    if len(a[0]) > len(n[0]):                                 # neuere X-Camera-Fassung beim Nutzer: deren Spalten behalten
        namen, kopf, vorlage = a[0], a[1], bleibt[0]
    else:
        namen, kopf, vorlage = n[0], n[1], n[2][0] if n[2] else []
    belegt = {nummer(a[0], z) for z in bleibt}
    unsere = [_angleichen(n[0], z, namen, vorlage) for z in n[2] if nummer(n[0], z) not in belegt]
    dazu = [_angleichen(a[0], z, namen, vorlage) for z in bleibt]
    ende = "\r\n" if b"\r\n" in neu else "\n"
    return _schreiben(kopf, unsere + dazu, ende), len(bleibt)


def nur_eigene(alt, bekannt, grundlage=None):
    """Datei für die Deinstallation: eigene Sichten, dazu die der Originaldatei. None, wenn es keine eigenen gibt."""
    a = lesen(alt)
    dazu = eigene(alt, bekannt)
    if not dazu:
        return None
    if grundlage:
        return zusammenfuehren(grundlage, alt, bekannt)[0]
    return _schreiben(a[1], dazu, "\r\n" if b"\r\n" in alt else "\n")
