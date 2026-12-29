# TrueStitch für KI-Agenten

TrueStitch macht aus einer SVG eine geprüfte Stickdatei (PES) für die Brother Innov-is 880 E.

## Etwas sticken lassen

Die ganze Anleitung steht in `truestitch --help`. Im Projektordner heißt der Befehl `uv run truestitch`, beim
heruntergeladenen Programm `./TrueStitch`, unter Windows `TrueStitch.exe`.

```sh
uv run truestitch logo.svg --stoff tshirt_jersey --breite 80 --json
```

1. JSON lesen: Hinweise (`findings`), Größe, Rahmen, Formen.
2. Das PNG aus `files` ansehen, nicht nur das JSON lesen. Stellen aus den Hinweisen mit `--ausschnitt` vergrößern.
3. Einstellungen ändern und wiederholen. Braucht es eine andere Zeichnung, eine Kopie der SVG ändern, nie das Original.
4. Dem Menschen sagen, welche Hinweise bleiben und dass nichts gestickt ist, bevor er es ausprobiert hat.

- Eine Form ist ungünstig zerlegt? Eine Kopie der SVG bekommt eine Liste mit Schnitten, Sticharten und Ecken, passende
  Punkte stehen im JSON unter `parts`. Einzelheiten: `truestitch --help`, Abschnitt Nacharbeit.
  `<metadata><nacharbeit xmlns="urn:truestitch">[{"form": "e", "at": [13, 6], "stitch": "fill"}]</nacharbeit></metadata>`
- Was der Mensch unter *Aufbau* selbst geändert hat, steht nach `--weiter` in der SVG unter `files`. Darauf aufbauen,
  sonst geht es verloren.
- Will der Mensch zusehen, startet er selbst `truestitch` und lässt die Seite offen. Der Aufruf bleibt derselbe.
- Bedient wird nur über diesen Befehl. Die Adressen unter `/api/` können sich jederzeit ändern.
- Hinweise sind Rat, keine Fehler. Die Stickdatei gibt es trotzdem.
- Was die SVG braucht, steht im [README](README.md#benutzen). Text muss vorher zu Pfaden werden, mit Inkscape zum Beispiel:
  `inkscape logo.svg --export-text-to-path --export-filename=logo-pfade.svg`

## Einen Stoff kalibrieren

Drei Testplatten ersetzen die geschätzten Werte eines Stoffs durch gemessene. Führe den Menschen hindurch, mehr als
diesen Befehl brauchst du nicht:

```sh
uv run truestitch --stoff pique --stand --json
```

Die Antwort nennt unter `next` die Aufgabe und unter `questions` die Fragen dazu. `--platte 1` schreibt eine Platte als
PES und Bild, `--ablesung satin_field=3` trägt eine Antwort ein. Beides antwortet genauso, bis alles fertig ist.
Einzelheiten: `truestitch --help`, Abschnitt Kalibrieren.

- **Der Mensch liest ab, du fragst und trägst genau das ein, was er sagt.** Nie schätzen oder erfinden, denn falsche
  Werte verschlechtern jede spätere Stickerei auf diesem Stoff.
- Aus einem Foto der gestickten Platte darfst du Werte vorschlagen. Eintragen erst, wenn der Mensch sie bestätigt hat.
- Das PNG der Platte ist eine Vorschau. Es hilft beim Erklären, abgelesen wird am Stoff.

## Am Programm arbeiten

- Aufbau: [doc/04-technik.md](doc/04-technik.md), Zahlenwerte: [profile/](profile/README.md), Lücken:
  [doc/08-offen.md](doc/08-offen.md)
- Texte, Kommentare und Doku in einfachem Deutsch, Bezeichner Englisch, so wenig Code wie möglich
- Vor jedem Commit: `uv run pre-commit run`
