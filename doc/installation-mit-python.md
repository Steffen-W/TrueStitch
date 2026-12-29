# Mit Python installieren

Nur nötig, wenn du das [fertige Programm](../README.md#herunterladen-und-starten) nicht nutzen
kannst oder möchtest. Programmierkenntnisse brauchst du auch hier nicht.

Kopiere die Zeilen einzeln in das Fenster und drücke jeweils Enter. Bei Schritt 2 werden etwa
45 MB geladen und viel Text erscheint. Fertig ist es, wenn `Successfully installed` dasteht. Das
ist nur einmal nötig.

## Windows

1. Startmenü öffnen, `PowerShell` eintippen, Enter. Python installieren:

   ```powershell
   winget install Python.Python.3.13
   ```

   Fragt das Fenster nach Zustimmung, `J` (oder `Y`) und Enter drücken. Fragt Windows, ob
   Änderungen erlaubt sind, *Ja* wählen.

2. Das Fenster **schließen und neu öffnen**. Dann TrueStitch installieren:

   ```powershell
   cd ~
   py -3.13 -m venv truestitch-app
   truestitch-app\Scripts\python -m pip install --force-reinstall https://github.com/Steffen-W/TrueStitch/archive/master.zip
   ```

3. Starten:

   ```powershell
   truestitch-app\Scripts\truestitch
   ```

**Bequemer mit Symbol auf dem Desktop:** Diese drei Zeilen legen es an. Danach genügt ein
Doppelklick auf *TrueStitch*.

```powershell
$s = (New-Object -ComObject WScript.Shell).CreateShortcut("$([Environment]::GetFolderPath('Desktop'))\TrueStitch.lnk")
$s.TargetPath = "$HOME\truestitch-app\Scripts\truestitch.exe"
$s.Save()
```

## Linux (Ubuntu ab 24.04, Mint ab 22)

1. Terminal öffnen und Python installieren:

   ```sh
   sudo apt install python3 python3-venv
   ```

   Beim Eintippen des Passworts erscheinen keine Zeichen, das ist normal. Mit `J` und Enter
   bestätigen.

2. TrueStitch installieren:

   ```sh
   cd ~
   python3 -m venv truestitch-app
   truestitch-app/bin/python -m pip install --force-reinstall https://github.com/Steffen-W/TrueStitch/archive/master.zip
   ```

3. Starten:

   ```sh
   ~/truestitch-app/bin/truestitch
   ```

## Mac

1. Python 3.13 von [python.org](https://www.python.org/downloads/macos/) laden und installieren.
2. Programm „Terminal“ öffnen und TrueStitch installieren:

   ```sh
   cd ~
   python3.13 -m venv truestitch-app
   truestitch-app/bin/python -m pip install --force-reinstall https://github.com/Steffen-W/TrueStitch/archive/master.zip
   ```

3. Starten:

   ```sh
   ~/truestitch-app/bin/truestitch
   ```

**Was ist `truestitch-app`?** Ein eigener Ordner nur für dieses Programm (eine
„virtuelle Umgebung“, kurz venv). So kommt es anderen Programmen nicht in die Quere.

## Benutzen

Beim ersten Start lädt TrueStitch noch etwa 5 MB nach, danach arbeitet es ohne Internet. Alles
Weitere steht im [README](../README.md#benutzen).

## Aktualisieren

TrueStitch schließen und **Schritt 2 wiederholen**. Das holt immer den neuesten Stand.

## Entfernen

Den Ordner `truestitch-app` löschen, unter Windows auch das Symbol auf dem Desktop. Die beim
ersten Start geladenen 5 MB und deine Messwerte vom [Kalibrieren](09-kalibrieren.md) liegen hier:

| System | Ordner |
|---|---|
| Windows | `%LOCALAPPDATA%\truestitch` |
| Linux | `~/.local/share/truestitch` |
| Mac | `~/Library/Application Support/truestitch` |

## Wenn etwas nicht klappt

| Meldung | Lösung |
|---|---|
| `winget` wird nicht erkannt | Python von [python.org](https://www.python.org/downloads/windows/) laden und installieren |
| `py` wird nicht erkannt | PowerShell schließen und neu öffnen |
| `requires a different Python` | Python ist älter als 3.12, bitte eine neuere Version installieren |
| Download fehlgeschlagen | Internetverbindung prüfen und TrueStitch neu starten |
