-- P_CL650_Werte.lua
-- Stellt in der Hot Start Challenger 650 die Livewerte für die Stream-Deck-Profile (P_CL650) als eigene Datarefs bereit.
--
-- Hintergrund: Die CL650 führt die am FCP/DCP gewählten Werte nur auf ihren ARINC-429-Bussen (abus/CL650/ARINC429/…,
-- SI-Einheiten). Diese Datarefs entstehen erst, wenn die Avionik Strom hat. X-KeyPad bricht das Laden der ganzen
-- Konfiguration ab, sobald ein Dataref fehlt – mit den abus-Datarefs direkt in der Konfiguration ginge cold & dark
-- keine einzige Taste. Dieses Skript legt deshalb beim Laden eigene Datarefs P_CL650/… an (immer vorhanden), füllt
-- sie in jedem Frame aus den abus-Datarefs, sobald es diese gibt (Suche jede Sekunde), rechnet in Cockpit-Einheiten um und lädt die
-- X-KeyPad-Konfiguration einmal neu, damit sie die eigenen Datarefs sicher findet.
--
-- Eigene Datarefs (Float; 0, solange die Quelle fehlt bzw. kein Wert gewählt ist):
--   P_CL650/fcp/spd   gewählte Geschwindigkeit kt   (FDCU-1 FCC IAS_SEL, m/s × 1,943844)
--   P_CL650/fcp/hdg   gewählter Steuerkurs °        (FDCU-1 FCC HDG_SEL)
--   P_CL650/fcp/alt   gewählte Höhe ft              (FDCU-1 FCC ALT_SEL, m ÷ 0,3048)
--   P_CL650/fcp/vs    gewählte Steigrate ft/min     (FDCU-1 FCC VS_TGT, m/s × 196,85; im Pitch-Modus 0)
--   P_CL650/dcp1/baro, P_CL650/dcp2/baro   eingestellter Luftdruck hPa (L-PFD-1 EFIS 0 / R-PFD-1 EFIS 1 QNH, Pa ÷ 100)
--   P_CL650/dcp1/range, P_CL650/dcp2/range Kartenbereich NM            (L-PFD-1 EFIS 0 / R-PFD-1 EFIS 1 MAP_RANGE, m ÷ 1852)
-- Einheiten live bestimmt am 2026-11-09 (IAS 119,6 m/s bei Mach 0,585 ↔ TAS 183,6 m/s, ALT_SEL 11887,2 m = 39000 ft,
-- QNH 101325 Pa, MAP_RANGE 370400 m = 200 NM).

-- Kommandos für die CDU-Helligkeit (Plus-Regler CL CDU1–3 BRT):
--   P_CL650/cdu1|cdu2|cdu3/brt_hoch, …/brt_runter   je Raste 5 %
-- Die BRT-Wippen der CDUs wirken nur, solange sie gehalten werden (rund 40 % je Sekunde); ein Befehl, der im selben
-- Frame beginnt und endet, ändert nichts, und der Helligkeitswert selbst ist schreibgeschützt. Das Skript hält die
-- Wippe deshalb, bis der Zielwert erreicht ist, und lässt los, wenn sich 0,5 s nichts ändert (Anschlag, kein Strom).

