-- P_B738_Plus.lua
-- ALT-Regler am Stream Deck Plus mit 100- oder 1000-ft-Schritten für den Zibo 737-800 (Ordner B737-800X)
-- und die LevelUp 737NG (Ordner „737NG Series…“, gleiche ZiboMod-Kommandos).
--
-- Das MCP kennt nur laminar/B738/autopilot/altitude_up und altitude_dn (je 100 ft).
-- Eigene Kommandos:
--   P_B3/alt_hoch, P_B3/alt_runter   eine Raste: 100 ft, im 1000er-Modus bis zum nächsten vollen Tausender
--   P_B3/alt_schritt                 schaltet zwischen 100 und 1000 ft um (Tippen aufs Regler-Display)
-- Eigener Dataref (Float): P_B3/alt/schritt   0 = 100 ft, 1 = 1000 ft
-- Den Zielwert für 1000 ft rechnet das Skript aus der MCP-Anzeige laminar/B738/autopilot/mcp_alt_dial.
-- Die nötigen altitude_up/_dn werden gesammelt und einzeln je Frame gesendet.
-- X-KeyPad wird nach dem Anlegen einmal neu geladen, damit die Konfiguration die eigenen Kommandos findet.
-- Erkannt wird das Flugzeug am .acf-Namen (wie im Installer) oder am Ordnernamen, damit ein umbenannter
-- Flugzeugordner nicht stört. In anderen Flugzeugen ist das Skript untätig.

local P_B3_ACF = { ["b738.acf"] = true, ["b738_4k.acf"] = true,
                   ["737_60ng.acf"] = true, ["737_70ng.acf"] = true, ["737_80ng.acf"] = true }

if P_B3_ACF[string.lower(AIRCRAFT_FILENAME)]
    or string.find(AIRCRAFT_PATH, "B737-800X", 1, true) or string.find(AIRCRAFT_PATH, "737NG Series", 1, true) then
    define_shared_DataRef("P_B3/alt/schritt", "Float")
    local schritt = dataref_table("P_B3/alt/schritt")
    local alt_wert = nil                                  -- MCP-Anzeige, erst nach dem Anlegen durch ZiboMod da
    local offen = 0                                       -- noch zu sendende Rasten: + altitude_up, − altitude_dn

    local function anzeige_holen()
        if alt_wert == nil and XPLMFindDataRef("laminar/B738/autopilot/mcp_alt_dial") ~= nil then
            alt_wert = dataref_table("laminar/B738/autopilot/mcp_alt_dial")
        end
        return alt_wert
    end

    function p_b3_alt_drehen(richtung)
        if schritt[0] < 0.5 then
            offen = offen + richtung
            return
        end
        if anzeige_holen() == nil then
            offen = offen + 10 * richtung
            return
        end
        local ziel = alt_wert[0] + 100 * offen            -- Wert nach den schon gesammelten Rasten
        local neu
        if richtung > 0 then
            neu = (math.floor(ziel / 1000 + 0.001) + 1) * 1000
        else
            neu = (math.ceil(ziel / 1000 - 0.001) - 1) * 1000
        end
        offen = offen + math.floor((neu - ziel) / 100 + 0.5)
    end

    function p_b3_alt_schritt()
        if schritt[0] < 0.5 then
            schritt[0] = 1
        else
            schritt[0] = 0
        end
    end

    function p_b3_alt_senden()
        if offen == 0 then
            return
        end
        if anzeige_holen() == nil then                    -- Flugzeug noch nicht fertig geladen: nichts senden
            offen = 0
            return
        end
        if offen > 0 then
            command_once("laminar/B738/autopilot/altitude_up")
            offen = offen - 1
        else
            command_once("laminar/B738/autopilot/altitude_dn")
            offen = offen + 1
        end
    end

    create_command("P_B3/alt_hoch", "737 Zibo/LevelUp: MCP ALT eine Raste hoch (100/1000 ft)", "p_b3_alt_drehen(1)", "", "")
    create_command("P_B3/alt_runter", "737 Zibo/LevelUp: MCP ALT eine Raste runter (100/1000 ft)", "p_b3_alt_drehen(-1)", "", "")
    create_command("P_B3/alt_schritt", "737 Zibo/LevelUp: ALT-Schritt 100/1000 ft umschalten", "p_b3_alt_schritt()", "", "")
    do_every_frame("p_b3_alt_senden()")

    -- einmal nach dem Anlegen X-KeyPad nachladen
    local sekunden = 0
    function p_b3_nachladen()
        sekunden = sekunden + 1
        if sekunden == 3 then
            command_once("SRS/X-KeyPad/Reload_Configuration")
            logMsg("P_B738_Plus: Kommandos angelegt, X-KeyPad-Konfiguration nachgeladen")
        end
    end
    do_often("p_b3_nachladen()")
end
