# TrueStitch

Macht aus einer Zeichnung (SVG) eine Stickdatei (PES) für die **Brother Innov-is 880 E**.
Vorlage und Stiche liegen im Browser übereinander, sodass du vor dem Sticken siehst, was
herauskommt. Alles läuft auf deinem Rechner, deine Dateien werden nirgends hochgeladen.

> **Noch in Entwicklung.** Bisher wurde nichts gestickt, die Werte für die Stoffe sind
> geschätzt. Bitte immer zuerst auf einem Reststück testen.

**Andere Maschinen:** Auch andere Maschinen, die PES lesen, sollten die Dateien annehmen, zum
Beispiel von Brother oder Baby Lock. Ausprobiert ist das nicht. Achte dann selbst auf die Größe
deines Rahmens, denn TrueStitch prüft nur die Grenze der 880 E (260 × 160 mm).

## Herunterladen und starten

Der einfachste Weg: Du musst nichts installieren. Eine Datei hat etwa 50 MB.

| System | Datei |
|---|---|
| Windows 10 und 11 | [TrueStitch-Windows.zip](https://github.com/Steffen-W/TrueStitch/releases/latest/download/TrueStitch-Windows.zip) |
| Mac mit Apple-Chip (M1 oder neuer), ab macOS 14 | [TrueStitch-Mac-Apple.zip](https://github.com/Steffen-W/TrueStitch/releases/latest/download/TrueStitch-Mac-Apple.zip) |
| Mac mit Intel-Prozessor, ab macOS 14 | [TrueStitch-Mac-Intel.zip](https://github.com/Steffen-W/TrueStitch/releases/latest/download/TrueStitch-Mac-Intel.zip) |
| Linux (Ubuntu ab 24.04, Mint ab 22) | [TrueStitch-Linux.zip](https://github.com/Steffen-W/TrueStitch/releases/latest/download/TrueStitch-Linux.zip) |

**Beim ersten Start kommt unter Windows und auf dem Mac eine Warnung.** TrueStitch ist nicht
kostenpflichtig signiert, deshalb kennt dein Rechner den Herausgeber nicht. Lass es nur zu,
wenn du die Datei von dieser Seite geladen hast und ihr vertraust. Schalte dafür keinen
Schutz ab, die Ausnahme gilt nur für dieses Programm.

### Windows

1. Rechtsklick auf die ZIP-Datei, *Alle extrahieren*. Dann `TrueStitch` doppelklicken.
2. Bei „Der Computer wurde durch Windows geschützt“ auf *Weitere Informationen* und dann auf
   *Trotzdem ausführen* klicken.

Fehlt *Trotzdem ausführen* oder meldet sich die *intelligente App-Steuerung* (Smart App Control),
erlaubt dein Rechner
[keine einzelnen Ausnahmen](https://support.microsoft.com/de-de/topic/was-ist-smart-app-control-285ea03d-fa88-4d56-882e-6698afdb7003).
Dann läuft TrueStitch dort leider nicht.

### Mac

1. ZIP-Datei doppelklicken, dann `TrueStitch` doppelklicken. Die Warnung ohne Löschen schließen.
2. *Systemeinstellungen → Datenschutz & Sicherheit* öffnen, nach unten scrollen und bei
   TrueStitch auf *Dennoch öffnen* klicken. Das geht etwa
   [eine Stunde lang](https://support.apple.com/de-de/guide/mac-help/mh40616/mac) nach dem
   Versuch. Mit deinem Passwort bestätigen.

### Linux

1. Rechtsklick auf die ZIP-Datei, *Hier entpacken*.
2. Im entpackten Ordner Rechtsklick auf eine freie Stelle, *Im Terminal öffnen*, dann eintippen:

   ```sh
   ./TrueStitch
   ```

Weiter geht es bei [Benutzen](#benutzen).

Läuft das fertige Programm bei dir nicht oder soll es ohne gehen: [Mit Python installieren](doc/installation-mit-python.md).

## Benutzen

Nach einigen Sekunden öffnet sich die Seite im Browser. TrueStitch arbeitet ohne Internet.

1. SVG in das Fenster ziehen. Sie wird sofort umgerechnet, links siehst du den Fortschritt.
   Große Flächen können eine Minute dauern.
2. Stoff wählen und bei Bedarf eine andere Breite eintragen.
3. Unten den Regler von *Vorlage* zu *Stiche* schieben: So siehst du, ob Details verloren
   gehen. *Fehlende Stellen* markiert rot, was voraussichtlich kein Faden bedeckt.
4. **PES herunterladen** und auf einen USB-Stick kopieren.

Das Fenster, in dem du TrueStitch gestartet hast, muss offen bleiben. Zum Beenden schließen
oder dort Strg+C drücken.

**Was die SVG braucht:** Linien werden je nach Breite zu Laufstich oder Satin, gefüllte
Formen zu Füllstich. Texte vorher in Pfade umwandeln (Inkscape: *Pfad → Objekt in Pfad
umwandeln*). Formen mit Füllung **und** Kontur bitte trennen. Fotos und Farbverläufe gehen
nicht. Das Motiv darf höchstens 260 × 160 mm groß sein. Passt etwas nicht, sagt TrueStitch,
was zu ändern ist.

## Aktualisieren

TrueStitch schließen, die neue Datei [herunterladen](#herunterladen-und-starten) und die alte
damit ersetzen. Die Warnung beim ersten Start kommt dann noch einmal.

## Entfernen

Die heruntergeladene Datei und den entpackten Ordner löschen, mehr ist nicht nötig.

## Mitentwickeln

Mit Git und [uv](https://docs.astral.sh/uv/):

```sh
git clone https://github.com/Steffen-W/TrueStitch.git
cd TrueStitch
uv run pre-commit install   # prüft ab jetzt jeden Commit
uv run truestitch
```

Konzept, Technik und Stickwissen: [doc/](doc/README.md)

## Lizenz

[GPL-3.0-or-later](LICENSE), wie [Ink/Stitch](https://github.com/inkstitch/inkstitch), das die
Stiche erzeugt. Den fertigen Programmen liegen Ink/Stitch und die Lizenzen aller enthaltenen
Pakete bei (`LIZENZEN.txt`). TrueStitch gehört nicht zu Brother oder Ink/Stitch.
