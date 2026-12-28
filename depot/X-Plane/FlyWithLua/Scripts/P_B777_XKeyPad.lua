-- P_B777_XKeyPad.lua
-- Lädt in der FlightFactor 777, 767 und 757 die X-KeyPad-Konfiguration einmal nach, sobald das Flugzeug seine Kommandos
-- angelegt hat.
--
-- Hintergrund: X-KeyPad liest die Stream-Deck-Konfiguration beim Laden des Flugzeugs direkt nach
-- „[B777 INFO]: Initializing modules…“. Die 777 legt ihre Kommandos (1-sim/command/…) aber erst in den
-- folgenden Frames und Sekunden an; X-KeyPad bricht dann mit „Unable to find command“ ab.
-- LOAD_DELAY in X-KeyPad_777-*.ini reicht mit 10 nicht (getestet am 2026-10-25, Einheit sind Frames).
-- Die MFD-Taste CAM (nur 300ER und F) legt die 777 deutlich später an als die übrigen Kommandos.
-- Dieses Skript meldet die Kommandos deshalb schon beim Laden an (kein Fehlerfenster) und prüft dann jede Sekunde, ob das
-- Flugzeug bereit ist (alle Datarefs der Konfiguration; ohne Vorab-Anmeldung: alle Kommandos der Liste). Es wartet noch PUFFER Sekunden
-- und löst einmal SRS/X-KeyPad/Reload_Configuration aus (= Menü Plugins › X-KeyPad › Reload configuration files).
-- Spätestens nach 90 s lädt es auf jeden Fall nach.
-- 767 (Ordner Boeing767-Full) und 757 (Boeing757-Full): gleiches Verfahren mit den MCP-Kommandos (Taster und Knopf).
--
-- 757/767 zusätzlich: ALT-Regler am Stream Deck Plus mit 100- oder 1000-ft-Schritten.
-- Das MCP kennt nur 1-sim/comm/AP/altUP und altDN (je 100 ft); der Wert 1-sim/AP/altSetting ist nicht beschreibbar.
-- Eigene Kommandos:
--   P_B6/alt_hoch, P_B6/alt_runter   eine Raste: 100 ft, im 1000er-Modus bis zum nächsten vollen Tausender
--   P_B6/alt_schritt                 schaltet zwischen 100 und 1000 ft um (Tippen aufs Regler-Display)
-- Eigener Dataref (Float): P_B6/alt/schritt   0 = 100 ft, 1 = 1000 ft
-- Die nötigen altUP/altDN gehen als Paket in einem Frame hinaus, damit die Anzeige springt statt durchzulaufen. Kommt nicht
-- das ganze Paket am MCP an, sendet das Skript den Rest einzeln je Frame.

-- 777 zusätzlich: MINS-Regler (Kapitän) am Stream Deck Plus mit Höhenanzeige und schnellem Drehen.
-- Die 777 gibt die eingestellte Höhe nicht aus. Der Knopfzähler 1-sim/ckpt/cptHsiMinsRotary/anim ändert sich um 1 je ft und
-- gilt für RADIO und BARO gemeinsam; die Höhen selbst sind getrennt. Das Skript führt deshalb je Stellung eine Höhe mit.
--   P_B7/mins_hoch, P_B7/mins_runter   eine Raste: langsam 1 ft, schnell bis zum nächsten vollen 10er, anhaltend schnell 50er
--   Dataref (Float) P_B7/mins/wert     Höhe der gewählten Stellung in ft
--   Dataref (Float) P_B7/mins/anzeige  0 RADIO, 1 BARO mit bekannter Höhe; 2 RADIO, 3 BARO ohne bekannte Höhe
-- Startwert beider Höhen nach dem Laden: 200 ft (aus einer Messung errechnet, nicht am frisch geladenen Flugzeug abgelesen).
-- Die Höhe gilt als unbekannt (keine Zahl am Regler) bis zum nächsten Laden des Flugzeugs:
--   Skript startet bei schon gedrehtem Knopf, RST gedrückt, Übernahme der Minimums vom Copiloten, Zählersprung ohne Drehen,
--   Drehen bei hängendem Wahlschalter, Höhe außerhalb 0 … 2500 ft (RADIO) bzw. 0 … 15000 ft (BARO).

