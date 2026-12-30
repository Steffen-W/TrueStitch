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
- **SVG mit Nacharbeit sichern** erscheint, sobald unter *Aufbau* etwas geändert ist. Beim nächsten Öffnen dieser
  Datei ist alles wieder da.
- **Stickzettel drucken:** Bild, Größe, Rahmen, Stickzeit, Vlies, Folie, Nadel, Garnfolge, Tempo und eine
  kurze Liste zum Abhaken vor dem Start. Strg+P druckt denselben Zettel, immer passend zum Bild.
- **Deckung der Flächen:** Leicht, Normal oder Dicht, gerechnet vom Wert des Stoffs, siehe
  [03-parameter.md](03-parameter.md#stichwerte). Ein eigener Abstand unter *Feineinstellungen* hat Vorrang.
- **Feineinstellungen:** Abstände, Stichlängen, Richtung der Reihen, Zugabe, Grenzen für Satin, Satin und
  Laufstich für schmale Flächen, Unterlage. Leere Felder folgen dem Stoff.
- **Breiten je Form:** Soll, Nadelbreite und Zugabe. Ein ≈ heißt geschätzt.
- **Mit Foto vergleichen:** Foto oder Scan der fertigen Stickerei zum Garnbild legen, auch bei
  Testplatten. Zum Ausrichten zwei Stellen erst im Foto und dann in der Stickerei anklicken. Danach blendet der
  Regler *Foto* über. Das Foto wird gedreht und in der Größe angepasst, aber nicht verzerrt: So bleibt der Verzug
  sichtbar. Schräg aufgenommene Fotos passen deshalb nicht genau, ein Scan passt am besten. Ob alles zusammen
  kleiner geworden ist, zeigt nur das Lineal am Stoff. Das Foto verlässt den Browser nicht.
- **Andere Stickdatei vergleichen:** PES, DST, EXP, JEF oder VP3 als blaue Linien über dem Motiv.
- **Stoff kalibrieren:** drei Testplatten, siehe [09-kalibrieren.md](09-kalibrieren.md).

## Rechts: ansehen

- Drei Ansichten: *Garn* ist der [Zwilling](05-digitaler-zwilling.md) mit Reglern für Stoffzug und Ablauf
  sowie wählbarer Stofffarbe. *Stiche* zeigt Linien, Einstiche und Unterlage. *Aufbau* zeigt, wie jede Form
  gestickt wird, und dort lässt es sich ändern, siehe unten.
- *Vorlage – Stickerei* blendet über. *Fehlende Stellen*, *Rahmen* und *Sprungfäden* lassen sich in *Garn* und
  *Stiche* zuschalten.
- *Messen* misst den Abstand zweier Punkte. In der Ansicht *Stiche* rastet es auf Einstiche ein.
- Mausrad zoomt, Ziehen verschiebt, auch beim Messen und Ausrichten.

Die Reihenfolge wählt TrueStitch so, dass gleiche Farben zusammenkommen und die Sprungfäden kurz sind. Am Bild
ändert das nichts. Soll etwas an seinem Platz bleiben, in Inkscape bei der Form davor mit Ink/Stitch einen Halt
oder Schnitt setzen, siehe [Technik](04-technik.md#reihenfolge).

Der Rahmen wird automatisch gewählt: der kleinste vorhandene, in dem ringsum 3 mm frei bleiben.

### Aufbau ändern

Zu sehen sind Satinspalten mit ihrer Mittellinie, Linien und Flächen mit der Richtung ihrer Reihen.

- **Ecken** sind Punkte auf der Mittellinie: Bei Grün läuft die Naht herum, bei Gelb ist sie geteilt. Ein Klick
  wechselt, noch einer stellt die Automatik wieder her.
- **Form anklicken**, dann unten wählen: *Automatisch*, *Satin*, *Linie*, *Fläche* oder *Weglassen*, bei Flächen auch
  die Richtung der Reihen. Jeder Buchstabe eines Worts zählt einzeln.
- **Aufschneiden:** zwei Stellen am Rand anklicken, Ecken rasten ein. Danach lässt sich jeder Teil einzeln einstellen.
- *Rückgängig* oder Strg+Z nimmt den letzten Schritt zurück, *Alles automatisch* jede Änderung.

Gespeichert wird das in der SVG, siehe [Technik](04-technik.md#nacharbeit). Deine Datei ändert sich dabei nicht, erst
*SVG mit Nacharbeit sichern* schreibt eine neue. Ginge Ungesichertes verloren, fragt TrueStitch vorher nach.

## Kommandozeile

Mit einer SVG schreibt TrueStitch direkt die PES und ein Bild der Stickerei, hier `logo-stickerei.pes` und
`logo-stickerei.png`. So arbeiten auch KI-Agenten damit:

```sh
truestitch logo.svg --stoff webstoff --breite 80 --ausgabe ordner
```

Alle Angaben erklärt `truestitch --help`. Feineinstellungen und gespeicherte Messwerte gelten auch hier, ebenso die
Nacharbeit, sie steht in der SVG. Das Bild hat ein Lineal in mm und an den Stellen der Hinweise nummerierte Rahmen.

**Kalibrieren** geht auch ohne Oberfläche. Jeder dieser Aufrufe sagt am Ende, was als Nächstes zu tun und abzulesen ist:

```sh
truestitch --stoff webstoff --stand                     # wie weit ist der Stoff?
truestitch --stoff webstoff --platte 1                  # platte1-webstoff.pes und .png
truestitch --stoff webstoff --ablesung satin_field=3    # abgelesenen Wert eintragen, auch mehrere auf einmal
```

Die Werte sind dieselben wie in der Oberfläche. Eine offene Seite zeigt neu eingetragene, sobald du wieder in ihr
Fenster wechselst. Hast du dort selbst etwas eingetippt, bleibt es stehen.

**Zusehen:** Läuft die Oberfläche, wechselt sie auf jedes Ergebnis der Kommandozeile. Links steht dann *Von der
Kommandozeile* mit einer Schaltfläche zurück zum eigenen Motiv, samt Stoff, Breite, Feineinstellungen und Foto. Beim
Kalibrieren und beim Ausrichten eines Fotos wechselt sie erst danach. Hast du am Motiv der Kommandozeile selbst etwas
unter *Aufbau* geändert, bleibt auch das gemerkt, die Schaltfläche führt dann zuerst dorthin. Umgekehrt nimmt
`--weiter` das Motiv, das in der Oberfläche zu sehen ist. Sind mehrere Seiten offen, wechseln alle, und `--weiter`
nimmt das zuletzt berechnete. Seine SVG samt Nacharbeit legt es als `logo-weiter.svg` dazu.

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
