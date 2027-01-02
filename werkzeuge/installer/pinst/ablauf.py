"""Ablauf des Installers: erkennen → Vorschlag → Plan → ausführen; dazu Deinstallieren und Wiederherstellen.

Der Plan ist eine Liste von Schritten, vorab vollständig berechnet und im Fenster gezeigt. Jeder Schritt hat einen
Fall, der sagt, was mit dem Ziel geschieht:
  neu          Ziel fehlt → schreiben
  gleich       Ziel entspricht schon der neuen Fassung → nur Register
  ersetzen     Ziel unverändert (eigene frühere Fassung oder Fassung eines früheren Release) → sichern, schreiben
  geaendert    Ziel ist eine vom Nutzer geänderte P_-Datei / ein geändertes P_-Profil → Frage, Vorgabe: behalten
               (Datei: neue Fassung daneben als <Name>.p_neu)
  fremd        Ziel ist eine fremde Datei (z. B. eigene X-KeyPad-Konfiguration): Konfiguration → Original dauerhaft
               aufheben, ersetzen (Vorgabe ja); Kamera-Sichten, SimLoad-Profile → Frage, Vorgabe behalten;
               Kamera-Datei, die nur X-Cameras selbst angelegte Pilotensicht enthält → wie Konfiguration (Vorgabe ja)
  (Kamera-Dateien mit Sichten der P_Profile werden ohne Frage Sicht für Sicht zusammengeführt, siehe kamera.py:
  eigene und selbst nachgestellte Sichten bleiben bei jeder Aktualisierung und auch beim Deinstallieren erhalten)
  weg          eigene Datei/eigenes Profil, das nicht mehr gebraucht wird (abgewählt, nicht mehr im Paket) und
               unverändert ist → in die Sicherung verschieben bzw. Original zurück
  weg_geaendert   wie weg, aber vom Nutzer geändert → Frage
  kopie        vom Profilwechsel-Plugin früher angelegte Kopie → in die Sicherung
  weitere      anderes Profil mit Namen P_… (z. B. per Doppelklick importiert) → Frage, Vorgabe behalten
Fragen (frage=True) zeigt das Fenster mit Haken; „tun“ ist die Vorgabe bzw. die Wahl des Nutzers.
Eigene Stream-Deck-Profile (andere Namen und IDs) und Dateien, die nie zum Paket gehörten, tauchen im Plan nicht auf.
"""
import json
import os
import shutil

from . import orte, versionen, werte, streamdeck as sd
from .paket import Paket
from .register import Register, Sicherung, original_pfad, entfernen, inhalt
from .texte import T
from . import helfer, kamera as kam

P_KENNUNG = "Einheitlicher Tastensatz STD"     # steht in jeder P_-X-KeyPad-Konfiguration
UEBERSPRINGEN = {"liveries", "objects", "plugins", "cockpit_objects", "sounds", "airfoils", "weapons", "fmod",
                 "manuals", "documentation", "documents"}


def _nur_startsicht(pfad):
    """Kameradatei, wie X-Camera sie beim ersten Einschalten selbst anlegt: genau eine Sicht „Cockpit, Pilot View“, Nummer 1.
    Bliebe sie stehen, hätten alle anderen Sichttasten kein Ziel."""
    try:
        with open(pfad, encoding="utf-8-sig", errors="replace") as f:
            zeilen = [[t.strip() for t in z.split(",")[:3]] for z in f.read().splitlines() if z.strip()]
    except OSError:
        return False
    return len(zeilen) == 2 and zeilen[0][0] == "Category Name" and zeilen[1] == ["Cockpit", "Pilot View", "1"]


class Schritt:
    def __init__(self, bereich, fall, ziel, text, *, quelle=None, daten=None, schluessel=None, h=None, profil=None,
                 geraet=None, frage=False, tun=True, art_neu="neu"):
        self.bereich = bereich          # konfig | kamera | ziffern | lua | python | simload | xplugin | xpilot | sd | sd_plugin | paket
        self.fall = fall
        self.ziel = ziel
        self.text = text
        self.quelle = quelle            # Pfad im Paket
        self.daten = daten              # fertige Bytes (z. B. neutralisierte Konfiguration)
        self.schluessel = schluessel    # Schlüssel in bekannt.json
        self.h = h                      # Prüfsumme der neuen Fassung
        self.profil = profil
        self.geraet = geraet
        self.frage = frage
        self.tun = tun
        self.art_neu = art_neu

    def __repr__(self):
        return f"<{self.bereich} {self.fall} {self.ziel}>"