-- 777 zusätzlich: SPD, HDG, ALT und V/S am Stream Deck Plus als Segmentziffern wie in den MCP-Fenstern.
--   Datarefs (Int) P_B7/mcp/spd_1 … spd_5, hdg_…, alt_…, vs_…   Bildnummer je Ziffernplatz, von links nach rechts
--   Die Bildnummern liefert X-KeyPad (X-KeyPad-LUA_777-*.json) in SRS/X-KeyPad/lua/p_b7_bilder.
--   Geschlossene Fenster (SPD bei VNAV, V/S außerhalb von V/S und FPA) sind leer wie im Cockpit.

-- Erkannt wird das Flugzeug am .acf-Namen (wie im Installer) oder am Ordnernamen, damit ein umbenannter
-- Flugzeugordner nicht stört.
local P_ACF = string.lower(AIRCRAFT_FILENAME)
local P_ACF_777 = { ["777-200er_xp12.acf"] = true, ["777-200er_xp12_lo.acf"] = true, ["777-200lr_xp12.acf"] = true,
                    ["777-300er_xp12.acf"] = true, ["777-f_xp12.acf"] = true }
local P_ACF_76 = {}
for _, n in ipairs({ "767-200er", "767-300er", "767-f", "767-sf", "767-400er", "757-200", "757-300", "757-c32", "757-rf" }) do
    P_ACF_76[n .. "_xp12.acf"], P_ACF_76[n .. "_xp11.acf"] = true, true
end

local KOMMANDOS, DATAREF, FF76 = nil, nil, false
if P_ACF_777[P_ACF] or string.find(AIRCRAFT_PATH, "FlightFactor777", 1, true) then
    KOMMANDOS = {"1-sim/command/beaconLightSwitch_button"}
    if string.find(AIRCRAFT_FILENAME, "300ER", 1, true) or string.find(AIRCRAFT_FILENAME, "777-F", 1, true) then
        table.insert(KOMMANDOS, "1-sim/command/mfdPageCamButtom_button")
    end
    DATAREF = "1-sim/ckpt/beaconLightSwitch/anim"          -- falls XPLMFindCommand fehlt
elseif P_ACF_76[P_ACF]
    or (string.find(AIRCRAFT_PATH, "Boeing767-Full", 1, true) and string.find(AIRCRAFT_FILENAME, "767", 1, true))
    or string.find(AIRCRAFT_PATH, "Boeing757-Full", 1, true) then
    KOMMANDOS = {"1-sim/command/AP/lnavButton_button", "1-sim/comm/AP/spdUP"}
    DATAREF = "1-sim/AP/lnavButton"
    FF76 = true
end

