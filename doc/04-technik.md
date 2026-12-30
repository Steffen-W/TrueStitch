# Technik

## Überblick

```text
SVG (die Datei bleibt unverändert)
      |
      v
drawing.py    aufbereiten, Nacharbeit anwenden (rework.py), schmale Flächen in Spalten zerlegen (columns.py)
      |
      v
digitize.py   Stichart, Unterlage und Zugabe je Form  <----  Profile, Messwerte, Feineinstellungen
      |
      v
Ink/Stitch  --->  Stichplan mit Form und Lage je Stich
                     |            |             |
                     v            v             v
                 Zwilling      Hinweise       PES
              (web/twin.js)   (rules.py)        |
                                                v
                                     zurücklesen und mit dem
                                  Stichplan vergleichen (check.py)
```

Der **Stichplan** speist Vorschau, Hinweise und Zwilling. Die PES wird nur geschrieben und kontrolliert.
Aus Sicht der Leser pyembroidery/pystitch stehen darin nämlich nur Positionen, Sprünge, Farben und
Schnittmarken. Nicht enthalten sind Unterlage oder Deckstich, Satin oder Füllung und die zugehörige
Form. [Quellcode] [1]

Eine andere Stickdatei zum Vergleichen (PES, DST, EXP, JEF, VP3) zeigt die Oberfläche deshalb nur als
blaue Linien.

## Stichplan

Aufbau in [`plan.py`](../truestitch/plan.py):

| Teil | Inhalt |
|---|---|
| Form (`objects`) | Name aus der SVG, Stichart, Farbe, Sollbreite, Unterlage, Zugabe und ihre Herkunft, erwartete Abweichung |
| Farbblock (`blocks`) | Garnfarbe und Stiche in Stickreihenfolge |
| Stich | x und y in mm, Befehl, Lage, Form |
| Ausgelassenes (`skipped`) | Grund, Rat und Stelle |
| Teil (`parts`) | Umriss, Mittellinie, Spalten und Ecken für die Ansicht *Aufbau*, in Einheiten und Reihenfolge der Zeichnung |
| Nacharbeit (`edits`, `misfits`) | was von Hand festgelegt ist und was davon sich nicht umsetzen ließ |

Befehle sind `stitch`, `jump`, `trim`, `color_change` und `stop`. Lagen sind `cover` (Deckstich),
`underlay` (Unterlage), `travel` (Verbindung in einer Satinspalte) und `lock` (Vernähstich).

`pull_comp_source` ist `fallback` (geschätzt) oder `calibration` (gemessen). So ist immer klar, woher
die Zugabe stammt.

### Lagen aus Ink/Stitch

Ink/Stitch kennt die Lagen intern: Jeder Stich trägt Markierungen, zum Beispiel
`satin_column_underlay`, `satin_column_edge`, `fill_underlay` oder `fill_top`
[Quellcode, v3.3.0] [2]. Bei der PES-Ausgabe gehen sie verloren.

[`digitize.py`](../truestitch/digitize.py) ruft Ink/Stitch deshalb als Python-Code auf, Form für Form
(`element.embroider(...)`), und hängt jedem Stich den Namen der Form an. Stichplan und PES entstehen aus
demselben Durchlauf. Die [Tests](../tests/test_schnittstelle.py) sichern das ab.

- Vernähstiche kennen ihre Form nicht. Nach einem Sprung gehören sie zur folgenden, sonst zur vorherigen.
- Ein Verbindungsstich zwischen zwei Formen gehört zur folgenden.
- Endet eine Satinspalte nicht an ihrem Ende, teilt Ink/Stitch die Deckstiche und verliert
  dabei ihre Markierung. TrueStitch setzt sie wieder, die Stiche bleiben gleich.
- In solchen Spalten liegt ein Teil der Deckstiche **vor** der restlichen Unterlage.
- Für die Breite zählen nur Stiche der Lage `cover`.

Formen einzeln oder ohne Unterlage zu berechnen, ergäbe andere Stiche: Start- und Endpunkte hängen von
den Nachbarn und der Unterlage ab.