class Sitzung:
    def __init__(self, paket_ordner, aktualisieren=False):
        self.paket = Paket(paket_ordner)
        self.reg = Register()
        self.aktualisieren = aktualisieren
        self.xp = self._xp_finden()
        self.meldungen = []

    # ------------------------------------------------------------ erkennen

    def _xp_finden(self):
        kand = []
        o = self.paket.ordner
        teile = os.path.normpath(o).split(os.sep)
        if len(teile) >= 3 and teile[-2].lower() == "plugins" and teile[-3].lower() == "resources":
            kand.append(os.sep.join(teile[:-3]) or os.sep)
        kand.append(os.path.dirname(o))                       # alte Lage <X-Plane>/P_Profile
        if self.reg.daten.get("xp"):
            kand.append(self.reg.daten["xp"])
        kand.append(orte.XP_VORGABE if not orte.TEST else os.path.join(orte.TEST, "X-Plane 12"))
        for k in kand:
            if k and os.path.isdir(os.path.join(k, "Aircraft")) and os.path.isdir(os.path.join(k, "Resources")):
                return k
        return ""

    def xp_setzen(self, ordner):
        if os.path.isdir(os.path.join(ordner, "Aircraft")) and os.path.isdir(os.path.join(ordner, "Resources")):
            self.xp = ordner
            return True
        return False

    def geraet_zuordnen(self, modell, art):
        """Unbekanntes Stream Deck: Der Nutzer legt fest, welche Profile es bekommt (gemerkt im Register)."""
        self.reg.daten.setdefault("geraete", {})[modell] = art
        self.reg.speichern()

    def hier(self, pfad):
        """Liegt der Pfad im gewählten X-Plane-Ordner oder bei Stream Deck? Nur dort wird entfernt. Register-Einträge
        eines anderen (verschobenen oder kopierten) X-Plane-Ordners bleiben unberührt stehen."""
        p = os.path.normcase(os.path.abspath(pfad))
        for basis in (self.xp, orte.SD_DATEN):
            if basis:
                b = os.path.normcase(os.path.abspath(basis))
                if p == b or p.startswith(b + os.sep):
                    return True
        return False

    def plugins_ordner(self, *teile):
        return os.path.join(self.xp, "Resources", "plugins", *teile)

    def erkennen(self):
        """Stand des Systems für Fenster und Vorschlag."""
        e = {"xp": self.xp, "sd_ordner": os.path.isdir(orte.SD_PROFILE), "geraete": sd.geraete(orte.SD_PROFILE, self.reg.daten.get("geraete")),
             "version": self.reg.daten.get("version") or "", "aus_v4": self.reg.aus_v4}
        e["geraete_andere"], e["geraete_unbekannt"] = sd.andere_geraete(orte.SD_PROFILE, self.reg.daten.get("geraete"))
        e["plugins"] = {k: os.path.isdir(self.plugins_ordner(ordner)) for k, ordner, _p, _n in self.paket.plugins}
        # mitgelieferte Plugins (nur macOS): wählbar, auch wenn sie noch nicht installiert sind
        e["plugins_da"] = dict(e["plugins"])
        e["mitgeliefert"] = {k: o for k, o, _p, _n in self.paket.plugins if orte.MAC and self.paket.xplane_plugin_dateien(o)}
        for k in e["mitgeliefert"]:
            e["plugins"][k] = True
        e["xpython"] = os.path.isdir(self.plugins_ordner("XPPython3"))
        e["flywithlua"] = os.path.isdir(self.plugins_ordner("FlyWithLua"))
        e["xpilot"] = orte.xpilot_ordner()
        e["flugzeuge"] = self.flugzeuge() if self.xp else {}
        vorhanden = {pid for pid, _o, _m in sd.alle_profile(orte.SD_PROFILE)}
        e["sd_installiert"] = {x.kurz for x in self.paket.profile if vorhanden & set(x.ids().values())}
        e["vormerken"] = self._vormerken()
        e["voraussetzungen"] = versionen.pruefen(self.xp)
        self.stand = e
        return e

    def flugzeuge(self):
        """Kürzel → [(acf, Ordner, konfig_rel, kamera_rel)] der gefundenen Flugzeuge."""
        ac = os.path.join(self.xp, "Aircraft")
        idx = {}
        tiefe0 = ac.rstrip(os.sep).count(os.sep)
        for ordner, unter, dateien in os.walk(ac):
            if ordner.count(os.sep) - tiefe0 >= 4:
                unter[:] = []
            unter[:] = [u for u in unter if u.lower() not in UEBERSPRINGEN and not u.startswith(".")]
            for d in dateien:
                if d.lower().endswith(".acf"):
                    idx.setdefault(d[:-4], []).append(ordner)
        aus = {}
        for x in self.paket.profile:
            for acf, acf_name, konfig, kamera in x.zuordnung:
                for ordner in idx.get(acf, []):
                    if acf_name and not _acf_name_passt(os.path.join(ordner, acf + ".acf"), acf_name):
                        continue
                    aus.setdefault(x.kurz, []).append((acf, ordner, konfig, kamera))
        return aus

    def _vormerken(self):
        p = os.path.join(self.xp, "Output", "preferences", "P_Steuerung.json") if self.xp else ""
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f).get("vormerken") or {}
        except (OSError, ValueError):
            return {}

    # ------------------------------------------------------------ Vorschlag

    def installierte_profile(self):
        """Kürzel, die schon installiert sind (Stream-Deck-Profil vorhanden oder Konfiguration im Register)."""
        aus = set(self.stand["sd_installiert"])
        konfig_namen = {}
        for x in self.paket.profile:
            for _acf, _n, konfig, _k in x.zuordnung:
                konfig_namen[os.path.basename(konfig)] = x.kurz
        for pfad in self.reg.dateien:
            k = konfig_namen.get(os.path.basename(pfad))
            if k:
                aus.add(k)
        return aus

    def vorschlag(self):
        st = self.stand
        alt = self.reg.daten.get("wahl") or {}
        installiert = self.installierte_profile()
        if self.aktualisieren or installiert:
            profile = set(installiert)
        else:
            profile = set(st["flugzeuge"])
        vm = st["vormerken"]
        teil = {}
        for art, feld in (("streamdeck", "sd"), ("xkeypad", "konfig")):
            for k, an in (vm.get(art) or {}).items():
                if k not in self.paket.nach_kurz:
                    continue
                if an:
                    profile.add(k)
                else:
                    teil.setdefault(k, {"sd": True, "konfig": True})[feld] = False
        plugins = {}
        for k, _o, _p, _n in self.paket.plugins:
            vorh = st["plugins"].get(k, False)
            gemerkt = (alt.get("plugins") or {}).get(k)
            if k == "xc" and not gemerkt and "xc" in (alt.get("plugins_fehlten") or []):
                gemerkt = None                                # X-Camera fehlte damals, war also nicht abgewählt: nachgerüstet = vorbelegt
            plugins[k] = st["plugins_da"].get(k, False) if gemerkt is None else (gemerkt and vorh)
        lua = set(alt.get("lua") or [])
        for datei, _de, _en, fuer in self.paket.lua:
            if os.path.exists(os.path.join(self.plugins_ordner("FlyWithLua", "Scripts"), datei)) or \
                    os.path.exists(os.path.join(self.plugins_ordner("FlyWithLua", "P_Skripte_aus"), datei)):
                lua.add(datei)
            if fuer & profile:
                lua.add(datei)
        lua &= {d for d, *_r in self.paket.lua}
        return {"profile": profile, "teil": teil, "plugins": plugins, "lua": lua,
                "aero": alt.get("aero", True),
                "discord": alt.get("discord", os.path.isdir(os.path.join(orte.SD_PLUGINS, "com.elgato.discord.sdPlugin"))),
                "profilwechsel": alt.get("profilwechsel", True), "helfer": alt.get("helfer", True)}

    # ------------------------------------------------------------ Plan

    def _plugin_aus(self, wahl):
        """Kürzel der abgewählten bzw. fehlenden Plugins (XPPython3 und FlyWithLua zählen wie Plugins)."""
        aus = {k for k, an in wahl["plugins"].items() if not an}
        aus |= {k for k, _o, _p, _n in self.paket.plugins if not self.stand["plugins"].get(k, False)}
        if "P_XPilot.lua" not in wahl["lua"] or not self.stand["flywithlua"]:
            aus.add("fwx")
        return aus

    def _lua_aus(self, wahl):
        """Präfixe der Lua-Skripte, die nicht laufen werden: FlyWithLua fehlt, abgewählt oder in P_Settings abgeschaltet."""
        aus = ()
        for datei, praef in self.paket.lua_praefixe.items():
            abgeschaltet = os.path.exists(self.plugins_ordner("FlyWithLua", "P_Skripte_aus", datei)) and \
                not os.path.exists(self.plugins_ordner("FlyWithLua", "Scripts", datei))
            if not self.stand["flywithlua"] or datei not in wahl["lua"] or abgeschaltet:
                aus += praef
        return aus

    def _fall_datei(self, ziel, h_neu, schluessel, bereich):
        """Fall eines Ziels, das geschrieben werden soll."""
        if not os.path.exists(ziel):
            return "neu"
        h = werte.datei_hash(ziel, self.paket.alle_praefixe())
        if h == h_neu:
            return "gleich"
        e = self.reg.dateien.get(ziel)
        if e and e.get("fremd_behalten"):
            return "fremd"                                    # fremde Datei, früher schon behalten
        if e and e.get("hash") and h == e["hash"]:
            return "ersetzen"
        if h in self.paket.bekannte(schluessel) or h in self._bekannt_fuer(ziel):
            return "ersetzen"                                 # auch nach Umbenennen des Flugzeugordners (V1p1 → V1p3)
        if e:
            return "geaendert"
        if bereich == "konfig":
            try:
                with open(ziel, encoding="utf-8-sig", errors="replace") as f:
                    return "geaendert" if P_KENNUNG in f.read() else "fremd"
            except OSError:
                return "fremd"
        if bereich in ("lua", "python", "xpilot", "xplugin"):
            return "geaendert"                                # P_-Name: frühere oder geänderte Fassung von uns
        return "fremd"

    def _privat(self, pfad):
        """Enthält die Datei bzw. der Profilordner private Tasten (orte.private_kennungen)? Dann bleibt sie, wie sie ist."""
        kennungen = orte.private_kennungen()
        if not kennungen:
            return False
        dateien = [pfad] if os.path.isfile(pfad) else \
            [os.path.join(o, d) for o, _u, ds in os.walk(pfad) for d in ds if d == "manifest.json"]
        for p in dateien:
            with open(p, "rb") as f:
                inhalt = f.read()
            if any(b'"' + k in inhalt for k in kennungen):
                return True
        return False

    def _datei_schritt(self, plan, bereich, ziel, text, quelle=None, daten=None, schluessel=None):
        if daten is None:
            with open(quelle, "rb") as f:
                daten = f.read()
        zusammen = None
        if bereich == "kamera" and os.path.exists(ziel):
            with open(ziel, "rb") as f:
                alt = f.read()
            bekannt = self._sichten_bekannt(ziel) | kam.kennungen(daten)
            if kam.von_uns(alt, bekannt) and not _nur_startsicht(ziel):
                daten, zusammen = kam.zusammenfuehren(daten, alt, bekannt)
        h = werte.daten_hash(daten, ziel, self.paket.alle_praefixe())
        if bereich == "konfig" and self._privat(ziel):
            s = Schritt(bereich, "privat", ziel, text)
            s.tun = False
            plan.append(s)
            return s
        fall = self._fall_datei(ziel, h, schluessel, bereich)
        if fall == "gleich" and bereich == "konfig" and werte.datei_hash(ziel) != werte.daten_hash(daten, ziel):
            fall = "ersetzen"                                 # gleiche Fassung, aber andere Plugin-Wahl
        if zusammen is not None and fall != "gleich":
            fall = "ersetzen"                                 # nichts geht verloren, deshalb keine Frage
            self.reg.dateien.get(ziel, {}).pop("fremd_behalten", None)
            if zusammen:
                text += T(f" (eigene Sichten bleiben: {zusammen})", f" (your own views are kept: {zusammen})")
        s = Schritt(bereich, fall, ziel, text, quelle=quelle, daten=daten, schluessel=schluessel, h=h)
        if fall == "geaendert":
            s.frage, s.tun = True, False
        elif fall == "fremd":
            s.frage, s.tun = True, bereich == "konfig" or bereich == "kamera" and _nur_startsicht(ziel)
        plan.append(s)
        return s

    def planen(self, wahl):
        """Alle Schritte der Installation (siehe Kopf)."""
        st = self.stand
        pk = self.paket
        plan = []
        aus = self._plugin_aus(wahl)
        praefixe_aus = tuple(p for k, _o, praef, _n in pk.plugins if k in aus for p in praef) + self._lua_aus(wahl)
        ziele = set()

        # 1. X-KeyPad-Konfigurationen, Kamera-Sichten, Ziffernbilder
        for kurz in sorted(wahl["profile"]):
            if not wahl["teil"].get(kurz, {}).get("konfig", True):
                continue
            for acf, ordner, konfig, kamera in st["flugzeuge"].get(kurz, []):
                q = pk.pfad("X-Plane", "Aircraft", *konfig.split("/"))
                with open(q, encoding="utf-8-sig") as f:
                    text = werte.neutralisieren(f.read(), praefixe_aus)
                z = os.path.join(ordner, os.path.basename(konfig))
                self._datei_schritt(plan, "konfig", z, f"P_{kurz}: {os.path.basename(konfig)}",
                                    daten=text.encode("utf-8"), schluessel="Aircraft/" + konfig)
                ziele.add(z)
                lua_json = os.path.join(os.path.dirname(q), f"X-KeyPad-LUA_{acf}.json")
                if os.path.exists(lua_json):
                    z = os.path.join(ordner, os.path.basename(lua_json))
                    self._datei_schritt(plan, "ziffern", z, f"P_{kurz}: {os.path.basename(lua_json)}", quelle=lua_json,
                                        schluessel="Aircraft/" + os.path.dirname(konfig) + "/" + os.path.basename(lua_json))
                    ziele.add(z)
                if kamera and "xc" not in aus:
                    qk = pk.pfad("X-Plane", "Aircraft", *kamera.split("/"))
                    if os.path.exists(qk):
                        z = os.path.join(ordner, os.path.basename(kamera))
                        self._datei_schritt(plan, "kamera", z, f"P_{kurz}: {os.path.basename(kamera)}", quelle=qk,
                                            schluessel="Aircraft/" + kamera)
                        ziele.add(z)

        # 2. Lua-Skripte (nur mit FlyWithLua); ein abgeschaltetes Skript (P_Skripte_aus) bleibt abgeschaltet
        if st["flywithlua"]:
            for datei, _de, _en, _f in pk.lua:
                if datei not in wahl["lua"]:
                    continue
                z = self.plugins_ordner("FlyWithLua", "Scripts", datei)
                aus_ordner = self.plugins_ordner("FlyWithLua", "P_Skripte_aus", datei)
                if not os.path.exists(z) and os.path.exists(aus_ordner):
                    z = aus_ordner
                self._datei_schritt(plan, "lua", z, datei, quelle=pk.pfad("X-Plane", "FlyWithLua", "Scripts", datei),
                                    schluessel="FlyWithLua/Scripts/" + datei)
                ziele.add(z)

        # 3. XPPython3-Plugin P_Steuerung
        if st["xpython"]:
            for rel, q in pk.python_dateien():
                z = self.plugins_ordner("PythonPlugins", *rel.split(os.sep))
                self._datei_schritt(plan, "python", z, "P_Settings: " + rel.replace(os.sep, "/"), quelle=q,
                                    schluessel="PythonPlugins/" + rel.replace(os.sep, "/"))
                ziele.add(z)

        # 4. SimLoad-Profile (abgeschaltete in profiles/deaktiviert bleiben dort)
        if "slm" not in aus:
            for datei in pk.simload_profile():
                z = self.plugins_ordner("SimLoadManager", "profiles", datei)
                deakt = self.plugins_ordner("SimLoadManager", "profiles", "deaktiviert", datei)
                if not os.path.exists(z) and os.path.exists(deakt):
                    z = deakt
                self._datei_schritt(plan, "simload", z, "SimLoad: " + datei[:-len(".slmprofile")],
                                    quelle=pk.pfad("X-Plane", "SimLoad", "profiles", datei), schluessel="SimLoad/" + datei)
                ziele.add(z)

        # 5. mitgelieferte X-Plane-Plugins (Browser-Fenster)
        for k, ordner in st["mitgeliefert"].items():
            if k in aus:
                continue
            for rel, q in pk.xplane_plugin_dateien(ordner):
                z = self.plugins_ordner(*rel.split(os.sep))
                rel = rel.replace(os.sep, "/")
                self._datei_schritt(plan, "xplugin", z, "Plugin: " + rel, quelle=q, schluessel="Plugins/" + rel)
                ziele.add(z)

        # 6. xPilot-Plugin
        if "xp" not in aus and "fwx" not in aus and st["xpilot"]:
            z = os.path.join(st["xpilot"], "Plugins", "P_XPilot.dll")
            self._datei_schritt(plan, "xpilot", z, "xPilot: P_XPilot.dll", quelle=pk.pfad("xPilot", "P_XPilot.dll"),
                                schluessel="xPilot/P_XPilot.dll")
            ziele.add(z)

        # 7. Dateien, die nicht mehr gebraucht werden: im Register, aber nicht mehr im Plan; alte Paketdateien
        alt_kand = dict.fromkeys(p for p in self.reg.dateien if p not in ziele and self.hier(p))
        for rel in pk.bekannt["alt_dateien"]:
            for z in self._alt_ziele(rel):
                if z not in ziele:
                    alt_kand[z] = None
        self._ziele = ziele
        for z in alt_kand:
            if not os.path.exists(z):
                continue
            e = self.reg.dateien.get(z) or {}
            if e.get("fremd_behalten"):
                continue                                      # fremde Datei, nie ersetzt: nicht anfassen
            h = werte.datei_hash(z, pk.alle_praefixe())
            unveraendert = (e.get("hash") and h == e["hash"]) or h in self._bekannt_fuer(z)
            fall = "weg" if unveraendert else "weg_geaendert"
            s = Schritt("alt", fall, z, os.path.basename(z))
            if fall == "weg_geaendert":
                s.frage, s.tun = True, False
            plan.append(s)

        # 8. Stream Deck
        plan += self._plan_streamdeck(wahl, aus)

        # 9. Paketordner nach Resources/plugins/P_Profile (Updater, Listen für P_Steuerung)
        ziel_paket = self.plugins_ordner("P_Profile")
        if os.path.normcase(os.path.abspath(pk.ordner)) != os.path.normcase(os.path.abspath(ziel_paket)):
            plan.append(Schritt("paket", "neu" if not os.path.exists(ziel_paket) else "ersetzen", ziel_paket,
                                T("Paketordner P_Profile (für Updates)", "Package folder P_Profile (for updates)")))
        return plan

    def _alt_ziele(self, rel):
        """Absolute Ziele eines relativen Pfads aus bekannt.json (alt_dateien)."""
        teile = rel.split("/")
        if teile[0] == "FlyWithLua":
            return [self.plugins_ordner("FlyWithLua", *teile[1:]),
                    self.plugins_ordner("FlyWithLua", "P_Skripte_aus", teile[-1])]
        if teile[0] == "PythonPlugins":
            return [self.plugins_ordner("PythonPlugins", *teile[1:])]
        if teile[0] == "SimLoad":
            return [self.plugins_ordner("SimLoadManager", "profiles", teile[-1])]
        return []

    def _bekannt_fuer(self, ziel):
        """Bekannte Prüfsummen für ein absolutes Ziel (über den Dateinamen; Flugzeugordner können anders heißen)."""
        if not hasattr(self, "_nach_name"):
            self._nach_name = {}
            for schl, liste in self.paket.bekannt["dateien"].items():
                self._nach_name.setdefault(schl.rsplit("/", 1)[-1], set()).update(liste)
        return self._nach_name.get(os.path.basename(ziel), set())

    def _sichten_bekannt(self, ziel):
        """Kennungen aller je ausgelieferten Sichten für eine Kameradatei (über den Dateinamen)."""
        return set(self.paket.bekannt.get("sichten", {}).get(os.path.basename(ziel), ()))

    def _plan_streamdeck(self, wahl, aus):
        pk = self.paket
        plan = []
        if not self.stand["sd_ordner"]:
            return plan
        geraete = self.stand["geraete"]
        vorhanden = {pid: (o, m) for pid, o, m in sd.alle_profile(orte.SD_PROFILE)}
        id_profil = pk.id_zu_profil()
        soll = set()
        for kurz in sorted(wahl["profile"]):
            if not wahl["teil"].get(kurz, {}).get("sd", True):
                continue
            x = pk.nach_kurz[kurz]
            for geraet in sd.pk.GERAETE:
                if geraet not in geraete or geraet not in x.ids():
                    continue
                pid = x.ids()[geraet]
                soll.add(pid)
                name = f"P_{kurz} {sd.pk.GERAETE[geraet][0]}"
                if pid not in vorhanden:
                    plan.append(Schritt("sd", "neu", pid, name, profil=x, geraet=geraet))
                    continue
                fall = "privat" if self._privat(vorhanden[pid][0]) else self._fall_profil(pid, vorhanden[pid][0], kurz)
                s = Schritt("sd", fall, pid, name, profil=x, geraet=geraet)
                if fall == "privat":
                    s.tun = False
                if fall == "geaendert":
                    s.frage, s.tun = True, False
                plan.append(s)
        # nicht mehr gewählt / nicht mehr im Paket
        kandidaten = (set(self.reg.profile) | set(pk.bekannt["alt_profile"]) | set(id_profil)) - soll
        for pid in sorted(kandidaten):
            if pid not in vorhanden:
                continue
            x = id_profil.get(pid, (None, None))[0]
            kurz = x.kurz if x else ""
            unveraendert = self._fall_profil(pid, vorhanden[pid][0], kurz) in ("gleich", "ersetzen")
            name = vorhanden[pid][1].get("Name", pid)
            abgewaehlt = x is not None
            s = Schritt("sd_alt", "weg" if unveraendert else "weg_geaendert", pid, name, profil=x)
            if not unveraendert:
                s.frage, s.tun = True, abgewaehlt       # bewusst abgewählt: Vorgabe weg (liegt in der Sicherung)
            plan.append(s)
        # Kopien des Profilwechsel-Plugins und weitere P_-Profile
        bekannte_ids = pk.alle_ids() | set(pk.bekannt["alt_profile"])
        for pid, (o, m) in sorted(vorhanden.items()):
            if pid in bekannte_ids:
                continue
            if m.get("InstalledByPluginUUID") == sd.pk.PLUGIN_UUID:
                plan.append(Schritt("sd_alt", "kopie", pid, m.get("Name", pid)))
            elif str(m.get("Name", "")).startswith("P_"):
                plan.append(Schritt("sd_alt", "weitere", pid, m.get("Name", pid), frage=True, tun=False))
        # Plugin Profilwechsel
        ziel = os.path.join(orte.SD_PLUGINS, sd.pk.PLUGIN_UUID + ".sdPlugin")
        if wahl["profilwechsel"]:
            plan.append(Schritt("sd_plugin", "ersetzen" if os.path.exists(ziel) else "neu", ziel,
                                T("Stream-Deck-Plugin „P_Profile Profilwechsel“", "Stream Deck plugin “P_Profile Profilwechsel”")))
        elif os.path.exists(ziel):
            plan.append(Schritt("sd_plugin", "weg", ziel, T("Stream-Deck-Plugin „P_Profile Profilwechsel“ entfernen",
                                                             "Remove Stream Deck plugin “P_Profile Profilwechsel”")))
        return plan

    def _fall_profil(self, pid, ordner, kurz):
        tasten = self.paket.alle_plugin_tasten(kurz) if kurz else set()
        h = werte.profil_hash(ordner, tasten)
        q = sd.profil_ordner(self.paket.pfad("StreamDeck", "Profile"), pid)
        if os.path.isdir(q) and h == werte.profil_hash(q, tasten):
            return "gleich"
        e = self.reg.profile.get(pid) or {}
        if e.get("hash") and h == e["hash"]:
            return "ersetzen"
        if h in set(self.paket.bekannt["profile"].get(pid, ())):
            return "ersetzen"
        return "geaendert"

    # ------------------------------------------------------------ ausführen

    def ausfuehren(self, plan, wahl, log, anlass="Installation"):
        """Plan ausführen. Voraussetzung: X-Plane und Stream-Deck-Software beendet (prüft das Fenster vorher)."""
        pk = self.paket
        self.sicherung = Sicherung(anlass)
        self.reg.daten["xp"] = self.xp
        self.reg.daten["sprache"] = wahl.get("sprache") or self.reg.daten.get("sprache") or "de"
        self.reg.speichern()
        n = {"neu": 0, "ersetzt": 0, "behalten": 0, "entfernt": 0}
        behalten = []
        # neue Fassungen behaltener Dateien (<Ziel>.p_neu) werden gleich neu geschrieben, nicht als Rest entfernt
        neben = {s.ziel + ".p_neu" for s in plan if s.fall in ("geaendert", "fremd") and not s.tun}
        for s in plan:
            if s.bereich in ("sd", "sd_alt", "sd_plugin", "paket"):
                continue
            if s.bereich == "alt":
                if s.ziel in neben:
                    continue
                if s.tun:
                    self._datei_weg(s.ziel)
                    n["entfernt"] += 1
                    log(T("entfernt: ", "removed: ") + s.ziel)
                continue
            if s.fall == "privat":
                n["behalten"] += 1
                log("• " + s.text + T(" (private Fassung bleibt)", " (private version is kept)"))
                continue
            self._datei_schreiben(s)
            if s.fall in ("geaendert", "fremd") and not s.tun:
                n["behalten"] += 1
                behalten.append(s)
            elif s.fall == "neu":
                n["neu"] += 1
            elif s.fall != "gleich":
                n["ersetzt"] += 1
            if s.fall != "gleich":
                log(("✓ " if s.tun or s.fall == "neu" else "• ") + s.text)
        self._plugin_ordner_aufraeumen()
        self._sd_ausfuehren(plan, wahl, log, n, behalten)
        for s in plan:
            if s.bereich == "paket":
                self._paket_einspielen(s.ziel, log)
        # fremde Dateien, die nicht mehr Ziel sind, aus dem Register (sie gehören dem Nutzer)
        for z in [z for z, e in self.reg.dateien.items() if e.get("fremd_behalten") and z not in self._ziele]:
            self.reg.datei_vergessen(z)
        # Vormerkungen des Plugins sind erledigt
        self._vormerken_loeschen()
        # Register, Helfer
        self.reg.daten["version"] = pk.version
        self.reg.daten["wahl"] = {"profile": sorted(wahl["profile"]), "plugins": wahl["plugins"],
                                  "plugins_fehlten": sorted(k for k, da in self.stand["plugins_da"].items() if not da),
                                  "lua": sorted(wahl["lua"]), "aero": wahl["aero"], "discord": wahl["discord"],
                                  "profilwechsel": wahl["profilwechsel"], "helfer": wahl["helfer"]}
        self.reg.speichern()
        self.reg.v4_reste_entfernen()
        helfer.version_merken(pk.version)
        if wahl["helfer"] or not self.aktualisieren:
            helfer.einrichten(pk, self.xp, wahl["helfer"], self.aktualisieren)
        self.ergebnis = {"zahlen": n, "behalten": behalten,
                         "sicherung": self.sicherung.ordner if self.sicherung.vorhanden() else ""}
        return self.ergebnis

    def _plugin_ordner_aufraeumen(self):
        """Leere Ordner entfernter mitgelieferter Plugins löschen (os.rmdir lässt Ordner mit Inhalt stehen)."""
        for _k, ordner, _p, _n in self.paket.plugins:
            unter = {os.path.dirname(rel) for rel, _q in self.paket.xplane_plugin_dateien(ordner)}
            for o in sorted(unter, key=len, reverse=True):
                try:
                    os.rmdir(self.plugins_ordner(*o.split(os.sep)))
                except OSError:
                    pass

    def _schreiben(self, ziel, daten):
        os.makedirs(os.path.dirname(ziel), exist_ok=True)
        tmp = ziel + ".p_tmp"
        with open(tmp, "wb") as f:
            f.write(daten)
        os.replace(tmp, ziel)

    def _datei_schreiben(self, s):
        e = self.reg.dateien.get(s.ziel) or {}
        if s.fall == "gleich":
            self.reg.datei_merken(s.ziel, e.get("art") or "p", s.h)
            return
        if s.fall in ("geaendert", "fremd") and not s.tun:
            # Ziel bleibt; neue Fassung daneben
            if not e:
                self.reg.datei_merken(s.ziel, "p" if s.fall == "geaendert" else "ersetzt", None)
                if s.fall == "fremd":
                    self.reg.dateien[s.ziel]["fremd_behalten"] = True
                    self.reg.speichern()
            neben = s.ziel + ".p_neu"
            self.reg.datei_merken(neben, "neu", s.h)
            self._schreiben(neben, s.daten)
            return
        original = None
        if s.fall == "fremd":
            original = original_pfad(s.ziel)
            if not os.path.exists(original):
                os.makedirs(os.path.dirname(original), exist_ok=True)
                shutil.copy2(s.ziel, original)
            art = "ersetzt"
        elif s.fall == "neu":
            art = e.get("art") or "neu"
        else:
            art = e.get("art") or "p"
        if s.fall != "neu":
            self.sicherung.sichern(s.ziel)
        self.reg.datei_merken(s.ziel, art, s.h, original)
        self._schreiben(s.ziel, s.daten)

    def _datei_weg(self, ziel):
        """Eigene Datei entfernen: Original zurück (art ersetzt) oder in die Sicherung verschieben."""
        e = self.reg.dateien.get(ziel) or {}
        orig = e.get("original")
        rest = None                                           # eigene Kamerasichten überleben das Entfernen
        if os.path.basename(ziel).startswith("X-Camera_") and ziel.endswith(".csv"):
            with open(ziel, "rb") as f:
                alt = f.read()
            grund = None
            if e.get("art") == "ersetzt" and orig and os.path.exists(orig):
                with open(orig, "rb") as f:
                    grund = f.read()
            bekannt = self._sichten_bekannt(ziel)
            if kam.von_uns(alt, bekannt):
                rest = kam.nur_eigene(alt, bekannt, grund)
        if e.get("art") == "ersetzt" and orig and os.path.exists(orig):
            self.sicherung.sichern(ziel)
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            shutil.copy2(orig, ziel)
        else:
            self.sicherung.sichern(ziel, verschieben=True)
        if rest:
            self._schreiben(ziel, rest)
        self.reg.datei_vergessen(ziel)

    def _sd_ausfuehren(self, plan, wahl, log, n, behalten):
        pk = self.paket
        geraete = self.stand["geraete"]
        installiert = []
        for s in plan:
            if s.bereich == "sd_alt":
                if s.tun:
                    self.sicherung.sichern(sd.profil_ordner(orte.SD_PROFILE, s.ziel), verschieben=True)
                    self.reg.profil_vergessen(s.ziel)
                    n["entfernt"] += 1
                    log(T("Stream Deck: in die Sicherung: ", "Stream Deck: moved to backup: ") + s.text)
            elif s.bereich == "sd":
                ordner = sd.profil_ordner(orte.SD_PROFILE, s.ziel)
                if s.fall in ("geaendert", "privat") and not s.tun:
                    sd.anmelden(ordner, s.profil.kurz, s.geraet)  # nur Anmeldung beim Plugin, Tasten bleiben
                    if s.fall != "privat":
                        behalten.append(s)
                    n["behalten"] += 1
                    installiert.append((s.profil.kurz, s.geraet))
                    log("• " + s.text + T(" (deine Fassung bleibt)", " (your version is kept)"))
                    continue
                if os.path.exists(ordner):
                    self.sicherung.sichern(ordner)
                self.reg.profil_merken(s.ziel, None)
                aus = self._plugin_aus(wahl)
                weg = set()
                for pl in aus:
                    weg |= pk.plugin_tasten.get((s.profil.kurz, pl), set())
                sd.profil_einspielen(pk, s.profil, s.geraet, orte.SD_PROFILE, geraete, weg,
                                     wahl["aero"], wahl["discord"], wahl.get("sprache") or "de")
                self.reg.profil_merken(s.ziel, werte.profil_hash(ordner, pk.alle_plugin_tasten(s.profil.kurz)))
                installiert.append((s.profil.kurz, s.geraet))
                if s.fall != "gleich":
                    n["neu" if s.fall == "neu" else "ersetzt"] += 1
                    log("✓ Stream Deck: " + s.text)
        for s in plan:
            if s.bereich == "sd_plugin":
                if s.fall == "weg":
                    self.sicherung.sichern(s.ziel, verschieben=True)
                    if s.ziel in self.reg.daten["ordner"]:
                        self.reg.daten["ordner"].remove(s.ziel)
                        self.reg.speichern()
                else:
                    self.reg.ordner_merken(s.ziel)
                    sd.plugin_einspielen(pk, orte.SD_PLUGINS, installiert)
                log("✓ " + s.text)

    def _paket_einspielen(self, ziel, log):
        """Paketordner ersetzen. Der alte enthält nur Dateien eines Release (jederzeit wieder ladbar) und kommt
        deshalb nicht in die Sicherung (sonst je Lauf mehrere hundert MB)."""
        if os.path.exists(ziel):
            entfernen(ziel)
        self.reg.ordner_merken(ziel)
        shutil.copytree(self.paket.ordner, ziel, symlinks=True,
                        ignore=shutil.ignore_patterns(".DS_Store", "__pycache__"))
        log("✓ " + T("Paketordner: ", "Package folder: ") + ziel)

    def _vormerken_loeschen(self):
        p = os.path.join(self.xp, "Output", "preferences", "P_Steuerung.json")
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return
        if d.get("vormerken"):
            self.sicherung.sichern(p)
            d["vormerken"] = {}
            self._schreiben(p, json.dumps(d, indent=1, ensure_ascii=False).encode("utf-8"))

    # ------------------------------------------------------------ Deinstallieren

    def plan_deinstallieren(self):
        """Alles Eigene entfernen; Originale zurück. Geänderte eigene Dateien/Profile: Frage, Vorgabe entfernen
        (sie liegen danach in der Sicherung)."""
        pk = self.paket
        plan = []
        for z in sorted(self.reg.dateien):
            if not os.path.exists(z) or not self.hier(z):
                continue
            e = self.reg.dateien[z]
            if e.get("fremd_behalten"):
                continue                                      # fremde Datei, nie ersetzt
            h = werte.datei_hash(z, pk.alle_praefixe())
            unveraendert = (e.get("hash") and h == e["hash"]) or h in self._bekannt_fuer(z)
            s = Schritt("alt", "weg" if unveraendert else "weg_geaendert", z, os.path.basename(z))
            if not unveraendert:
                s.frage = True
            plan.append(s)
        for z in self.reg.daten["ordner"]:
            if os.path.exists(z) and self.hier(z):
                plan.append(Schritt("ordner", "weg", z, z))
        vorhanden = {pid: (o, m) for pid, o, m in sd.alle_profile(orte.SD_PROFILE)}
        id_profil = pk.id_zu_profil()
        for pid in sorted((set(self.reg.profile) | set(id_profil) | set(pk.bekannt["alt_profile"])) & set(vorhanden)):
            x = id_profil.get(pid, (None, None))[0]
            unveraendert = self._fall_profil(pid, vorhanden[pid][0], x.kurz if x else "") in ("gleich", "ersetzen")
            s = Schritt("sd_alt", "weg" if unveraendert else "weg_geaendert", pid, vorhanden[pid][1].get("Name", pid))
            if not unveraendert:
                s.frage = True
            plan.append(s)
        for pid, (o, m) in sorted(vorhanden.items()):
            if pid not in id_profil and m.get("InstalledByPluginUUID") == sd.pk.PLUGIN_UUID:
                plan.append(Schritt("sd_alt", "kopie", pid, m.get("Name", pid)))
        einst = os.path.join(self.xp, "Output", "preferences", "P_Steuerung.json") if self.xp else ""
        if einst and os.path.exists(einst):
            plan.append(Schritt("ordner", "weg", einst, T("Einstellungen von P_Settings", "P_Settings settings")))
        lage = os.path.join(self.xp, "Output", "preferences", "browserfenster.txt") if self.xp else ""
        if lage and os.path.exists(lage):
            plan.append(Schritt("ordner", "weg", lage, T("Fensterlage des Browser-Fensters", "Position of the browser window")))
        cache = self.plugins_ordner("PythonPlugins", "p_steuerung", "__pycache__") if self.xp else ""
        if cache and os.path.exists(cache):
            plan.append(Schritt("ordner", "weg", cache, "__pycache__"))
        return plan

    def deinstallieren(self, plan, log):
        self.sicherung = Sicherung("Deinstallation")
        n = {"entfernt": 0, "zurueck": 0, "behalten": 0}
        behalten = []
        for s in plan:
            if not s.tun:
                n["behalten"] += 1
                behalten.append(s)
                continue
            if s.bereich == "alt":
                e = self.reg.dateien.get(s.ziel) or {}
                if e.get("art") == "ersetzt" and e.get("original") and os.path.exists(e["original"]):
                    n["zurueck"] += 1
                    log(T("Original zurück: ", "Original restored: ") + s.ziel)
                else:
                    n["entfernt"] += 1
                    log(T("entfernt: ", "removed: ") + s.ziel)
                self._datei_weg(s.ziel)
            elif s.bereich == "sd_alt":
                self.sicherung.sichern(sd.profil_ordner(orte.SD_PROFILE, s.ziel), verschieben=True)
                self.reg.profil_vergessen(s.ziel)
                n["entfernt"] += 1
                log("Stream Deck: " + s.text)
            elif s.bereich == "ordner":
                if s.ziel == os.path.abspath(self.paket.ordner) and orte.WIN:
                    _spaeter_loeschen(s.ziel)                 # läuft gerade aus diesem Ordner
                else:
                    self.sicherung.sichern(s.ziel, verschieben=True)
                n["entfernt"] += 1
                log(T("entfernt: ", "removed: ") + s.text)
        # Pakete-leere Ordner aufräumen
        self._plugin_ordner_aufraeumen()
        for o in (self.plugins_ordner("PythonPlugins", "p_steuerung", "tueren"),
                  self.plugins_ordner("PythonPlugins", "p_steuerung"),
                  self.plugins_ordner("FlyWithLua", "P_Skripte_aus")):
            try:
                os.rmdir(o)
            except OSError:
                pass
        # Zustand: Register und Protokoll in die Sicherung, dann Ordner weg; Helfer zuletzt
        for d in ("register.json", "helfer.log"):
            p = os.path.join(orte.ZUSTAND, d)
            if os.path.exists(p):
                self.sicherung.sichern(p)
        self.ergebnis = {"zahlen": n, "behalten": behalten,
                         "sicherung": self.sicherung.ordner if self.sicherung.vorhanden() else ""}
        helfer.entfernen()
        anderswo = [z for z in self.reg.dateien if os.path.exists(z) and not self.hier(z)]
        if not behalten and not anderswo:
            if os.path.isdir(orte.ZUSTAND):
                shutil.rmtree(orte.ZUSTAND, ignore_errors=True)
        else:
            self.reg.speichern()                              # Behaltenes und Einträge anderer X-Plane-Ordner bleiben
        return self.ergebnis

    # ------------------------------------------------------------ Wiederherstellen

    def wiederherstellen(self, ordner, log):
        """Stand einer Sicherung zurückholen. Stream-Deck-Profile nur einzeln (P_-Profile); eine v4-Sicherung des
        ganzen Profilordners ersetzt nie eigene Profile des Nutzers."""
        self.sicherung = Sicherung("vor_Wiederherstellen")
        ids = self.paket.alle_ids() | set(self.paket.bekannt["alt_profile"]) | set(self.reg.profile)
        n = 0
        for q, orig in inhalt(ordner) or _v4_inhalt(ordner):
            if not os.path.exists(q):
                continue
            if os.path.basename(orig) == "ProfilesV3" and os.path.isdir(q):
                for d in sorted(os.listdir(q)):
                    pid = d[:-len(".sdProfile")].upper() if d.endswith(".sdProfile") else ""
                    if pid in ids:
                        self._zurueck(os.path.join(q, d), os.path.join(orig, d))
                        self.reg.profil_vergessen(pid)
                        self.reg.profile[pid] = {"art": "neu", "hash": None}
                        n += 1
                continue
            self._zurueck(q, orig)
            pid = os.path.basename(orig)[:-len(".sdProfile")].upper() if orig.endswith(".sdProfile") else ""
            if pid:
                self.reg.profile[pid] = {"art": "neu", "hash": None}
            elif orig in self.reg.dateien:
                self.reg.dateien[orig]["hash"] = None
            n += 1
            log(T("zurück: ", "restored: ") + orig)
        self.reg.speichern()
        return {"anzahl": n, "sicherung": self.sicherung.ordner if self.sicherung.vorhanden() else ""}

    def _zurueck(self, q, ziel):
        if os.path.lexists(ziel):
            self.sicherung.sichern(ziel, verschieben=True)
        os.makedirs(os.path.dirname(ziel), exist_ok=True)
        if os.path.isdir(q):
            shutil.copytree(q, ziel, symlinks=True)
        else:
            shutil.copy2(q, ziel)


