-- P_Q4XP_Plus.lua
-- FlyJSim Dash 8 Q400 (Q4XP.acf): eigene Kommandos für die Regler am Stream Deck Plus (P_DH8D).
--
-- ALT: Der Höhenknopf im Cockpit nutzt die X-Plane-Kommandos sim/autopilot/altitude_up|down und damit die
-- Vorwahlhöhe sim/cockpit2/autopilot/altitude_dial_ft.
--   P_Q4XP/alt_hoch, P_Q4XP/alt_runter   eine Raste: 100 ft (Kommando wie im Cockpit), im 1000er-Modus bis zum
--                                        nächsten vollen Tausender
--   P_Q4XP/alt_schritt                   schaltet zwischen 100 und 1000 ft um (Tippen aufs Regler-Display)
--   Dataref (Float) P_Q4XP/alt/schritt   0 = 100 ft, 1 = 1000 ft
--
-- BARO (Kapitän): sim/cockpit2/gauges/actuators/barometer_setting_in_hg_pilot. Das Cockpit hat keinen Schalter
-- IN/HPA; die Einheit gilt nur für den Regler.
--   P_Q4XP/baro_hoch, P_Q4XP/baro_runter eine Raste: in inHg das Kommando wie im Cockpit, in hPa genau 1 hPa
--   P_Q4XP/baro_einheit                  schaltet zwischen inHg und hPa um (Tippen aufs Regler-Display)
--   Dataref (Float) P_Q4XP/baro/einheit  0 = inHg, 1 = hPa
--
-- DH/MDA (Kapitän): P_Q4XP/mins_art dreht den Wähler DH/MDA am ICP 1 abwechselnd in die eine und die andere Richtung
-- (Tippen aufs Regler-Display). Die Stellung gibt die Q4XP nicht heraus; steht der Wähler schon dort, wirkt erst das
-- zweite Tippen.
--
-- Modi: Datarefs (Float) P_Q4XP/an/<modus> = 1, wenn aktiv (ap yd hdg nav appr vnav ias vs alt altsel), und
-- P_Q4XP/vor/<modus> = 1, wenn vorgewählt (nav appr altsel). Quelle ist die Modusanzeige FJS/Q4XP/FMA/…, gemessen:
--   roll_act  3 Grundmodus · 4 HDG · 8 LOC einfangen · 9 LOC · 17 LNAV      roll_arm  2 LOC · 4 BC
--   pitch_act 1 Grundmodus · 2 IAS · 3 VS · 4 ALT SEL einfangen · 5 ALT · 7 GS einfangen · 8 GS · 11 VNAV
--   pitch_arm 2 GS      alt_arm 1 ALT SEL
-- Nicht gemessen und deshalb ohne Anzeige: VOR (aktiv/vorgewählt), vorgewähltes LNAV und VNAV, BC aktiv.
--
-- X-KeyPad wird nach dem Anlegen einmal neu geladen, damit die Konfiguration die eigenen Kommandos findet.
-- In anderen Flugzeugen ist das Skript untätig.

