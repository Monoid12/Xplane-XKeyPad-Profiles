"""SBStudio Audio Suite (kostenpflichtige Soundpakete von Soundbox Studio): Absturz auf dem Mac erkennen und beheben.

Ursache: Das Mac-Plugin SBStudioAudioSuite.xpl bindet seine ImGui-Funktionen als „weak definitions“. macOS nimmt dafür
die zuerst geladene Fassung im Prozess, und das ist die von XPPython3 (imgui/core…so, geladen von fenster.py). Beim
Zeichnen des Fensters „SBStudio Audio Suite“ ruft das Plugin dann fremde ImGui-Funktionen auf, X-Plane stürzt ab.

Behebung: In der Datei des Nutzers zeigen die betroffenen Verweise fest auf die Funktionen im Plugin selbst (Tabelle
LC_DYLD_CHAINED_FIXUPS: Eintrag „bind“ wird „rebase“). Verweise der C++-Laufzeit bleiben. Danach wird die Datei lokal
(ad hoc) neu signiert, sonst lädt macOS sie nicht. Das Original bleibt daneben als SBStudioAudioSuite.xpl.original.
Dieses Paket enthält keine Datei des Herstellers; geändert wird nur auf Knopfdruck. Eine Quarantäne-Markierung bleibt.
Nur macOS. Ein Update des Soundpakets überschreibt die Behebung, der Hinweis erscheint dann wieder.

Ohne X-Plane nutzbar (Prüfung): python3 sbstudio.py <Datei.xpl>  zählt nur die betroffenen Verweise.
"""
import os
import platform
import shutil
import struct
import subprocess
import sys

DATEI = os.path.join("plugins", "SBStudioAudioSuite", "mac_x64", "SBStudioAudioSuite.xpl")
ENDUNG = ".original"
# C++-Laufzeit: muss im ganzen Prozess gemeinsam bleiben
LAUFZEIT = ("__ZNSt", "__ZNKSt", "__ZTI", "__ZTS", "__ZTV", "__Zdl", "__Zda", "__Znw", "__Zna")
WEAK = 0xFD                                                    # BIND_SPECIAL_DYLIB_WEAK_LOOKUP (-3) in 8 Bit


class Unbekannt(Exception):
    """Aufbau der Datei passt nicht zu dem, was dieses Modul sicher ändern kann."""


def _teile(d, nur_laufend=False):
    """Anfänge der 64-Bit-Teile (arm64, x86_64) in der Datei; nur_laufend: nur der Teil, den dieser Prozess lädt."""
    if d[:4] == b"\xca\xfe\xba\xbe":
        n, = struct.unpack_from(">I", d, 4)
        teile = [struct.unpack_from(">5I", d, 8 + 20 * i) for i in range(n)]
        cpu = 0x0100000C if platform.machine() == "arm64" else 0x01000007
        return [t[2] for t in teile if t[0] == cpu or not nur_laufend]
    return [0]


def _name(d, o):
    return bytes(d[o:d.index(b"\0", o)]).decode("ascii", "replace")


def _stellen(d, s):
    """[(Dateistelle, neuer Wert)] für alle betroffenen Verweise im Teil ab s."""
    if d[s:s + 4] != b"\xcf\xfa\xed\xfe":
        raise Unbekannt("kein 64-Bit-Mach-O")
    befehle, = struct.unpack_from("<I", d, s + 16)
    o, segmente, tabelle, symbole = s + 32, [], None, None
    for _ in range(befehle):
        art, laenge = struct.unpack_from("<2I", d, o)
        if art == 0x19:                                        # LC_SEGMENT_64
            segmente.append(struct.unpack_from("<4Q", d, o + 24))
        elif art == 0x80000034:                                # LC_DYLD_CHAINED_FIXUPS
            tabelle = s + struct.unpack_from("<I", d, o + 8)[0]
        elif art == 0x2:                                       # LC_SYMTAB
            symbole = struct.unpack_from("<4I", d, o + 8)
        o += laenge
    if tabelle is None or symbole is None:
        raise Unbekannt("keine Tabelle der Verweise")

    eigene = {}
    ab, anzahl, texte, _ = symbole
    for i in range(anzahl):
        n, typ, _sect, _desc, wert = struct.unpack_from("<IBBHQ", d, s + ab + 16 * i)
        if not typ & 0xE0 and typ & 0x0E == 0x0E:              # im Plugin selbst definiert, kein Debug-Eintrag
            eigene[_name(d, s + texte + n)] = wert

    _v, starts, importe, namen, zahl, form, gepackt = struct.unpack_from("<7I", d, tabelle)
    if form != 1 or gepackt:
        raise Unbekannt("unbekannte Form der Importe")
    ziele = {}
    for i in range(zahl):
        e, = struct.unpack_from("<I", d, tabelle + importe + 4 * i)
        if e & 0xFF == WEAK:
            name = _name(d, tabelle + namen + (e >> 9))
            if not name.startswith(LAUFZEIT) and name in eigene:
                ziele[i] = eigene[name]

    funde = []
    anf = tabelle + starts
    for k in range(struct.unpack_from("<I", d, anf)[0]):
        versatz, = struct.unpack_from("<I", d, anf + 4 + 4 * k)
        if not versatz:
            continue
        _g, seite, zeigerform, _seg, _max, seiten = struct.unpack_from("<IHHQIH", d, anf + versatz)
        if zeigerform != 6:                                    # DYLD_CHAINED_PTR_64_OFFSET
            raise Unbekannt("unbekannte Form der Verweise")
        for p in range(seiten):
            start, = struct.unpack_from("<H", d, anf + versatz + 22 + 2 * p)
            if start == 0xFFFF:
                continue
            if start & 0x8000:
                raise Unbekannt("mehrere Ketten je Seite")
            o = s + segmente[k][2] + p * seite + start
            while True:
                w, = struct.unpack_from("<Q", d, o)
                weiter = (w >> 51) & 0xFFF
                if w >> 63 and (w & 0xFFFFFF) in ziele:
                    if (w >> 24) & 0xFF:
                        raise Unbekannt("Verweis mit Zuschlag")
                    funde.append((o, ziele[w & 0xFFFFFF] | (weiter << 51)))
                if not weiter:
                    break
                o += 4 * weiter
    return funde


