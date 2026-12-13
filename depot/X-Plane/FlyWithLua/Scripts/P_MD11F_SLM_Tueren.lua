-- P_MD11F_SLM_Tueren.lua
-- Türsteuerung der Rotate MD-11F für SimLoad Manager (Profil „MD11-Frachter“).
--
-- Die Rotate-Türschalter haben drei Stellungen (-1 zu, 0 Halt, 1 auf). Die Rotate-Befehle
-- controls_c/*_door_dn und *_door_up schieben den Schalter nur um eine Stufe weiter
-- (dn = Richtung auf, up = Richtung zu). Ein einzelner Befehl öffnet oder schließt
-- also nicht sicher: Steht der Schalter auf „zu“, kommt er mit einem Befehl nur auf „Halt“.
-- Dieses Skript legt je Tür einen Befehl „auf“ und „zu“ an, der den Schalter direkt auf
-- 1 bzw. -1 setzt. SimLoad ruft sie auf und liest die echte Türstellung
-- (systems/*_door_ratio, 0 = zu … 1 = offen) als Status.
-- Die Türen brauchen etwa 8–10 s und liegen damit unter der 15-s-Grenze von SimLoad.
--
-- Befehle:  P_MD11F/SLM/<Tür>_auf  und  P_MD11F/SLM/<Tür>_zu
-- Türen:    L1 (Crew-Tür links vorn), Hauptdeck (Hauptfrachttor links),
--           Fracht_vorn (Unterdeck vorn rechts), Fracht_mitte (Unterdeck Mitte rechts),
--           Bulk (links hinten)

if PLANE_ICAO ~= "MD11" then return end
if not string.find(AIRCRAFT_PATH or "", "MD%-11F") then return end  -- nur der Frachter

local R = "Rotate/aircraft/controls/"

-- Je Tür: Rotate-Schalter-Dataref (-1 zu, 0 Halt, 1 auf)
local TUEREN = {
    L1           = R .. "fwd_l_ckt_door_ctrl",
    Hauptdeck    = R .. "main_cargo_door_ctrl",
    Fracht_vorn  = R .. "fwd_r_cargo_door_ctrl",
    Fracht_mitte = R .. "ctr_r_cargo_door_ctrl",
    Bulk         = R .. "aft_l_cargo_door_ctrl",
}

local SCHALTER = {}
for name, dref in pairs(TUEREN) do
    SCHALTER[name] = dataref_table(dref)
end

-- Befehl ausführen: Rotate-Schalter auf „auf“ (1) oder „zu“ (-1) setzen.
function p_md11f_slm_tuer(name, richtung)
    SCHALTER[name][0] = (richtung > 0) and 1 or -1
end

for name, _ in pairs(TUEREN) do
    create_command("P_MD11F/SLM/" .. name .. "_auf", "MD-11F: " .. name .. " öffnen (SimLoad)",
                   "p_md11f_slm_tuer('" .. name .. "', 1)", "", "")
    create_command("P_MD11F/SLM/" .. name .. "_zu", "MD-11F: " .. name .. " schließen (SimLoad)",
                   "p_md11f_slm_tuer('" .. name .. "', -1)", "", "")
end