-- Erkannt wird das Flugzeug am .acf-Namen (wie im Installer), unabhängig vom Ordnernamen.
if string.lower(AIRCRAFT_FILENAME) == "cl650.acf" then
    local A = "abus/CL650/ARINC429/"
    -- eigener Dataref → (Quelle, Umrechnungsfaktor)
    local WERTE = {
        {"P_CL650/fcp/spd", A .. "FDCU-1/words/FCC/0/IAS_SEL", 1.943844},
        {"P_CL650/fcp/hdg", A .. "FDCU-1/words/FCC/0/HDG_SEL", 1},
        {"P_CL650/fcp/alt", A .. "FDCU-1/words/FCC/0/ALT_SEL", 1 / 0.3048},
        {"P_CL650/fcp/vs", A .. "FDCU-1/words/FCC/0/VS_TGT", 196.8504},
        {"P_CL650/dcp1/baro", A .. "L-PFD-1/words/EFIS/0/QNH", 0.01},
        {"P_CL650/dcp2/baro", A .. "R-PFD-1/words/EFIS/1/QNH", 0.01},
        {"P_CL650/dcp1/range", A .. "L-PFD-1/words/EFIS/0/MAP_RANGE", 1 / 1852},
        {"P_CL650/dcp2/range", A .. "R-PFD-1/words/EFIS/1/MAP_RANGE", 1 / 1852},
    }
    for _, w in ipairs(WERTE) do
        define_shared_DataRef(w[1], "Float")
        w.ziel = dataref_table(w[1])
    end

    local nachgeladen = false
    local sekunden = 0

    -- jede Sekunde: fehlende Quellen suchen, einmal nachladen
    function p_cl650_suchen()
        for _, w in ipairs(WERTE) do
            if w.quelle == nil and XPLMFindDataRef(w[2]) ~= nil then
                w.quelle = dataref_table(w[2])          -- Bus-Wort ist da (Avionik hat Strom)
            end
        end
        -- einmal nach dem Anlegen nachladen, damit X-KeyPad die eigenen Datarefs findet
        sekunden = sekunden + 1
        if not nachgeladen and sekunden >= 3 then
            nachgeladen = true
            command_once("SRS/X-KeyPad/Reload_Configuration")
            logMsg("P_CL650_Werte: Datarefs angelegt, X-KeyPad-Konfiguration nachgeladen")
        end
    end

    -- jeder Frame: Werte umrechnen und kopieren (Anzeige folgt dem Drehen sofort)
    function p_cl650_werte()
        for _, w in ipairs(WERTE) do
            local v = 0
            if w.quelle ~= nil then
                v = w.quelle[0]
                if v ~= v then v = 0 end                -- NaN: kein Wert gewählt (z. B. VS im Pitch-Modus)
            end
            w.ziel[0] = v * w[3]
        end
    end

    -- ---------- CDU-Helligkeit ----------
    local CDU_SCHRITT = 0.05                            -- Helligkeit je Raste (0–1)
    local CDU_STILL   = 0.5                             -- s ohne Änderung, dann Wippe loslassen
    local zeit = dataref_table("sim/network/misc/network_time_sec")
    local CDU = {}
    for n = 1, 3 do
        CDU[n] = {pfad = "CL650/CDU/" .. n .. "/"}
    end

    local function cdu_loslassen(c)
        if c.gehalten ~= nil then command_end(c.gehalten) end
        c.gehalten = nil
        c.ziel = nil
    end

    -- eine Raste am Stream Deck: r = +1 heller, -1 dunkler
    function p_cl650_cdu_drehen(n, r)
        local c = CDU[n]
        if c.wert == nil then
            if XPLMFindDataRef(c.pfad .. "screen/brt") == nil then return end
            c.wert = dataref_table(c.pfad .. "screen/brt")
        end
        local basis = c.wert[0]
        if c.ziel ~= nil and r == c.richtung then
            basis = c.ziel                              -- weitere Raste gleicher Richtung: ab dem Zielwert
        elseif c.ziel ~= nil then
            cdu_loslassen(c)                            -- Richtungswechsel: ab dem aktuellen Wert
        end
        local ziel = math.max(0, math.min(1, basis + r * CDU_SCHRITT))
        if c.gehalten == nil then
            if math.abs(ziel - c.wert[0]) < 0.005 then return end      -- schon am Anschlag
            c.gehalten = c.pfad .. ((r > 0) and "brt_up" or "brt_down")
            command_begin(c.gehalten)
            c.zuletzt = c.wert[0]
            c.ab = zeit[0]
        end
        c.ziel = ziel
        c.richtung = r
    end

    -- jeder Frame: Wippe loslassen, sobald das Ziel erreicht ist oder sich nichts mehr ändert
    function p_cl650_cdu()
        for _, c in ipairs(CDU) do
            if c.gehalten ~= nil then
                local w = c.wert[0]
                if w ~= c.zuletzt then
                    c.zuletzt = w
                    c.ab = zeit[0]
                end
                if (c.ziel - w) * c.richtung < 0.005 or zeit[0] - c.ab > CDU_STILL then cdu_loslassen(c) end
            end
        end
    end

    for n = 1, 3 do
        create_command("P_CL650/cdu" .. n .. "/brt_hoch", "CL650: CDU " .. n .. " heller (5 %)",
                       "p_cl650_cdu_drehen(" .. n .. ", 1)", "", "")
        create_command("P_CL650/cdu" .. n .. "/brt_runter", "CL650: CDU " .. n .. " dunkler (5 %)",
                       "p_cl650_cdu_drehen(" .. n .. ", -1)", "", "")
    end

    do_often("p_cl650_suchen()")
    do_every_frame("p_cl650_werte()")
    do_every_frame("p_cl650_cdu()")
end