## Winkel

| Winkel | Zählung |
|---|---|
| Richtung der Reihen in Flächen | 0° waagerecht, gegen den Uhrzeigersinn, wie auf dem Bildschirm |
| Linie zum Maschenlauf (`column_to_grain_deg`) | 0° senkrecht, 90° waagerecht |

Der Maschenlauf ist immer senkrecht angenommen, also von oben nach unten. Bei einer gebogenen Linie gilt
der über ihre Länge gemittelte Winkel. Schrägen nach links und nach rechts zählen gleich, das ist eine
**Annahme**. Wer das Motiv an der Maschine dreht, muss den Stoff mitdrehen. Daran erinnert der
Stickzettel.

## Umgang mit fremden SVGs

[`drawing.py`](../truestitch/drawing.py) bereitet jede SVG auf, bevor Ink/Stitch sie sieht. Es
formt um, ohne dass sich das Bild ändert. Was nicht geht, fehlt in der Stickerei, der Rest wird trotzdem
gestickt. Der Hinweis dazu nennt Grund, Rat und, wenn bekannt, die Stelle:

| In der SVG | Ink/Stitch 3.3.0 allein | TrueStitch |
|---|---|---|
| eigene Ink/Stitch-Einstellungen | verfälschen die Werte aus den Profilen | entfernt, außer Schnitt und Halt |
| Satinlinie aus mehreren Stücken | hält sie für die Kanten einer breiten Spalte | teilt sie |
| überlappende Teile einer Fläche | macht daraus Löcher | beachtet die Füllregel |
| Farben mit Prozent, Deckkraft 0, Maße in Prozent | falsche Farbe oder Größe | umgerechnet |
| runde oder überstehende Linienenden | übergeht sie | ebenso, die Linie endet gerade; zu sehen unter *Fehlende Stellen* |
| Linie fast ohne Länge mit runden Enden (Punkt in Icons) | rechnet minutenlang | wird ein gefüllter Kreis |
| Beschneidung in einer verschobenen Gruppe | liegt an der falschen Stelle | an die richtige gesetzt |
| Beschneidung mit offenem Dreieck | übergeht sie | geschlossen |
| Beschneidung, die selbst beschnitten ist | übergeht die innere | ausgelassen |
| Maske, Filter, Strichelung, Pfeilspitze, beschnittener Satin | übergeht sie | ausgelassen |
| ungleichmäßig skalierte Linie | mittelt die Breite | ausgelassen |
| Text, Foto, Klon, Verlauf | je nach Fall übergangen | ausgelassen |
| verzerrte oder abgeschnittene Seite (`preserveAspectRatio`) | falsche Lage | Abbruch, betrifft das ganze Motiv |

Ebenfalls ausgelassen werden Formen mit Füllung **und** Kontur, Linien über 6 mm, fertige Satinspalten aus
Ink/Stitch und alles, was zum Sticken zu klein ist. Unsichtbares fehlt ohne Hinweis. Bleibt gar nichts
übrig, bricht TrueStitch mit dem Grund ab.

Dateien über 20 MB lehnt der Server ab. Eine Grenze für die Zahl der Formen gibt es nicht, lange
Berechnungen lassen sich in der Oberfläche abbrechen.

## Schmale Flächen als Satin

Logos und Schriften bestehen meist aus gefüllten Umrissen. In Ink/Stitch ist „Fill to Satin“ nur
halbautomatisch [6]. TrueStitch erledigt das in [`columns.py`](../truestitch/columns.py) selbst, einzeln
für jeden zusammenhängenden Teil einer Fläche:

