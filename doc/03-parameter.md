# Parameter und Prüfregeln

Ausgangslage: 40er-Polyestergarn auf Baumwolljersey mit Schneidvlies. Alle Werte
sind **[Startwert]**, auch die mit Quelle. Maßgeblich sind die Dateien in
[../profile/](../profile/README.md), diese Seite erklärt sie.

## Stichwerte

| Parameter | Wert | Sinnvoller Bereich |
|---|---|---|
| Satin, Abstand Spitze zu Spitze | 0,40 mm (Ink/Stitch-Standard) | 0,35–0,48 |
| Füllstich, Reihenabstand | 0,25 mm [2] | 0,20–0,40 |
| Füllstich, max. Stichlänge | 4 mm (Ink/Stitch-Standard) | 3–4 |
| Laufstichlänge | 2 mm | 1,5–2,5 |
| Tempo | 500 Stiche/min, steht auf dem Stickzettel | 400–600 |

Ink/Stitch misst den Satinabstand von Spitze zu Spitze, also Hin- und Rückstich
zusammen. Vor Vergleichen mit anderen Programmen die Zählweise prüfen.

Beim Füllstich zählt dagegen jede Reihe einzeln. Rechnerisch schließt eine Fläche mit 40er-Garn erst bei 0,20 mm
ganz. Für helles Garn auf dunklem Stoff lohnt sich deshalb *Dicht*, der Stoff verzieht sich dabei aber stärker.

| Deckung der Flächen | Reihenabstand | bei 0,25 mm |
|---|---|---|
| Leicht | 1,2 × Wert des Stoffs | 0,30 mm |
| Normal | Wert des Stoffs, geschätzt oder abgelesen | 0,25 mm |
| Dicht | 0,8 × Wert des Stoffs | 0,20 mm |

Satin deckt durch Hin- und Rückstich schon und ändert sich dabei nicht.

Satinabstand, Reihenabstand und die kleinste Satinbreite ersetzt die
[Kalibrierung](09-kalibrieren.md) durch abgelesene Werte. Alles außer dem Tempo lässt sich unter
*Feineinstellungen* ändern.

## Stichart nach Breite

