# Parameter und Prüfregeln

Ausgangslage: 40er-Polyestergarn auf Baumwolljersey mit Schneidvlies. Alle Werte
sind **[Startwert]**, auch die mit Quelle.

## Stichwerte

| Parameter | Start | Testbereich |
|---|---|---|
| Satin, Abstand Spitze zu Spitze | 0,40 mm (Ink/Stitch-Standard) | 0,35–0,48 |
| Füllstich, Reihenabstand | T-Shirt 0,30 mm, sonst 0,25; hell auf dunkel höchstens 0,25 [2] | 0,25–0,40 |
| Füllstich, max. Stichlänge | 4 mm (Ink/Stitch-Standard) | 3–4 |
| Laufstichlänge | 2 mm | 1,5–2,5 |
| Überlappung von Objekten | 0,3 mm [2] | 0,2–0,4 |
| Tempo | 500 Stiche/min | 400–600 |

Ink/Stitch misst den Satinabstand von Spitze zu Spitze, also Hin- und Rückstich
zusammen. Vor Vergleichen mit anderen Programmen die Zählweise prüfen.

## Zugkompensation

Vor der Kalibrierung gilt ein Startwert je Seite. Für breite Spalten:

| Stoff | je Seite | Quelle |
|---|---|---|
| Webstoff | 0,20 mm | [1][2] |
| T-Shirt (Jersey) | 0,35 mm | [1][2] |
| Piqué / Polo | 0,35 mm | [2] |
| Sweatshirt | 0,40 mm | [1][2] |
| nur Schrift | 0,2–0,3 mm | [1] |

Wilcom [1] sagt nicht, ob seine Werte je Seite oder gesamt gelten.

**Vorsicht bei schmalen Teilen.** Der feste Wert wirkt dort besonders stark:

| Soll | Nadelbreite bei 0,35 mm je Seite | Zuwachs |
|---:|---:|---:|
| 1,0 mm | 1,7 mm | +70 % |
| 1,5 mm | 2,2 mm | +47 % |
| 2,0 mm | 2,7 mm | +35 % |
| 4,0 mm | 4,7 mm | +18 % |

Eine Lücke von 0,8 mm zwischen zwei Spalten schrumpft in der Nadelgeometrie auf
0,1 mm. Schmale Teile bekommen deshalb weniger, mit **stufenlosem** Übergang
(Beispiel T-Shirt):

| Sollbreite | je Seite |
|---:|---:|
| bis 1,5 mm | 0,20 mm |
| 2,0 mm | 0,25 mm |
| 2,5 mm | 0,30 mm |
| ab 3,0 mm | 0,35 mm |

Ein harter Wechsel bei 2 mm würde zwei fast gleiche Striche um 0,3 mm verschieden
breit machen.

Nach der Kalibrierung ersetzt der berechnete Wert je Objekt den Startwert. Beide
werden **nie addiert**, siehe [05-digitaler-zwilling.md](05-digitaler-zwilling.md).

## Unterlage nach Spaltenbreite [3]

Maßgeblich ist die **Sollbreite vor** der Kompensation. Das ist unsere Festlegung.

| Sollbreite | Unterlage |
|---|---|
| unter 2 mm | Mittellinie, bei Bedarf mehrfach |
| ab 2 bis unter 4 mm | Kontur, 0,4–0,6 mm eingerückt |
| ab 4 mm | Kontur + Zickzack, Stichlänge begrenzen |

Die Quelle nennt 1–2, 2–3,5 und über 4 mm. Die Ränder dazwischen haben wir
festgelegt.

## Prüfregeln

Drei Klassen. Nur ein **Fehler** sperrt den Download.

### Fehler: technisch nicht ausführbar

| Regel | Grundlage |
|---|---|
| Nadelpunkte außerhalb des gewählten Rahmens, Drehung um 90° berücksichtigt | [Hersteller] |
| Muster größer als 260 × 160 mm | [Hersteller] |
| PES nicht lesbar oder weicht nach dem [normalisierten Vergleich](04-technik.md#pes-kontrolle) ab | eigene Kontrolle |
| Ein Soll-Objekt hat gar keine Stiche | eigene Kontrolle |

### Warnung: Qualitätsrisiko, im Bild markiert

| Regel | Startwert |
|---|---|
| Mehr als zwei Deckflächen übereinander | unsere Auslegung von S. 46 |
| Garn stapelt sich, **Unterlage mitgezählt** | Grenze [offen], am Testmotiv festlegen |
| Viele Einstiche fast am selben Punkt | über 3 im Umkreis von 0,2 mm, Vernähstiche ausgenommen |
| Satin zu schmal | Sollbreite unter 1,0 mm |
| Satin zu breit und ungeteilt | Nadelbreite über 7 mm |
| Kompensation schwankt entlang einer Kurve | über 0,1 mm |
| Dateiname | andere Zeichen als von Brother empfohlen |
| Einzelstich sehr lang | über 12,1 mm (Grenze von **DST**, für die 880 E nicht belegt) |
| Lücke geht zu | nach Kompensation unter 0,4 mm in der Nadelgeometrie |
| Innenraum geht zu | vorhergesagter Durchmesser unter 0,5 mm |
| Kleine Schrift | Großbuchstaben unter 5 mm |
| Muster nah am Rahmenrand | unter 3 mm |
| Sichtbarer Verbindungsstich | außerhalb der Sollfläche und länger als 1 mm |

Eine normale Satinspalte mit Unterlage hat schon mehrere Fäden übereinander. Brothers
„drei Stiche“ wörtlich zu zählen, würde deshalb ständig warnen.

Satin wird automatisch nur bis **6 mm Sollbreite** gewählt. So bleibt die Nadelbreite
auch mit Kompensation unter 7 mm.

Laufstiche haben keine Mindestbreite. Gewollte Überlappung ist keine Lücke. Regeln
gelten daher immer je Stichart und Objekt.

### Hinweis: Optimierung

- vermeidbare Farbwechsel, sofern die Lagen es erlauben
- viele Sprünge, passende Sprungstich-Einstellung
- sehr viele Stiche insgesamt (ab 25.000 [2])

## Profile

Vier getrennte Teile, damit man sie einzeln tauschen kann:

| Profil | Inhalt |
|---|---|
| Maschine | Rahmen, Formate, Grenzen |
| Material | Stoff, Vlies, Garn, Nadel, Tempo, Fülldichte, Startwerte der Kompensation |
| Digitalisierung | Satinabstand, Unterlage, Überlappung, Sticharten, Prüfregeln |
| Kalibrierung | Messwerte, gültiger Bereich, Datum |

In der GUI wählt man nur den Stoff. Die anderen Teile hängen daran.

Dateien: [../profile/](../profile/README.md). Sie sind maßgeblich, diese Seite
erklärt die Werte.

| Stoff | Vlies | Folie |
|---|---|---|
| T-Shirt | Schneidvlies | optional |
| Sweatshirt, Piqué | Schneidvlies | ja |
| Webstoff | Reißvlies | nein |

## Quellen

1. [Wilcom, Zugkompensation](https://docs.wilcom.com/embroiderystudio/26/en/OnlineHelp/Quality/underlays/Apply_automatic_pull_compensation.htm)
2. [Embroidery Magic, README und `fabrics.py`](https://github.com/9valleb9/embroidery-magic/tree/360489d621e4990918bfbc795ea961c953cc9c8b);
   laut Projekt übliche Startwerte, nicht gemessen
3. [Ink/Stitch, Unterlage](https://inkstitch.org/tutorials/underlay/)