1. Mittellinie aus einem Voronoi-Diagramm des Umrisses. Äste, die nur in eine Ecke laufen, fallen weg.
2. An Ecken und Kreuzungen trennen, denn dort hat ein Strich keine eindeutige Breite.
3. Striche verlängern und verbinden: Was geradeaus geht, läuft durch, der Rest stößt an. An einer Ecke läuft die
   Naht herum, solange der schräge Stich in die Spitze höchstens 6 mm lang wird. Das reicht bei einem Knick von 60°
   bis 5,2 mm Strichbreite, bei 90° bis 4,2 mm, bei 120° bis 3 mm und bei 140° bis 2 mm. Die Stiche drehen sich davor
   und danach gleichmäßig. Breitere und spitzere Ecken teilt TrueStitch: Ein Strich reicht bis außen, der andere
   stößt an. Passen die Spalten mit durchlaufenden Ecken nicht zur Form, versucht es alle geteilt.
4. **Prüfen, welcher Stich besser passt.** Was den Spalten fehlt und was übersteht, darf zusammen höchstens
   5 % der Form ausmachen, und keine Lücke darf länger sein als das 1,5-Fache der Strichbreite. Sonst bleibt
   sie eine Fläche.
5. Enden 0,2 mm vor dem Umriss setzen, denn der letzte Faden ragt um seine halbe Dicke darüber hinaus, und die
   PES rundet. Endet ein Strich gerade, liegt der letzte Stich genau an dieser Kante, auch wenn sie schräg ist.
   Die Stiche davor drehen sich auf einem kurzen Stück dorthin.

**Ganz feine Formen** werden ein Laufstich auf der Mittellinie, ein Zug durch die ganze Form. Er läuft jeden
Strich einmal hin und einmal zurück, deshalb braucht er keinen Sprung und ist überall gleich dick. Das gilt immer
für die ganze zusammenhängende Form: im Mittel unter 0,5 mm breit, oder unter 1 mm, wenn Satin nicht passt. Als
Füllstich liefen solche Buchstaben zu. Nur Punkte und Reste unter 0,05 mm Breite bleiben Flächen.

Der Füllstich deckt eine Form fast immer genauer ab, schmale Buchstaben sehen damit aber stufig aus. Deshalb
gewinnt nicht der genauere Stich, sondern Satin, sobald er genau genug ist. Nach oben gilt dieselbe Grenze wie
bei Linien, genau 6 mm werden noch Satin. Nach unten reicht er bis 0,5 mm statt 1 mm: Mit der Zugabe für den
Stoff ist die Naht dann rund 0,9 mm breit, ein Laufstich wirkte neben kräftigeren Buchstaben zu dünn. Einzelne
Querstriche dürfen noch dünner sein, damit nicht der ganze Buchstabe an ihnen scheitert. `satin_from_share` (0,5
der Laufstichgrenze) und die 5 % stehen unter `narrow_area` in
[`standard.json`](../profile/digitalisierung/standard.json). Kreise mit kleinem Loch bleiben Flächen, denn alle
Stiche träfen sich dort in der Mitte. Formen, die allein schon größer sind als das größte Muster der Maschine,
werden gar nicht erst zerlegt.

Gemessen an 62 Zeichen (A–Z, a–z, 0–9) je Schrift [Messwert, 29.12.2026]: Bei sieben Schriften ohne Serifen
wurden mit 0,6 bis 3 mm breiten Strichen je Breite 417 bis 426 von 434 vollständig zu Satin, mit 0,4 mm 420 zu
Laufstich. Bei einer mit Serifen waren es 54 bis 58 von 62. Am häufigsten bleiben Punkte auf i und j sowie
fettes a, g und m Flächen, beide Stiche mischen sich dann in einem Wort. Je Zeichen dauert das 10 bis 25 ms.
Beschnittene Flächen und die Testplatten bleiben unverändert.

## Nacharbeit

Was in der Ansicht *Aufbau* geändert ist, steht als Liste in der SVG selbst ([`edits.py`](../truestitch/edits.py)). So
bleibt es bei jeder Breite und beim Weitergeben erhalten, und Oberfläche, Kommandozeile und Texteditor benutzen
dasselbe. Andere Programme lassen den Eintrag in Ruhe:

