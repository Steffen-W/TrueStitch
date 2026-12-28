# Technik

## Architektur

```text
Original-SVG (bleibt unverändert)
      |
      v
Stickobjekte  <---- Profile (Maschine, Material, Digitalisierung, Kalibrierung)
      |
      v
Ink/Stitch  --->  Stichplan mit Objekt- und Lagenangaben
                     |            |             |
                     v            v             v
                 Zwilling      Prüfung      PES-Export
                                                |
                                                v
                                     zurücklesen, mit dem
                                     Stichplan vergleichen
```

Der **Stichplan** speist Vorschau, Prüfung und Zwilling. Die PES wird nur
geschrieben und kontrolliert.

Grund: In der PES stehen aus Sicht der Leser pyembroidery/pystitch nur Positionen,
Sprünge, Farben und Schnittmarken. Nicht enthalten sind Unterlage oder Deckstich,
Satin oder Füllung und das zugehörige Objekt. [Quellcode] [1]

Ausnahme: Für fremde Dateien gibt es nur Koordinaten. Dort
ist die Einteilung in Spalten geschätzt und wird so gekennzeichnet.

## Datenmodell

| Modell | Inhalt |
|---|---|
| Design | Sollgeometrie in mm, unverändert |
| Stickobjekt | Stichart, Richtung, Unterlage, Kompensation, Reihenfolge, Bezug zur SVG |
| Stichplan | Einstiche und Befehle, jeweils mit Objekt und Lage |
| Messung | Ist-Werte mit allen Versuchsbedingungen |

Beispiel: [../beispiele/projekt.json](../beispiele/projekt.json).

## Winkel

Alle Winkel in Grad, gegen den Uhrzeigersinn, 0 = waagerecht, wie auf dem Bildschirm.

| Feld | Bedeutung |
|---|---|
| `column_angle_deg` | Verlauf der Spalte in der SVG |
| `stitch_angle_deg` | Richtung der Stiche in der SVG |
| `rotation_deg` | Drehung des Motivs im Rahmen |
| `fabric_grain_angle_deg` | Maschenlauf im Rahmen |

Für die Kalibriertabelle zählt der Winkel der Spalte zum Maschenlauf:

```text
w = (column_angle + rotation - fabric_grain_angle) mod 180
wenn w > 90: w = 180 - w
```

Die zweite Zeile behandelt 45° und 135° gleich. Das ist eine **Annahme**. Dreht die GUI das Motiv, wird neu gerechnet.

## Herkunft der Kompensation

`pull_comp_source` ist `fallback`, `calibration` oder `manual`. So ist immer klar,
woher der Wert stammt.

## Stichplan mit Lagen aus Ink/Stitch

Ink/Stitch kennt die Lagen intern: Jeder Stich trägt Markierungen, zum Beispiel
`satin_column_underlay`, `satin_column_edge`, `fill_underlay` oder `fill_top`
[Quellcode, v3.3.0] [2]. Bei der PES-Ausgabe gehen sie verloren.

**Weg:** Ein kleines Skript ruft Ink/Stitch als Python-Code auf. Ink/Stitch erzeugt
die Stichgruppen Objekt für Objekt (`element.embroider(...)`). Direkt danach
bekommt jeder Stich die Objekt-ID als weitere Markierung. JSON und PES entstehen aus
demselben Stichplan.

Gesondert zu behandeln, weil sie erst später oder zwischen Objekten entstehen:

| Stiche | Zuordnung |
|---|---|
| Vernähstiche | Objekt davor oder danach, Lage „vernähen“ |
| Verbindung zwischen Objekten | eigenes Element „Weg“ mit beiden IDs |
| Sprung, Schnitt, Farbwechsel | Befehl, kein Objekt |

Das ist ein aussichtsreicher Weg, aber noch nicht ausprobiert, siehe Schritt 0 im
[Fahrplan](06-gui-und-fahrplan.md).

Objekte einzeln oder ohne Unterlage zu exportieren, ist **kein** Ersatz: Start- und
Endpunkte hängen von den Nachbarn und der Unterlage ab, die Stiche wären andere.

## PES-Kontrolle

