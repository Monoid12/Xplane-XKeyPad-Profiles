-- P_B742F_SLM_Tueren.lua
-- Türsteuerung des Felis 747-200F für SimLoad Manager (Profil „B742F - Felis“).
--
-- Der Felis bietet für seine Türen keine X-Plane-Befehle an, nur Schalter-Datarefs.
-- Dieses Skript legt je Tür einen Befehl „auf“ und „zu“ an. SimLoad ruft sie auf und
-- liest die echte Türstellung (Animations-Dataref, 0 = zu … 1 = offen) als Status.
-- So warten Lader und Treppe, bis die Tür ganz offen ist.
--
-- Die Felis-Türen brauchen von sich aus über 30 s; SimLoad wartet höchstens 15 s.
-- Darum schiebt das Skript die Türstellung zusätzlich weiter (TEMPO), solange eine
-- per Befehl ausgelöste Bewegung läuft: Bug- und Seitentür brauchen so etwa 14 s
-- (knapp unter der 15-s-Grenze von SimLoad).
-- Von Hand (Cockpit, Stream Deck) bewegte Türen bleiben unverändert.
--
-- Befehle:  P_B742F/SLM/<Tür>_auf  und  P_B742F/SLM/<Tür>_zu
-- Türen:    Bug, Seite, Fracht_vorn, Fracht_hinten, Bulk, L1

if PLANE_ICAO ~= "B742" then return end
if XPLMFindDataRef("B742/anim/cargo_front_open") == nil then return end  -- nur der Frachter

local TEMPO = 0.072  -- zusätzlicher Türweg pro Sekunde (Anteil von 0 … 1), ≈ 14 s für den ganzen Weg

local schalter_fracht = dataref_table("B742/anim/commanded_cargo_doors")
local schalter_pax    = dataref_table("B742/anim/commanded_pax_doors")
local zeit            = dataref_table("sim/time/total_running_time_sec")

-- Je Tür: Schalter-Dataref mit Index, Schalterwerte für auf/zu, Animations-Dataref.
-- Bug und Seite haben einen Dreistufen-Schalter (-1 zu, 0 Halt, 1 auf),
-- die übrigen Türen einen Kippschalter (0 zu, 1 auf).
local TUEREN = {
    Bug           = { schalter = schalter_fracht, index = 3, auf = 1, zu = -1, anim = "B742/anim/cargo_front_open" },
    Seite         = { schalter = schalter_fracht, index = 4, auf = 1, zu = -1, anim = "B742/anim/cargo_side_open" },
    Fracht_vorn   = { schalter = schalter_fracht, index = 0, auf = 1, zu = 0,  anim = "B742/anim/cargo_1_door_open" },
    Fracht_hinten = { schalter = schalter_fracht, index = 1, auf = 1, zu = 0,  anim = "B742/anim/cargo_2_door_open" },
    Bulk          = { schalter = schalter_fracht, index = 2, auf = 1, zu = 0,  anim = "B742/anim/cargo_3_door_open" },
    L1            = { schalter = schalter_pax,    index = 0, auf = 1, zu = 0,  anim = "B742/anim/pax_door_1_left" },
}

for _, t in pairs(TUEREN) do
    t.stellung = dataref_table(t.anim)
    t.richtung = 0          -- +1 öffnet, -1 schließt, 0 ruht
end

-- Befehl ausführen: Felis-Schalter setzen und das Nachschieben starten.
function p_b742f_slm_tuer(name, richtung)
    local t = TUEREN[name]
    t.schalter[t.index] = (richtung > 0) and t.auf or t.zu
    t.richtung = richtung
end

-- Jedes Bild: laufende Türen um TEMPO × Bildzeit weiterschieben, am Ende anhalten.
local t_letzt = zeit[0]
function p_b742f_slm_tueren_bild()
    local jetzt = zeit[0]
    local dt = jetzt - t_letzt
    t_letzt = jetzt
    if dt <= 0 or dt > 1 then return end   -- Pause oder Sprung: nichts tun
    for _, t in pairs(TUEREN) do
        if t.richtung ~= 0 then
            local v = t.stellung[0] + t.richtung * TEMPO * dt
            if v >= 1 then v = 1; t.richtung = 0 elseif v <= 0 then v = 0; t.richtung = 0 end
            t.stellung[0] = v
        end
    end
end

for name, _ in pairs(TUEREN) do
    create_command("P_B742F/SLM/" .. name .. "_auf", "747-200F: " .. name .. " öffnen (SimLoad)",
                   "p_b742f_slm_tuer('" .. name .. "', 1)", "", "")
    create_command("P_B742F/SLM/" .. name .. "_zu", "747-200F: " .. name .. " schließen (SimLoad)",
                   "p_b742f_slm_tuer('" .. name .. "', -1)", "", "")
end

do_every_frame("p_b742f_slm_tueren_bild()")
