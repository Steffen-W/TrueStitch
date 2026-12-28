# Digitaler Zwilling

Zweck: vor dem Sticken sehen, wo das Ergebnis voraussichtlich vom Soll abweicht,
und damit Parameter und Eingangsdatei verbessern.

## Ebenen

Alle Ebenen liegen in denselben mm-Koordinaten.

| Ebene | Inhalt | Darstellung |
|---|---|---|
| 1 Soll | SVG in Endgröße | blaue Kontur |
| 2 Stickdatei | Einstiche und Stiche, Unterlage getrennt schaltbar | dünne Linien |
| 3 Zwilling | vorhergesagtes Ergebnis | halbtransparente Fläche |
| 4 Ist (später) | Scan | Bild |

Jede Ebene lässt sich ausblenden und in der Deckkraft regeln. Ansicht
**Abweichung** (1 gegen 3): rot = Garn fehlt, orange = Garn steht über, neutral =
innerhalb der Toleranz.

Verglichen werden 1 und 3. Ebene 2 *soll* breiter sein als das Soll.

## Drei Stufen

In der GUI gibt es nur zwei Angaben: **geschätzt** (Stufe 1) oder **gemessen**
(Stufe 2), nach Platte B mit Fehlerangabe, etwa „gemessen, ±0,15 mm“.

| Stufe | Braucht | Liefert |
|---|---|---|
| **0 Nadelgeometrie** | nur die Datei | exakte Einstiche, Nadelbreiten, Dichte, Sprünge |
| **1 Vorschau** | angenommene Garnbreite | ungefähres Aussehen, **keine** Vorhersage |
| **2 Vorhersage** | Messwerte dieses Profils | erwartete Breite mit Streuung |

Stufe 0 hilft sofort: Sie zeigt, ob eine Linie schon in der Stickdatei zu schmal ist
oder erst auf dem Stoff schmaler wird. Dafür ist kein Modell nötig.

## Modell für Stufe 2

Gerechnet wird **je Satinspalte**, nicht je Stich:

```text
abweichung = b_ist - b_nadel
b_ist      = b_nadel + abweichung(b_nadel, winkel, unterlage)
```