Stichplan und zurückgelesene PES sind nie Zeile für Zeile gleich. Der Export
verschiebt den Ursprung, rundet, ergänzt Nullstiche und kodiert Sprünge um. Ohne
Normalisierung würden gültige Dateien gesperrt.

1. Beide Listen auf denselben Ursprung verschieben, in 0,1 mm umrechnen.
2. Nullbewegungen entfernen, aufeinanderfolgende Sprünge zusammenfassen.
3. Vergleichen:

| Eigenschaft | Erwartung |
|---|---|
| Einstiche | gleiche Reihenfolge und Anzahl, je Achse höchstens 0,06 mm Abweichung |
| Farbblöcke | gleiche Reihenfolge |
| Sprünge | an denselben Stellen, Schnittmarken nicht einzeln vergleichen |
| Stickfeld | aus allen Bewegungen der PES bestimmt, passt in den Rahmen |

Die Rundungsfehler summieren sich nicht, weil der Export von der gerundeten
Position aus weiterrechnet [1].

## Ink/Stitch

Version **3.3.0** (31.07.2026) fest verwenden. Alle Angaben unten stammen aus
diesem Stand. Auch die Version von pystitch muss festgelegt werden, denn Ink/Stitch
nennt sie ohne Versionsnummer. Sie wird in Schritt 0 ermittelt und in
`standard.json` eingetragen. Der Entwicklungszweig hat bereits eine andere Dateistruktur.

```sh
# PES auf die Standardausgabe
./inkstitch --extension=output --format=pes eingang.svg > ausgabe.pes

# mehrere Formate als Archiv
./inkstitch --extension=zip --format-pes=True --format-csv=True eingang.svg > ausgabe.zip
```

- Unter Linux ist auch für die Kommandozeile eine Anzeige nötig, sonst `xvfb-run`
  [3].
- Embroidery Magic nennt 20–60 s je Export [3]. Auf diesem Rechner nicht gemessen.
  Die GUI muss trotzdem sofort reagieren: Die Vorschau der Kontur läuft ohne
  Ink/Stitch, die Stiche werden im Hintergrund neu berechnet.
- In die erzeugte SVG gehört `inkstitch_svg_version` = 4. Sonst behandelt
  Ink/Stitch 3.x sie als alte Datei und schreibt Parameter um [3].

### Füllstich

| Attribut (`inkstitch:`) | Einheit | Standard |
|---|---|---|
| `row_spacing_mm` | mm | 0,25 |
| `max_stitch_length_mm` | mm | 4,0 |
| `angle` | Grad | 0 |
| `expand_mm` | mm | 0 |
| `pull_compensation_mm` | mm je Seite | 0 |
| `fill_underlay` | an/aus | an |
| `fill_underlay_row_spacing_mm` | mm | 3 × Reihenabstand |

### Satin

| Attribut (`inkstitch:`) | Einheit | Standard |
|---|---|---|
| `satin_column` | an/aus | – |
| `zigzag_spacing_mm` | mm, Spitze zu Spitze | 0,4 |
| `pull_compensation_mm` | mm je Seite, zwei Werte möglich | 0 |
| `push_compensation_mm` | mm je Seite | 0 |
| `max_stitch_length_mm` | mm | keiner, also keine Teilung |
| `short_stitch_distance_mm` | mm | 0,25 |
| `short_stitch_inset` | % | 15 |
| `center_walk_underlay_repeats` | Anzahl | 2 |
| `contour_underlay_inset_mm` | mm je Seite | 0,4 |
| `zigzag_underlay_spacing_mm` | mm | 3 |
| `zigzag_underlay_max_stitch_length_mm` | mm | keiner |

Die Richtung einer Satinspalte lässt sich auf zwei Arten vorgeben [4]:

- gleich viele, paarweise passende Knoten auf beiden Außenlinien
- Querlinien; dann werden mindestens drei empfohlen

Für automatisch erzeugte Spalten ist die erste Art einfacher.

## Zwei Fallen beim Export

**Kurze Lücken werden durchgenäht.** Ist der Weg zwischen zwei Objekten höchstens
3 mm lang, setzt Ink/Stitch ohne weitere Vorgabe keinen Sprung, sondern einen
normalen Verbindungsstich [Quellcode] [5]. Bei Buchstaben und anderen eng stehenden Teilen liegt der
sichtbar auf dem Stoff, und die Maschine erkennt ihn nicht als Sprung. Das gilt
innerhalb einer Farbe und ohne Schnittbefehl oder erzwungenes Vernähen.

