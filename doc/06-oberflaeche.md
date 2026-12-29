# Oberfläche

Drei Schritte: **Datei hineinziehen, Stoff und Breite wählen, herunterladen.** Alles andere hat einen
brauchbaren Standard. Eine Anleitung für den Einstieg steht im [README](../README.md#benutzen).

## Links: einstellen und herunterladen

- **Vorlage, Breite, Stoff.** Nach jeder Änderung wird sofort neu gerechnet, der letzte Stoff bleibt gemerkt.
  Die Breite gilt für die ganze Zeichenfläche. Beim Start ist das Testmotiv geladen.
- **Geht etwas nicht,** steht der Grund groß im Bild. Ist das Motiv zu groß für die Maschine, verkleinert eine
  Schaltfläche es gleich passend.
- **Arbeitsschritte** mit Fortschritt sind immer sichtbar. *Abbrechen* hält eine lange Berechnung an.
- **Hinweise** in Alltagssprache mit Lösung, höchstens drei auf einmal, die übrigen auf Klick. Eine
  Schaltfläche zeigt die Stelle im Bild. Sie sperren den Download nicht. Die Regeln stehen in
  [03-parameter.md](03-parameter.md#prüfregeln).
- **PES herunterladen** gibt genau die Datei, die zu sehen ist.
- **Stickzettel drucken:** Bild, Größe, Rahmen, Stickzeit, Vlies, Folie, Nadel, Garnfolge, Tempo und eine
  kurze Liste zum Abhaken vor dem Start. Strg+P druckt denselben Zettel, immer passend zum Bild.
- **Feineinstellungen:** Abstände, Stichlängen, Richtung der Reihen, Zugabe, Grenzen für Satin, Satin für
  schmale Flächen, Unterlage. Leere Felder folgen dem Stoff.
- **Breiten je Form:** Soll, Nadelbreite und Zugabe. Ein ≈ heißt geschätzt.
- **Mit Foto vergleichen:** Foto oder Scan der fertigen Stickerei zum Garnbild legen, auch bei
  Testplatten. Zum Ausrichten zwei Stellen erst im Foto und dann in der Stickerei anklicken. Danach blendet der
  Regler *Foto* über. Das Foto wird gedreht und in der Größe angepasst, aber nicht verzerrt: So bleibt der Verzug
  sichtbar. Schräg aufgenommene Fotos passen deshalb nicht genau, ein Scan passt am besten. Ob alles zusammen
  kleiner geworden ist, zeigt nur das Lineal am Stoff. Das Foto verlässt den Browser nicht.
- **Andere Stickdatei vergleichen:** PES, DST, EXP, JEF oder VP3 als blaue Linien über dem Motiv.
- **Stoff kalibrieren:** drei Testplatten, siehe [09-kalibrieren.md](09-kalibrieren.md).

## Rechts: ansehen

- Zwei Ansichten: *Garn* ist der [Zwilling](05-digitaler-zwilling.md) mit Reglern für Stoffzug und Ablauf
  sowie wählbarer Stofffarbe. *Stiche* zeigt Linien, Einstiche und Unterlage.
- *Vorlage – Stickerei* blendet über. *Fehlende Stellen*, *Rahmen* und *Sprungfäden* lassen sich in beiden
  Ansichten zuschalten.
- *Messen* misst den Abstand zweier Punkte. In der Ansicht *Stiche* rastet es auf Einstiche ein.
- Mausrad zoomt, Ziehen verschiebt, auch beim Messen und Ausrichten.

Der Rahmen wird automatisch gewählt: der kleinste vorhandene, in dem ringsum 3 mm frei bleiben.

## Kommandozeile

Ohne Browser erzeugt TrueStitch eine PES und eine [JSON-Datei](04-technik.md#nachvollziehbarkeit) dazu:

```sh
truestitch logo.svg --stoff webstoff --breite 80 --ausgabe ordner
```

| Angabe | Bedeutung | Ohne Angabe |
|---|---|---|
| `--stoff` | `tshirt_jersey`, `pique`, `sweatshirt` oder `webstoff` | `tshirt_jersey` |
| `--breite` | Breite der Zeichenfläche in mm | wie in der SVG |
| `--ausgabe` | Zielordner | `ausgabe` |

Gespeicherte Messwerte gelten auch hier. Hinweise stehen im Terminal. Feineinstellungen, Testplatten und ein
Bild der Stickerei gibt es nur in der Oberfläche.

## Nicht im Umfang

- Fotos in Stickdateien umwandeln
- Stiche einzeln von Hand bearbeiten
- Cloud, Benutzerkonten, Profile für andere Maschinen
- neuronale Netze, Finite-Elemente-Simulation

## Das Testmotiv

[truestitch.svg](../beispiele/truestitch.svg) ist ein eigener Entwurf, 60 × 32 mm, zwei Farben. Es enthält
absichtlich die schwierigen Fälle:

| Teil | Prüft |
|---|---|
| Spulenränder, T | waagerecht gegen senkrecht, T-Verbindung |
| Wicklung | schräge, eng stehende Linien |
| S | gebogene Satinlinie |
| Nadelöhr | kleiner Innenraum, 1,6 mm breit |
| Nadelschaft | schmaler Satin, 1,2 mm |
| Faden | Laufstich |

## Private Dateien

Eigene oder fremde Logos, Stickdateien und Fotos gehören in `privat/`. Der Ordner ist
per `.gitignore` ausgeschlossen. Ins Repo kommen nur selbst erstellte Beispiele.
