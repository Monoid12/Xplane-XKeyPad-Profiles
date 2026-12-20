-- P_B742_Plus.lua
-- Felis 747-200 / 747-200F: eigene Kommandos für die Regler am Stream Deck Plus (P_B742, P_B74F).
--
-- ALT (MCP-Höhe B742/AP_panel/altitude_set, direkt beschreibbar):
--   P_B4/alt_hoch, P_B4/alt_runter   eine Raste: 100 ft, im 1000er-Modus bis zum nächsten vollen Tausender
--   P_B4/alt_schritt                 schaltet zwischen 100 und 1000 ft um (Tippen aufs Regler-Display)
--   Dataref (Float) P_B4/alt/schritt 0 = 100 ft, 1 = 1000 ft
--
-- BARO: ein Regler stellt alle Höhenmesser und den Baro-Wähler der Druckkabine gleich ein.
--   Führender Wert ist der Kapitän (sim/cockpit2/gauges/actuators/barometer_setting_in_hg_pilot); Kopilot und
--   Standby (…_copilot, …_stby) übernimmt die Felis direkt aus den X-Plane-Datarefs.
--   Flugingenieur-Höhenmesser: Knopf B742/AIR_COND/cabin_alt_press_set. Die Felis zählt jede Änderung des
--   Knopfwerts als eine Raste (0,01 inHg), in Richtung des Vorzeichens, unabhängig von der Größe. Das Skript gibt
--   deshalb je Frame eine Raste von 0,1 und liest den Wert aus dem Fenster
--   B742/AIR_COND/cabin_alt_gau_press_digits[0..3] zurück (Einer der Hundertstel zuerst: 2,9,9,2 = 29,92).
--   Baro-Wähler der Druckkabine: Knopf B742/AIR_COND/baro_set_rotary 0…24, Fenster in hPa = 890 + 10 × Knopf.
--   P_B4/baro_hoch, P_B4/baro_runter   eine Raste: 0,01 inHg bzw. im hPa-Modus 1 hPa
--   P_B4/baro_std                      alle auf Standarddruck 29,92 inHg / 1013 hPa
--   P_B4/baro_einheit                  Anzeige am Regler inHg ↔ hPa (Tippen aufs Regler-Display)
--   Dataref (Float) P_B4/baro/einheit  0 = inHg, 1 = hPa
--
-- Die Felis legt ihre Datarefs (B742/…) manchmal erst nach dem Start der Lua-Skripte an. Das Skript sucht sie deshalb
-- jede Sekunde und verbindet sich, sobald alle vorhanden sind; bis dahin tun ALT und BARO nichts.
--
-- X-KeyPad wird nach dem Anlegen einmal neu geladen, damit die Konfiguration die eigenen Datarefs findet.