- `b_nadel`: Abstand der beiden Einstichreihen, quer zur Spalte
- `b_ist`: gemessene sichtbare Breite
- `winkel`: Spalte zum Maschenlauf, 0–90°, siehe [04-technik.md](04-technik.md#winkel)
- `unterlage`: die tatsächlich verwendete, eigene Tabelle je Art
- `abweichung`: Messwerte, zwischen Breiten und Winkeln linear interpoliert, **nie
  zwischen Unterlagen**

Die Unterlage richtet sich nach der Sollbreite, die Tabelle nach der größeren
Nadelbreite. Ohne getrennte Tabellen würde an den Übergängen mit der falschen
Unterlage gerechnet.

Ändert sich der Winkel entlang einer Kurve, gilt der nach Länge gewichtete
Mittelwert der Kompensation, weil Ink/Stitch je Spalte nur einen Wert kennt. Bei mehr
als 0,1 mm Schwankung kommt eine Warnung; dann die Spalte teilen.

Aufbau der Tabelle:
[../profile/kalibrierung/beispiel.json](../profile/kalibrierung/beispiel.json) mit
erfundenen Zahlen zum Testen des Codes.

Die Abweichung enthält alles zusammen: Garnbreite, Zug und Einsinken. Aus der
Breite allein lassen sich diese Anteile nicht trennen, denn 0,4 mm Garn mit
0,3 mm Zug je Seite ergibt dasselbe wie 0,2 mm Garn mit 0,2 mm Zug. Für die
Korrektur ist die Trennung auch nicht nötig.

Der Zwilling zeichnet die Spalte so: beide Außenkanten der Nadelgeometrie werden um
die halbe Abweichung verschoben. Bei kurzen Stichen in Kurven zählt die äußere
Einhüllende, weil dort einzelne Einstiche absichtlich weiter innen liegen.

**Was das Modell nicht abdeckt:**

| Element | Darstellung |
|---|---|
| Füllstich, Laufstich | nur Vorschau (Stufe 1) |
| Spaltenenden (Push), Ecken, Verzweigungen | nur Vorschau, markiert |
| Breite außerhalb der Messwerte | keine Extrapolation, markiert |
| Einfluss von Nachbarn und Reihenfolge | nicht enthalten |

Einzelne Stiche werden **nicht** gekürzt. Bei Füllstichen teilen sich
Nachbarstiche einen Einstich; Kürzen würde Lücken erzeugen, die es nicht gibt.

## Rückrechnung

Gesucht ist die Nadelbreite, die das Soll ergibt:

```text
b_nadel + abweichung(b_nadel, winkel, unterlage) = b_soll
kompensation je Seite = (b_nadel - b_soll) / 2
```

Regeln:

1. Dieser Wert geht als `pull_compensation_mm` an Ink/Stitch und **ersetzt** den
   Startwert des Stoffs. Die Prozent-Kompensation bleibt 0.
2. Die Außenlinien der Spalte bleiben auf Sollbreite. Sonst würde doppelt
   korrigiert.
3. Danach wird auf Lücken und Innenräume geprüft, siehe
   [03-parameter.md](03-parameter.md).
4. Die Tabelle muss eindeutig umkehrbar sein: Mehr Nadelbreite muss mehr Ist-Breite
   ergeben. Falls nicht, sind Messwerte zu prüfen.

Beispiel mit **erfundenen** Zahlen: Soll 1,5 mm, Abweichung −0,2 mm. Dann ist die
Nadelbreite 1,7 mm und die Kompensation 0,1 mm je Seite.

**Kein Beweis:** Rechnet man das Ergebnis wieder vorwärts, kommt zwangsläufig das
Soll heraus. Das prüft nur die Programmierung. Ob die Vorhersage stimmt, zeigt nur
ein neuer Stickversuch.

## Kalibrierung

So klein wie möglich: nur das, was Logos und Schrift wirklich brauchen.

### Platte A: messen (16 Balken)

| Unterlage | Nadelbreiten in mm |
|---|---|
| Mittellinie | 1,0 / 1,5 / 2,0 / 2,5 |
| Kontur | 2,0 / 3,0 / 4,0 / 5,0 |

- jeder Balken einmal waagerecht und einmal senkrecht, 20 mm lang, 8 mm Abstand
- Kompensation 0, Dichte nach Profil, gemischte Reihenfolge
- **zweimal** sticken, neu eingespannt

Das Tool erzeugt die Platte mit Nummern neben den Balken und dazu ein passendes
Eingabeformular. Als Nadelbreite nimmt es den Wert aus der exportierten PES.

Die Breiten überlappen sich bei 2,0–2,5 mm, weil kompensierte Spalten breiter werden
und trotzdem ihre Unterlage behalten.

### Platte B: prüfen

Neu eingespannt, **mit** berechneter Kompensation: Balken mit 1,25 / 1,75 / 3,5 mm
Soll, waagerecht und senkrecht, je zweimal (12 Balken), daneben das
[Testmotiv](../beispiele/truestitch.svg).

- Die Balken liefern die Kennzahl unten. Sie fließen nicht in die Tabelle ein.
- Das Testmotiv zeigt Verbindungen, Bögen und Innenräume. Das wird mit dem Auge beurteilt, weil das
  Modell diese Stellen nicht berechnet.

### Was nicht gemessen ist

| Fall | Verhalten |
|---|---|
| schräge und gebogene Spalten | Wert zwischen 0° und 90° interpoliert, als „geschätzt“ markiert |
| Sollbreite ab 4 mm (mit Zickzack) | Startwert des Stoffs, „geschätzt“ |

Reicht das nicht, kommen Balken mit 45° oder Zickzack auf eine Zusatzplatte. Vorher
nicht.

### Messvorschrift

- 24 Stunden nach dem Ausspannen, ungebügelt, immer gleich. [Startwert]
- Nur die mittleren 10 mm eines Balkens, Enden getrennt notieren.
- **Messschieber:** drei Stellen, geschlossene Garnfläche ohne abstehende Fasern.
- **Scan:** Kante dort, wo die Helligkeit in der Mitte zwischen Stoff und Garn liegt.
  Breite = Garnfläche des Abschnitts geteilt durch 10 mm.
- Vorab dasselbe Stück fünfmal neu auflegen und messen. Die Streuung der Messung
  sollte deutlich unter 0,1 mm liegen, sonst zuerst das Messen verbessern.

### Auswerten

Rohwerte bleiben je Balken und Einspannung erhalten, Beispiel:
[../beispiele/messung.json](../beispiele/messung.json). Erst je Balken mitteln, dann je
Einspannung, dann gesamt. Drei Messstellen an einem Balken sind **keine** drei
unabhängigen Versuche. Zwei Einspannungen zeigen nur grob, wie stark es streut.

### Wann eine Kalibrierung gilt

Die Datei enthält unter `conditions` eine Kopie aller Bedingungen: Stoff, Vlies, Garn,
Nadel, Spannung, Tempo, Satinabstand, Unterlage und Programmversionen. Der Code
vergleicht sie selbst mit den aktuellen Profilen. Bei einer Abweichung steht im
Zwilling wieder „geschätzt“, und der Unterschied wird genannt. Unbekannte Felder
(`null`) stören nicht, werden aber angezeigt.

### Scan

600 dpi sind 42 µm je Pixel. Das ist die Auflösung, nicht die Messgenauigkeit.
Entscheidend ist, wie eindeutig sich die Garnkante erkennen lässt.

- Maßstab des Scanners mit einem Lineal in beiden Richtungen prüfen.
- Das Bild nur **verschieben und drehen**, nicht an gestickten Marken strecken. Die
  Marken verziehen sich mit dem Stoff; Strecken würde den Fehler wegrechnen.
- Gesamte Größenänderung als eigene Zahl ausgeben.

## Woran wir Erfolg messen

| Kennzahl | Ziel (Balken von Platte B) |
|---|---|
| mittlerer Fehler `b_ist - b_soll` | nahe 0, zeigt Über- oder Unterkorrektur |
| größter Fehler `max(abs(b_ist - b_soll))` der 12 Balken | höchstens 0,2 mm |
| Unterschied zwischen den Einspannungen von Platte A | wird berichtet |

Große Unterschiede zwischen Einspannungen begrenzen, wie genau eine Vorhersage sein
kann. Ob ±0,2 mm zuverlässig erreichbar ist, zeigen erst mehrere unabhängige
Stickversuche.

Flächenüberdeckung (IoU) taugt hier nicht als Hauptmaß: Eine 1,5 mm breite Linie,
um 0,3 mm versetzt, erreicht nur 67 %.

## Später, nur bei Bedarf

Push an den Enden, andere Unterlagen und Dichten, Einfluss von Nachbarn und
Reihenfolge. Eine Erweiterung kommt nur, wenn Messungen zeigen, dass der Restfehler
dort liegt.
