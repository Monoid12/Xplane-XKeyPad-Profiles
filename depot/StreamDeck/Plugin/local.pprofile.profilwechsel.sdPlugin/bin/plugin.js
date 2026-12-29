/**
 * P_Profile Profilwechsel – Stream-Deck-Plugin (SDK 3, Node 24, ohne Fremdbibliothek).
 *
 * Liest alle 2 s über die X-Plane-Web-API (http://localhost:8086) den Text-Dataref P_Steuerung/profil, den das
 * XPPython3-Plugin P_Steuerung beim Laden eines Flugzeugs setzt (Profilkürzel, z. B. „B738“; leer = nicht wechseln).
 * Ändert sich der Wert, wechselt jedes angeschlossene Stream Deck XL auf „profiles/P_<Kürzel>_XL“ und jedes
 * Stream Deck + auf „profiles/P_<Kürzel>_Plus“, jedes Stream Deck + XL auf „profiles/P_<Kürzel>_PlusXL“. Gewechselt wird nur auf Profile, die dieses Plugin mitbringt
 * (Liste PROFILE in profile.json, Vorgabe der Stream-Deck-Software). Protokoll: logs/profilwechsel.log.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ORDNER = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const API = "http://localhost:8086/api/v3";
const DATAREF = "P_Steuerung/profil";
const TAKT_MS = 2000;
const GERAET = { 2: "XL", 7: "Plus", 13: "PlusXL" };                 // Stream-Deck-Gerätetyp → Endung des Profilnamens
// Unbekannter Gerätetyp: nach Tastenfeld, das die Stream-Deck-Software meldet
const nachFeld = (f) => !f ? "" : f.columns >= 9 && f.rows >= 4 ? "PlusXL" : f.columns === 8 && f.rows >= 4 ? "XL" : f.columns === 4 && f.rows === 2 ? "Plus" : "";
const PROFILE = new Set(JSON.parse(fs.readFileSync(path.join(ORDNER, "profile.json"), "utf8")));

fs.mkdirSync(path.join(ORDNER, "logs"), { recursive: true });
const LOG = path.join(ORDNER, "logs", "profilwechsel.log");
function log(text) {
  fs.appendFileSync(LOG, `${new Date().toISOString()} ${text}\n`);
}

// Startparameter der Stream-Deck-Software: -port, -pluginUUID, -registerEvent, -info
const arg = {};
for (let i = 2; i < process.argv.length - 1; i += 2) arg[process.argv[i]] = process.argv[i + 1];
const info = JSON.parse(arg["-info"] || "{}");
const geraete = new Map();                             // Geräte-ID → Typ
const felder = new Map();                              // Geräte-ID → Tastenfeld
for (const g of info.devices || []) { geraete.set(g.id, g.type); felder.set(g.id, g.size); }

const ws = new WebSocket(`ws://127.0.0.1:${arg["-port"]}`);
ws.onopen = () => {
  ws.send(JSON.stringify({ event: arg["-registerEvent"], uuid: arg["-pluginUUID"] }));
  log(`gestartet, Geräte: ${[...geraete.values()].join(", ") || "keine"}`);
};
ws.onmessage = (ev) => {
  const m = JSON.parse(ev.data);
  if (m.event === "deviceDidConnect") {
    geraete.set(m.device, m.deviceInfo?.type);
    felder.set(m.device, m.deviceInfo?.size);
    zuletzt = "";                                      // neu angestecktes Gerät bekommt das Profil beim nächsten Takt
  } else if (m.event === "deviceDidDisconnect") {
    geraete.delete(m.device);
  }
};
ws.onclose = () => process.exit(0);

function wechseln(kuerzel) {
  for (const [id, typ] of geraete) {
    const endung = GERAET[typ] || nachFeld(felder.get(id));
    if (!endung) continue;
    const profil = `profiles/P_${kuerzel}_${endung}`;
    if (!PROFILE.has(profil)) {
      log(`P_${kuerzel}_${endung}: nicht mitgeliefert, kein Wechsel`);
      continue;
    }
    ws.send(JSON.stringify({ event: "switchToProfile", context: arg["-pluginUUID"], device: id, payload: { profile: profil } }));
    log(`Wechsel auf ${profil} (${endung})`);
  }
}

let refId = null;                                      // Kennung des Datarefs (gilt eine X-Plane-Sitzung lang)
let zuletzt = "";
let fehler = 0;                                        // Fehlschläge in Folge
const FEHLER_AUS = 15;                                 // 15 × 2 s = 30 s ohne Antwort: X-Plane gilt als beendet
async function holen(url) {
  const r = await fetch(url, { signal: AbortSignal.timeout(1500) });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}
async function takt() {
  let zuletzt_neu;
  try {
    if (refId === null) {
      const j = await holen(`${API}/datarefs?filter%5Bname%5D=${encodeURIComponent(DATAREF)}`);
      if (!j.data?.length) return;                     // P_Steuerung nicht geladen
      refId = j.data[0].id;
    }
    const j = await holen(`${API}/datarefs/${refId}/value`);
    const kuerzel = Buffer.from(j.data || "", "base64").toString("utf8").replace(/\0/g, "").trim();
    zuletzt_neu = kuerzel;
  } catch (e) {
    // Beim Laden eines Flugzeugs antwortet X-Plane oft verspätet (Zeitüberschreitung): dann nur diesen Takt
    // auslassen. Erst nach FEHLER_AUS Fehlschlägen in Folge (X-Plane beendet) wird alles vergessen, damit der
    // nächste Start wieder wechselt.
    fehler += 1;
    if (fehler === FEHLER_AUS) {
      log(`X-Plane nicht erreichbar (${e.message}), Wechsel beim nächsten Start neu`);
      refId = null;
      zuletzt = "";
    }
    return;
  }
  fehler = 0;
  if (zuletzt_neu && zuletzt_neu !== zuletzt) wechseln(zuletzt_neu);
  zuletzt = zuletzt_neu;
}
setInterval(takt, TAKT_MS);