```xml
<metadata><nacharbeit xmlns="urn:truestitch">[
  {"form": "wort", "cut": [[12.5, 4], [14, 9.2]]},
  {"form": "wort", "at": [13, 6], "stitch": "fill", "angle_deg": 45},
  {"form": "wort", "at": [20, 5], "corner": "joined"}
]</nacharbeit></metadata>
```

| Eintrag | Wirkung |
|---|---|
| `cut` | schneidet eine Fläche zwischen zwei Punkten an ihrem Rand durch |
| `stitch` | `satin`, `running` (Linie), `fill` (Fläche) oder `skip` (weglassen), sonst automatisch |
| `angle_deg` | Richtung der Reihen einer Fläche |
| `corner` | `joined`: Die Naht läuft um die Ecke herum, `split`: Sie setzt dort neu an |

- Punkte zählen in Einheiten der SVG. `form` ist die `id` oder ohne sie die Stelle in der Zeichnung, zum Beispiel
  `form3`. `at` ist irgendein Punkt im gemeinten Teil.
- Die Einträge gelten der Reihe nach. Eine Stichart von vor einem Schnitt behalten deshalb beide Teile.
- Getrennte Teile reichen je 0,3 mm über den Schnitt, sonst klaffte dort eine Lücke. Trennt ein Schnitt nichts, wie
  bei einem Ring, setzt die Naht dort nur neu an.
- Von Hand gewählter Satin darf breiter und ungenauer sein, bis 9 mm im Mittel und 30 % Abweichung.
- Was nicht mehr zur Zeichnung passt oder nicht geht, meldet ein Hinweis, der Rest gilt.

## Reihenfolge

[`order.py`](../truestitch/order.py) ordnet die Formen vor dem Sticken:

1. **Das Bild bleibt gleich.** Was sich überdeckt oder weniger als 0,5 mm Abstand hat, behält seine
   Reihenfolge, auch über Farben hinweg. Über einen Schnitt oder Halt aus der SVG wandert nichts. Nur Teile
   derselben gezeichneten Form sind untereinander frei, denn sie haben eine Farbe und in der Zeichnung keine
   Reihenfolge.
2. **Gleiche Farben zusammen.** Jede Form kommt in den frühesten Farbblock, der das erlaubt. Es werden nie
   mehr Blöcke als in der Zeichnung.
3. **Kurze Sprünge.** Im Block werden Formen, ganze Buchstaben und Abschnitte so lange versetzt oder
   umgedreht, bis der Weg nicht mehr kürzer wird. Ein Laufstich beginnt dabei an dem Ende, das besser liegt.
   Um in der Reihenfolge der Zeichnung zu bleiben, darf jeder Übergang 2 mm länger sein. So entstehen Zeilen
   am Stück, abwechselnd vorwärts und rückwärts.

Das Ergebnis ist nicht immer der kürzeste Weg, aber nah daran. Summe aller Sprünge [Messwert, 29.12.2026]:

| Motiv | in Reihenfolge der Zeichnung | geordnet |
|---|---|---|
| Testmotiv | 61 mm | 46 mm |
| drei Zeilen Schrift, 24 mm hoch | 257 mm | 135 mm |
| Wort mit Serifen, 26 mm hoch | 107 mm | 51 mm |
| 96 kleine Formen, zufällig gezeichnet | 5374 mm | 578 mm |

Für 500 Formen einer Farbe dauert das rund 0,2 s. Mehr als 1000 je Block werden in Gruppen geordnet. Die
Testplatten bleiben unverändert.

## Werte für Ink/Stitch

Die wichtigsten Attribute (`inkstitch:`) je Form. Ein – heißt: TrueStitch setzt nichts, es bleibt beim
Standard. Die Zahlen gelten für das T-Shirt ohne Messwerte und Feineinstellungen.

### Füllstich

