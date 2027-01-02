P_ Profiles for X-Plane 12 – version 6.0
Stream Deck profiles (Stream Deck XL, + and + XL) with X-KeyPad – keys as in the cockpit
© 2026 Michael Damhorst · CC BY-NC-SA 4.0
(Deutsch: siehe LIESMICH.txt)

76 aircraft, 198 profiles (66 each for Stream Deck XL, + and + XL)

 Airliners
  Zibo / LevelUp 737-800 Zibo, 737-600, 737-700, 737-800, 737-900, 737-900ER (LevelUp)
  FlyJSim        737-200 TwinJet, Dash 8-400 (Q4XP)
  Felis          747-200, 747-200F
  Sparky         747-400 (freeware)
  FPS            747-8, 747-8F, E175, E190, E195
  FlightFactor   757-200, 757-300, 757-C32, 757-RF
                 767-200ER, 767-300ER, 767F, 767SF, 767-400ER
                 777-200ER, 777-200LR, 777-300ER, 777F
                 A350 XWB
  ToLiss         A319, A320neo, A321, A330-900, A340-600
  Laminar        A330-300
  Rotate         MD-11, MD-11F
  DeltaWing      ATR 72-600
  X-Crafts       ERJ 135, ERJ 140, ERJ 145, ERJ 145XR, Legacy 600
                 E170, E175, E190, E195, Lineage 1000
  Just Flight    BAe 146-100, -200, -300
  Colimata       Concorde
 Business jets
  Hot Start      Challenger 650
  Aerobask       Falcon 8X, Phenom 300
  AKD            Gulfstream G550, G650, G650ER
  TorqueSim      CitationJet 525
  Laminar        Citation X
  Airfoillabs    King Air 350 (GNS and GTN)
 General aviation
  Just Flight    C152, PA-28R Turbo Arrow (also with REP)
  Airfoillabs    C172 NG Analog, C172 NG Digital
  Laminar        Cessna 172 SP (included with X-Plane 12)
  CIS            Seneca II (3- and 2-blade)
  PAE            Bonanza G36, Bonanza A36 Analog/Glass
  Thranda        V35B Bonanza, C208 Caravan, Grand Caravan, Amphibian, GC Amphibian
                 Pilatus PC-12
  RSG            DA40 NG

Full manual with every page and every key: Handbook_P_Profiles_v6.0_EN.pdf

REQUIREMENTS
  Required: X-Plane 12, Stream Deck software (7.1 or later), X-KeyPad (registered), FlyWithLua NG+
  Recommended: XPPython3 – for the bundled plugin P_Settings (SimLoad keys, doors for SimLoad,
            automatic profile switch, settings window in X-Plane)
  Optional: X-Camera, BetterPushback, SimLoad Manager (6.3.2), AviTab, xPilot – the installer
            detects them and leaves out the keys of missing plugins; Discord plugin for Stream Deck;
            AeroACARS (German Sky Group)

INSTALLATION
1. Start the Stream Deck software once with the devices connected.
2. Quit X-Plane.
3. Unpack the zip archive completely.
4. Start the installer:
   macOS:   double-click "P_Profile Installer". On the first start allow it once:
            System Settings › Privacy & Security › "Open Anyway"
   Windows: double-click "Installieren_Windows.bat". If SmartScreen reports "Windows protected
            your PC": "More info" › "Run anyway"
5. Choose the language, check profiles, plugins, scripts and options, look at the decisions,
   then "Install".
6. When an aircraft loads, all Stream Decks switch to its profile by themselves.

The installer places the package as "X-Plane 12/Resources/plugins/P_Profile" (for updates).
It keeps files and profiles you changed yourself (the new version is placed next to them as
".p_neu") and never touches your own Stream Deck profiles. Everything it replaces or removes is
backed up first to the folder shown under “Backups” on the start page (suggested:
Documents/P_Profile_Sicherungen, you can choose another one). Running it again adds profiles or
changes the selection.

MOVING UP FROM VERSION 4
The update arrives as usual via the SkunkCrafts Updater. The installer takes over the previous
choice, removes scripts that are no longer needed (P_B742F_SLM_Tueren.lua, P_MD11F_SLM_Tueren.lua,
P_SLM_Steuerung.lua) and replaces the old update helper. The keys ZURÜCK/TYP/VOR are gone – the
profile switch is now automatic.

UNINSTALL AND RESTORE
Start the installer (X-Plane closed); on the start page:
  "Uninstall …"  removes everything the P_ Profiles created and gives back replaced files of
                 your own as the original (handbook chapter 3.7)
  "Restore …"    brings back the state of a backup (handbook chapter 3.9)

UPDATES
The SkunkCrafts Updater finds the folder "P_Profile" in "Resources/plugins" by itself and keeps
it up to date. With "Automatic updates", the installer window opens by itself after every
update (handbook chapter 3.10).

Note: the Windows installer has not yet been tested on Windows.