if string.find(AIRCRAFT_FILENAME, "Felis", 1, true) and string.find(AIRCRAFT_FILENAME, "B742", 1, true) then
    local G = "sim/cockpit2/gauges/actuators/barometer_setting_in_hg_"
    local C = "B742/AIR_COND/"
    local HPA = 33.8639                                   -- hPa je inHg

    -- ALT ------------------------------------------------------------------------------------------------------
    define_shared_DataRef("P_B4/alt/schritt", "Float")
    local alt_schritt = dataref_table("P_B4/alt/schritt")
    local alt_wert = nil                                  -- Datarefs der Felis, gesetzt in p_b4_verbinden
    local bereit = false                                  -- true, sobald alle Felis-Datarefs verbunden sind

    function p_b4_alt_drehen(richtung)
        if not bereit then return end
        local alt = alt_wert[0]
        local neu
        if alt_schritt[0] < 0.5 then
            neu = alt + 100 * richtung
        elseif richtung > 0 then
            neu = (math.floor(alt / 1000 + 0.001) + 1) * 1000
        else
            neu = (math.ceil(alt / 1000 - 0.001) - 1) * 1000
        end
        alt_wert[0] = math.max(0, math.min(50000, neu))
    end

    function p_b4_alt_schritt()
        if alt_schritt[0] < 0.5 then alt_schritt[0] = 1 else alt_schritt[0] = 0 end
    end

    create_command("P_B4/alt_hoch", "Felis 747: MCP ALT eine Raste hoch (100/1000 ft)", "p_b4_alt_drehen(1)", "", "")
    create_command("P_B4/alt_runter", "Felis 747: MCP ALT eine Raste runter (100/1000 ft)", "p_b4_alt_drehen(-1)", "", "")
    create_command("P_B4/alt_schritt", "Felis 747: ALT-Schritt 100/1000 ft umschalten", "p_b4_alt_schritt()", "", "")

    -- BARO -----------------------------------------------------------------------------------------------------
    define_shared_DataRef("P_B4/baro/einheit", "Float")
    local einheit = dataref_table("P_B4/baro/einheit")
    local capt = dataref_table(G .. "pilot")
    local fo = dataref_table(G .. "copilot")
    local stby = dataref_table(G .. "stby")
    local fe_knopf, fe_ziffern, kabine_knopf = nil, nil, nil   -- Datarefs der Felis, gesetzt in p_b4_verbinden

    function p_b4_verbinden()
        if bereit then return end
        for _, name in ipairs({"B742/AP_panel/altitude_set", C .. "cabin_alt_press_set",
                               C .. "cabin_alt_gau_press_digits", C .. "baro_set_rotary"}) do
            if XPLMFindDataRef(name) == nil then return end
        end
        alt_wert = dataref_table("B742/AP_panel/altitude_set")
        fe_knopf = dataref_table(C .. "cabin_alt_press_set")
        fe_ziffern = dataref_table(C .. "cabin_alt_gau_press_digits")
        kabine_knopf = dataref_table(C .. "baro_set_rotary")
        bereit = true
        logMsg("P_B742_Plus: mit der Felis 747 verbunden")
    end
    do_often("p_b4_verbinden()")

    local fe_ziel = nil                                   -- Sollwert des FE-Höhenmessers in Hundertstel inHg
    local fe_offen = 0                                    -- noch zu gebende Rasten (+ hoch, − runter)
    local fe_ruhe = 0                                     -- Zeitpunkt der letzten Raste (Sim-Laufzeit in s)
    local laufzeit = dataref_table("sim/time/total_running_time_sec")

    local function fe_ist()                               -- Fensterwert in Hundertstel inHg
        return math.floor(fe_ziffern[3] + 0.5) * 1000 + math.floor(fe_ziffern[2] + 0.5) * 100
            + math.floor(fe_ziffern[1] + 0.5) * 10 + math.floor(fe_ziffern[0] + 0.5)
    end

    -- alle übrigen auf den Wert in inHg setzen
    local function angleichen(inhg)
        capt[0] = inhg
        fo[0] = inhg
        stby[0] = inhg
        kabine_knopf[0] = math.max(0, math.min(24, (math.floor(inhg * HPA + 0.5) - 890) / 10))
        fe_ziel = math.floor(inhg * 100 + 0.5)
        fe_offen = fe_ziel - fe_ist()
    end

    function p_b4_baro_drehen(richtung)
        if not bereit then return end
        local inhg = capt[0]
        if einheit[0] > 0.5 then
            inhg = (math.floor(inhg * HPA + 0.5) + richtung) / HPA
        else
            inhg = (math.floor(inhg * 100 + 0.5) + richtung) / 100
        end
        angleichen(inhg)
    end

    function p_b4_baro_std()
        if not bereit then return end
        angleichen(29.92)
    end

    function p_b4_baro_einheit()
        if einheit[0] < 0.5 then einheit[0] = 1 else einheit[0] = 0 end
    end

    -- jeder Frame: eine Raste am FE-Höhenmesser; ist alles gegeben, nach 1 s Ruhe mit dem Fenster vergleichen
    function p_b4_baro_fe()
        if fe_ziel == nil then return end
        if fe_offen ~= 0 then
            local r = (fe_offen > 0) and 1 or -1
            local k = fe_knopf[0] + 0.1 * r
            if k > 29 or k < -19 then k = fe_knopf[0] - 0.1 * r end   -- nie an den Anschlag: Gegenrichtung zählt
            if (k - fe_knopf[0]) * r > 0 then
                fe_knopf[0] = k
                fe_offen = fe_offen - r
            else
                fe_offen = 0                                         -- am Anschlag: abbrechen
                fe_ziel = nil
            end
            fe_ruhe = laufzeit[0]
        elseif laufzeit[0] - fe_ruhe > 1 then
            fe_offen = fe_ziel - fe_ist()
            if fe_offen == 0 then fe_ziel = nil end
            fe_ruhe = laufzeit[0]
        end
    end
    do_every_frame("p_b4_baro_fe()")

    create_command("P_B4/baro_hoch", "Felis 747: BARO alle Höhenmesser eine Raste hoch", "p_b4_baro_drehen(1)", "", "")
    create_command("P_B4/baro_runter", "Felis 747: BARO alle Höhenmesser eine Raste runter", "p_b4_baro_drehen(-1)", "", "")
    create_command("P_B4/baro_std", "Felis 747: BARO alle Höhenmesser auf 29,92 / 1013", "p_b4_baro_std()", "", "")
    create_command("P_B4/baro_einheit", "Felis 747: BARO-Anzeige inHg/hPa umschalten", "p_b4_baro_einheit()", "", "")

    -- einmal nach dem Anlegen X-KeyPad nachladen
    local sekunden = 0
    function p_b4_nachladen()
        sekunden = sekunden + 1
        if sekunden == 3 then
            command_once("SRS/X-KeyPad/Reload_Configuration")
            logMsg("P_B742_Plus: Datarefs angelegt, X-KeyPad-Konfiguration nachgeladen")
        end
    end
    do_often("p_b4_nachladen()")
end
