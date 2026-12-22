-- P_B748_Plus.lua
-- FPS Boeing 747-8 Intercontinental und 747-8F (Dateien FPS_B748-I.acf, FPS_B748-F.acf): eigene Kommandos für die
-- Regler am Stream Deck Plus (P_B748, P_B748F).
--
-- ALT: Die FPS kennt zwei Zähl-Datarefs am ALT-Knopf; jede Änderung des Werts ist eine Raste in Richtung der
-- Änderung, egal um wie viel (live gemessen 2026-12-22, deshalb höchstens eine Änderung je Frame):
--   FPS/B748/MCP/mcp_alt_target_sw     100 ft je Raste
--   FPS/B748/MCP/mcp_alt_target_f_sw   1000 ft je Raste („Faster 10X“)
--   Zielhöhe im Fenster: FPS/B748/MCP/mcp_alt_target_act
--   P_B8/alt_hoch, P_B8/alt_runter   eine Raste: 100 ft, im 1000er-Modus bis zum nächsten vollen Tausender
--   P_B8/alt_schritt                 schaltet zwischen 100 und 1000 ft um (Tippen aufs Regler-Display)
--   Dataref (Float) P_B8/alt/schritt 0 = 100 ft, 1 = 1000 ft
--
-- BARO (Kapitän): FPS/PFD/baro_act = Zoll × 100 (2400 … 3500). Die X-Plane-Kommandos barometer_up/_down wirken in
-- der FPS nicht. Die Schrittweite folgt dem IN/HPA-Ring FPS/PFD/baro_type_sw (0 = IN, 1 = HPA):
--   P_B8/baro_hoch, P_B8/baro_runter eine Raste: 0,01 inHg bzw. im hPa-Modus 1 hPa
--   Das PFD schneidet den hPa-Wert ab (29,91 inHg = 1012,88 hPa zeigt „1012“); das Skript wählt deshalb den
--   kleinsten Zollwert, dessen abgeschnittener hPa-Wert der gewünschte ist.
--
-- MINS: Der RADIO/BARO-Ring FPS/PFD/dh_mode_sw bestimmt den Knopf (aus dem Cockpit-Modell: 0 = BARO, 1 = RADIO):
--   BARO FPS/AP/minimum_baro_sw 0 … 830 (eine Stufe = 10 ft, Wert FPS/AP/minimum_baro_dailed in ft)
--   RADIO FPS/AP/minimum_radio_sw 0 … 50 (Wert FPS/AP/minimum_radio_dailed in ft)
--   P_B8/mins_hoch, P_B8/mins_runter  eine Stufe am gewählten Knopf
--   Dataref (Float) P_B8/mins/wert    eingestellte Minimums des gewählten Knopfs in ft (Anzeige am Regler)
--
-- Die Datarefs des Flugzeugs entstehen erst beim Laden; das Skript sucht sie bei Bedarf.
-- X-KeyPad wird nach dem Anlegen einmal neu geladen, damit die Konfiguration die eigenen Kommandos findet.
-- In anderen Flugzeugen ist das Skript untätig.

