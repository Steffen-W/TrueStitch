# Digitaler Zwilling

Der Zwilling zeigt vor dem Sticken, wie das Ergebnis voraussichtlich aussieht und wo es von der Vorlage
abweicht. Er ist eine Rechnung, kein Beweis: Mit einem echten Stickergebnis wurde er noch nicht verglichen.

## Was zu sehen ist

Alles liegt in denselben mm-Koordinaten übereinander:

| Ansicht | Zeigt | Beruht auf |
|---|---|---|
| Vorlage | die SVG in Endgröße | der Datei |
| *Stiche* | Deckstiche, auf Wunsch Unterlage und Einstiche | dem Stichplan, also genau dem, was die Nadel tut |
| *Garn* | das voraussichtliche Ergebnis auf dem Stoff | Stichplan und Verzug, geschätzt oder gemessen |
| *Fehlende Stellen* | rot: Teile der Vorlage, die voraussichtlich kein Faden bedeckt | wie *Garn* |

*Stiche* zeigt, ob eine Linie schon in der Stickdatei zu schmal ist oder erst auf dem Stoff schmaler
wird. Die Stiche *sollen* breiter sein als die Vorlage, denn der Faden zieht den Stoff zusammen.

Worauf der Verzug beruht, steht unter dem Stoff: „Geschätzte Werte“, „Zum Teil gemessen“ oder „Mit
Messwerten vom …“.

## So ist er umgesetzt

Die Ansicht *Garn* zeichnet jeden Faden 0,25 mm breit auf dem Stoff, in Stickreihenfolge und mit
Glanz je nach Richtung ([twin.js](../truestitch/web/twin.js)). Die Einstiche wandern vorher so weit
nach innen, wie es die Abweichung aus dem Modell unten verlangt:

```text
weg je Seite = (garnbreite - abweichung) / 2
```

Ohne Messwerte gilt als Abweichung die geschätzte Zugabe mit umgekehrtem Vorzeichen. Dann zeigt das Bild
immer die Sollbreite. Aufschlussreich ist der Regler *Stoffzug*: Er rechnet mit 0 bis 200 % des
Verzugs und zeigt, welche Linien und Lücken empfindlich sind.

*Fehlende Stellen* rechnet mit demselben Verzug. Jeder Faden zählt dort 0,5 mm breit, auch die
Unterlage. Das ist mehr als in Wirklichkeit, sonst gälte der normale Abstand der Satinstiche am Rand als Lücke. Ob der
Stoff zwischen den Reihen durchscheint, zeigt deshalb nur die Ansicht *Garn*.

Die Fadenbreite ist geschätzt: 40er-Polyestergarn wiegt 27 g je 1000 m. Rund wäre es etwa 0,2 mm dick, gespannt auf
dem Stoff liegt es etwas breiter. Ein freiliegender Faden auf einem Foto der ersten Stickerei maß höchstens 0,33 mm.

## Rechenmodell

Gerechnet wird **je Satinlinie**, nicht je Stich:

```text
abweichung = b_ist - b_nadel
b_ist      = b_nadel + abweichung(b_nadel, winkel, unterlage)
```