if FF76 then
    define_shared_DataRef("P_B6/alt/schritt", "Float")
    local schritt = dataref_table("P_B6/alt/schritt")
    local alt_wert = nil                                  -- 1-sim/AP/altSetting, erst nach dem Anlegen durch FF da
    local ziel = nil                                      -- gewünschte Höhe in ft; nil = nichts zu tun
    local erwartet = nil                                  -- Höhe, die nach dem letzten Paket anliegen muss
    local gewartet = 0                                    -- Frames seit dem letzten Paket
    local einzeln = false                                 -- true, sobald ein Paket nicht vollständig ankam
    local WARTEN = 5                                      -- Frames, bis ein Paket spätestens in der Anzeige steht
    local OBEN = 50000                                    -- höchste Höhe, die das Skript anfordert

    function p_b6_alt_drehen(richtung)
        if alt_wert == nil then
            if XPLMFindDataRef("1-sim/AP/altSetting") == nil then return end
            alt_wert = dataref_table("1-sim/AP/altSetting")
        end
        local von = ziel or alt_wert[0]                   -- schnelle Rasten bauen auf dem noch offenen Ziel auf
        if schritt[0] < 0.5 then
            von = von + 100 * richtung
        elseif richtung > 0 then
            von = (math.floor(von / 1000 + 0.001) + 1) * 1000
        else
            von = (math.ceil(von / 1000 - 0.001) - 1) * 1000
        end
        ziel = math.max(0, math.min(OBEN, von))
    end

    function p_b6_alt_schritt()
        if schritt[0] < 0.5 then
            schritt[0] = 1
        else
            schritt[0] = 0
        end
    end

    function p_b6_alt_senden()
        if ziel == nil then return end
        local ist = alt_wert[0]
        if erwartet ~= nil and math.abs(ist - erwartet) > 50 then
            gewartet = gewartet + 1
            if gewartet < WARTEN then return end
            if einzeln then ziel, erwartet = nil, nil return end   -- MCP nimmt nichts mehr an (Anschlag, kein Strom)
            einzeln = true
        end
        erwartet, gewartet = nil, 0
        local rasten = math.floor((ziel - ist) / 100 + 0.5)
        if rasten == 0 then ziel = nil return end
        local richtung = rasten > 0 and 1 or -1
        local anzahl = einzeln and 1 or math.abs(rasten)
        for _ = 1, anzahl do
            command_once(richtung > 0 and "1-sim/comm/AP/altUP" or "1-sim/comm/AP/altDN")
        end
        erwartet = ist + 100 * richtung * anzahl
    end

    create_command("P_B6/alt_hoch", "FF 757/767: MCP ALT eine Raste hoch (100/1000 ft)", "p_b6_alt_drehen(1)", "", "")
    create_command("P_B6/alt_runter", "FF 757/767: MCP ALT eine Raste runter (100/1000 ft)", "p_b6_alt_drehen(-1)", "", "")
    create_command("P_B6/alt_schritt", "FF 757/767: ALT-Schritt 100/1000 ft umschalten", "p_b6_alt_schritt()", "", "")
    do_every_frame("p_b6_alt_senden()")
end