if string.find(AIRCRAFT_FILENAME, "FPS_B748", 1, true) == 1 then
    local HPA = 33.8639                                   -- hPa je inHg
    local M = "FPS/B748/MCP/"

    local refs = {}                                       -- gefundene Datarefs des Flugzeugs
    local function ref(name)
        if refs[name] == nil and XPLMFindDataRef(name) ~= nil then
            refs[name] = dataref_table(name)
        end
        return refs[name]
    end

    -- ALT ------------------------------------------------------------------------------------------------------
    define_shared_DataRef("P_B8/alt/schritt", "Float")
    local alt_schritt = dataref_table("P_B8/alt/schritt")
    local offen = 0                                       -- noch zu sendende 100-ft-Rasten (+ hoch, − runter)
    local tausend = 0                                     -- noch zu sendende 1000-ft-Rasten

    function p_b8_alt_drehen(richtung)
        local fenster = ref(M .. "mcp_alt_target_act")
        if fenster == nil then return end
        if alt_schritt[0] < 0.5 then
            offen = offen + richtung
            return
        end
        local ziel = fenster[0] + 100 * offen + 1000 * tausend    -- Wert nach den schon gesammelten Rasten
        if math.abs(ziel / 1000 - math.floor(ziel / 1000 + 0.5)) < 0.001 then
            tausend = tausend + richtung                  -- schon voller Tausender: eine 1000-ft-Raste
            return
        end
        local neu
        if richtung > 0 then
            neu = (math.floor(ziel / 1000 + 0.001) + 1) * 1000
        else
            neu = (math.ceil(ziel / 1000 - 0.001) - 1) * 1000
        end
        offen = offen + math.floor((neu - ziel) / 100 + 0.5)
    end

    function p_b8_alt_schritt()
        if alt_schritt[0] < 0.5 then alt_schritt[0] = 1 else alt_schritt[0] = 0 end
    end

    function p_b8_alt_senden()                            -- je Frame höchstens eine Raste
        if offen == 0 and tausend == 0 then return end
        local knopf
        if tausend ~= 0 then
            knopf = ref(M .. "mcp_alt_target_f_sw")
        else
            knopf = ref(M .. "mcp_alt_target_sw")
        end
        if knopf == nil then
            offen, tausend = 0, 0
            return
        end
        if tausend ~= 0 then
            local r = tausend > 0 and 1 or -1
            knopf[0] = knopf[0] + r
            tausend = tausend - r
        else
            local r = offen > 0 and 1 or -1
            knopf[0] = knopf[0] + r
            offen = offen - r
        end
    end
    do_every_frame("p_b8_alt_senden()")

    create_command("P_B8/alt_hoch", "FPS 747-8: ALT eine Raste hoch (100/1000 ft)", "p_b8_alt_drehen(1)", "", "")
    create_command("P_B8/alt_runter", "FPS 747-8: ALT eine Raste runter (100/1000 ft)", "p_b8_alt_drehen(-1)", "", "")
    create_command("P_B8/alt_schritt", "FPS 747-8: ALT-Schritt 100/1000 ft umschalten", "p_b8_alt_schritt()", "", "")

    -- BARO -----------------------------------------------------------------------------------------------------
    function p_b8_baro_drehen(richtung)
        local baro = ref("FPS/PFD/baro_act")
        if baro == nil then return end
        local einheit = ref("FPS/PFD/baro_type_sw")
        local n = math.floor(baro[0] + 0.5)
        if einheit ~= nil and einheit[0] > 0.5 then
            local hpa = math.floor(n * HPA / 100 + 0.0001) + richtung
            n = math.ceil(hpa * 100 / HPA - 0.0001)
            if math.floor(n * HPA / 100 + 0.0001) < hpa then n = n + 1 end
        else
            n = n + richtung
        end
        baro[0] = math.max(2400, math.min(3500, n))
    end

    create_command("P_B8/baro_hoch", "FPS 747-8: BARO Kapitän eine Raste hoch (0,01 inHg / 1 hPa)", "p_b8_baro_drehen(1)", "", "")
    create_command("P_B8/baro_runter", "FPS 747-8: BARO Kapitän eine Raste runter (0,01 inHg / 1 hPa)", "p_b8_baro_drehen(-1)", "", "")

    -- MINS -----------------------------------------------------------------------------------------------------
    define_shared_DataRef("P_B8/mins/wert", "Float")
    local mins_wert = dataref_table("P_B8/mins/wert")

    local function mins_radio()                           -- true, wenn der Ring auf RADIO steht
        local wahl = ref("FPS/PFD/dh_mode_sw")
        return wahl ~= nil and wahl[0] > 0.5
    end

    function p_b8_mins_drehen(richtung)
        local name, hoechst = "FPS/AP/minimum_baro_sw", 830
        if mins_radio() then name, hoechst = "FPS/AP/minimum_radio_sw", 50 end
        local knopf = ref(name)
        if knopf == nil then return end
        knopf[0] = math.max(0, math.min(hoechst, math.floor(knopf[0] + 0.5) + richtung))
    end

    function p_b8_mins_anzeige()
        local name = "FPS/AP/minimum_baro_dailed"
        if mins_radio() then name = "FPS/AP/minimum_radio_dailed" end
        local wert = ref(name)
        if wert ~= nil then mins_wert[0] = wert[0] end
    end
    do_every_frame("p_b8_mins_anzeige()")

    create_command("P_B8/mins_hoch", "FPS 747-8: MINS (RADIO/BARO nach Wahlring) eine Stufe hoch", "p_b8_mins_drehen(1)", "", "")
    create_command("P_B8/mins_runter", "FPS 747-8: MINS (RADIO/BARO nach Wahlring) eine Stufe runter", "p_b8_mins_drehen(-1)", "", "")

    -- einmal nach dem Anlegen X-KeyPad nachladen
    local sekunden = 0
    function p_b8_nachladen()
        sekunden = sekunden + 1
        if sekunden == 3 then
            command_once("SRS/X-KeyPad/Reload_Configuration")
            logMsg("P_B748_Plus: Kommandos angelegt, X-KeyPad-Konfiguration nachgeladen")
        end
    end
    do_often("p_b8_nachladen()")
end
