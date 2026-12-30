-- P_FA8X_Plus.lua
-- Aerobask Falcon 8X: SPEED, HDG/TRK, ASEL und VS am Stream Deck Plus als Segmentziffern wie in den Fenstern des FGP.
--   Datarefs (Int) P_F8/fgp/spd_1 … spd_5, hdg_…, alt_…, vs_…   Bildnummer je Ziffernplatz, von links nach rechts
--   Die Bildnummern liefert X-KeyPad (X-KeyPad-LUA_Falcon8X.json) in SRS/X-KeyPad/lua/p_f8_bilder:
--   0–9 Ziffer, 10 Minus, 11 leer; +12 = dasselbe mit Punkt rechts.
-- Steht der Wähler MAN/FMS am FGP auf FMS, bleibt die Anzeige SPEED leer wie das Fenster im Cockpit.
-- Die Falcon führt die gewählten Werte in den X-Plane-Datarefs sim/cockpit2/autopilot/… Das Skript liest sie nur.
-- X-KeyPad wird nach dem Anlegen einmal nachgeladen, damit die Konfiguration die eigenen Datarefs findet.
-- Erkannt wird das Flugzeug am .acf-Namen; in anderen Flugzeugen ist das Skript untätig.

if string.lower(AIRCRAFT_FILENAME) == "falcon8x.acf" then
    local PLAETZE = 5
    local RUECK = { spd = 1, hdg = 1, alt = 0, vs = 0 }   -- freie Plätze rechts: dreistellige Werte stehen mittig
    local BILDER = "SRS/X-KeyPad/lua/p_f8_bilder"
    local AP = "sim/cockpit2/autopilot/"
    local w = { spd = dataref_table(AP .. "airspeed_dial_kts_mach"), mach = dataref_table(AP .. "airspeed_is_mach"),
                hdg = dataref_table(AP .. "heading_dial_deg_mag_pilot"), alt = dataref_table(AP .. "altitude_dial_ft"),
                vs = dataref_table(AP .. "vvi_dial_fpm") }
    local WAEHLER = "aerobask/otto/knob_at_man_fms"       -- 0 MAN, 1 FMS; das Flugzeug legt ihn erst beim Laden an
    local platz, gezeigt = {}, {}
    for f in pairs(RUECK) do
        platz[f] = {}
        for i = 1, PLAETZE do
            define_shared_DataRef("P_F8/fgp/" .. f .. "_" .. i, "Int")
            platz[f][i] = dataref_table("P_F8/fgp/" .. f .. "_" .. i)
        end
    end
    local bilder = nil
    local erstes = 0                                      -- Nummer des ersten Bilds; ändert sich beim Nachladen von X-KeyPad

    local function texte()                                -- Inhalt der vier Anzeigen
        local spd
        if w.fms and w.fms[0] > 0.5 then
            spd = ""                                                              -- FMS führt die Fahrt
        elseif w.mach[0] > 0.5 then
            spd = string.gsub(string.format("%.3f", w.spd[0]), "^0", "")          -- .870
        else
            spd = string.format("%d", math.floor(w.spd[0] + 0.5))
        end
        return { spd = spd, hdg = string.format("%03d", math.floor(w.hdg[0] + 0.5)),
                 alt = string.format("%05d", math.floor(w.alt[0] / 10 + 0.5) * 10),
                 vs = string.format("%d", math.floor(w.vs[0] / 10 + 0.5) * 10) }
    end

    local function zeigen(f, text)                        -- rechtsbündig; ein Punkt gehört zum Platz links davon
        local nr = {}
        for i = 1, PLAETZE do nr[i] = 11 end
        local i, punkt = PLAETZE - RUECK[f], 0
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

    function p_f8_fgp_frame()
        if bilder == nil then
            if XPLMFindDataRef(BILDER) == nil then return end
            bilder = dataref_table(BILDER)
        end
        if w.fms == nil and XPLMFindDataRef(WAEHLER) ~= nil then w.fms = dataref_table(WAEHLER) end
        local neu = bilder[0] ~= erstes
        erstes = bilder[0]
        for f, text in pairs(texte()) do
            if neu or gezeigt[f] ~= text then             -- nur bei Änderung schreiben
                zeigen(f, text)
                gezeigt[f] = text
            end
        end
    end
    do_every_frame("p_f8_fgp_frame()")

    P_XKEYPAD_LAEDT_NACH = true                           -- P_XPilot.lua überlässt das Nachladen diesem Skript
    local sekunden = 0
    function p_f8_nachladen()
        sekunden = sekunden + 1
        if sekunden == 3 then
            command_once("SRS/X-KeyPad/Reload_Configuration")
            logMsg("P_FA8X_Plus: Datarefs angelegt, X-KeyPad-Konfiguration nachgeladen")
        end
    end
    do_often("p_f8_nachladen()")
end
