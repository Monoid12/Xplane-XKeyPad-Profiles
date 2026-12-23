// P_-Profile für X-Plane 12 – Brücke für den Update-Helfer von v4.x (macOS)
//
// Der Update-Helfer von v4.x startet nach einem Update „osascript -l JavaScript <Paket>/StreamDeck/installer_macos.js
// <Paket> --aktualisieren“. Ab v5 ist der Installer ein eigenes Programm; diese Datei startet es über
// installer_starten.sh mit denselben Argumenten. Der neue Installer ersetzt dabei den alten Helfer.
function run(argv) {
  const app = Application.currentApplication();
  app.includeStandardAdditions = true;
  const q = (s) => "'" + String(s).replace(/'/g, "'\\''") + "'";
  const pp = argv[0];
  const rest = argv.slice(1).map(q).join(' ');
  app.doShellScript('/bin/zsh ' + q(pp + '/StreamDeck/installer_starten.sh') + ' ' + q(pp) + ' ' + rest);
}
