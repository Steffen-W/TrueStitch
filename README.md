# TrueStitch

Macht aus einer Zeichnung (SVG) eine Stickdatei (PES) für die **Brother Innov-is 880 E**.
Vorlage und Stiche liegen im Browser übereinander, sodass du vor dem Sticken siehst, was
herauskommt. Alles läuft auf deinem Rechner, deine Dateien werden nirgends hochgeladen.

![Die Oberfläche: links Stoff, Breite und Hinweise, rechts das Motiv als gesticktes Garn](doc/bilder/oberflaeche.png)

> **Noch in Entwicklung.** Die 880 E stickt die Dateien, aber die Werte für die Stoffe sind noch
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

Das Allerneueste, aber wenig erprobt, gibt es als
[Vorabversion](https://github.com/Steffen-W/TrueStitch/releases/tag/vorab).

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

Läuft das fertige Programm bei dir nicht oder soll es ohne gehen:
[Mit Python installieren](doc/installation-mit-python.md).

## Benutzen

Nach einigen Sekunden öffnet sich die Seite im Browser. TrueStitch arbeitet ohne Internet.

1. SVG in das Fenster ziehen. Sie wird sofort umgerechnet, links siehst du den Fortschritt.
   Große Flächen können eine Minute dauern.
2. Stoff wählen und bei Bedarf eine andere Breite eintragen. Für helles Garn auf dunklem Stoff die Deckung
   auf *Dicht* stellen.
3. Rechts siehst du, wie es voraussichtlich wird. Mit dem Regler *Vorlage – Stickerei* blendest du
   zum Vergleich über. *Fehlende Stellen* markiert rot, was voraussichtlich kein Faden bedeckt.
   Links stehen Hinweise, falls sich etwas schlecht sticken lässt.
4. **PES herunterladen** und auf einen USB-Stick kopieren. *Stickzettel drucken* fasst zusammen,
   welcher Rahmen, welche Nadel und welches Garn dazugehören.

**Genauer für deinen Stoff:** Unter *Stoff kalibrieren* gibt es drei Testplatten zum Sticken. Was
gut aussieht, liest du mit bloßem Auge ab und trägst es ein: [Anleitung](doc/09-kalibrieren.md).
Auch ein KI-Agent kann dich Schritt für Schritt hindurchführen.

**Mit einem KI-Agenten** wie Claude Code oder Codex: TrueStitch starten, die Seite offen lassen und dem Agenten
sagen, was du möchtest, zum Beispiel „Mach aus logo.svg eine 8 cm breite Stickerei für ein Polo. Lies vorher
`truestitch --help`.“ Beim heruntergeladenen Programm nenne ihm den Ort der Datei `TrueStitch`. Jedes Ergebnis
erscheint sofort auf deiner Seite, und mit einem Klick bist du wieder bei deinem Motiv.

> **Datenschutz:** TrueStitch selbst schickt nichts ins Internet. Ein Agent, der in der Cloud rechnet, bekommt aber
> alles, was er liest: deine Zeichnung, das Bild der Stickerei, Dateinamen und Ordner. Mit `--weiter` kann er auch das
> Motiv abrufen, das du gerade offen hast. Ein Foto, das du in TrueStitch öffnest, bleibt im Browser.

Das Fenster, in dem du TrueStitch gestartet hast, muss offen bleiben. Zum Beenden schließen
oder dort Strg+C drücken.

**Was die SVG braucht:** Linien werden je nach Breite zu Laufstich oder Satin, gefüllte
Formen zu Füllstich. Linien über 6 mm Breite bitte als gefüllte Form zeichnen. Texte vorher in
Pfade umwandeln (Inkscape: *Pfad → Objekt in Pfad umwandeln*). Formen mit Füllung **und** Kontur
bitte trennen. Fotos und Farbverläufe gehen nicht. Das Motiv darf höchstens
260 × 160 mm groß sein. Geht ein Teil nicht, fehlt nur dieser. TrueStitch sagt, welcher das ist und
was zu ändern wäre.

**Schrift und schmale Formen** stickt TrueStitch als Satin, auch wenn sie gefüllt gezeichnet sind. Die
Stiche liegen dann quer zum Strich und folgen jedem Bogen. Das geschieht nur, wenn der Satin die Form
gut genug trifft, sonst bleibt sie eine Fläche mit geraden Reihen. Am besten klappt es bei Schriften
ohne Serifen mit 1 bis 6 mm breiten Strichen. Unter etwa 0,5 mm wird jeder Strich eine dünne Linie, damit
kleine Buchstaben nicht zulaufen. Abschalten lässt es sich unter *Feineinstellungen*.

**Gefällt dir die Aufteilung nicht,** klick unten auf *Aufbau*. Dort siehst du, wie jede Form gestickt wird, und
änderst es mit einem Klick: Satin, Linie oder Fläche, Ecken durchlaufend oder geteilt, Formen aufschneiden.

## Aktualisieren

TrueStitch schließen, die neue Datei [herunterladen](#herunterladen-und-starten) und die alte
damit ersetzen. Die Warnung beim ersten Start kommt dann noch einmal.

## Entfernen

Die heruntergeladene Datei und den entpackten Ordner löschen. Falls du Stoffe kalibriert
hast, auch den [Ordner mit den Messwerten](doc/09-kalibrieren.md#so-wird-gerechnet).

## Mitentwickeln

Mit Git und [uv](https://docs.astral.sh/uv/):

```sh
git clone https://github.com/Steffen-W/TrueStitch.git
cd TrueStitch
uv run pre-commit install   # prüft ab jetzt jeden Commit
uv run truestitch
```

Technik, Stickwissen und alle Zahlenwerte: [doc/](doc/README.md). Was noch fehlt oder ungeprüft ist:
[Offen](doc/08-offen.md). Es geht auch [ohne Browser](doc/06-oberflaeche.md#kommandozeile).

## Lizenz

[GPL-3.0-or-later](LICENSE), wie [Ink/Stitch](https://github.com/inkstitch/inkstitch), das die
Stiche erzeugt. Den fertigen Programmen liegen Ink/Stitch und die Lizenzen aller enthaltenen
Pakete bei (`LIZENZEN.txt`). TrueStitch gehört nicht zu Brother oder Ink/Stitch.