| Attribut | Einheit | Standard | TrueStitch |
|---|---|---|---|
| `row_spacing_mm` | mm | 0,25 | 0,25, je nach Stoff |
| `max_stitch_length_mm` | mm | 4,0 | 4,0 |
| `angle` | Grad | 0 | 0 |
| `pull_compensation_mm` | mm je Seite | 0 | berechnet, siehe unten |
| `fill_underlay` | an/aus | an | an |
| `fill_underlay_row_spacing_mm` | mm | 3 × Reihenabstand | – |
| `fill_underlay_inset_mm` | mm je Seite | 0 | 0,4, sonst schaut die Unterlage am Rand hervor |

Sobald eine Kompensation gesetzt ist, legt Ink/Stitch 3.3.0 zusätzlich einen Rand von 0,4 Reihenabständen
um jede Reihe und rundet die Reihenenden. TrueStitch ersetzt diesen Schritt: Jede Reihe wird genau um die Zugabe
länger, und der Rand bleibt so gerade wie in der Vorlage.

### Satin

| Attribut | Einheit | Standard | TrueStitch |
|---|---|---|---|
| `zigzag_spacing_mm` | mm, Spitze zu Spitze | 0,4 | 0,4 |
| `pull_compensation_mm` | mm je Seite | 0 | berechnet |
| `push_compensation_mm` | mm je Seite | 0 | – |
| `max_stitch_length_mm` | mm | keiner, also keine Teilung | – |
| `short_stitch_distance_mm` | mm | 0,25 | 0,25 |
| `short_stitch_inset` | % | 15 | 20 und 40 im Wechsel, damit sich die Einstiche in engen Kurven verteilen |
| `center_walk_underlay_repeats` | Anzahl | 2 | – |
| `contour_underlay_inset_mm` | mm je Seite | 0,4 | 0,4 |
| `zigzag_underlay_spacing_mm` | mm | 3 | 3 |
| `zigzag_underlay_max_stitch_length_mm` | mm | keiner | 4 |

Aus einer Linie macht Ink/Stitch selbst eine Spalte. Bei einer zerlegten Fläche gibt TrueStitch beide
Kanten mit gleich vielen, paarweise passenden Punkten vor [4].

### Laufstich und Sprünge

Linien unter 1 mm werden ein einfacher Laufstich mit 2 mm Stichlänge. `running_stitch_tolerance_mm` ist 0,05
statt 0,1, damit enge Bögen kleiner Buchstaben rund bleiben.

**Kurze Lücken.** Ist der Weg zwischen zwei Formen höchstens 3 mm lang, setzt Ink/Stitch ohne weitere Vorgabe
keinen Sprung, sondern einen normalen Verbindungsstich [Quellcode] [5]. Zwischen Buchstaben läge der sichtbar
auf dem Stoff. TrueStitch setzt `min_jump_stitch_length_mm` deshalb auf 0,5 mm: Erst wenn der Weg **länger**
ist, wird gesprungen. Es zählt der Wert der **vorherigen** Form. Von der Unterlage zur Decklage derselben Fläche
geht es bis 2 mm ohne Sprung, denn diesen Weg verdeckt die Decklage.

## PES-Kontrolle

**PES rechnet in 0,1 mm.** Jeder Einstich wird darauf gerundet [Quellcode] [1]. Die
Nadelbreite weicht dadurch bei waagerechten und senkrechten Linien um höchstens
0,1 mm ab, bei schrägen um höchstens 0,14 mm. Das ist der ungünstigste Fall, nicht der
übliche, aber viel gemessen am Ziel von ±0,2 mm. Die Fehler summieren sich nicht, weil der Export von der
gerundeten Position aus weiterrechnet [1]. Zwilling und Hinweise rechnen mit dem ungerundeten Stichplan.

Stichplan und zurückgelesene PES sind nie Zeile für Zeile gleich. Der Export
verschiebt den Ursprung, rundet, ergänzt Nullstiche und kodiert Sprünge um. Außerdem versieht er jeden Sprung
nach dem ersten mit einer Schnittmarke [1], ein echter Schnittbefehl ist danach nicht mehr zu
unterscheiden. [`check.py`](../truestitch/check.py) bringt deshalb beide Seiten erst auf dieselbe Form:
gleicher Ursprung, keine Nullbewegungen, aufeinanderfolgende Sprünge zusammengefasst. Dann vergleicht es:

