-- P_XEJET_Plus.lua
-- X-Crafts E-Jets Family (E170, E175, E190, E195, Lineage 1000): eigene Kommandos für die Regler am
-- Stream Deck Plus (P_E170X, P_E175X, P_E190X, P_E195X, P_LINX).
--
-- ALT: Wählhöhe XCrafts/ERJ/autopilot/altitude in ft (0 … 41000, derselbe Wert wie am Knopf im Cockpit).
--   P_XE/alt_hoch, P_XE/alt_runter   eine Raste: 100 ft, im 1000er-Modus bis zum nächsten vollen Tausender
--   P_XE/alt_schritt                 schaltet zwischen 100 und 1000 ft um (Tippen aufs Regler-Display)
--   Dataref (Float) P_XE/alt/schritt 0 = 100 ft, 1 = 1000 ft
--
-- BARO (Kapitän): sim/cockpit2/gauges/actuators/barometer_setting_in_hg_pilot (26,00 … 31,50 inHg).
-- Die Schrittweite folgt dem IN/HPA-Schalter im Cockpit sim/physics/metric_press (0 = IN, 1 = HPA).
--   P_XE/baro_hoch, P_XE/baro_runter eine Raste: 0,01 inHg bzw. im hPa-Modus 1 hPa
--   Umrechnung wie im PFD des Flugzeugs: 29,92 inHg = 1013,21 hPa, 30,00 inHg = 1015,92 hPa.
--
-- MINS: Der Wahlschalter im Cockpit XCrafts/ERJ/RA_BARO_Mins (0 = RA, 1 = BARO) bestimmt, welches Minimum sich ändert.
--   P_XE/mins_hoch, P_XE/mins_runter eine Raste: RA mit dem X-Plane-Kommando des Cockpitknopfs, BARO in 10 ft (0 … 10000)
--
-- Die Datarefs des Flugzeugs entstehen erst beim Laden; das Skript sucht sie bei Bedarf.
-- X-KeyPad wird nach dem Anlegen einmal neu geladen, damit die Konfiguration die eigenen Kommandos findet.
-- In anderen Flugzeugen ist das Skript untätig.

local EJETS = { ["E170.acf"] = true, ["E175.acf"] = true, ["E190.acf"] = true, ["E195.acf"] = true, ["Lineage.acf"] = true }

if EJETS[AIRCRAFT_FILENAME] then
    local HPA = (1015.919983 - 1013.210022) / 0.08        -- hPa je inHg in der PFD-Anzeige

    -- ALT ------------------------------------------------------------------------------------------------------
    define_shared_DataRef("P_XE/alt/schritt", "Float")
    local alt_schritt = dataref_table("P_XE/alt/schritt")
    local alt_wert = nil                                  -- Wählhöhe, gesetzt beim ersten Gebrauch

    function p_xe_alt_drehen(richtung)
        if alt_schritt[0] < 0.5 then                      -- 100 ft: Kommando des Flugzeugs
            command_once(richtung > 0 and "XCrafts/ERJ/ALT_up_100" or "XCrafts/ERJ/ALT_dn_100")
            return
        end
        if alt_wert == nil then
            if XPLMFindDataRef("XCrafts/ERJ/autopilot/altitude") == nil then return end
            alt_wert = dataref_table("XCrafts/ERJ/autopilot/altitude")
        end
        local neu
        if richtung > 0 then
            neu = (math.floor(alt_wert[0] / 1000 + 0.001) + 1) * 1000
        else
            neu = (math.ceil(alt_wert[0] / 1000 - 0.001) - 1) * 1000
        end
        alt_wert[0] = math.max(0, math.min(41000, neu))
    end

    function p_xe_alt_schritt()
        if alt_schritt[0] < 0.5 then alt_schritt[0] = 1 else alt_schritt[0] = 0 end
    end

    create_command("P_XE/alt_hoch", "X-Crafts E-Jet: ALT eine Raste hoch (100/1000 ft)", "p_xe_alt_drehen(1)", "", "")
    create_command("P_XE/alt_runter", "X-Crafts E-Jet: ALT eine Raste runter (100/1000 ft)", "p_xe_alt_drehen(-1)", "", "")
    create_command("P_XE/alt_schritt", "X-Crafts E-Jet: ALT-Schritt 100/1000 ft umschalten", "p_xe_alt_schritt()", "", "")

    -- BARO -----------------------------------------------------------------------------------------------------
    local capt = dataref_table("sim/cockpit2/gauges/actuators/barometer_setting_in_hg_pilot")
    local einheit = dataref_table("sim/physics/metric_press")

    function p_xe_baro_drehen(richtung)
        local inhg = capt[0]
        if einheit[0] > 0.5 then
            local hpa = math.floor(1013.210022 + (inhg - 29.92) * HPA + 0.5) + richtung
            inhg = 29.92 + (hpa - 1013.210022) / HPA
        else
            inhg = (math.floor(inhg * 100 + 0.5) + richtung) / 100
        end
        capt[0] = math.max(26.0, math.min(31.5, inhg))
    end

    create_command("P_XE/baro_hoch", "X-Crafts E-Jet: BARO Kapitän eine Raste hoch (0,01 inHg / 1 hPa)", "p_xe_baro_drehen(1)", "", "")
    create_command("P_XE/baro_runter", "X-Crafts E-Jet: BARO Kapitän eine Raste runter (0,01 inHg / 1 hPa)", "p_xe_baro_drehen(-1)", "", "")

    -- MINS -----------------------------------------------------------------------------------------------------
    local mins_wahl, mins_baro = nil, nil                 -- gesetzt beim ersten Gebrauch

    function p_xe_mins_drehen(richtung)
        if mins_wahl == nil then
            if XPLMFindDataRef("XCrafts/ERJ/RA_BARO_Mins") == nil
                or XPLMFindDataRef("XCrafts/ERJ/baro_altimeter_minimums") == nil then return end
            mins_wahl = dataref_table("XCrafts/ERJ/RA_BARO_Mins")
            mins_baro = dataref_table("XCrafts/ERJ/baro_altimeter_minimums")
        end
        if mins_wahl[0] < 0.5 then
            command_once(richtung > 0 and "sim/instruments/dh_ref_up" or "sim/instruments/dh_ref_down")
        else
            mins_baro[0] = math.max(0, math.min(10000, (math.floor(mins_baro[0] / 10 + 0.5) + richtung) * 10))
        end
    end

    create_command("P_XE/mins_hoch", "X-Crafts E-Jet: MINS eine Raste hoch (RA oder BARO)", "p_xe_mins_drehen(1)", "", "")
    create_command("P_XE/mins_runter", "X-Crafts E-Jet: MINS eine Raste runter (RA oder BARO)", "p_xe_mins_drehen(-1)", "", "")

    -- einmal nach dem Anlegen X-KeyPad nachladen
    local sekunden = 0
    function p_xe_nachladen()
        sekunden = sekunden + 1
        if sekunden == 3 then
            command_once("SRS/X-KeyPad/Reload_Configuration")
            logMsg("P_XEJET_Plus: Kommandos angelegt, X-KeyPad-Konfiguration nachgeladen")
        end
    end
    do_often("p_xe_nachladen()")
end