- `b_nadel`: Abstand der beiden Einstichreihen, quer zur Linie
- `b_ist`: sichtbare Breite auf dem Stoff
- `winkel`: Linie zum Maschenlauf, 0–90°, siehe [04-technik.md](04-technik.md#winkel)
- `unterlage`: die tatsächlich verwendete, eigene Messwerte je Art
- `abweichung`: Messwerte, zwischen Breiten und Winkeln linear interpoliert, **nie
  zwischen Unterlagen**

Die Unterlage richtet sich nach der Sollbreite, die Abweichung nach der größeren Nadelbreite. Ohne
getrennte Messwerte würde an den Übergängen mit der falschen Unterlage gerechnet.

Die Abweichung enthält alles zusammen: Garnbreite, Zug und Einsinken. Aus der
Breite allein lassen sich diese Anteile nicht trennen, denn 0,4 mm Garn mit
0,3 mm Zug je Seite ergibt dasselbe wie 0,2 mm Garn mit 0,2 mm Zug. Für die
Korrektur ist die Trennung auch nicht nötig.

### Was es nicht abdeckt

| Element | Verhalten |
|---|---|
| Flächen | ein Wert für alle Größen |
| Laufstich | wird ohne Verzug gezeichnet |
| Linienenden (Push), Ecken, Verzweigungen | Verzug quer zur Stichrichtung fehlt |
| Breite außerhalb der Messwerte | es gilt die Abweichung am Rand |
| gebogene Linien | eine Zugabe für die ganze Linie, nach dem mittleren Winkel |
| Nachbarn und Reihenfolge | gegenseitiger Zug fehlt |
| Stoff und Garn | keine Falten, kein zur Seite gedrücktes Garn; Glanz und Schatten nach Augenmaß |

## Rückrechnung

Gesucht ist die Nadelbreite, die das Soll ergibt:

```text
b_nadel + abweichung(b_nadel, winkel, unterlage) = b_soll
kompensation je Seite = (b_nadel - b_soll) / 2
```

1. Dieser Wert geht als `pull_compensation_mm` an Ink/Stitch und **ersetzt** den Startwert des Stoffs.
   Nur eine Eingabe unter *Feineinstellungen* (*Alles breiter oder schmaler*) kommt noch hinzu.
2. Die gezeichnete Linie bleibt auf Sollbreite. Sonst würde doppelt korrigiert.
3. Danach wird geprüft, ob Lücken zugehen, siehe [03-parameter.md](03-parameter.md#prüfregeln).
4. Mehr Nadelbreite muss mehr Ist-Breite ergeben. Ablesungen, die dem widersprechen, nimmt TrueStitch
   nicht an.

Beispiel mit **erfundenen** Zahlen: Soll 1,5 mm, Abweichung −0,2 mm. Dann ist die
Nadelbreite 1,7 mm und die Kompensation 0,1 mm je Seite.

**Kein Beweis:** Rechnet man das Ergebnis wieder vorwärts, kommt zwangsläufig das
Soll heraus. Das prüft nur die Programmierung. Ob die Vorhersage stimmt, zeigt nur
ein neuer Stickversuch.

## Messwerte

Sie stammen aus drei Testplatten, abgelesen mit bloßem Auge: [09-kalibrieren.md](09-kalibrieren.md).
Platte 2 liefert je Unterlage und Richtung die Abweichung an zwei Nadelbreiten:

| Unterlage | Nadelbreiten in mm |
|---|---|
| Mittellinie | 1,0 / 1,9 |
| Kontur | 2,1 / 3,9 |
| Kontur + Zickzack | 4,1 / 6,0 |

Fehlt davon für eine Unterlage etwas, gilt für sie weiter der geschätzte Wert. Zwei Einspannungen werden
gemittelt. Liegen sie an einem Keil mehr als zwei Striche auseinander, sagt es die Oberfläche.

### Kontrolle

Platte 3 wird **mit** berechneter Kompensation und anderen Breiten gestickt (1,4 / 3,0 / 5,0 mm). Erst
sie zeigt, wie gut die Vorhersage stimmt. Bestanden ist sie, wenn alle sechs Keile höchstens **0,2 mm**
danebenliegen und Platte 2 vollständig ist. Es zählt der größte Fehler, nicht der Mittelwert. Ist er zu groß,
sagt die Oberfläche auch, ob die Linien im Mittel zu breit oder zu schmal werden.

### Wann Messwerte gelten

Die Datei enthält unter `conditions` eine Kopie aller Bedingungen aus den Profilen: Stoff, Vlies, Garn,
Nadel, Spannung, Tempo, Stichwerte, Unterlage, Programmversionen und Fassung der Platten. Weicht etwas davon
vom aktuellen Profil ab, gelten wieder die Startwerte, und die Oberfläche sagt es. Eine Kopie statt einer
Versionsnummer, weil man eine Nummer leicht zu erhöhen vergisst. Was wirklich im Rahmen liegt, weiß
TrueStitch nicht.

Ändert sich nur der Satinabstand durch Platte 1, müssen nur Platte 2 und 3 neu gestickt werden.
Aufbau der Datei: [beispiel.json](../profile/kalibrierung/beispiel.json) mit erfundenen Zahlen.
