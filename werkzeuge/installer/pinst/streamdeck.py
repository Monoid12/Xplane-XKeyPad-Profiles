"""Stream-Deck-Profile und das Plugin „P_Profile Profilwechsel“ (nur bei beendeter Stream-Deck-Software).

Profile liegen unter fester ID (StreamDeck/profile.txt) in ProfilesV3/<ID>.sdProfile. Beim Einspielen:
  1. Platzhalter der Geräte-Kennung durch die Kennung des eigenen Geräts ersetzen (aus vorhandenen Profilen gelesen).
  2. Tasten abgewählter Plugins entfernen (auch in Mehrfachaktionen), danach Ordner-Tasten, deren Seite nur noch
     „Zurück“ enthält; der Platz bleibt leer.
  3. Discord- und AeroACARS-Tasten der Startseite nach Wahl behalten oder entfernen.
  4. Tastenbilder ZURÜCK/STUMM/TAUB auf die gewählte Sprache stellen.
  5. Beim Plugin anmelden: InstalledByPluginUUID, PreconfiguredName („profiles/P_<K>_<XL|Plus>“) und ReadOnly=false
     in der manifest.json. So wechselt das Plugin auf genau dieses Profil, ohne dass die Stream-Deck-Software eine
     Kopie mit neuer ID anlegt.
Eigene Profile des Nutzers (andere IDs) werden nie verändert. Kopien, die die Stream-Deck-Software früher vom Plugin
installiert hat (unsere Plugin-Kennung, andere ID), räumt der Installer in die Sicherung.
"""
import json
import os
import re
import shutil

from . import orte
from . import paket as pk
from . import werte

AEROACARS = "eu.german-sky-group.aeroacars"
DISCORD = "com.elgato.discord"
SPRACHBILD = {
    "de": {"back": "zurueck.png", "prev": "zurueck.png", "next": "vor.png", "mute": "d_mute.png",
           "mute_an": "d_mute_an.png", "deaf": "d_deaf.png", "deaf_an": "d_deaf_an.png"},
    "en": {"back": "en_back.png", "prev": "en_prev.png", "next": "en_next.png", "mute": "en_mute.png",
           "mute_an": "en_mute_an.png", "deaf": "en_deaf.png", "deaf_an": "en_deaf_an.png"},
}


def lesen(pfad):
    with open(pfad, encoding="utf-8-sig") as f:
        return json.load(f)


def schreiben(pfad, daten):
    tmp = pfad + ".p_tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, pfad)


def profil_ordner(sd, pid):
    return os.path.join(sd, pid.upper() + ".sdProfile")


def alle_profile(sd):
    """[(ID groß, Ordner, manifest)] aller Profile in ProfilesV3."""
    aus = []
    for d in sorted(os.listdir(sd)) if os.path.isdir(sd) else []:
        if not d.endswith(".sdProfile"):
            continue
        o = os.path.join(sd, d)
        try:
            m = lesen(os.path.join(o, "manifest.json"))
        except (OSError, ValueError):
            continue
        aus.append((d[:-len(".sdProfile")].upper(), o, m))
    return aus


def _produkt(kennung):
    """USB-Produktnummer aus „@(1)[4057/143/…]“ oder None (z. B. Stream Deck Mobile)."""
    m = re.match(r"@\(\d+\)\[4057/(\d+)/", kennung or "")
    return int(m.group(1)) if m else None


def _kennungen(sd):
    """[(Modell oder "", Kennung)] aller bekannten Geräte: zuerst aus vorhandenen Profilen, dann aus der Geräteliste
    der Stream-Deck-Software (Gerät angeschlossen, aber noch ohne Profil), zuletzt direkt aus USB."""
    aus = []
    for _pid, _o, m in alle_profile(sd):
        g = m.get("Device") or {}
        if g.get("UUID") and "P0PROFIL" not in g["UUID"]:
            aus.append((g.get("Model") or "", g["UUID"]))
    return aus + [("", k) for k in orte.sd_geraeteliste() + orte.usb_geraete()]


def geraete(sd):
    """{'xl': (Modell, Kennung), 'plus': (Modell, Kennung)} der bekannten Geräte (je Modell die erste echte Kennung).
    Das Modell steht im Profil; fehlt es, bestimmt es die USB-Produktnummer der Kennung."""
    je_modell = {}
    for modell, kennung in _kennungen(sd):
        modell = modell or pk.USB_MODELL.get(_produkt(kennung), "")
        if modell:
            je_modell.setdefault(modell, kennung)
    aus = {}
    for modell in pk.MODELLE_XL:
        if modell in je_modell:
            aus["xl"] = (modell, je_modell[modell])
            break
    if pk.MODELL_PLUS in je_modell:
        aus["plus"] = (pk.MODELL_PLUS, je_modell[pk.MODELL_PLUS])
    return aus