| Eigenschaft | Erwartung |
|---|---|
| Einstiche | gleiche Reihenfolge und Anzahl, je Achse höchstens 0,06 mm Abweichung |
| Farbwechsel und Halte | gleiche Reihenfolge an denselben Stellen; ein Halt direkt vor einem Farbwechsel oder am Ende entfällt vorher, dort hält die Maschine ohnehin |
| Garnfarben | je Block die Farbe, die der Export aus der Brother-Garnpalette wählt |
| Sprünge | an denselben Stellen, Schnittmarken nicht einzeln verglichen |
| Stickfeld | aus allen Bewegungen, auch Sprüngen: gleich groß wie im Stichplan |

Die Farben in der Datei weichen vom Entwurf ab, denn PES kennt nur 64 Garnfarben. Mehr verschiedene lehnt
TrueStitch ab. Eine vorhandene Datei wird erst ersetzt, wenn die neue die Kontrolle bestanden hat.

Belegt ist damit, dass die Datei dem Plan entspricht. Wie sie auf Stoff aussieht, zeigt erst das Sticken.

## Ink/Stitch

Fest verwendet wird Version **3.3.0** (31.07.2026) mit pystitch 1.0.0, wie in der `uv.lock` von
Ink/Stitch. Alle Angaben hier stammen aus diesem Stand. Mit Python 3.12 bis 3.15 und numpy 2.2.6 und 2.6.0
entstand dieselbe PES [Messwert, 28.12.2026].

TrueStitch lädt Ink/Stitch und `inkex` beim ersten Start mit Prüfsumme herunter
([`download.py`](../truestitch/download.py)) und benutzt den Quellcode direkt, ohne Inkscape und ohne
Anzeige. wxPython entfällt, weil nur die Fenster von Ink/Stitch es benutzen. Eine vorhandene
Ink/Stitch-Installation bleibt unberührt. Alles dafür Nötige steht in
[`inkstitch.py`](../truestitch/inkstitch.py).

In der aufbereiteten SVG steht `inkstitch_svg_version` = 4. Sonst behandelt Ink/Stitch 3.x sie als alte
Datei und schreibt Parameter um [3].

### Laufzeit

| Motiv | Zeit | Gemessen |
|---|---|---|
| Testmotiv | 0,2 s, dazu einmalig 0,2 s zum Laden | 28.12.2026 |
| gefüllter Kreis, 50 mm | 0,8 s | 29.12.2026 |
| gefüllter Kreis, 100 mm | 2,7 s | 29.12.2026 |
| gefüllte Ellipse, 248 × 148 mm | 11 s | 29.12.2026 |

Ohne Eingriff braucht Ink/Stitch für den Kreis mit 100 mm 19,7 s [Messwert, 28.12.2026]. Fast die ganze Zeit
steckt in wenigen Hilfsfunktionen, die für jeden Punkt oder Weg den ganzen Rand neu ablaufen. TrueStitch
ersetzt sie in [`inkstitch.py`](../truestitch/inkstitch.py) durch gleichwertige, bei gleichen Stichen.

Gemerkt wird nur im Arbeitsspeicher:

- **Die letzten acht Ergebnisse** behält der Server. Zurück zu einer früheren Breite oder einem früheren Stoff
  geht es ohne neue Berechnung.
- **Die Formen des letzten Motivs** behält der Rechenprozess. Nach einer Änderung rechnet er nur Formen neu, die
  sie betrifft. Dazu gehören oft auch die folgenden, denn wo eine Form beginnt, hängt vom Ende der vorherigen ab.
  Eine neue Breite ändert jede Form.

### Rechenprozess

Der Server rechnet nicht selbst, sondern in einem eigenen Prozess
([`worker.py`](../truestitch/worker.py)). Die Oberfläche antwortet so immer, veraltete
Berechnungen werden abgebrochen, und ein Absturz von Ink/Stitch beendet TrueStitch nicht.

