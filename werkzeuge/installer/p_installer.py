"""P_Profile Installer – Einstieg (macOS-Programm „P_Profile Installer.app“, Windows „P_Profile_Installer.exe“).

Aufruf: P_Profile Installer [--paket ORDNER] [--aktualisieren] [--wiederherstellen]
  --paket            Paketordner (sonst: der Ordner, in dem das Programm liegt, bzw. sein Original, wenn macOS das
                     Programm beim ersten Start an einen Zufallsort verlegt hat – „App Translocation“)
  --aktualisieren    Update-Modus (vom Update-Helfer gestartet): Knopf „Später“, Auswahl wie zuletzt
  --wiederherstellen gleich die Seite „Wiederherstellen“

Testlauf ohne Fenster (nur Entwicklung): --test DATEI.json mit {"wahl": {…Abweichungen…}, "antworten": {Ziel: true|false},
"art": "installieren"|"deinstallieren"}; dazu P_TEST_WURZEL (siehe pinst/orte.py). Gibt den Plan und das Ergebnis aus.
"""
import json
import os
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)


def _ist_paket(o):
    return os.path.isfile(os.path.join(o, "VERSION")) and os.path.isfile(os.path.join(o, "StreamDeck", "profile.txt"))


def _original_ort(pfad):
    """macOS: ursprünglicher Ort eines verlegten Programms (Security-Framework, SecTranslocateCreateOriginalPathForURL)."""
    if "/AppTranslocation/" not in pfad:
        return pfad
    try:
        import ctypes
        import ctypes.util
        cf = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreFoundation"))
        sec = ctypes.cdll.LoadLibrary(ctypes.util.find_library("Security"))
        cf.CFURLCreateFromFileSystemRepresentation.restype = ctypes.c_void_p
        cf.CFURLCreateFromFileSystemRepresentation.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_bool]
        sec.SecTranslocateCreateOriginalPathForURL.restype = ctypes.c_void_p
        sec.SecTranslocateCreateOriginalPathForURL.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        cf.CFURLGetFileSystemRepresentation.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_char_p, ctypes.c_long]
        roh = pfad.encode("utf-8")
        url = cf.CFURLCreateFromFileSystemRepresentation(None, roh, len(roh), True)
        orig = sec.SecTranslocateCreateOriginalPathForURL(url, None)
        if orig:
            puffer = ctypes.create_string_buffer(4096)
            if cf.CFURLGetFileSystemRepresentation(orig, True, puffer, 4096):
                return puffer.value.decode("utf-8")
    except Exception:
        pass
    return pfad


def paket_finden(arg):
    if arg:
        return os.path.abspath(arg)
    if os.environ.get("P_PAKET"):
        return os.environ["P_PAKET"]
    start = os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__)
    if ".app/Contents/" in start:
        bundle = start[:start.index(".app/Contents/") + 4]
        start = os.path.join(_original_ort(bundle), "x")
    o = os.path.dirname(start)
    for _ in range(6):
        if _ist_paket(o):
            return o
        o = os.path.dirname(o)
    return ""


def _testlauf(paket, datei):
    from pinst.ablauf import Sitzung
    from pinst.texte import setzen
    setzen("de")
    with open(datei, encoding="utf-8") as f:
        t = json.load(f)
    s = Sitzung(paket, t.get("aktualisieren", False))
    if t.get("xp"):
        s.xp_setzen(t["xp"])
    s.erkennen()
    art = t.get("art", "installieren")
    if art == "deinstallieren":
        plan = s.plan_deinstallieren()
    else:
        wahl = s.vorschlag()
        for k, v in (t.get("wahl") or {}).items():
            wahl[k] = set(v) if k in ("profile", "lua") else v
        plan = s.planen(wahl)
    antw = t.get("antworten") or {}
    zahl = {}
    for x in plan:
        zahl[(x.bereich, x.fall)] = zahl.get((x.bereich, x.fall), 0) + 1
        if x.ziel in antw:
            x.tun = antw[x.ziel]
    print("PLAN", json.dumps({f"{b}/{f}": n for (b, f), n in sorted(zahl.items())}, ensure_ascii=False))
    for x in plan:
        if x.frage or x.fall in ("weg", "kopie", "fremd"):
            print("  ", x.bereich, x.fall, "tun" if x.tun else "lassen", x.ziel)
    if t.get("nur_plan"):
        return
    if art == "deinstallieren":
        erg = s.deinstallieren(plan, lambda m: None)
    else:
        erg = s.ausfuehren(plan, wahl, lambda m: None)
    print("ERGEBNIS", json.dumps(erg.get("zahlen"), ensure_ascii=False), "Sicherung:", bool(erg.get("sicherung")))


def main():
    a = sys.argv[1:]
    paket = a[a.index("--paket") + 1] if "--paket" in a and a.index("--paket") + 1 < len(a) else ""
    paket = paket_finden(paket)
    if "--test" in a:
        _testlauf(paket, a[a.index("--test") + 1])
        return
    from pinst.fenster import Fenster
    if not paket or not _ist_paket(paket):
        import tkinter as tk
        from tkinter import filedialog, messagebox
        w = tk.Tk()
        w.withdraw()
        messagebox.showinfo("P_Profile", "Bitte den entpackten Ordner P_Profile wählen.\n"
                                         "Please choose the unpacked folder P_Profile.")
        paket = filedialog.askdirectory(title="P_Profile")
        w.destroy()
        if not paket or not _ist_paket(paket):
            return
    Fenster(paket, "--aktualisieren" in a, "--wiederherstellen" in a).los()


if __name__ == "__main__":
    main()