if KOMMANDOS and not FF76 then
    define_shared_DataRef("P_B7/mins/wert", "Float")
    define_shared_DataRef("P_B7/mins/anzeige", "Float")
    local aus_wert = dataref_table("P_B7/mins/wert")
    local aus_anzeige = dataref_table("P_B7/mins/anzeige")
    local zeit = dataref_table("sim/time/total_running_time_sec")

    local START = 200                                     -- ft, beide Höhen nach dem Laden
    local GRENZE = { [0] = 2500, [1] = 15000 }            -- höchste glaubhafte Höhe RADIO / BARO
    local SPRUNG = 100                                    -- größere Änderung in einem Frame stammt nicht vom Drehen
    local SCHNELL = 0.25                                  -- s, größter Abstand zweier Rasten beim schnellen Drehen
    local PAKET_MAX = 50                                  -- höchstens so viele Knopf-Kommandos auf einmal
    local WARTEN = 0.3                                    -- s, bis ein Paket am Zähler angekommen sein muss

    -- Datarefs der 777 entstehen erst nach dem Laden; vorher nicht anfassen. NAMEN sind Pflicht, KANN nur, wenn vorhanden
    -- (den Sync-Knopf Copilot → Kapitän gibt es seit dem 777-Update 020618 nicht mehr als Dataref).
    local NAMEN = { zaehler = "1-sim/ckpt/cptHsiMinsRotary/anim", wahl = "1-sim/ckpt/cptHsiMinsModeRotary/anim",
                    rst = "1-sim/ckpt/cptHsiRstButton/anim" }
    local KANN = { sync = "1-sim/ckpt/foToCptMinsSync/anim" }
    local ref = nil
    local hoehe = { [0] = nil, [1] = nil }                -- nil = unbekannt
    local letzter, stellung = 0, 0
    local ziel = nil                                      -- Zählerstand, der erreicht werden soll
    local paket, gesendet, von, seit = PAKET_MAX, 0, 0, 0
    local letzte_raste, letzte_richtung, folge = -1, 0, 0
    aus_anzeige[0] = 2

    local function verbinden()
        for _, n in pairs(NAMEN) do
            if XPLMFindDataRef(n) == nil then return false end
        end
        ref = {}
        for k, n in pairs(NAMEN) do ref[k] = dataref_table(n) end
        for k, n in pairs(KANN) do
            if XPLMFindDataRef(n) ~= nil then ref[k] = dataref_table(n) end
        end
        letzter = ref.zaehler[0]
        stellung = ref.wahl[0] < 0.5 and 0 or 1
        if letzter == 0 then hoehe[0], hoehe[1] = START, START end
        return true
    end

    local function zaehlen()                              -- Zähleränderung der gewählten Höhe zuschlagen
        local z, w = ref.zaehler[0], ref.wahl[0]
        local neu = w < 0.5 and 0 or 1
        if neu ~= stellung then stellung, ziel, gesendet = neu, nil, 0 end
        local d = z - letzter
        letzter = z
        if d ~= 0 then
            if math.abs(d) > SPRUNG or (w > 0.05 and w < 0.95) then
                hoehe[0], hoehe[1] = nil, nil
            elseif hoehe[stellung] ~= nil then
                local h = hoehe[stellung] + d
                if h < -0.5 or h > GRENZE[stellung] + 0.5 then h = nil end
                hoehe[stellung] = h
            end
        end
        if ref.rst[0] > 0.1 then hoehe[stellung] = nil end
        if ref.sync and ref.sync[0] > 0.1 then hoehe[0], hoehe[1] = nil, nil end
    end

    local function senden()                               -- Knopf-Kommandos in Paketen, bis der Zähler am Ziel ist
        if ziel == nil then return end
        local jetzt = zeit[0]
        if gesendet > 0 then
            local bewegt = math.abs(letzter - von)
            if bewegt < gesendet - 0.5 then
                if jetzt - seit < WARTEN then return end
                if bewegt < 0.5 then ziel, gesendet = nil, 0 return end
                paket = math.max(1, math.floor(bewegt + 0.5))    -- die 777 nimmt nicht mehr je Paket an
            end
            gesendet = 0
        end
        local rest = ziel - letzter
        if math.abs(rest) < 0.5 then ziel = nil return end
        gesendet = math.min(paket, math.floor(math.abs(rest) + 0.5))
        von, seit = letzter, jetzt
        local k = rest > 0 and "1-sim/command/cptHsiMinsRotary_rotary+" or "1-sim/command/cptHsiMinsRotary_rotary-"
        for _ = 1, gesendet do command_once(k) end
    end

    function p_b7_mins_frame()
        if ref == nil and not verbinden() then return end
        zaehlen()
        senden()
        local h = hoehe[stellung]
        aus_wert[0] = h and math.floor(h + 0.5) or 0
        aus_anzeige[0] = stellung + (h and 0 or 2)
    end

    function p_b7_mins_drehen(richtung)
        if ref == nil then return end
        local jetzt = zeit[0]
        if richtung ~= letzte_richtung then
            folge, ziel, gesendet = 0, nil, 0             -- Richtungswechsel: Rest verwerfen
        elseif jetzt - letzte_raste <= SCHNELL then
            folge = folge + 1
        else
            folge = 0
        end
        letzte_raste, letzte_richtung = jetzt, richtung
        local schritt = folge >= 15 and 50 or (folge >= 3 and 10 or 1)
        local basis = ziel or letzter
        if schritt == 1 then
            ziel = basis + richtung
            return
        end
        local h = (hoehe[stellung] or 0) + basis - letzter      -- Höhe am bisherigen Ziel
        local neu
        if richtung > 0 then
            neu = (math.floor(h / schritt + 0.001) + 1) * schritt
        else
            neu = (math.ceil(h / schritt - 0.001) - 1) * schritt
        end
        if hoehe[stellung] ~= nil then neu = math.max(0, math.min(GRENZE[stellung], neu)) end
        ziel = basis + neu - h
        ziel = math.max(letzter - 100, math.min(letzter + 100, ziel))   -- kein langes Nachlaufen
    end

    create_command("P_B7/mins_hoch", "FF 777: MINS Kapitän eine Raste hoch (schnell 10/50 ft)", "p_b7_mins_drehen(1)", "", "")
    create_command("P_B7/mins_runter", "FF 777: MINS Kapitän eine Raste runter (schnell 10/50 ft)", "p_b7_mins_drehen(-1)", "", "")
    do_every_frame("p_b7_mins_frame()")
