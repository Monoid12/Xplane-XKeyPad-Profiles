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
-- Zweite Aufgabe: ALT-Regler am Stream Deck Plus mit 100- oder 1000-ft-Schritten.
-- Das FCP kennt nur Rotate/aircraft/controls_c/fgs_alt_sel_up und _dn (eine Raste des Knopfs).
-- Eigene Kommandos:
--   P_MD11/alt_hoch, P_MD11/alt_runter   eine Raste: im 100er-Modus eine FCP-Raste, im 1000er-Modus
--                                        so viele FCP-Rasten, bis das Fenster den nächsten vollen Tausender zeigt
--   P_MD11/alt_schritt                   schaltet zwischen 100 und 1000 ft um (Tippen aufs Regler-Display)
-- Eigener Dataref (Float): P_MD11/alt/schritt   0 = 100 ft, 1 = 1000 ft
-- Fensterwert wie in der Konfiguration: gcp_alt_presel_ft, wenn gcp_alt_presel_set steht, sonst gcp_alt_sel_ft.
-- Jede FCP-Raste wird ALT_HALTEN s gehalten (Rotate wertet ein im selben Frame beendetes Kommando nicht aus).
-- Im 1000er-Modus wartet das Skript nach jeder Raste, bis sich das Fenster ändert (höchstens ALT_WARTEN s);
-- ändert es sich nicht (Anschlag), bricht es ab.
--
-- Beide Teile laden nur in der Rotate MD-11 (ICAO MD11); in anderen Flugzeugen ist das Skript untätig.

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

-- ---------- ALT-Regler: 100- oder 1000-ft-Schritte ----------
local ALT_HALTEN = 0.05                                   -- s eine FCP-Raste gehalten
local ALT_WARTEN = 0.3                                    -- s höchstens auf den neuen Fensterwert warten
local ALT_HOCH   = "Rotate/aircraft/controls_c/fgs_alt_sel_up"
local ALT_RUNTER = "Rotate/aircraft/controls_c/fgs_alt_sel_dn"

define_shared_DataRef("P_MD11/alt/schritt", "Float")
local alt_schritt = dataref_table("P_MD11/alt/schritt")
local alt_vor     = dataref_table("Rotate/aircraft/systems/gcp_alt_presel_ft")
local alt_vor_set = dataref_table("Rotate/aircraft/systems/gcp_alt_presel_set")
local alt_aktiv   = dataref_table("Rotate/aircraft/systems/gcp_alt_sel_ft")

local alt_offen    = 0                                    -- 100er-Modus: noch zu gebende Rasten (+ hoch, − runter)
local alt_ziel     = nil                                  -- 1000er-Modus: angepeilter Tausender
local alt_richtung = 0                                    -- 1000er-Modus: +1 hoch, −1 runter
local alt_gehalten = nil                                  -- gerade gehaltenes FCP-Kommando
local alt_warten   = false                                -- 1000er-Modus: auf neuen Fensterwert warten
local alt_vorher   = 0                                    -- Fensterwert vor der letzten Raste
local alt_ab       = 0                                    -- Zeitpunkt des letzten Wechsels

-- Wert im FCP-Fenster: vorgewählt, wenn der Merker steht, sonst aktiv
local function alt_fenster()
    if alt_vor_set[0] > 0.5 then return alt_vor[0] end
    return alt_aktiv[0]
end

local function alt_druecken(r)
    alt_gehalten = (r > 0) and ALT_HOCH or ALT_RUNTER
    command_begin(alt_gehalten)
    alt_ab = zeit[0]
end

-- eine Raste am Stream Deck: r = +1 hoch, −1 runter
function p_md11_alt_drehen(r)
    if alt_schritt[0] < 0.5 then
        alt_ziel = nil
        alt_offen = alt_offen + r
        return
    end
    alt_offen = 0
    local basis = alt_fenster()
    if alt_ziel ~= nil and r == alt_richtung then
        basis = alt_ziel                                  -- weitere Raste gleicher Richtung: ab dem angepeilten Tausender
    end
    if r > 0 then
        alt_ziel = (math.floor(basis / 1000 + 0.001) + 1) * 1000
    else
        alt_ziel = (math.ceil(basis / 1000 - 0.001) - 1) * 1000
    end
    alt_richtung = r
end

function p_md11_alt_schritt()
    if alt_schritt[0] < 0.5 then alt_schritt[0] = 1 else alt_schritt[0] = 0 end
end

function p_md11_alt()
    local jetzt = zeit[0]
    if alt_gehalten ~= nil then                           -- Raste loslassen nach ALT_HALTEN
        if jetzt - alt_ab >= ALT_HALTEN then
            command_end(alt_gehalten)
            alt_gehalten = nil
            alt_ab = jetzt
        end
        return
    end
    if alt_warten then                                    -- 1000er-Modus: hat das Fenster die Raste übernommen?
        if alt_fenster() ~= alt_vorher then
            alt_warten = false
        elseif jetzt - alt_ab >= ALT_WARTEN then
            alt_warten = false
            alt_ziel = nil
            logMsg("P_MD11_XPDR: ALT-Fenster ändert sich nicht (Anschlag?), 1000-ft-Schritt abgebrochen")
            return
        else
            return
        end
    end
    if alt_ziel ~= nil then
        local w = alt_fenster()
        local r = 0
        if w < alt_ziel - 0.5 then r = 1 elseif w > alt_ziel + 0.5 then r = -1 end
        if r ~= alt_richtung then                         -- erreicht (oder überschritten): fertig
            alt_ziel = nil
            return
        end
        alt_vorher = w
        alt_warten = true
        alt_druecken(r)
        return
    end
    if alt_offen ~= 0 then
        local r = (alt_offen > 0) and 1 or -1
        alt_offen = alt_offen - r
        alt_druecken(r)
    end
end

create_command("P_MD11/alt_hoch", "MD-11: FCP ALT eine Raste hoch (100/1000 ft)", "p_md11_alt_drehen(1)", "", "")
create_command("P_MD11/alt_runter", "MD-11: FCP ALT eine Raste runter (100/1000 ft)", "p_md11_alt_drehen(-1)", "", "")
create_command("P_MD11/alt_schritt", "MD-11: ALT-Schritt 100/1000 ft umschalten", "p_md11_alt_schritt()", "", "")
do_every_frame("p_md11_alt()")

-- X-KeyPad kann die Konfiguration vor diesem Skript geladen haben; ohne P_MD11/xpdr/eingabe und
-- P_MD11/alt/schritt lädt sie nicht. Deshalb einmal nach dem Anlegen X-KeyPad nachladen.
local sekunden = 0
function p_md11_xpdr_nachladen()
    sekunden = sekunden + 1
    if sekunden == 3 then
        command_once("SRS/X-KeyPad/Reload_Configuration")
        logMsg("P_MD11_XPDR: Dataref angelegt, X-KeyPad-Konfiguration nachgeladen")
    end
end
do_often("p_md11_xpdr_nachladen()")
