-- P_MD11_XPDR.lua
-- Squawk-Eingabe vom Stream Deck für die Rotate MD-11 (Passagier und Frachter).
--
-- Rotate führt den Transpondercode selbst (Rotate/aircraft/systems/atc_active_code) und
-- schreibt ihn laufend in den X-Plane-Transpondercode zurück. Ein direkt in
-- sim/cockpit/radios/transponder_code geschriebener Code wird deshalb sofort überschrieben.
-- Der Code muss wie im Cockpit über den Ziffernblock des ATC-Panels eingegeben werden.
--
-- Die X-KeyPad-Taste „MD XPDR XPDR“ schreibt den eingetippten Code in P_MD11/xpdr/eingabe.
-- Das Skript drückt daraufhin am Panel CLR und die vier Ziffern nacheinander: Taste je
-- 0,3 s gedrückt (Rotate/aircraft/controls/atc_pad_<n> = 1), danach 0,3 s losgelassen (0).
-- Gültig sind nur vierstellige Codes aus den Ziffern 0–7; alles andere wird verworfen.
-- Nach der Übernahme steht P_MD11/xpdr/eingabe wieder auf -1 (bereit für den nächsten Code).
--
-- In anderen Flugzeugen ist das Skript untätig.

if PLANE_ICAO ~= "MD11" then return end
if XPLMFindDataRef("Rotate/aircraft/controls/atc_pad_clr") == nil then return end

local GEDRUECKT = 0.3                                     -- s Taste gedrückt
local PAUSE     = 0.3                                     -- s Taste losgelassen

define_shared_DataRef("P_MD11/xpdr/eingabe", "Int")
local eingabe = dataref_table("P_MD11/xpdr/eingabe")
eingabe[0] = -1

local zeit = dataref_table("sim/time/total_running_time_sec")

local TASTEN = {}                                         -- Panel-Tasten clr, 0 … 7
for _, n in ipairs({ "clr", "0", "1", "2", "3", "4", "5", "6", "7" }) do
    TASTEN[n] = dataref_table("Rotate/aircraft/controls/atc_pad_" .. n)
end

local folge = {}                                          -- noch zu drückende Tasten
local schritt = 0                                         -- 0 = nichts zu tun
local gedrueckt = false
local ab = 0                                              -- Zeitpunkt des letzten Wechsels

-- Neuen Code annehmen: vier Ziffern 0–7, sonst verwerfen.
local function code_annehmen(wert)
    local text = string.format("%04d", wert)
    if wert < 0 or wert > 7777 or not string.match(text, "^[0-7][0-7][0-7][0-7]$") then
        logMsg("P_MD11_XPDR: Code " .. tostring(wert) .. " ungültig, verworfen")
        return
    end
    folge = { "clr" }
    for i = 1, 4 do folge[#folge + 1] = string.sub(text, i, i) end
    schritt = 1
    gedrueckt = false
    ab = zeit[0] - PAUSE
    logMsg("P_MD11_XPDR: gebe Code " .. text .. " am Panel ein")
end

function p_md11_xpdr()
    if eingabe[0] >= 0 then
        local wert = eingabe[0]
        eingabe[0] = -1
        code_annehmen(wert)
    end
    if schritt == 0 then return end
    local jetzt = zeit[0]
    local taste = TASTEN[folge[schritt]]
    if not gedrueckt and jetzt - ab >= PAUSE then
        taste[0] = 1
        gedrueckt = true
        ab = jetzt
    elseif gedrueckt and jetzt - ab >= GEDRUECKT then
        taste[0] = 0
        gedrueckt = false
        ab = jetzt
        schritt = schritt + 1
        if schritt > #folge then schritt = 0 end
    end
end

do_every_frame("p_md11_xpdr()")

-- X-KeyPad kann die Konfiguration vor diesem Skript geladen haben; ohne P_MD11/xpdr/eingabe
-- lädt sie nicht. Deshalb einmal nach dem Anlegen X-KeyPad nachladen.
local sekunden = 0
function p_md11_xpdr_nachladen()
    sekunden = sekunden + 1
    if sekunden == 3 then
        command_once("SRS/X-KeyPad/Reload_Configuration")
        logMsg("P_MD11_XPDR: Dataref angelegt, X-KeyPad-Konfiguration nachgeladen")
    end
end
do_often("p_md11_xpdr_nachladen()")