end

if KOMMANDOS and not FF76 then
    local FENSTER = { "spd", "hdg", "alt", "vs" }
    local PLAETZE = 5
    local MCP = "1-sim/output/mcp/"
    local WERTE = { "spd", "isSpdOpen", "isMachTrg", "hdg", "alt", "vs", "isVsOpen", "isVsTrg" }
    local BILDER = "SRS/X-KeyPad/lua/p_b7_bilder"
    local platz, gezeigt = {}, {}
    for _, f in ipairs(FENSTER) do
        platz[f] = {}
        for i = 1, PLAETZE do
            define_shared_DataRef("P_B7/mcp/" .. f .. "_" .. i, "Int")
            platz[f][i] = dataref_table("P_B7/mcp/" .. f .. "_" .. i)
        end
    end
    local w, bilder = nil, nil
    local erstes = 0                                      -- Nummer des ersten Bilds; ändert sich beim Nachladen von X-KeyPad

    local function verbinden()                            -- Datarefs erst anfassen, wenn sie da sind
        if XPLMFindDataRef(BILDER) == nil then return false end
        for _, n in ipairs(WERTE) do
            if XPLMFindDataRef(MCP .. n) == nil then return false end
        end
        w = {}
        for _, n in ipairs(WERTE) do w[n] = dataref_table(MCP .. n) end
        bilder = dataref_table(BILDER)
        return true
    end

    local function ganz(x) return string.format("%d", math.floor(x + 0.5)) end

    local function texte()                                -- Inhalt der vier Fenster
        local spd, vs = "", ""
        if w.isSpdOpen[0] > 0.5 then
            if w.isMachTrg[0] > 0.5 then                  -- .85, dritte Stelle nur, wenn sie nicht 0 ist
                spd = string.gsub(string.format("%.3f", w.spd[0]), "^0", "")
                spd = string.gsub(spd, "0$", "")
            else
                spd = ganz(w.spd[0])
            end
        end
        if w.isVsOpen[0] > 0.5 then
            if w.isVsTrg[0] > 0.5 then vs = ganz(w.vs[0]) else vs = string.format("%.1f", w.vs[0]) end
            if vs == "-0.0" then vs = "0.0" end
        end
        return { spd = spd, hdg = string.format("%03d", math.floor(w.hdg[0] + 0.5)), alt = ganz(w.alt[0]), vs = vs }
    end

    local function zeigen(f, text)                        -- rechtsbündig; ein Punkt gehört zum Platz links davon
        local nr = {}
        for i = 1, PLAETZE do nr[i] = 11 end
        local i, punkt = PLAETZE, 0
        for z in string.gmatch(string.reverse(text), ".") do
            if z == "." then
                punkt = 12
            elseif i >= 1 then
                nr[i] = (z == "-" and 10 or tonumber(z)) + punkt
                i, punkt = i - 1, 0
            end
        end
        if punkt > 0 and i >= 1 then nr[i] = 11 + punkt end
        for k = 1, PLAETZE do platz[f][k][0] = bilder[nr[k]] end
    end

    function p_b7_mcp_frame()
        if w == nil and not verbinden() then return end
        local neu = bilder[0] ~= erstes
        erstes = bilder[0]
        for f, text in pairs(texte()) do
            if neu or gezeigt[f] ~= text then             -- nur bei Änderung schreiben
                zeigen(f, text)
                gezeigt[f] = text
            end
        end
    end

    do_every_frame("p_b7_mcp_frame()")
