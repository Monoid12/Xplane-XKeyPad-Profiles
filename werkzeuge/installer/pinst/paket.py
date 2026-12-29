"""Inhalt des Pakets P_Profile (Ordner, in dem der Installer liegt, bzw. Resources/plugins/P_Profile).

Paketdateien (|-getrennt, # = Kommentar):
  VERSION                                  Versionsnummer
  StreamDeck/profile.txt                   Kürzel | Name | ID XL | ID Plus | ID + XL
  StreamDeck/Profile/<ID>.sdProfile        Profile, Geräte-Kennungen als Platzhalter
  StreamDeck/Einzelimport/P_<K>_<XL|Plus|PlusXL>.streamDeckProfile   dieselben Profile als Einzeldatei
  StreamDeck/Sprache/de|en/*.png           Tastenbilder je Sprache
  StreamDeck/Plugin/local.pprofile.profilwechsel.sdPlugin     Plugin für den automatischen Profilwechsel (ohne
                                           Profile; die trägt der Installer für die installierten Profile ein)
  X-Plane/zuordnung.txt                    Kürzel | acf | Wert „P acf/_name“ oder leer | Konfiguration | Kamera
  X-Plane/Aircraft/…                       X-KeyPad-Konfigurationen, X-Camera-Sichten, Ziffernbilder (LUA)
  X-Plane/plugins.txt                      Kürzel | Ordner in Resources/plugins | Präfixe | Anzeigename
  X-Plane/plugin_tasten.txt                Profil | Plugin-Kürzel | Tastennamen (TAB-getrennt)
  X-Plane/FlyWithLua/lua.txt, Scripts/     Lua-Skripte: Datei | Text DE | Text EN | Profile, die es brauchen |
                                           Präfixe der Kommandos und Datarefs, die das Skript anlegt
  X-Plane/PythonPlugins/                   XPPython3-Plugin P_Steuerung (PI_P_Steuerung.py, p_steuerung/)
  X-Plane/SimLoad/profiles/*.slmprofile    SimLoad-Profile
  X-Plane/Plugins/<Ordner>/                mitgelieferte X-Plane-Plugins (Browser-Fenster, nur macOS)
  xPilot/P_XPilot.dll                      Plugin für den xPilot-Client
  bekannt.json                             Prüfsummen früherer Fassungen (siehe werte.py) und alte Paketdateien
"""
import json
import os

PLATZ = {"xl": "@(1)[4057/143/P0PROFILXL000]", "plus": "@(1)[4057/132/P0PROFILPLUS0]",
         "plusxl": "@(1)[4057/198/P0PROFILPXL00]"}
MODELLE_XL = ("20GAT9902", "20GAT9901")
MODELL_PLUS = "20GBD9901"
MODELL_PLUSXL = "20GBX9901"
# Gerät → (Endung der Profilnamen, Anzeigename, Gerätetyp der Stream-Deck-Software)
GERAETE = {"xl": ("XL", "Stream Deck XL", 2), "plus": ("Plus", "Stream Deck +", 7), "plusxl": ("PlusXL", "Stream Deck + XL", 13)}
# Baureihe = Anfang der Modellnummer: So laufen auch neue Ausführungen eines Geräts (20GAT9903, 20GBX9902 …) mit
BAUREIHE = {"20GAT": "xl", "20GBD": "plus", "20GBX": "plusxl"}
# Geräte ohne passende Tastenzahl, für eine verständliche Meldung
ANDERE = {"20GAA": "Stream Deck", "20GBA": "Stream Deck", "20GAI": "Stream Deck Mini", "20GBJ": "Stream Deck Neo", "20GBF": "Stream Deck Pedal"}
# USB-Produktnummer (Hersteller 4057 = Elgato) → Modell: XL 0x6C und 0x8F, Stream Deck + 0x84, Stream Deck + XL 0xC6
USB_MODELL = {108: "20GAT9901", 143: "20GAT9902", 132: MODELL_PLUS, 198: MODELL_PLUSXL}
PLUGIN_UUID = "local.pprofile.profilwechsel"


def _zeilen(pfad):
    try:
        with open(pfad, encoding="utf-8-sig") as f:
            return [z.rstrip("\r\n").split("|") for z in f if z.strip() and not z.startswith("#")]
    except OSError:
        return []


class Profil:
    def __init__(self, kurz, name, xl, plus, plusxl=""):
        self.kurz, self.name, self.xl, self.plus, self.plusxl = kurz, name, xl.upper(), plus.upper(), plusxl.upper()
        self.zuordnung = []                 # [(acf, acf_name, konfig, kamera)]
        self.lua = set()                    # Lua-Skripte, die dieses Profil braucht

    def ids(self):
        return {g: i for g, i in (("xl", self.xl), ("plus", self.plus), ("plusxl", self.plusxl)) if i}


