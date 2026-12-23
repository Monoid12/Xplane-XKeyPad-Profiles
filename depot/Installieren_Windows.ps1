# P_-Profile für X-Plane 12 – Brücke für den Update-Helfer von v4.x (Windows)
#
# Der Update-Helfer von v4.x startet nach einem Update „Installieren_Windows.ps1 -Aktualisieren“. Ab v5 ist der
# Installer ein eigenes Programm (Installer\Windows\P_Profile_Installer.exe); diese Datei startet es mit denselben
# Wünschen und wartet auf sein Ende. Der neue Installer ersetzt dabei den alten Helfer.
param([switch]$Aktualisieren, [switch]$Wiederherstellen)
$Hier = Split-Path -Parent $MyInvocation.MyCommand.Path
$Exe = Join-Path $Hier 'Installer\Windows\P_Profile_Installer.exe'
$Arg = @('--paket', "`"$Hier`"")
if ($Aktualisieren) { $Arg += '--aktualisieren' }
if ($Wiederherstellen) { $Arg += '--wiederherstellen' }
$p = Start-Process $Exe -ArgumentList $Arg -Wait -PassThru
exit $p.ExitCode