end

if KOMMANDOS then
    local VORAB = false                                   -- true: alle Kommandos stehen schon vor dem ersten Lesen bereit
    local DATAREFS = {}                                   -- dann zeigt das Vorhandensein dieser Datarefs, dass das Flugzeug fertig ist
    -- Kommandos des Flugzeugs vorab anmelden: X-KeyPad liest die Konfiguration, bevor die 777 sie anlegt (sie wartet auf ihren
    -- Startdialog), und meldet sonst jedes fehlende in einem Fehlerfenster. XPLMCreateCommand liefert für einen vorhandenen Namen
    -- dasselbe Kommando, das Flugzeug hängt seine Funktion später daran.
    local function vorab_anmelden()
        local f = io.open(AIRCRAFT_PATH .. "X-KeyPad-SD_" .. string.gsub(AIRCRAFT_FILENAME, "%.acf$", "") .. ".json", "r")
        if f == nil then return end
        local text = f:read("*a")
        f:close()
        local ffi = require("ffi")
        ffi.cdef("void *XPLMCreateCommand(const char *inName, const char *inDescription);")
        local datei = (SYSTEM == "IBM" and "XPLM_64.dll") or (SYSTEM == "LIN" and "XPLM_64.so") or "XPLM.framework/XPLM"
        local xplm = ffi.load(SYSTEM_DIRECTORY .. "Resources/plugins/" .. datei)
        local n = 0
        for name in string.gmatch(text, '"Name"%s*:%s*"(1%-sim/[^"]+)"') do
            if XPLMFindCommand(name) == nil then
                xplm.XPLMCreateCommand(name, "")
                n = n + 1
            end
        end
        for name in string.gmatch(text, '"Dataref Name"%s*:%s*"(1%-sim/[^"%[]+)') do DATAREFS[name] = true end
        VORAB = true
        logMsg("P_B777_XKeyPad: " .. n .. " Kommandos vorab angemeldet")
    end
    local ok, fehler = pcall(vorab_anmelden)
    if not ok then logMsg("P_B777_XKeyPad: Vorab-Anmeldung nicht möglich: " .. tostring(fehler)) end

    P_XKEYPAD_LAEDT_NACH = true                           -- P_XPilot.lua überlässt das Nachladen diesem Skript
    local PUFFER = 5
    local erledigt = false
    local sekunden = 0
    local gefunden = 0                                    -- Sekunden, seit alle Kommandos vorhanden sind

    local fehlt = nil                                     -- zuletzt noch vermisster Dataref, fürs Protokoll
    local function vorhanden()
        if type(XPLMFindCommand) ~= "function" then
            return XPLMFindDataRef(DATAREF) ~= nil
        end
        if VORAB then
            for name in pairs(DATAREFS) do
                if XPLMFindDataRef(name) == nil then fehlt = name return false end
            end
            return true
        end
        for _, k in ipairs(KOMMANDOS) do
            if XPLMFindCommand(k) == nil then
                return false
            end
        end
        return true
    end

    function p_b777_xkeypad_nachladen()
        if erledigt then
            return
        end
        sekunden = sekunden + 1
        if vorhanden() then
            gefunden = gefunden + 1
        end
        if gefunden > PUFFER or sekunden >= 90 then
            erledigt = true
            command_once("SRS/X-KeyPad/Reload_Configuration")
            logMsg("P_B777_XKeyPad: X-KeyPad-Konfiguration nach " .. sekunden .. " s nachgeladen" ..
                   ((gefunden == 0 and fehlt) and (", noch nicht vorhanden: " .. fehlt) or ""))
        end
    end

    do_often("p_b777_xkeypad_nachladen()")
end