class Paket:
    def __init__(self, ordner):
        self.ordner = os.path.abspath(ordner)
        p = self.pfad
        self.version = open(p("VERSION"), encoding="utf-8").read().strip()
        self.profile = [Profil(*z[:5]) for z in _zeilen(p("StreamDeck", "profile.txt")) if len(z) >= 4]
        self.nach_kurz = {x.kurz: x for x in self.profile}
        for z in _zeilen(p("X-Plane", "zuordnung.txt")):
            if len(z) >= 5 and z[0] in self.nach_kurz:
                self.nach_kurz[z[0]].zuordnung.append((z[1], z[2], z[3], z[4]))
        # Plugins: [(Kürzel, Ordner, Präfixe, Anzeigename)]
        self.plugins = [(z[0], z[1], tuple(x for x in z[2].split(",") if x), z[3])
                        for z in _zeilen(p("X-Plane", "plugins.txt")) if len(z) >= 4]
        self.plugin_tasten = {}             # (Profil, Plugin) → {Tastennamen}
        for z in _zeilen(p("X-Plane", "plugin_tasten.txt")):
            if len(z) >= 3:
                self.plugin_tasten[(z[0], z[1])] = set(z[2].split("\t"))
        # Lua: [(Datei, Text DE, Text EN, {Profile})]
        self.lua = []
        self.lua_praefixe = {}              # Skript → Präfixe seiner Kommandos und Datarefs
        for z in _zeilen(p("X-Plane", "FlyWithLua", "lua.txt")):
            profile = {k.strip() for k in (z[3] if len(z) > 3 else "").split(",") if k.strip()}
            self.lua.append((z[0], z[1] if len(z) > 1 else "", z[2] if len(z) > 2 else "", profile))
            self.lua_praefixe[z[0]] = tuple(x for x in (z[4] if len(z) > 4 else "").split(",") if x)
            for k in profile:
                if k in self.nach_kurz:
                    self.nach_kurz[k].lua.add(z[0])
        try:
            with open(p("bekannt.json"), encoding="utf-8") as f:
                self.bekannt = json.load(f)
        except (OSError, ValueError):
            self.bekannt = {}
        self.bekannt.setdefault("dateien", {})   # relativer Zielpfad → [Prüfsummen]
        self.bekannt.setdefault("profile", {})   # Profil-ID → [Prüfsummen]
        self.bekannt.setdefault("alt_dateien", [])  # Zielpfade früherer Versionen, die es nicht mehr gibt
        self.bekannt.setdefault("alt_profile", [])  # Profil-IDs früherer Versionen, die es nicht mehr gibt

    def pfad(self, *teile):
        return os.path.join(self.ordner, *teile)

    def alle_praefixe(self):
        return tuple(x for pl in self.plugins for x in pl[2]) + tuple(x for v in self.lua_praefixe.values() for x in v)

    def alle_plugin_tasten(self, kurz):
        aus = set()
        for (profil, _pl), tasten in self.plugin_tasten.items():
            if profil == kurz:
                aus |= tasten
        return aus

    def alle_ids(self):
        return {i for x in self.profile for i in x.ids().values()}

    def id_zu_profil(self):
        aus = {}
        for x in self.profile:
            for g, i in x.ids().items():
                aus[i] = (x, g)
        return aus

    def bekannte(self, schluessel):
        return set(self.bekannt["dateien"].get(schluessel, ()))

    # ------------------------------------------------------------ Dateien des Pakets

    def python_dateien(self):
        """[(Pfad relativ zu PythonPlugins, Pfad im Paket)] des Plugins P_Steuerung."""
        wurzel = self.pfad("X-Plane", "PythonPlugins")
        aus = []
        for ordner, unter, dateien in os.walk(wurzel):
            unter[:] = sorted(u for u in unter if u != "__pycache__")
            for d in sorted(dateien):
                if d.startswith(".") or d.endswith(".pyc"):
                    continue
                q = os.path.join(ordner, d)
                aus.append((os.path.relpath(q, wurzel), q))
        return aus

    def xplane_plugin_dateien(self, ordner):
        """[(Pfad relativ zu Resources/plugins, Pfad im Paket)] eines mitgelieferten X-Plane-Plugins."""
        wurzel = self.pfad("X-Plane", "Plugins")
        aus = []
        for o, unter, dateien in os.walk(os.path.join(wurzel, ordner)):
            unter.sort()
            for d in sorted(dateien):
                if not d.startswith("."):
                    q = os.path.join(o, d)
                    aus.append((os.path.relpath(q, wurzel), q))
        return aus

    def simload_profile(self):
        wurzel = self.pfad("X-Plane", "SimLoad", "profiles")
        return sorted(d for d in os.listdir(wurzel) if d.endswith(".slmprofile")) if os.path.isdir(wurzel) else []

    def sd_plugin(self):
        return self.pfad("StreamDeck", "Plugin", PLUGIN_UUID + ".sdPlugin")

    def einzelimport(self, kurz, geraet):
        return self.pfad("StreamDeck", "Einzelimport", f"P_{kurz}_{GERAETE[geraet][0]}.streamDeckProfile")
