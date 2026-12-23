"""Profile und Skripte an/aus: SimLoad-Profile, Stream-Deck-Profile, X-KeyPad-Konfigurationen, Lua-Skripte, Admin.

SimLoad-Profile (Resources/plugins/SimLoadManager/profiles): Aus = Datei nach profiles/deaktiviert (SimLoad liest nur
  Dateien direkt in profiles/, laut SimLoad-Handbuch), An = zurück. Gelöscht wird nichts. Wirkt beim nächsten Laden des
  Flugzeugs; ein geändertes aktives Profil liest das Fenster über slm.profil_neu_einlesen() sofort neu ein.
Stream-Deck-Profile und X-KeyPad-Konfigurationen: dürfen nur bei beendeter Stream-Deck-Software bzw. beendetem X-Plane
  geschrieben werden. Die Wahl wird deshalb nur vorgemerkt (Abschnitt „vormerken“ in P_Steuerung.json) und vom
  Installer bei seinem nächsten Lauf übernommen (auch beim Update über den Update-Helfer).
Lua-Skripte des Pakets (Liste P_Profile/X-Plane/FlyWithLua/lua.txt): Aus = Datei aus FlyWithLua/Scripts nach
  FlyWithLua/P_Skripte_aus, An = zurück. Wirkt nach dem Neuladen der FlyWithLua-Skripte. Ein Skript, das die
  X-KeyPad-Konfiguration des geladenen Flugzeugs braucht (Pflicht), wird nur nach Bestätigung abgeschaltet: ohne seine
  Befehle verwirft X-KeyPad die ganze Konfiguration.
Admin (Ordner Resources/plugins/P_Admin, nie im Release): eigene Lua-Skripte in P_Admin/*.lua. An = Kopie nach
  FlyWithLua/Scripts, Aus = diese Kopie entfernen, aber nur, wenn sie unverändert der Datei in P_Admin gleicht
  (sonst bleibt sie und es kommt eine Meldung). Der Bereich erscheint nur, wenn der Ordner P_Admin vorhanden ist.
"""
import filecmp
import os
import shutil

from . import kern

K = "P_Verwaltung"
SLM_PROFILE = os.path.join(kern.SLM_ORDNER, "profiles")
SLM_AUS = os.path.join(SLM_PROFILE, "deaktiviert")
LUA_AUS = os.path.join(kern.PLUGINS, "FlyWithLua", "P_Skripte_aus")


def _liste(pfad):
    """Zeilen einer |-Liste des Pakets (ohne Kommentare) als Listen von Feldern."""
    try:
        with open(pfad, encoding="utf-8") as f:
            return [z.rstrip("\n").split("|") for z in f if z.strip() and not z.startswith("#")]
    except OSError:
        return []


def _verschieben(quelle, ziel_ordner):
    os.makedirs(ziel_ordner, exist_ok=True)
    ziel = os.path.join(ziel_ordner, os.path.basename(quelle))
    if os.path.exists(ziel):
        raise OSError(f"{os.path.basename(quelle)} liegt schon in {ziel_ordner}")
    shutil.move(quelle, ziel)


# ------------------------------------------------------------------------------------------- SimLoad-Profile

def slm_profile():
    """[(Dateiname, an?)] aller SimLoad-Profile, alphabetisch."""
    aus = []
    for ordner, an in ((SLM_PROFILE, True), (SLM_AUS, False)):
        if os.path.isdir(ordner):
            aus += [(d, an) for d in os.listdir(ordner) if d.endswith(".slmprofile")]
    return sorted(aus, key=lambda e: e[0].lower())


def slm_schalten(datei, an):
    try:
        if an:
            _verschieben(os.path.join(SLM_AUS, datei), SLM_PROFILE)
        else:
            _verschieben(os.path.join(SLM_PROFILE, datei), SLM_AUS)
        kern.meldung(f"SimLoad-Profil {'an' if an else 'aus'}: {datei} (wirkt beim nächsten Laden des Flugzeugs)", K)
        return True
    except OSError as e:
        kern.meldung(f"SimLoad-Profil nicht geschaltet: {e}", K)
        return False


# ------------------------------------------------------------------------------------------- vormerken

def stream_deck_profile():
    """[(Kürzel, Anzeigename)] aus P_Profile/StreamDeck/profile.txt."""
    return [(z[0], z[1]) for z in _liste(os.path.join(kern.PAKET, "StreamDeck", "profile.txt")) if len(z) > 1]


