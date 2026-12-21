-- P_ATR_Hebel.lua
-- Eigene Kommandos für die DWSim ATR 72-600: beide Condition Lever eine Raste hoch bzw. runter, Parkbremse,
-- ALT- und BARO-Regler am Stream Deck Plus.
--
-- Hintergrund: Die ATR bietet für die Condition Lever kein Kommando; sim/engines/prop_up/_down wirkt nicht.
-- Die Hebelstellung steht in DWSim/ATR_Series/datarefs/throttleQuadrant/fuelConditionLever/<left|right>/rotation
-- (Grad, beschreibbar); die Triebwerkslogik übernimmt den geschriebenen Wert (audio/eng/<n>/cla folgt,
-- audio/eng/<n>/cl_detent meldet die Raste).
-- Rasten (live gemessen 2026-10-28): FUEL S.O. 0 · FTR 25 · AUTO 42,5 (erkannt 41,5–43,5) · 100% OVRD 60
--
-- Belegen: X-Plane → Einstellungen → Joystick → Taste wählen → Kommando „P_Joystick/atr_cl_hoch“ bzw. „…_runter“.

if XPLMFindDataRef("DWSim/ATR_Series/datarefs/throttleQuadrant/fuelConditionLever/left/rotation") ~= nil then
    local links = dataref_table("DWSim/ATR_Series/datarefs/throttleQuadrant/fuelConditionLever/left/rotation")
    local rechts = dataref_table("DWSim/ATR_Series/datarefs/throttleQuadrant/fuelConditionLever/right/rotation")
    local RASTEN = {0, 25, 42.5, 60}
    local TOLERANZ = 1        -- so nah an einer Raste gilt der Hebel als in dieser Raste

    -- richtung +1: nächste Raste über der jetzigen Stellung, -1: nächste darunter; am Ende bleibt er stehen
    function p_atr_cl_raste(richtung)
        local ist = links[0]
        local ziel = nil
        if richtung > 0 then
            for i = 1, #RASTEN do
                if RASTEN[i] > ist + TOLERANZ then ziel = RASTEN[i]; break end
            end
        else
            for i = #RASTEN, 1, -1 do
                if RASTEN[i] < ist - TOLERANZ then ziel = RASTEN[i]; break end
            end
        end
        if ziel ~= nil then
            links[0] = ziel
            rechts[0] = ziel
        end
    end

    create_command("P_Joystick/atr_cl_hoch", "ATR: beide Condition Lever eine Raste hoch",
                   "p_atr_cl_raste(1)", "", "")
    create_command("P_Joystick/atr_cl_runter", "ATR: beide Condition Lever eine Raste runter",
                   "p_atr_cl_raste(-1)", "", "")

    -- Parkbremse: sim/flight_controls/park_brake_set/_release ändern nur X-Planes Wert, der ATR-Hebel bleibt stehen.
    -- Den Hebel bewegt nur DWSim/…/parkingBrake/lever/toggle, reihum durch drei Stellungen
    -- (throttleQuadrant/parkingBrake/movement: 1 PARK → 0 AUS → 0,5 → 1, jeweils kurz animiert).
    -- Die Kommandos schalten deshalb so oft um, bis die gewünschte Stellung erreicht ist.
    local bremse = dataref_table("DWSim/ATR_Series/datarefs/throttleQuadrant/parkingBrake/movement")
    local bremse_ziel = nil   -- 1 PARK, 0 AUS, nil = nichts zu tun
    local zeit = dataref_table("sim/time/total_running_time_sec")
    local WARTEN = 2          -- Sekunden nach jedem Umschalten (Animation; ein Umschalten mitten darin kehrt sie um)
    local naechster = 0       -- Laufzeit, ab der wieder nachgesehen wird
    local versuche = 0        -- Schutz: höchstens 3 Umschaltungen (einmal reihum)

    function p_atr_bremse(ziel)
        bremse_ziel = ziel
        naechster = 0
        versuche = 0
    end

    function p_atr_bremse_fahren()
        if bremse_ziel == nil then return end
        if zeit[0] < naechster then return end
        if math.abs(bremse[0] - bremse_ziel) < 0.01 or versuche >= 3 then
            bremse_ziel = nil
            return
        end
        command_once("DWSim/ATR_Series/commands/throttleQuadrant/parkingBrake/lever/toggle")
        versuche = versuche + 1
        naechster = zeit[0] + WARTEN
    end

    do_every_frame("p_atr_bremse_fahren()")

    create_command("P_Joystick/atr_parkbremse_an", "ATR: Parkbremse auf PARK", "p_atr_bremse(1)", "", "")
    create_command("P_Joystick/atr_parkbremse_aus", "ATR: Parkbremse lösen", "p_atr_bremse(0)", "", "")

    -- ALT und BARO am Stream Deck Plus: gedreht werden immer die Knöpfe des Cockpits (Kommandos rotateRight/rotateLeft).
    --   P_ATR/alt_hoch, P_ATR/alt_runter    ein Rastschritt 100 ft oder, im 1000er-Modus, bis zum nächsten Tausender
    --   P_ATR/alt_schritt                   schaltet 100/1000 ft um;  Dataref P_ATR/alt/schritt   0 = 100, 1 = 1000
    --   P_ATR/baro_hoch, P_ATR/baro_runter  inHg: ein Rastschritt des Knopfs; hPa: bis zum nächsten vollen hPa
    --   P_ATR/baro_einheit                  schaltet inHg/hPa um;     Dataref P_ATR/baro/einheit  0 = inHg, 1 = hPa
    -- Die Einheit gilt nur für den Regler: Das PFD zeigt immer beide, im Cockpit gibt es dafür keinen Schalter.
    local AFCS = "DWSim/ATR_Series/afcs/"
    local FRONT = "DWSim/ATR_Series/commands/front/"
    local HPA = 33.8639                                   -- hPa je inHg
    define_shared_DataRef("P_ATR/alt/schritt", "Float")
    define_shared_DataRef("P_ATR/baro/einheit", "Float")
    local alt_schritt = dataref_table("P_ATR/alt/schritt")
    local einheit = dataref_table("P_ATR/baro/einheit")
    local alt_ist = dataref_table(AFCS .. "alt_sel_ft")
    local baro_ist = dataref_table(AFCS .. "baro_capt_inhg")

    -- Ein Knopf fährt auf sein Ziel: Rast für Rast, die nächste erst, wenn sich der Wert geändert hat. Nach
    -- 0,3 s ohne Änderung (Anschlag, Regler ohne Strom) oder am Ziel ist Schluss.
    local function knopf(kommando, lesen, nahe)
        return { kommando = kommando, lesen = lesen, nahe = nahe, ziel = nil, richtung = 0, zuletzt = nil, frist = 0 }
    end
    local alt = knopf(FRONT .. "afcs/altSel/", function() return alt_ist[0] end, 50)
    local baro = knopf(FRONT .. "icp/left/baroSetRotationKnob/", function() return baro_ist[0] * HPA end, 0.2)

    local function rast(k, richtung)
        if richtung > 0 then command_once(k.kommando .. "rotateRight") else command_once(k.kommando .. "rotateLeft") end
    end

    local function fahren(k)
        if k.ziel == nil then return end
        local ist = k.lesen()
        local nahe = k.nahe
        if k.zuletzt ~= nil then                          -- eine Rast ist unterwegs
            local schritt = math.abs(ist - k.zuletzt)
            if schritt < 0.001 then
                if zeit[0] > k.frist then k.ziel, k.zuletzt = nil, nil end
                return
            end
            nahe = math.max(nahe, schritt * 0.51)         -- näher als mit einer weiteren Rast
        end
        if (k.ziel - ist) * k.richtung <= nahe then k.ziel, k.zuletzt = nil, nil return end    -- am Ziel oder darüber
        k.zuletzt = ist
        k.frist = zeit[0] + 0.3
        rast(k, k.richtung)
    end

    local function auftrag(k, ziel, richtung)
        k.ziel, k.richtung = ziel, richtung               -- eine noch laufende Rast wird abgewartet
    end

    function p_atr_alt_drehen(richtung)
        if alt_schritt[0] < 0.5 then
            alt.ziel = nil
            rast(alt, richtung)
            return
        end
        local von = alt_ist[0]
        if alt.ziel ~= nil and alt.richtung == richtung then von = alt.ziel end       -- schnelles Drehen zählt weiter
        local ziel
        if richtung > 0 then
            ziel = (math.floor(von / 1000 + 0.001) + 1) * 1000
        else
            ziel = (math.ceil(von / 1000 - 0.001) - 1) * 1000
        end
        auftrag(alt, math.max(0, math.min(25000, ziel)), richtung)                    -- Bereich laut FCOM
    end

    function p_atr_alt_schritt()
        alt.ziel = nil
        if alt_schritt[0] < 0.5 then alt_schritt[0] = 1 else alt_schritt[0] = 0 end
    end

    function p_atr_baro_drehen(richtung)
        if einheit[0] < 0.5 then
            baro.ziel = nil
            rast(baro, richtung)
            return
        end
        local von = math.floor(baro_ist[0] * HPA + 0.5)
        if baro.ziel ~= nil and baro.richtung == richtung then von = baro.ziel end
        auftrag(baro, von + richtung, richtung)
    end

    function p_atr_baro_einheit()
        baro.ziel = nil
        if einheit[0] < 0.5 then einheit[0] = 1 else einheit[0] = 0 end
    end

    function p_atr_regler_fahren()
        fahren(alt)
        fahren(baro)
    end
    do_every_frame("p_atr_regler_fahren()")

    create_command("P_ATR/alt_hoch", "ATR: ALT SEL eine Raste hoch (100/1000 ft)", "p_atr_alt_drehen(1)", "", "")
    create_command("P_ATR/alt_runter", "ATR: ALT SEL eine Raste runter (100/1000 ft)", "p_atr_alt_drehen(-1)", "", "")
    create_command("P_ATR/alt_schritt", "ATR: ALT-Schritt 100/1000 ft umschalten", "p_atr_alt_schritt()", "", "")
    create_command("P_ATR/baro_hoch", "ATR: BARO Kapitän eine Raste hoch (inHg/hPa)", "p_atr_baro_drehen(1)", "", "")
    create_command("P_ATR/baro_runter", "ATR: BARO Kapitän eine Raste runter (inHg/hPa)", "p_atr_baro_drehen(-1)", "", "")
    create_command("P_ATR/baro_einheit", "ATR: BARO-Einheit inHg/hPa umschalten", "p_atr_baro_einheit()", "", "")
end