def _acf_name_passt(acf, wert):
    try:
        with open(acf, encoding="utf-8", errors="replace") as f:
            for zeile in f:
                if zeile.startswith("P acf/_name"):
                    return zeile.rstrip("\r\n")[len("P acf/_name"):].strip() == wert
    except OSError:
        pass
    return False


def _v4_inhalt(ordner):
    """v4-Sicherungen ohne inhalt.txt: Pfade aus dem Ordneraufbau (relativ zum Benutzerordner)."""
    aus = []
    def orig(q):
        rel = os.path.relpath(q, ordner)
        if rel.split(os.sep)[0] in ("Volumes", "Applications", "opt"):   # außerhalb des Benutzerordners
            return os.sep + rel
        return os.path.join(orte.HOME, rel)
    for wurzel, unter, dateien in os.walk(ordner):
        if wurzel.endswith("ProfilesV3"):
            aus.append((wurzel, orig(wurzel)))
            unter[:] = []
            continue
        for d in dateien:
            if d != ".DS_Store":
                aus.append((os.path.join(wurzel, d), orig(os.path.join(wurzel, d))))
    return aus


def _spaeter_loeschen(ordner):
    """Windows: Ordner nach dem Ende des Installers löschen (die laufende .exe liegt darin)."""
    import subprocess
    subprocess.Popen(["cmd", "/c", f'ping -n 6 127.0.0.1 >nul & rmdir /s /q "{ordner}"'],
                     creationflags=0x08000000 | 0x00000008)