def xkeypad_konfigurationen():
    """[(Kürzel, Konfiguration relativ zu Aircraft)] aus P_Profile/X-Plane/zuordnung.txt."""
    return [(z[0], z[3]) for z in _liste(os.path.join(kern.PAKET, "X-Plane", "zuordnung.txt")) if len(z) > 3 and z[3]]


def vorgemerkt(art, kuerzel):
    """True/False = vorgemerkt an/aus; None = nichts vorgemerkt (Stand wie installiert)."""
    return kern.abschnitt("vormerken").get(art, {}).get(kuerzel)


def vormerken(art, kuerzel, an):
    kern.abschnitt("vormerken").setdefault(art, {})[kuerzel] = bool(an)
    kern.merken()


# ------------------------------------------------------------------------------------------- Lua-Skripte des Pakets

def paket_skripte():
    """[(Datei, Zweck, Pflicht-Profile als Menge, an?)] aus P_Profile/X-Plane/FlyWithLua/lua.txt
    (Zeile wie vom Paketbau geschrieben: Datei | Text DE | Text EN | Profile, die es brauchen, durch Komma getrennt;
    leer = alle). Der Zweck kommt in der gewählten Sprache (fehlt der englische Text, der deutsche)."""
    aus = []
    for z in _liste(os.path.join(kern.PAKET, "X-Plane", "FlyWithLua", "lua.txt")):
        datei = z[0]
        de = z[1] if len(z) > 1 else ""
        en = z[2] if len(z) > 2 else ""
        zweck = kern.t(en or de, de)
        pflicht = {p.strip() for p in (z[3] if len(z) > 3 else "").split(",") if p.strip()}
        an = os.path.exists(os.path.join(kern.FWL_SKRIPTE, datei))
        aus.append((datei, zweck, pflicht, an))
    return aus


def pflicht_jetzt(pflicht):
    """True, wenn das geladene Flugzeug das Skript braucht (leere Pflicht-Menge = alle Flugzeuge)."""
    if not pflicht:
        return True
    _icao, datei, _pfad = kern.flugzeug()
    acf = datei[:-4] if datei.lower().endswith(".acf") else datei
    for z in _liste(os.path.join(kern.PAKET, "X-Plane", "zuordnung.txt")):
        if len(z) > 1 and z[1] == acf and z[0] in pflicht:
            return True
    return False


def lua_schalten(datei, an):
    try:
        if an:
            _verschieben(os.path.join(LUA_AUS, datei), kern.FWL_SKRIPTE)
        else:
            _verschieben(os.path.join(kern.FWL_SKRIPTE, datei), LUA_AUS)
        kern.meldung(f"Lua-Skript {'an' if an else 'aus'}: {datei} (wirkt nach dem Neuladen der FlyWithLua-Skripte)", K)
        return True
    except OSError as e:
        kern.meldung(f"Lua-Skript nicht geschaltet: {e}", K)
        return False


def flywithlua_neu_laden():
    if not kern.kommando("FlyWithLua/debugging/reload_scripts"):
        kern.meldung("FlyWithLua ist nicht geladen", K)


# ------------------------------------------------------------------------------------------- Admin

def admin_da():
    return os.path.isdir(kern.ADMIN)


def admin_skripte():
    """[(Datei, an?, Kopie verändert?)] der Lua-Skripte in P_Admin."""
    if not admin_da():
        return []
    aus = []
    for d in sorted(os.listdir(kern.ADMIN), key=str.lower):
        if d.endswith(".lua"):
            kopie = os.path.join(kern.FWL_SKRIPTE, d)
            an = os.path.exists(kopie)
            veraendert = an and not filecmp.cmp(kopie, os.path.join(kern.ADMIN, d), shallow=False)
            aus.append((d, an, veraendert))
    return aus


def admin_schalten(datei, an):
    quelle, kopie = os.path.join(kern.ADMIN, datei), os.path.join(kern.FWL_SKRIPTE, datei)
    try:
        if an:
            if os.path.exists(kopie):
                raise OSError(f"{datei} liegt schon in FlyWithLua/Scripts")
            shutil.copy2(quelle, kopie)
        else:
            if not filecmp.cmp(kopie, quelle, shallow=False):
                raise OSError(f"{datei} in FlyWithLua/Scripts weicht von P_Admin ab – bleibt stehen")
            os.remove(kopie)
        kern.meldung(f"Admin-Skript {'an' if an else 'aus'}: {datei} (wirkt nach dem Neuladen der FlyWithLua-Skripte)", K)
        return True
    except OSError as e:
        kern.meldung(f"Admin-Skript nicht geschaltet: {e}", K)
        return False