def andere_geraete(sd):
    """Bekannte Elgato-Geräte, für die es keine P_-Profile gibt (Modellnummer oder „USB <Nr.>“), für die Meldung im
    Fenster."""
    aus = []
    for modell, kennung in _kennungen(sd):
        nr = _produkt(kennung)
        if nr is None or nr in pk.USB_MODELL or modell in (*pk.MODELLE_XL, pk.MODELL_PLUS):
            continue
        name = modell or f"USB {nr}"
        if name not in aus:
            aus.append(name)
    return aus


def _seiten_dateien(ordner):
    wurzel = os.path.join(ordner, "Profiles")
    for sid in os.listdir(wurzel) if os.path.isdir(wurzel) else []:
        mf = os.path.join(wurzel, sid, "manifest.json")
        if os.path.exists(mf):
            yield sid, os.path.join(wurzel, sid), mf


def _aktionen(seite):
    for c in seite.get("Controllers") or []:
        for pos, a in list((c.get("Actions") or {}).items()):
            yield c, pos, a


def _trifft(a, weg):
    if (a.get("Settings") or {}).get("KeyName") in weg:
        return True
    return any(_trifft(x, weg) for x in a.get("Actions") or [] if isinstance(x, dict))


def plugin_tasten_entfernen(ordner, weg):
    """Tasten mit X-KeyPad-Namen aus weg entfernen, dann wiederholt Ordner-Tasten auf Seiten, die nur noch „Zurück“
    enthalten (Platz bleibt leer)."""
    if not weg:
        return
    seiten = {}
    for sid, _so, mf in _seiten_dateien(ordner):
        seiten[sid.upper()] = {"mf": mf, "pm": lesen(mf), "geaendert": False, "leer": False}
    for s in seiten.values():
        for c, pos, a in _aktionen(s["pm"]):
            if _trifft(a, weg):
                del c["Actions"][pos]
                s["geaendert"] = True
    runde = True
    while runde:
        runde = False
        for s in seiten.values():
            if s["geaendert"] and not s["leer"] and all(a.get("UUID") == werte.ZURUECK for _c, _p, a in _aktionen(s["pm"])):
                s["leer"] = True
        for s in seiten.values():
            for c, pos, a in _aktionen(s["pm"]):
                kind = seiten.get(str((a.get("Settings") or {}).get("ProfileUUID", "")).upper())
                if a.get("UUID") == werte.ORDNER and kind and kind["leer"]:
                    del c["Actions"][pos]
                    s["geaendert"] = runde = True
    for s in seiten.values():
        if s["geaendert"]:
            schreiben(s["mf"], s["pm"])


def _startseite(ordner):
    m = lesen(os.path.join(ordner, "manifest.json"))
    sid = m["Pages"]["Pages"][0].upper()
    so = os.path.join(ordner, "Profiles", sid)
    if not os.path.isdir(so):                                # Seitenordner können klein geschrieben sein
        for d in os.listdir(os.path.join(ordner, "Profiles")):
            if d.upper() == sid:
                so = os.path.join(ordner, "Profiles", d)
    return so, os.path.join(so, "manifest.json")


def zusatztasten(ordner, aero, discord):
    """Discord-/AeroACARS-Tasten der Startseite: an = wie im Paket, aus = entfernt."""
    so, mf = _startseite(ordner)
    pm = lesen(mf)
    geaendert = False
    for uuid, an in ((AEROACARS, aero), (DISCORD, discord)):
        if an:
            continue
        for c, pos, a in _aktionen(pm):
            if (a.get("Plugin") or {}).get("UUID") == uuid:
                del c["Actions"][pos]
                geaendert = True
    if geaendert:
        schreiben(mf, pm)


def sprache(ordner, spr, sprach_ordner):
    """Bilder der Rollen ZURÜCK/VOR/STUMM/TAUB auf allen Seiten auf die gewählte Sprache stellen."""
    rolle = {datei: r for tab in SPRACHBILD.values() for r, datei in tab.items()}
    for _sid, so, mf in _seiten_dateien(ordner):
        pm = lesen(mf)
        geaendert = False
        for _c, _pos, a in _aktionen(pm):
            for st in a.get("States") or []:
                datei = (st.get("Image") or "").replace("Images/", "", 1)
                if datei not in rolle:
                    continue
                r = rolle[datei]
                if r in ("prev", "back"):
                    r = "back" if a.get("UUID") == werte.ZURUECK else "prev"
                neu = SPRACHBILD[spr][r]
                ziel = os.path.join(so, "Images", neu)
                if not os.path.exists(ziel):
                    q = os.path.join(sprach_ordner, spr, neu)
                    if not os.path.exists(q):
                        continue
                    os.makedirs(os.path.dirname(ziel), exist_ok=True)
                    shutil.copy2(q, ziel)
                if st.get("Image") != "Images/" + neu:
                    st["Image"] = "Images/" + neu
                    geaendert = True
        if geaendert:
            schreiben(mf, pm)


