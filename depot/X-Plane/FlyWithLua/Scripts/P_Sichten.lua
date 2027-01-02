-- P_Sichten.lua
-- Namen der eigenen X-Camera-Sichten auf den acht freien Tasten der Seite CAMERA (STD CAM Eigen 1–8).
--
-- Die Tasten rufen die Sichten mit den Nummern (View ID) 41–48 auf. Der Nutzer legt sie in X-Camera an, gibt ihnen dort
-- einen beliebigen Namen und speichert. Dieses Skript liest die Kameradatei des geladenen Flugzeugs
-- (X-Camera_<acf>.csv: Kategorie, Name, View ID, …) und schreibt jeden Namen in ein Textfeld von X-KeyPad
-- (SRS/X-KeyPad/custom_string_42 … 49), das die Taste zeigt. Eine freie Taste zeigt „MY VIEW n“.
-- Aufbau eines Textfelds: zwei Zeilen zu je BREITE Bytes, mit Leerzeichen mittig gesetzt.
-- Die Textfelder gehören X-KeyPad: Fehlt dieses Skript, bleibt nur die Beschriftung leer, die Tasten schalten trotzdem.

local ERSTE_SICHT, ERSTES_FELD, ANZAHL, BREITE, TAKT = 41, 42, 8, 11, 5
local ffi = require("ffi")
ffi.cdef("void *XPLMFindDataRef(const char *inDataRefName);")
ffi.cdef("void XPLMSetDatab(void *inDataRef, void *inValue, int inOffset, int inLength);")
local xplm = ffi.load(SYSTEM_DIRECTORY .. "Resources/plugins/" ..
    ((SYSTEM == "IBM" and "XPLM_64.dll") or (SYSTEM == "LIN" and "XPLM_64.so") or "XPLM.framework/XPLM"))
local DATEI = AIRCRAFT_PATH .. "X-Camera_" .. string.gsub(AIRCRAFT_FILENAME, "%.acf$", "") .. ".csv"

-- Text in ganze UTF-8-Zeichen zerlegen, damit Umlaute nie zerschnitten werden
local function kuerzen(t, n)
    local r = ""
    for z in string.gmatch(t, "[%z\1-\127\194-\244][\128-\191]*") do
        if #r + #z > n then break end
        r = r .. z
    end
    return r
end

local function mittig(t)
    local frei = BREITE - #t
    local links = math.floor(frei / 2)
    return string.rep(" ", links) .. t .. string.rep(" ", frei - links)
end

-- Name auf zwei Zeilen: möglichst am Wortende umbrechen
local function zweizeilig(name)
    local eins, zwei = "", ""
    for wort in string.gmatch(name, "%S+") do
        local mit = (eins == "" and wort) or (eins .. " " .. wort)
        if zwei == "" and #mit <= BREITE then
            eins = mit
        elseif eins == "" then                              -- erstes Wort länger als eine Zeile
            eins = kuerzen(wort, BREITE)
            zwei = string.sub(wort, #eins + 1)
        else
            zwei = (zwei == "" and wort) or (zwei .. " " .. wort)
        end
    end
    return mittig(eins) .. mittig((string.gsub(kuerzen(zwei, BREITE), "%s+$", "")))
end

local function namen_lesen()
    local namen = {}
    local f = io.open(DATEI, "r")
    if f == nil then return namen end
    for zeile in f:lines() do
        local name, nr = string.match(zeile, '^[^,]*,"([^"]*)",%s*(%d+)%s*,')
        if name == nil then name, nr = string.match(zeile, "^[^,]*,([^,]*),%s*(%d+)%s*,") end
        nr = tonumber(nr)
        if nr and namen[nr] == nil and string.find(name, "%S") then namen[nr] = name end
    end
    f:close()
    return namen
end

local naechste = 0
function p_sichten_namen()
    if os.clock() < naechste then return end
    naechste = os.clock() + TAKT
    local namen = namen_lesen()
    for i = 0, ANZAHL - 1 do
        local ref = xplm.XPLMFindDataRef("SRS/X-KeyPad/custom_string_" .. (ERSTES_FELD + i))
        if ref ~= nil then
            local text = zweizeilig(namen[ERSTE_SICHT + i] or ("MY VIEW " .. (i + 1)))
            local puffer = ffi.new("char[?]", 2 * BREITE + 1, text)
            xplm.XPLMSetDatab(ref, puffer, 0, 2 * BREITE + 1)
        end
    end
end

do_often("p_sichten_namen()")
