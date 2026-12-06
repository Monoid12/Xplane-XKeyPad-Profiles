-- P_EJET_Plus.lua
-- FPS Embraer E175 / E190 / E195 (Dateien FPSE-175.acf, FPSE-190.acf, FPSE-195.acf): eigene Kommandos für die
-- Regler am Stream Deck Plus (P_E175F, P_E190F, P_E195F).
--
-- ALT: Wählknopf des Guidance Panels ssg/EJET/MCP/bug_sel_alt (Einheit 100 ft, -10 … 431, direkt beschreibbar;
-- Zielhöhe zeigt ssg/B748/MCP/mcp_alt_target_act).
--   P_EJ/alt_hoch, P_EJ/alt_runter   eine Raste: 100 ft, im 1000er-Modus bis zum nächsten vollen Tausender
--   P_EJ/alt_schritt                 schaltet zwischen 100 und 1000 ft um (Tippen aufs Regler-Display)
--   Dataref (Float) P_EJ/alt/schritt 0 = 100 ft, 1 = 1000 ft
--
-- BARO (Kapitän): sim/cockpit2/gauges/actuators/barometer_setting_in_hg_pilot (26,00 … 31,50 inHg).
-- Die Schrittweite folgt dem IN/HPA-Schalter im Cockpit SSG/PFD/baro_type_sw (0 = IN, 1 = HPA).
--   P_EJ/baro_hoch, P_EJ/baro_runter eine Raste: 0,01 inHg bzw. im hPa-Modus 1 hPa
--   Im hPa-Modus liegt der Wert 0,3 hPa über dem ganzen hPa-Wert: Das PFD zeigt dann denselben hPa-Wert, ob es mit
--   33,8639 rundet oder mit 33,86 abschneidet (ein genau ganzer Wert erschien im PFD eine Ziffer zu niedrig).
--
-- MINS: Wahlschalter SSG/AP/ra_baro_sel (0 = RA, 1 = BARO) bestimmt den Knopf:
--   BARO SSG/AP/minimum_baro_sw 0 … 1600 (eine Stufe = 10 ft, Wert SSG/AP/minimum_baro_dailed in ft)
--   RA   SSG/AP/minimum_radio_sw 0 … 99 (Wert SSG/AP/minimum_radio_dailed in ft)
--   P_EJ/mins_hoch, P_EJ/mins_runter  eine Stufe am gewählten Knopf
--   Dataref (Float) P_EJ/mins/wert    eingestellte Minimums des gewählten Knopfs in ft (Anzeige am Regler)
--
-- TOGA mit Schub: P_EJ/toga_schub schaltet die Autothrottle ein, falls sie aus ist (Knopf SSG/MCP/at_sw, Lampe
--   ssg/B748/MCP/mcp_at_arm_act), und drückt 0,5 s danach den TOGA-Knopf (SSG/EJET/MCP/Toga) wie ein Mausklick 0,3 s
--   lang; den Startschub fährt dann die Autothrottle – für einen Joystick-Knopf. Die Hebel selbst ganz nach vorn zu
--   schieben geht bei der FPS nicht: ohne Autothrottle setzt sie den Hebel bei etwa 88 % N1 auf 14 % zurück (gemessen).
--
-- AP trennen: P_EJ/ap_trennen drückt den AP-Trennknopf am Steuerhorn (ssg/EJET/MCP/yoke_p_ap_sw) 0,3 s lang – für
--   einen Joystick-Knopf.
--
-- Leerlauf nach Umkehrschub: Kommt der Umkehrschub-Hebel (Joystick-Achse) zurück, behält X-Plane als Vorwärtsschub
--   den letzten Umkehrwert (gemessen bis 12 %). Das Skript setzt den Schubhebel dieses Triebwerks dann einmal auf
--   Leerlauf (sim/cockpit2/engine/actuators/throttle_ratio, Umkehr = prop_mode 3).
--
-- Die Datarefs des Flugzeugs entstehen erst beim Laden; das Skript sucht sie bei Bedarf.
-- X-KeyPad wird nach dem Anlegen einmal neu geladen, damit die Konfiguration die eigenen Kommandos findet.
-- In anderen Flugzeugen ist das Skript untätig.