def geraet_eintragen(ordner, ersetzen):
    """Platzhalter der Geräte-Kennungen ({Platzhalter: eigene Kennung}) in allen manifest.json ersetzen (reiner
    Text). Beide Geräte: ein XL-Profil schaltet über Mehrfachaktionen auch das Plus-Profil."""
    for wurzel, _u, dateien in os.walk(ordner):
        for d in dateien:
            if d == "manifest.json":
                p = os.path.join(wurzel, d)
                with open(p, encoding="utf-8-sig") as f:
                    t = f.read()
                neu = t
                for platz, kennung in ersetzen.items():
                    neu = neu.replace(platz, kennung)
                if neu != t:
                    tmp = p + ".p_tmp"
                    with open(tmp, "w", encoding="utf-8") as f:
                        f.write(neu)
                    os.replace(tmp, p)


def anmelden(ordner, kurz, geraet):
    mf = os.path.join(ordner, "manifest.json")
    m = lesen(mf)
    m.update({"InstalledByPluginUUID": pk.PLUGIN_UUID,
              "PreconfiguredName": f"profiles/P_{kurz}_{'XL' if geraet == 'xl' else 'Plus'}", "ReadOnly": False})
    schreiben(mf, m)


def profil_einspielen(paket, profil, geraet, sd, geraete, weg_tasten, aero, discord, spr):
    """Profil aus dem Paket nach ProfilesV3 kopieren und einrichten (Ziel muss vorher gesichert/entfernt sein)."""
    pid = profil.ids()[geraet]
    q = profil_ordner(paket.pfad("StreamDeck", "Profile"), pid)
    z = profil_ordner(sd, pid)
    tmp = z + ".p_tmp"
    if os.path.exists(tmp):
        shutil.rmtree(tmp)
    shutil.copytree(q, tmp)
    geraet_eintragen(tmp, {pk.PLATZ[g]: geraete[g][1] for g in geraete})
    plugin_tasten_entfernen(tmp, weg_tasten)
    zusatztasten(tmp, aero, discord)
    sprache(tmp, spr, paket.pfad("StreamDeck", "Sprache"))
    anmelden(tmp, profil.kurz, geraet)
    if os.path.exists(z):
        shutil.rmtree(z)
    os.replace(tmp, z)
    return z


def plugin_einspielen(paket, ziel_plugins, installiert):
    """Plugin nach Stream Deck/Plugins kopieren; manifest.json („Profiles“), profile.json und profiles/ nur mit den
    installierten Profilen [(Kürzel, Gerät)]. Gibt den Plugin-Ordner zurück."""
    q = paket.sd_plugin()
    z = os.path.join(ziel_plugins, pk.PLUGIN_UUID + ".sdPlugin")
    tmp = z + ".p_tmp"
    if os.path.exists(tmp):
        shutil.rmtree(tmp)
    shutil.copytree(q, tmp, ignore=shutil.ignore_patterns("logs", "profiles"))
    os.makedirs(os.path.join(tmp, "profiles"))
    m = lesen(os.path.join(tmp, "manifest.json"))
    eintraege, namen = [], []
    for kurz, geraet in installiert:
        name = f"profiles/P_{kurz}_{'XL' if geraet == 'xl' else 'Plus'}"
        datei = paket.einzelimport(kurz, geraet)
        if os.path.exists(datei):
            shutil.copy2(datei, os.path.join(tmp, name + ".streamDeckProfile"))
        eintraege.append({"Name": name, "DeviceType": 2 if geraet == "xl" else 7, "Readonly": False,
                          "DontAutoSwitchWhenInstalled": True, "AutoInstall": False})
        namen.append(name)
    m["Profiles"] = eintraege
    schreiben(os.path.join(tmp, "manifest.json"), m)
    with open(os.path.join(tmp, "profile.json"), "w", encoding="utf-8") as f:
        json.dump(namen, f, indent=1)
    os.makedirs(ziel_plugins, exist_ok=True)
    if os.path.exists(z):
        shutil.rmtree(z)
    os.replace(tmp, z)
    return z
