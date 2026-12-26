"""Update-Helfer: startet den Installer im Update-Modus, direkt nachdem der SkunkCrafts Updater eine neue Version in
Resources/plugins/P_Profile abgelegt hat – nie bei der Anmeldung oder später von selbst (das prüfen die Skripte).

macOS   LaunchAgent com.p-profile.update (~/Library/LaunchAgents/com.p-profile.update.plist): startet
        Zustandsordner/update_helfer.sh <X-Plane-Ordner> bei Änderungen im Ordner P_Profile (auch an VERSION und
        skunkcrafts_updater.cfg, falls der Updater sie überschreibt statt neu anzulegen).
Windows geplante Aufgabe „P_Profile Update“: wscript.exe update_helfer_start.vbs update_helfer.ps1 <X-Plane-Ordner>
        alle 5 Minuten, ohne Fenster (die Aufgabenplanung kann keine Ordner beobachten).
Die Helfer-Skripte liegen im Paket unter StreamDeck/ und werden in den Zustandsordner kopiert; gleiche Namen wie in
v4.x, damit ein Update die alte Einrichtung einfach ersetzt. Zustandsdateien der Helfer: installiert.txt (Version),
abgelehnt.txt („Version Unixzeit“ nach „Später“), helfer.log.
"""
import os
import shutil
import time
from xml.sax.saxutils import escape

from . import orte

AGENT = "com.p-profile.update"
AUFGABE = "P_Profile Update"


def version_merken(version):
    os.makedirs(orte.ZUSTAND, exist_ok=True)
    with open(os.path.join(orte.ZUSTAND, "installiert.txt"), "w", encoding="utf-8") as f:
        f.write(version + "\n")
    p = os.path.join(orte.ZUSTAND, "abgelehnt.txt")
    if os.path.exists(p):
        os.remove(p)


def spaeter(version):
    os.makedirs(orte.ZUSTAND, exist_ok=True)
    with open(os.path.join(orte.ZUSTAND, "abgelehnt.txt"), "w", encoding="utf-8") as f:
        f.write(f"{version} {int(time.time())}\n")


def _plist(xp):
    skript = os.path.join(orte.ZUSTAND, "update_helfer.sh")
    log = os.path.join(orte.ZUSTAND, "helfer.log")
    pp = os.path.join(xp, "Resources", "plugins", "P_Profile")
    e = escape
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>{AGENT}</string>
  <key>ProgramArguments</key><array><string>/bin/zsh</string><string>{e(skript)}</string><string>{e(xp)}</string></array>
  <key>WatchPaths</key><array><string>{e(pp)}</string><string>{e(os.path.join(pp, "VERSION"))}</string><string>{e(os.path.join(pp, "skunkcrafts_updater.cfg"))}</string></array>
  <key>StandardOutPath</key><string>{e(log)}</string>
  <key>StandardErrorPath</key><string>{e(log)}</string>
</dict>
</plist>
"""


def einrichten(paket, xp, an, aktualisieren):
    """Helfer einrichten (an) oder entfernen. Im Update-Modus läuft der Helfer selbst noch: dann nur Dateien
    ersetzen, launchd/Aufgabe bleiben (macOS: neue plist gilt ab der nächsten Anmeldung)."""
    if not an:
        entfernen()
        return
    os.makedirs(orte.ZUSTAND, exist_ok=True)
    if orte.WIN:
        for d in ("update_helfer.ps1", "update_helfer_start.vbs"):
            shutil.copy2(paket.pfad("StreamDeck", d), os.path.join(orte.ZUSTAND, d))
        if orte.TEST:
            return
        ps1 = os.path.join(orte.ZUSTAND, "update_helfer.ps1")
        vbs = os.path.join(orte.ZUSTAND, "update_helfer_start.vbs")
        arg = f'//B //Nologo "{vbs}" "{ps1}" "{xp}"'.replace("'", "''")
        befehl = (
            f"$a = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument '{arg}';"
            "$t = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5);"
            "$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries "
            "-MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero);"
            f"if (Get-ScheduledTask -TaskName '{AUFGABE}' -ErrorAction SilentlyContinue) "
            f"{{ Set-ScheduledTask -TaskName '{AUFGABE}' -Action $a -Trigger $t -Settings $s | Out-Null }} "
            f"else {{ Register-ScheduledTask -TaskName '{AUFGABE}' -Action $a -Trigger $t -Settings $s | Out-Null }}")
        orte.lauf(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", befehl])
        return
    skript = os.path.join(orte.ZUSTAND, "update_helfer.sh")
    shutil.copy2(paket.pfad("StreamDeck", "update_helfer.sh"), skript)
    os.chmod(skript, 0o755)
    os.makedirs(orte.LAUNCH_AGENTS, exist_ok=True)
    plist = os.path.join(orte.LAUNCH_AGENTS, AGENT + ".plist")
    with open(plist, "w", encoding="utf-8") as f:
        f.write(_plist(xp))
    if orte.TEST or aktualisieren:
        return
    uid = str(os.getuid())
    orte.lauf(["launchctl", "bootout", f"gui/{uid}/{AGENT}"])
    orte.lauf(["launchctl", "bootstrap", f"gui/{uid}", plist])


def entfernen():
    """Helfer, LaunchAgent bzw. Aufgabe entfernen (Protokoll bleibt bis zur Deinstallation)."""
    if orte.WIN:
        if not orte.TEST:
            orte.lauf(["powershell", "-NoProfile", "-Command",
                       f"Unregister-ScheduledTask -TaskName '{AUFGABE}' -Confirm:$false -ErrorAction SilentlyContinue"])
        namen = ("update_helfer.ps1", "update_helfer_start.vbs")
    else:
        plist = os.path.join(orte.LAUNCH_AGENTS, AGENT + ".plist")
        if os.path.exists(plist):
            os.remove(plist)
        namen = ("update_helfer.sh",)
    for d in namen:
        p = os.path.join(orte.ZUSTAND, d)
        if os.path.exists(p):
            os.remove(p)
    if orte.MAC and not orte.TEST:
        # zuletzt: beendet einen gerade laufenden Helfer (und damit ggf. diesen Installer, wenn er davon gestartet wurde)
        orte.lauf(["launchctl", "bootout", f"gui/{os.getuid()}/{AGENT}"])


def eingerichtet():
    if orte.WIN:
        return os.path.exists(os.path.join(orte.ZUSTAND, "update_helfer.ps1"))
    return os.path.exists(os.path.join(orte.LAUNCH_AGENTS, AGENT + ".plist"))