if string.find(AIRCRAFT_FILENAME, "FPSE-1", 1, true) == 1 then
    local HPA = 33.8639                                   -- hPa je inHg

    local refs = {}                                       -- gefundene Datarefs des Flugzeugs
    local function ref(name)
        if refs[name] == nil and XPLMFindDataRef(name) ~= nil then
            refs[name] = dataref_table(name)
        end
        return refs[name]
    end

    -- ALT ------------------------------------------------------------------------------------------------------
    define_shared_DataRef("P_EJ/alt/schritt", "Float")
    local alt_schritt = dataref_table("P_EJ/alt/schritt")

    function p_ej_alt_drehen(richtung)
        local knopf = ref("ssg/EJET/MCP/bug_sel_alt")
        if knopf == nil then return end
        local wert = knopf[0]
        local neu
        if alt_schritt[0] < 0.5 then
            neu = math.floor(wert + 0.5) + richtung
        elseif richtung > 0 then
            neu = (math.floor(wert / 10 + 0.001) + 1) * 10
        else
            neu = (math.ceil(wert / 10 - 0.001) - 1) * 10
        end
        knopf[0] = math.max(-10, math.min(431, neu))
    end

    function p_ej_alt_schritt()
        if alt_schritt[0] < 0.5 then alt_schritt[0] = 1 else alt_schritt[0] = 0 end
    end

    create_command("P_EJ/alt_hoch", "FPS E-Jet: ALT eine Raste hoch (100/1000 ft)", "p_ej_alt_drehen(1)", "", "")
    create_command("P_EJ/alt_runter", "FPS E-Jet: ALT eine Raste runter (100/1000 ft)", "p_ej_alt_drehen(-1)", "", "")
    create_command("P_EJ/alt_schritt", "FPS E-Jet: ALT-Schritt 100/1000 ft umschalten", "p_ej_alt_schritt()", "", "")

    -- BARO -----------------------------------------------------------------------------------------------------
    local capt = dataref_table("sim/cockpit2/gauges/actuators/barometer_setting_in_hg_pilot")

    function p_ej_baro_drehen(richtung)
        local einheit = ref("SSG/PFD/baro_type_sw")
        local inhg = capt[0]
        if einheit ~= nil and einheit[0] > 0.5 then
            inhg = (math.floor(inhg * HPA - 0.3 + 0.5) + richtung + 0.3) / HPA
        else
            inhg = (math.floor(inhg * 100 + 0.5) + richtung) / 100
        end
        capt[0] = math.max(26.0, math.min(31.5, inhg))
    end

    create_command("P_EJ/baro_hoch", "FPS E-Jet: BARO Kapitän eine Raste hoch (0,01 inHg / 1 hPa)", "p_ej_baro_drehen(1)", "", "")
    create_command("P_EJ/baro_runter", "FPS E-Jet: BARO Kapitän eine Raste runter (0,01 inHg / 1 hPa)", "p_ej_baro_drehen(-1)", "", "")

    -- MINS -----------------------------------------------------------------------------------------------------
    define_shared_DataRef("P_EJ/mins/wert", "Float")
    local mins_wert = dataref_table("P_EJ/mins/wert")

    local function mins_baro()                            -- true, wenn der Wahlschalter auf BARO steht
        local wahl = ref("SSG/AP/ra_baro_sel")
        return wahl == nil or wahl[0] > 0.5
    end

    function p_ej_mins_drehen(richtung)
        local name, hoechst = "SSG/AP/minimum_radio_sw", 99
        if mins_baro() then name, hoechst = "SSG/AP/minimum_baro_sw", 1600 end
        local knopf = ref(name)
        if knopf == nil then return end
        knopf[0] = math.max(0, math.min(hoechst, math.floor(knopf[0] + 0.5) + richtung))
    end

    function p_ej_mins_anzeige()
        local name = "SSG/AP/minimum_radio_dailed"
        if mins_baro() then name = "SSG/AP/minimum_baro_dailed" end
        local wert = ref(name)
        if wert ~= nil then mins_wert[0] = wert[0] end
    end
    do_every_frame("p_ej_mins_anzeige()")

    create_command("P_EJ/mins_hoch", "FPS E-Jet: MINS (RA/BARO nach Wahlschalter) eine Stufe hoch", "p_ej_mins_drehen(1)", "", "")
    create_command("P_EJ/mins_runter", "FPS E-Jet: MINS (RA/BARO nach Wahlschalter) eine Stufe runter", "p_ej_mins_drehen(-1)", "", "")

    -- TOGA mit Schub ------------------------------------------------------------------------------------------
    local halten = {}                                     -- gedrückte Knöpfe: {loslassen = Zeitpunkt, ende = Funktion}
    local uhr = dataref_table("sim/time/total_running_time_sec")

    local function kurz_halten(beginn, ende)               -- Knopf 0,3 s gedrückt halten, wie ein Mausklick
        beginn()
        halten[#halten + 1] = {loslassen = uhr[0] + 0.3, ende = ende}
    end

    function p_ej_halten()
        for i = #halten, 1, -1 do
            if uhr[0] >= halten[i].loslassen then
                halten[i].ende()
                table.remove(halten, i)
            end
        end
    end
    do_every_frame("p_ej_halten()")

    local toga_um = nil                                   -- Zeitpunkt für TOGA nach dem Einschalten der Autothrottle

    local function toga_druecken()
        kurz_halten(function() command_begin("SSG/EJET/MCP/Toga") end,
                    function() command_end("SSG/EJET/MCP/Toga") end)
    end

    function p_ej_toga_schub()
        local at = ref("ssg/B748/MCP/mcp_at_arm_act")
        local knopf = ref("SSG/MCP/at_sw")
        if at ~= nil and knopf ~= nil and at[0] < 0.5 then
            kurz_halten(function() knopf[0] = 1 end, function() knopf[0] = 0 end)
            toga_um = uhr[0] + 0.5
        else
            toga_druecken()
        end
    end

    function p_ej_toga_warten()
        if toga_um ~= nil and uhr[0] >= toga_um then
            toga_um = nil
            toga_druecken()
        end
    end
    do_every_frame("p_ej_toga_warten()")

    create_command("P_EJ/toga_schub", "FPS E-Jet: Autothrottle ein und TOGA (Startschub)", "p_ej_toga_schub()", "", "")

    -- AP trennen -----------------------------------------------------------------------------------------------
    function p_ej_ap_trennen()
        local knopf = ref("ssg/EJET/MCP/yoke_p_ap_sw")
        if knopf == nil then return end
        kurz_halten(function() knopf[0] = 1 end, function() knopf[0] = 0 end)
    end

    create_command("P_EJ/ap_trennen", "FPS E-Jet: Autopilot trennen (Knopf am Steuerhorn)", "p_ej_ap_trennen()", "", "")

    -- Leerlauf nach Umkehrschub --------------------------------------------------------------------------------
    local modus = dataref_table("sim/cockpit2/engine/actuators/prop_mode")
    local hebel = dataref_table("sim/cockpit2/engine/actuators/throttle_ratio")
    local war_umkehr = {false, false}

    function p_ej_umkehr_ende()
        for i = 0, 1 do
            local umkehr = modus[i] == 3
            if war_umkehr[i + 1] and not umkehr then hebel[i] = 0 end
            war_umkehr[i + 1] = umkehr
        end
    end
    do_every_frame("p_ej_umkehr_ende()")

    -- einmal nach dem Anlegen X-KeyPad nachladen
    local sekunden = 0
    function p_ej_nachladen()
        sekunden = sekunden + 1
        if sekunden == 3 then
            command_once("SRS/X-KeyPad/Reload_Configuration")
            logMsg("P_EJET_Plus: Kommandos angelegt, X-KeyPad-Konfiguration nachgeladen")
        end
    end
    do_often("p_ej_nachladen()")
end