def betroffen(pfad, nur_laufend=True):
    """Zahl der Verweise, die in einer fremden ImGui-Fassung landen können; 0 = in Ordnung. Grundwert: nur im Teil für
    die Bauart, in der X-Plane gerade läuft."""
    with open(pfad, "rb") as f:
        d = f.read()
    try:
        return sum(len(_stellen(d, s)) for s in _teile(d, nur_laufend))
    except (struct.error, ValueError, IndexError) as e:
        raise Unbekannt(str(e))


def beheben(pfad):
    """Behebt den Fehler in der Datei und gibt die Zahl der geänderten Verweise zurück; bei einem Fehler bleibt sie,
    wie sie ist. Ausgetauscht wird über eine Zwischendatei, ein gerade geladenes Plugin läuft unverändert weiter."""
    neu = pfad + ".neu"
    try:
        shutil.copyfile(pfad, neu)
        with open(neu, "rb") as f:
            d = bytearray(f.read())
        try:
            funde = [x for s in _teile(d) for x in _stellen(d, s)]
        except (struct.error, ValueError, IndexError) as e:
            raise Unbekannt(str(e))
        if not funde:
            return 0
        subprocess.run(["/bin/cp", "-p", pfad, neu], check=True, capture_output=True)   # samt Rechten und Attributen
        for o, w in funde:
            struct.pack_into("<Q", d, o, w)
        with open(neu, "r+b") as f:
            f.write(d)
        for befehl in (["/usr/bin/codesign", "--force", "--sign", "-", neu], ["/usr/bin/codesign", "--verify", neu]):
            subprocess.run(befehl, check=True, capture_output=True, timeout=60)
        if betroffen(neu, nur_laufend=False):
            raise Unbekannt("Prüfung nach der Änderung fehlgeschlagen")
        subprocess.run(["/bin/cp", "-p", pfad, pfad + ENDUNG], check=True, capture_output=True)
        os.replace(neu, pfad)
        return len(funde)
    finally:
        if os.path.exists(neu):
            os.remove(neu)


class Pruefung:
    """Prüft das geladene Flugzeug und merkt sich das Ergebnis für den Hinweis im Fenster.

    stand: "" (nichts zu melden) · "betroffen" · "behoben" (wirkt nach X-Plane-Neustart) · "fehler" (Grund in .grund)
    """

    def __init__(self, zeigen):
        self.zeigen = zeigen                                   # öffnet das Fenster von P_Settings
        self.stand, self.grund, self.pfad = "", "", None
        self.gezeigt = set()
        self.offen = False                                     # Fenster beim nächsten Takt zeigen

    def flugzeug_gewechselt(self):
        if sys.platform != "darwin":
            return
        from . import kern
        self.stand, self.grund = "", ""
        self.pfad = os.path.join(os.path.dirname(kern.flugzeug()[2]), DATEI)
        if not os.path.isfile(self.pfad):
            return
        try:
            n = betroffen(self.pfad)
        except (Unbekannt, OSError) as e:
            kern.meldung(f"SBStudio Audio Suite nicht prüfbar ({e})")
            return
        if n:
            self.stand = "betroffen"
            kern.meldung("SBStudio Audio Suite: this Mac plugin crashes X-Plane when its window opens (conflict with "
                         "XPPython3). Fix: Plugins > P_Settings > Settings.")
            if self.pfad not in self.gezeigt:                  # je X-Plane-Sitzung einmal von selbst zeigen
                self.gezeigt.add(self.pfad)
                self.offen = True

    def takt(self):
        if self.offen:                                         # nicht schon in der Nachricht „Flugzeug geladen“
            self.offen = False
            self.zeigen()

    def jetzt_beheben(self):
        from . import kern
        try:
            n = beheben(self.pfad)
            self.stand = "behoben"
            kern.meldung(f"SBStudio Audio Suite: {n} Verweise behoben, Original als {ENDUNG} daneben")
        except (Unbekannt, OSError, subprocess.SubprocessError) as e:
            self.stand, self.grund = "fehler", str(e)
            kern.meldung(f"SBStudio Audio Suite nicht behoben ({e})")


if __name__ == "__main__":
    print(betroffen(sys.argv[1]))