- **Threads bringen nichts:** vier gleiche Aufträge nacheinander 18,7 s, mit vier Threads
  17,2 s, mit vier Prozessen 6,0 s [Messwert, 28.12.2026].
- **Ein Motiv auf mehrere Prozesse zu verteilen geht nicht ohne Weiteres:** Wo eine Form
  beginnt, hängt vom Ende der vorherigen ab.

### Kommandozeile und offene Seiten

Läuft die Oberfläche, rechnet die Kommandozeile nicht selbst, sondern schickt ihren Auftrag an denselben Server
([`command.py`](../truestitch/command.py)). Offene Seiten fragen dort laufend nach Neuem. Der Server antwortet erst, wenn
es etwas gibt, spätestens nach 25 s ([`live.py`](../truestitch/live.py)). Sie zeigen dann die fertige Antwort, ohne noch
einmal zu rechnen.

- Beide Seiten vergleichen vorher Version und Quellcode. Weichen sie ab, rechnet die Kommandozeile selbst und sagt es.
- Der Server nimmt Aufträge und Messwerte nur von der eigenen Seite und von Programmen auf diesem Rechner an. Schickt
  der Browser eine fremde Herkunft mit (`Origin`), lehnt er ab. Sonst könnte jede offene Webseite Aufträge abgeben.
- Das PNG zeichnet [`picture.py`](../truestitch/picture.py) ohne Browser. Es ist einfacher als das
  [Garnbild](05-digitaler-zwilling.md) der Oberfläche, rechnet aber mit demselben Verzug.
- Beim Kalibrieren rechnet und speichert die Kommandozeile immer selbst, in denselben Dateien wie die Oberfläche. Was als
  Nächstes zu tun ist, entscheidet für beide [`guide.py`](../truestitch/guide.py).

## Nachvollziehbarkeit

Was eine PES nicht enthält, hält in der Oberfläche der Stickzettel fest: Rahmen, Material und Garnfolge. Auf der
[Kommandozeile](06-oberflaeche.md#kommandozeile) nennt `--json` Stoff, geltende Einstellungen, Stand der Messwerte,
Hinweise, Formen und Nacharbeit.

[`beispiele/projekt.json`](../beispiele/projekt.json) ist ein früher Entwurf. TrueStitch liest und schreibt
dieses Format nicht.

## Fertiges Programm

[`truestitch.spec`](../truestitch.spec) packt mit PyInstaller alles in eine Datei, samt Python und
Ink/Stitch. GitHub baut sie für Windows, Linux und Mac und probiert sie dort aus
([`programm.yml`](../.github/workflows/programm.yml)). Jeder Push auf
`master` ersetzt die [Vorabversion](https://github.com/Steffen-W/TrueStitch/releases/tag/vorab). Ein Tag wie `v0.1.0`
hängt die Programme an das Release mit diesem Namen und legt es an, falls es noch fehlt. Beides geschieht nur, wenn
alle Tests bestehen. Auf dem eigenen Rechner:

```sh
uv run --group programm pyinstaller truestitch.spec
```

Die [Tests](../.github/workflows/test.yml) laufen bei jedem Push unter Linux mit Python 3.12 bis 3.14, unter
Windows und auf dem Mac mit 3.13. Mit `pre-commit` laufen sie auch vor jedem
Commit auf dem eigenen Rechner.

## Werkzeuge

| Aufgabe | Werkzeug |
|---|---|
| Stiche, PES schreiben | Ink/Stitch 3.3.0 (GPLv3, bei Weitergabe beachten) |
| Stickdateien lesen | pystitch (MIT), gepflegter Nachfolger von pyembroidery |
| Geometrie | Shapely, NumPy |
| Server | Python, FastAPI, Uvicorn; nur vom eigenen Rechner erreichbar |
| Oberfläche | eine Webseite mit SVG und Canvas, ohne weitere Bibliotheken |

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
