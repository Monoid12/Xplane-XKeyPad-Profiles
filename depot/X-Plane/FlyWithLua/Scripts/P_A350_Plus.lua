-- P_A350_Plus.lua
-- FlightFactor A350 XWB (Datei A350_xp12.acf): Lautstärke COM 1 und COM 2 vom Stream Deck über die Knöpfe VHF 1 und
-- VHF 2 am Audio-Panel des Kapitäns (P_A350, Regler COM1 VOL/COM2 VOL und XL-Tasten COM1 VOL +/−).
--
-- Gemessen am Boden (2026-12-22):
--   Knopf VHF 1 / VHF 2       1-sim/radio/1/1/rotary bzw. 1-sim/radio/1/2/rotary, Winkel 0 … 270°
--   Drücker VHF 1 / VHF 2     1-sim/radio/push/1/1 bzw. 1-sim/radio/push/1/2 (0/1)
--   Mithören in X-Plane       audio_selection_com1/2 ist 1, solange der Drücker gedrückt und der Knopf über 0 steht
--   Lautstärke in X-Plane     audio_volume_com1/2 folgt dem Knopf NICHT, und der Knopf folgt dem X-Plane-Wert nicht
-- Die Befehle drehen deshalb den Knopf um eine Raste (5 % = 13,5°) und setzen die X-Plane-Lautstärke auf
-- Knopfwinkel / 270:
--   P_A350/vhf1_lauter, P_A350/vhf1_leiser, P_A350/vhf2_lauter, P_A350/vhf2_leiser
--
-- Die Datarefs des Flugzeugs entstehen erst beim Laden; das Skript sucht sie bei Bedarf.
-- X-KeyPad wird nach dem Anlegen einmal neu geladen, damit die Konfiguration die eigenen Kommandos findet.
-- In anderen Flugzeugen ist das Skript untätig.

if AIRCRAFT_FILENAME == "A350_xp12.acf" then
    local VOLL = 270                                      -- Knopfwinkel bei 100 %
    local RASTE = 13.5                                    -- 5 % je Raste

    local refs = {}                                       -- gefundene Datarefs
    local function ref(name)
        if refs[name] == nil and XPLMFindDataRef(name) ~= nil then
            refs[name] = dataref_table(name)
        end
        return refs[name]
    end

    -- n = 1 oder 2 (VHF 1 / COM 1, VHF 2 / COM 2), richtung = 1 lauter, -1 leiser
    function p_a350_vhf_drehen(n, richtung)
        local knopf = ref("1-sim/radio/1/" .. n .. "/rotary")
        local vol = ref("sim/cockpit2/radios/actuators/audio_volume_com" .. n)
        if knopf == nil or vol == nil then return end
        local neu = math.max(0, math.min(VOLL, knopf[0] + richtung * RASTE))
        knopf[0] = neu
        vol[0] = neu / VOLL
    end

    create_command("P_A350/vhf1_lauter", "FF A350: VHF 1 (COM 1) eine Raste lauter", "p_a350_vhf_drehen(1, 1)", "", "")
    create_command("P_A350/vhf1_leiser", "FF A350: VHF 1 (COM 1) eine Raste leiser", "p_a350_vhf_drehen(1, -1)", "", "")
    create_command("P_A350/vhf2_lauter", "FF A350: VHF 2 (COM 2) eine Raste lauter", "p_a350_vhf_drehen(2, 1)", "", "")
    create_command("P_A350/vhf2_leiser", "FF A350: VHF 2 (COM 2) eine Raste leiser", "p_a350_vhf_drehen(2, -1)", "", "")

    -- einmal nach dem Anlegen X-KeyPad nachladen
    local sekunden = 0
    function p_a350_nachladen()
        sekunden = sekunden + 1
        if sekunden == 3 then
            command_once("SRS/X-KeyPad/Reload_Configuration")
            logMsg("P_A350_Plus: Kommandos angelegt, X-KeyPad-Konfiguration nachgeladen")
        end
    end
    do_often("p_a350_nachladen()")
end
