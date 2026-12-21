-- P_XPilot.lua
-- Kommandos der Stream-Deck-Seite XPILOT, die xPilot nicht selbst als X-Plane-Kommando anbietet. Sie gehen als Text an das
-- xPilot-Plugin P_XPilot.dll (127.0.0.1:49771, UDP), das sie über die offizielle Schnittstelle von xPilot ausführt:
--   P_XPilot/verbinden, trennen, fenster, modec, com1_info, com2_info
-- X-KeyPad verwirft die ganze Konfiguration, wenn ein Kommando fehlt. Dieses Skript legt sie deshalb in jedem Flugzeug an und
-- lädt die Konfiguration nach dem ersten Anlegen einmal neu. Ohne xPilot oder ohne das Plugin bleiben sie wirkungslos.

local PORT = 49771
local ok, socket = pcall(require, "socket")
local udp = nil
if ok and socket then
    udp = socket.udp()
    if udp then udp:settimeout(0) end
else
    logMsg("P_XPilot: LuaSocket fehlt, Verbinden/Trennen/Fenster/Mode C/Info ohne Wirkung")
end

local function senden(text)
    if udp then udp:sendto(text, "127.0.0.1", PORT) end
end

-- Zahl eines Datarefs lesen; nil, solange es fehlt (xPilot nicht installiert)
local function zahl(name)
    local r = XPLMFindDataRef(name)
    if r == nil then return nil end
    return XPLMGetDatai(r)
end

-- Rufzeichen des Lotsen auf COM 1/2 (Text-Dataref, nur beim Tastendruck gelesen)
local function rufzeichen(com)
    local name = "xpilot/com" .. com .. "_station_callsign"
    if XPLMFindDataRef(name) == nil then return "" end
    local t = get(name)
    return string.match(type(t) == "string" and t or "", "^[%w_%-]+") or ""
end

function p_xpilot_verbinden()
    if zahl("xpilot/login/status") == 1 then return end
    senden("connect")
end

function p_xpilot_trennen() senden("disconnect") end

function p_xpilot_fenster() senden("window") end

-- Transpondermodus: 0 aus, 1 Standby, ab 2 sendet er
function p_xpilot_modec()
    local m = zahl("sim/cockpit/radios/transponder_mode") or 0
    senden("modec|" .. (m >= 2 and "0" or "1"))
end

function p_xpilot_info(com)
    senden("info|" .. rufzeichen(com))
end

local neu = XPLMFindCommand("P_XPilot/com2_info") == nil
create_command("P_XPilot/verbinden", "xPilot: open the connect dialog", "p_xpilot_verbinden()", "", "")
create_command("P_XPilot/trennen", "xPilot: disconnect", "p_xpilot_trennen()", "", "")
create_command("P_XPilot/fenster", "xPilot: bring the client window to the current desktop / send it back", "p_xpilot_fenster()", "", "")
create_command("P_XPilot/modec", "xPilot: Mode C on/off", "p_xpilot_modec()", "", "")
create_command("P_XPilot/com1_info", "xPilot: controller information of the COM 1 station", "p_xpilot_info(1)", "", "")
create_command("P_XPilot/com2_info", "xPilot: controller information of the COM 2 station", "p_xpilot_info(2)", "", "")

local sekunden = 0
function p_xpilot_nachladen()
    if not neu then return end
    -- In FF 777/767/757 lädt P_B777_XKeyPad.lua nach, sobald das Flugzeug seine Kommandos angelegt hat; früher gäbe es Ladefehler
    if P_XKEYPAD_LAEDT_NACH then neu = false return end
    sekunden = sekunden + 1
    if sekunden >= 3 then
        neu = false
        command_once("SRS/X-KeyPad/Reload_Configuration")
        logMsg("P_XPilot: Kommandos angelegt, X-KeyPad-Konfiguration nachgeladen")
    end
end
do_often("p_xpilot_nachladen()")