Abhilfe: Schnittbefehl setzen oder `min_jump_stitch_length_mm` senken (Startwert
0,5 mm). Es zählt der Wert des **vorherigen** Objekts, und der Weg muss **länger** als
der Wert sein.

**PES rechnet in 0,1 mm.** Jeder Einstich wird darauf gerundet [Quellcode] [1]. Die
Nadelbreite weicht dadurch bei waagerechten und senkrechten Spalten um höchstens
0,1 mm ab, bei schrägen um höchstens 0,14 mm. Das ist der ungünstigste Fall, nicht der
übliche, aber viel gemessen am Ziel von ±0,2 mm. Zwilling und Kalibrierung rechnen
deshalb immer mit den exportierten Koordinaten.

Außerdem schreibt der PES-Export jeden Sprung nach dem ersten mit
Schnittmarkierung [1]. Ein echter Schnittbefehl ist in der Datei danach nicht mehr
von einem Sprung zu unterscheiden.

## Formen in Sticharten übersetzen

Logos bestehen meist aus gefüllten Umrissen. In Ink/Stitch ist „Fill to Satin“ nur
halbautomatisch [6]. Vorgehen je Form:

| Form | Strategie |
|---|---|
| Linie mit fester Breite | direkt Satin |
| Balken, Rahmenseite | Satin zwischen den beiden langen Kanten |
| sehr schmale Linie | Laufstich, einfach oder dreifach |
| Verzweigung (T, L, E) | in mehrere Spalten teilen |
| große oder unregelmäßige Fläche | Füllstich |
| nicht eindeutig | Nutzer wählt in der GUI |

Füllstich ist **kein** Rückfall für schmale Buchstaben. Das
[Testmotiv](../beispiele/truestitch.svg) besteht deshalb aus Linien mit fester Breite
und dient als Referenz für die Automatik.

## Nachvollziehbarkeit

Zu jeder PES eine JSON-Datei mit gleichem Namen: Ink/Stitch-Version, Profile,
Prüfsumme der SVG, Parameter je Objekt. Sonst ist ein Stickergebnis später keiner
Einstellung zuzuordnen.

## Werkzeuge

| Aufgabe | Werkzeug |
|---|---|
| Stiche, PES | Ink/Stitch 3.3.0 (GPLv3; bei Weitergabe beachten) |
| PES lesen | pystitch (MIT), gepflegter Nachfolger von pyembroidery |
| Geometrie | Shapely |
| Scan (später) | OpenCV |
| Server | Python, FastAPI |
| Oberfläche | eine Webseite mit SVG/Canvas |

## Quellen

1. pystitch, Commit `0593ccd`:
   [PecReader.py](https://github.com/inkstitch/pystitch/blob/0593ccd8271fa565548ed38774ea9a27d598b9f3/src/pystitch/PecReader.py),
   [PecWriter.py](https://github.com/inkstitch/pystitch/blob/0593ccd8271fa565548ed38774ea9a27d598b9f3/src/pystitch/PecWriter.py)
2. Ink/Stitch v3.3.0:
   [satin_column.py](https://github.com/inkstitch/inkstitch/blob/v3.3.0/lib/elements/satin_column.py),
   [fill_stitch.py](https://github.com/inkstitch/inkstitch/blob/v3.3.0/lib/elements/fill_stitch.py),
   [output.py](https://github.com/inkstitch/inkstitch/blob/v3.3.0/lib/extensions/output.py)
3. [Embroidery Magic](https://github.com/9valleb9/embroidery-magic/tree/360489d621e4990918bfbc795ea961c953cc9c8b)
4. [Ink/Stitch, Satinspalte](https://inkstitch.org/docs/stitches/satin-column/)
5. [stitch_plan.py, v3.3.0](https://github.com/inkstitch/inkstitch/blob/v3.3.0/lib/stitch_plan/stitch_plan.py)
6. [Ink/Stitch, Satin-Werkzeuge](https://inkstitch.org/docs/satin-tools/)
