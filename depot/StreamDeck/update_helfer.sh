#!/bin/zsh
# P_-Profile für X-Plane 12 – Update-Helfer (macOS)
#
# Vom Installer als LaunchAgent com.p-profile.update eingerichtet (~/Library/LaunchAgents/com.p-profile.update.plist)
# und nach ~/Library/Application Support/P_Profile/update_helfer.sh kopiert. launchd startet ihn nur, wenn sich der Ordner
# P_Profile ändert (SkunkCrafts Updater). Der Ordner liegt in
# <X-Plane>/Resources/plugins/P_Profile, bei älteren Installationen noch direkt in <X-Plane>/P_Profile.
#
# Er startet den Installer (Programm aus Installer/P_Profile_Installer_macOS.zip, über installer_starten.sh) im
# Update-Modus, wenn
#   - im Ordner P_Profile eine NEUERE Version liegt als die zuletzt installierte (installiert.txt),
#   - der Updater fertig ist (Version in skunkcrafts_updater.cfg = VERSION, seit einer Minute keine Änderung),
#   - sie gerade eben geladen wurde (VERSION höchstens FRISCH_MIN Minuten alt): Das Fenster geht nur im Anschluss an
#     ein Update im SkunkCrafts Updater auf, nie bei der Anmeldung oder später von selbst,
#   - „Später“ für diese Version nicht gewählt wurde (abgelehnt.txt),
#   - nicht schon ein Lauf aktiv ist (Sperre lauf.lock mit Prozessnummer).
# Wartet X-Plane noch, übernimmt das der Installer. Protokoll: helfer.log im selben Ordner.
#
# Aufruf: update_helfer.sh <X-Plane-Ordner>
# Abschalten: Installer erneut starten und „Automatische Updates“ mit Nein beantworten.
# Testmodus (nur Entwicklung): P_TEST_ZUSTAND (Zustandsordner), P_TEST_WARTEN (Sekunden zwischen den Prüfungen).

emulate -L zsh
autoload -Uz is-at-least

XP="$1"
PP="$XP/Resources/plugins/P_Profile"
[[ -d "$PP" ]] || PP="$XP/P_Profile"
ZUSTAND="${P_TEST_ZUSTAND:-$HOME/Library/Application Support/P_Profile}"   # P_TEST_*: nur Entwicklung
WARTEN=${P_TEST_WARTEN:-30}
FRISCH_MIN=20
zeit() { date '+%Y-%m-%d %H:%M:%S' }

[[ -n "$XP" && -f "$PP/VERSION" && -f "$PP/StreamDeck/installer_starten.sh" ]] || exit 0

neu=$(<"$PP/VERSION"); neu=${neu//[$'\r\n\t ']/}
alt=$(cat "$ZUSTAND/installiert.txt" 2>/dev/null); alt=${alt//[$'\r\n\t ']/}
[[ -n "$neu" && "$neu" != "$alt" ]] || exit 0
# nur aufwärts: liegt die installierte Version gleich hoch oder höher (z. B. per ZIP neuer installiert), nichts tun
if [[ -n "$alt" ]] && is-at-least "$neu" "$alt"; then exit 0; fi

# nur direkt nach dem Laden durch den Updater
[[ -n $(find "$PP/VERSION" -mmin -$FRISCH_MIN 2>/dev/null) ]] || exit 0

# „Später“ für diese Version: nicht erneut fragen (der Installer lässt sich jederzeit von Hand starten)
if [[ -f "$ZUSTAND/abgelehnt.txt" ]]; then
  read -r av at < "$ZUSTAND/abgelehnt.txt"
  if [[ "$av" == "$neu" ]]; then exit 0; fi
fi

# Updater fertig? Version in der cfg = VERSION und seit einer Minute keine Datei im Ordner geändert (max. 10 Minuten warten)
for i in {1..20}; do
  cfg=$(grep '^version|' "$PP/skunkcrafts_updater.cfg" 2>/dev/null | cut -d'|' -f2 | tr -d '\r ')
  if [[ "$cfg" == "$neu" && -z $(find "$PP" -mmin -1 -print -quit 2>/dev/null) ]]; then break; fi
  if (( i == 20 )); then echo "$(zeit) Update $alt → $neu: Updater nicht fertig geworden – kein Fenster"; exit 0; fi
  sleep $WARTEN
done

# Sperre: nur ein Lauf zur Zeit; eine verwaiste Sperre (Prozess beendet) wird übernommen
mkdir -p "$ZUSTAND"
SPERRE="$ZUSTAND/lauf.lock"
if ! mkdir "$SPERRE" 2>/dev/null; then
  pid=$(cat "$SPERRE/pid" 2>/dev/null)
  if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then exit 0; fi
  rm -rf "$SPERRE"; mkdir "$SPERRE" || exit 0
fi
print $$ > "$SPERRE/pid"
trap 'rm -rf "$SPERRE"' EXIT

echo "$(zeit) Update ${alt:-–} → $neu: Installer startet"
/bin/zsh "$PP/StreamDeck/installer_starten.sh" "$PP" --aktualisieren
echo "$(zeit) Installer beendet (Status $?)"