| In der Zeichnung | Stichart |
|---|---|
| Linie unter 1 mm | Laufstich |
| Linie von 1 bis 6 mm | Satin |
| Linie über 6 mm | wird ausgelassen und gemeldet, bitte als Fläche zeichnen |
| Fläche mit Strichen unter 0,5 mm, zum Beispiel sehr kleine Schrift | [Laufstich auf der Mittellinie](04-technik.md#schmale-flächen-als-satin) |
| Fläche mit Strichen von 0,5 bis 6 mm, zum Beispiel ein Buchstabe | Satin, wenn er die Form [gut genug trifft](04-technik.md#schmale-flächen-als-satin) |
| jede andere Fläche | Füllstich |

Bei höchstens 6 mm Sollbreite bleibt die Nadelbreite auch mit Zugabe unter 7 mm.

## Zugkompensation

Der Faden zieht den Stoff zusammen, deshalb wird breiter gestickt als gezeichnet. In der Oberfläche
heißt das *Zugabe*. Ohne Kalibrierung gilt ein Startwert je Seite. Für breite Linien und für Flächen:

| Stoff | je Seite | Quelle |
|---|---|---|
| Webstoff | 0,20 mm | [1][2] |
| T-Shirt (Jersey) | 0,35 mm | [1][2] |
| Piqué / Polo | 0,35 mm | [2] |
| Sweatshirt | 0,40 mm | [1][2] |

Wilcom [1] sagt nicht, ob seine Werte je Seite oder gesamt gelten.

**Schmale Linien bekommen weniger.** Ein fester Wert würde dort besonders stark wirken:

| Soll | Nadelbreite bei 0,35 mm je Seite | Zuwachs |
|---:|---:|---:|
| 1,0 mm | 1,7 mm | +70 % |
| 1,5 mm | 2,2 mm | +47 % |
| 2,0 mm | 2,7 mm | +35 % |
| 4,0 mm | 4,7 mm | +18 % |

Eine Lücke von 0,8 mm zwischen zwei Linien schrumpfte in der Nadelgeometrie auf 0,1 mm. Der Übergang
ist **stufenlos**, sonst würden zwei fast gleiche Striche deutlich verschieden breit. Beispiel T-Shirt:

| Sollbreite | je Seite |
|---:|---:|
| bis 1,5 mm | 0,20 mm |
| 2,0 mm | 0,25 mm |
| 2,5 mm | 0,30 mm |
| ab 3,0 mm | 0,35 mm |

Mit Messwerten ersetzt der berechnete Wert je Form den Startwert. Beide werden **nie addiert**, siehe
[05-digitaler-zwilling.md](05-digitaler-zwilling.md#rückrechnung).

## Unterlage nach Linienbreite [3]

Maßgeblich ist die **Sollbreite vor** der Zugabe. Das ist unsere Festlegung.

| Sollbreite | Unterlage |
|---|---|
| unter 2 mm | Mittellinie, hin und zurück |
| ab 2 bis unter 4 mm | Kontur, 0,4 mm eingerückt |
| ab 4 mm | Kontur + Zickzack, Stiche höchstens 4 mm lang |

Die Quelle nennt 1–2, 2–3,5 und über 4 mm. Die Ränder dazwischen haben wir
festgelegt. Flächen bekommen die Füllunterlage von Ink/Stitch.

## Prüfregeln

### Fehler: keine Datei

Dann gibt es nichts herunterzuladen, und die Meldung nennt den Grund:

- Das Motiv samt Sprüngen ist größer als 260 × 160 mm, auch um 90° gedreht. [Hersteller]
- Die PES weicht beim [Vergleich](04-technik.md#pes-kontrolle) vom Stichplan ab.
- Das Motiv hat mehr als 64 Farben.
- Die SVG ist unlesbar oder [verzerrt](04-technik.md#umgang-mit-fremden-svgs), oder es bleibt nichts
  Stickbares übrig.

### Hinweise: der Download bleibt möglich

[`rules.py`](../truestitch/rules.py) prüft den fertigen Stichplan, nicht die Zeichnung. Die Grenzwerte
stehen in [`pruefregeln.json`](../profile/digitalisierung/pruefregeln.json), `null` schaltet eine Regel
aus, bei `penetrations` auch einer der beiden Werte darin. Die Oberfläche zeigt die Hinweise in dieser Reihenfolge, je Regel höchstens einen:

| Hinweis | Grenze |
|---|---|
| Motiv nah am Rand des Rahmens | in keinem vorhandenen Rahmen bleiben ringsum 3 mm frei |
| Teil fehlt in der Stickerei | je Grund ein Hinweis |
| Einzelstich sehr lang | über 12,1 mm (Grenze von **DST**, für die 880 E nicht belegt) |
| Satin sehr breit | Nadelbreite über 7 mm |
| Viele Einstiche fast am selben Punkt | über 3 im Umkreis von 0,2 mm, nur Deckstiche einer Satinlinie |
| Lücke geht zu | unter 0,4 mm in der Nadelgeometrie, in der Vorlage aber vorhanden. Berühren sich zwei schmale Flächen nur in einem Punkt, kommt der Hinweis auch |
| Mehr als zwei Formen übereinander | erst ab 3 mm Breite; unsere Auslegung von Handbuch S. 46 |
| Offen laufender Faden | außerhalb der gestickten Flächen und länger als 1 mm |
| Sehr viele Stiche | über 25.000 [2] |
| Nicht alles geprüft | eine Form oder Regel ließ sich nicht berechnen. Fehlt eine Form, entfallen die Regeln zu Lücken und offenen Fäden |

Im Zweifel schweigt eine Regel, denn ein Fehlalarm schadet mehr als ein fehlender Hinweis. Deshalb zählt
auch die Unterlage nicht als Lage: Eine normale Satinlinie hat schon mehrere Fäden übereinander.
Brothers „drei Stiche“ wörtlich zu zählen, würde ständig warnen. Testplatten werden nicht geprüft.

Beim Herunterladen ersetzt die Oberfläche Zeichen im Dateinamen, die Brother nicht empfiehlt.

## Profile

| Profil | Inhalt |
|---|---|
| Maschine | Rahmen, größtes Muster |
| Material | Stoff, Vlies, Garn, Nadel, Tempo, Fülldichte, Startwerte der Zugabe |
| Digitalisierung | Satinabstand, Unterlage, Sticharten, Prüfregeln |
| Kalibrierung | Ablesungen, Bedingungen, Datum |

In der Oberfläche wählt man nur den Stoff. Die anderen Teile hängen daran.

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
