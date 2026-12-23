#!/bin/zsh
# P_-Profile für X-Plane 12 – Installer starten (macOS)
#
# Der SkunkCrafts Updater überträgt einzelne Dateien und kann kein Programm-Bundle (.app mit Verweisen) liefern.
# Deshalb liegt der Installer im Paket zusätzlich als Installer/P_Profile_Installer_macOS.zip. Dieses Skript entpackt
# ihn nach <Zustand>/Installer (nur wenn das Zip neuer ist als der entpackte Stand) und startet ihn; es wartet auf
# sein Ende. Aufgerufen vom Update-Helfer (update_helfer.sh) und von der Brücke installer_macos.js (Update von v4.x).
#
# Aufruf: installer_starten.sh <Paketordner> [--aktualisieren]
# Testmodus (nur Entwicklung): P_TEST_ZUSTAND = Zustandsordner.

PP="$1"; shift
Z="${P_TEST_ZUSTAND:-$HOME/Library/Application Support/P_Profile}"
ZIP="$PP/Installer/P_Profile_Installer_macOS.zip"
ZIEL="$Z/Installer"
APP="$ZIEL/P_Profile Installer.app"
[[ -f "$ZIP" ]] || { echo "Installer fehlt: $ZIP"; exit 1; }
if [[ ! -d "$APP" || "$ZIP" -nt "$ZIEL/.entpackt" ]]; then
  rm -rf "$ZIEL"
  mkdir -p "$ZIEL"
  ditto -x -k "$ZIP" "$ZIEL" || exit 1
  touch "$ZIEL/.entpackt"
fi
"$APP/Contents/MacOS/P_Profile Installer" --paket "$PP" "$@"