if AIRCRAFT_FILENAME == "Q4XP.acf" then
    local HPA = 33.8639                                   -- hPa je inHg

    -- ALT ------------------------------------------------------------------------------------------------------
    local hoehe = dataref_table("sim/cockpit2/autopilot/altitude_dial_ft")
    define_shared_DataRef("P_Q4XP/alt/schritt", "Float")
    local alt_schritt = dataref_table("P_Q4XP/alt/schritt")

    function p_q4xp_alt_drehen(richtung)
        if alt_schritt[0] < 0.5 then
            if richtung > 0 then
                command_once("sim/autopilot/altitude_up")
            else
                command_once("sim/autopilot/altitude_down")
            end
            return
        end
        local neu
        if richtung > 0 then
            neu = (math.floor(hoehe[0] / 1000 + 0.001) + 1) * 1000
        else
            neu = (math.ceil(hoehe[0] / 1000 - 0.001) - 1) * 1000
        end
        hoehe[0] = math.max(0, neu)
    end

    function p_q4xp_alt_schritt()
        if alt_schritt[0] < 0.5 then alt_schritt[0] = 1 else alt_schritt[0] = 0 end
    end

    create_command("P_Q4XP/alt_hoch", "Q4XP: ALT eine Raste hoch (100/1000 ft)", "p_q4xp_alt_drehen(1)", "", "")
    create_command("P_Q4XP/alt_runter", "Q4XP: ALT eine Raste runter (100/1000 ft)", "p_q4xp_alt_drehen(-1)", "", "")
    create_command("P_Q4XP/alt_schritt", "Q4XP: ALT-Schritt 100/1000 ft umschalten", "p_q4xp_alt_schritt()", "", "")

    -- BARO -----------------------------------------------------------------------------------------------------
    local capt = dataref_table("sim/cockpit2/gauges/actuators/barometer_setting_in_hg_pilot")
    define_shared_DataRef("P_Q4XP/baro/einheit", "Float")
    local einheit = dataref_table("P_Q4XP/baro/einheit")

    function p_q4xp_baro_drehen(richtung)
        if einheit[0] < 0.5 then
            if richtung > 0 then
                command_once("sim/instruments/barometer_up")
            else
                command_once("sim/instruments/barometer_down")
            end
            return
        end
        local inhg = (math.floor(capt[0] * HPA + 0.5) + richtung) / HPA
        capt[0] = math.max(26.0, math.min(31.5, inhg))
    end

    function p_q4xp_baro_einheit()
        if einheit[0] < 0.5 then einheit[0] = 1 else einheit[0] = 0 end
    end

    create_command("P_Q4XP/baro_hoch", "Q4XP: BARO Kapitän eine Raste hoch (inHg/hPa)", "p_q4xp_baro_drehen(1)", "", "")
    create_command("P_Q4XP/baro_runter", "Q4XP: BARO Kapitän eine Raste runter (inHg/hPa)", "p_q4xp_baro_drehen(-1)", "", "")
    create_command("P_Q4XP/baro_einheit", "Q4XP: BARO-Einheit inHg/hPa umschalten", "p_q4xp_baro_einheit()", "", "")

    -- DH/MDA ---------------------------------------------------------------------------------------------------
    local mins_hoch = true
    function p_q4xp_mins_art()
        if mins_hoch then
            command_once("FJS/Q4XP/Knobs/icp_dh_mda_sel_pilot_up")
        else
            command_once("FJS/Q4XP/Knobs/icp_dh_mda_sel_pilot_dn")
        end
        mins_hoch = not mins_hoch
    end

    create_command("P_Q4XP/mins_art", "Q4XP: DH/MDA Kapitän umschalten", "p_q4xp_mins_art()", "", "")

    -- Modi -----------------------------------------------------------------------------------------------------
    local fma                                             -- die FMA-Datarefs legt erst das Flugzeug-Plugin an
    local function fma_bereit()
        if fma == nil and XPLMFindDataRef("FJS/Q4XP/FMA/roll_act") ~= nil then
            fma = {}
            for _, n in ipairs({"roll_act", "roll_arm", "pitch_act", "pitch_arm", "alt_arm"}) do
                fma[n] = dataref_table("FJS/Q4XP/FMA/" .. n)
            end
        end
        return fma ~= nil
    end
    local servos    = dataref_table("sim/cockpit2/autopilot/servos_on")
    local daempfer  = dataref_table("sim/cockpit2/switches/yaw_damper_on")
    local feld, stand = {}, {}
    for _, n in ipairs({"an/ap", "an/yd", "an/hdg", "an/nav", "an/appr", "an/vnav", "an/ias", "an/vs", "an/alt",
                        "an/altsel", "vor/nav", "vor/appr", "vor/altsel"}) do
        define_shared_DataRef("P_Q4XP/" .. n, "Float")
        feld[n] = dataref_table("P_Q4XP/" .. n)
    end

    local function melden(n, an)
        local w = an and 1 or 0
        if stand[n] ~= w then
            feld[n][0] = w
            stand[n] = w
        end
    end

    function p_q4xp_modi()
        melden("an/ap", servos[0] == 1)
        melden("an/yd", daempfer[0] == 1)
        if not fma_bereit() then return end
        local r, ra, p, pa = fma.roll_act[0], fma.roll_arm[0], fma.pitch_act[0], fma.pitch_arm[0]
        local loc = r == 8 or r == 9
        local gs = p == 7 or p == 8
        local anflug = gs or pa == 2                      -- Gleitweg aktiv oder vorgewählt: APPR statt NAV
        melden("an/hdg", r == 4)
        melden("an/nav", r == 17 or (loc and not anflug))
        melden("an/appr", loc and anflug)
        melden("an/vnav", p == 11)
        melden("an/ias", p == 2)
        melden("an/vs", p == 3)
        melden("an/alt", p == 5)
        melden("an/altsel", p == 4)
        melden("vor/nav", ra == 2 and pa ~= 2)
        melden("vor/appr", ra == 2 and pa == 2)
        melden("vor/altsel", fma.alt_arm[0] == 1)
    end
    do_every_frame("p_q4xp_modi()")

    -- einmal nach dem Anlegen X-KeyPad nachladen
    local sekunden = 0
    function p_q4xp_nachladen()
        sekunden = sekunden + 1
        if sekunden == 3 then
            command_once("SRS/X-KeyPad/Reload_Configuration")
            logMsg("P_Q4XP_Plus: Kommandos angelegt, X-KeyPad-Konfiguration nachgeladen")
        end
    end
    do_often("p_q4xp_nachladen()")
end
