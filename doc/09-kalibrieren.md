# Einen Stoff kalibrieren

Drei Testplatten zeigen, was auf deinem Stoff geht und was nicht, ähnlich wie das „Benchy“ beim
3D-Druck. Ein Messschieber ist nicht nötig, du liest alles mit bloßem Auge ab.

> Bisher ist nur Platte 1 gestickt worden, abgelesen noch keine. Ob der Ablesebereich für jeden Stoff
> passt, zeigt erst der erste Versuch.

## Vorbereiten

- **Stoff, Vlies, Garn und Nadel** genau so wie später beim Motiv. Garn in kräftigem Kontrast.
- Rahmen 100 × 100 mm. Stoff glatt einspannen, aber nicht dehnen. Maschen laufen von oben nach unten.
- In TrueStitch zuerst den Stoff wählen, dann oben auf *Stoff kalibrieren* klicken. Dort steht, welcher
  Stoff gerade gilt.

Jede Platte geht gleich: herunterladen, sticken, Werte eintragen, *Speichern*, nächste Platte.
**Vor dem Ablesen** den Stoff aus dem Rahmen nehmen, flach hinlegen und nicht ziehen. Beim
Ausfüllen zeigt das Bild rechts den passenden Keil, der rote Strich deinen Wert. So lässt sich gut
vergleichen.

**Mit einem KI-Agenten:** Sag ihm zum Beispiel „Hilf mir, den Stoff für mein Polo zu kalibrieren. Lies vorher
`truestitch --help`.“ Er schreibt die Platten, erklärt jeden Schritt, fragt dich nach den Ablesungen und trägt sie ein.
Ablesen musst du selbst am Stoff. Du kannst ihm auch ein Foto der Platte geben, dann schlägt er Werte vor, und du prüfst
sie. Ohne Agenten geht dasselbe auf der [Kommandozeile](06-oberflaeche.md#kommandozeile).

## Platte 1: Grenzen

Felder von links nach rechts zählen.

| Nummer | Ablesen | Bestimmt |
|---|---|---|
| 1 Keil | Strich, bei dem der Spalt aufgeht, siehe unten | Zugabe bei Flächen |
| 2 Satin | letztes Feld, durch das kein Stoff scheint | Abstand der Satinstiche |
| 3 Linien | erste saubere, geschlossene Linie | ab welcher Breite Satin statt Laufstich |
| 4 Flächen | letztes Feld, durch das kein Stoff scheint | Abstand der Reihen |
| 25 | kleinste noch lesbare Höhe: 4, 5, 6 oder 8 mm | nichts, nur für dich als Anhalt |

Scheint der Stoff überall durch, wähle *keins*. TrueStitch nimmt dann das dichteste Feld. Eine Folie
obenauf hilft bei rauen Stoffen meist mehr als noch dichtere Stiche.

## Platte 2: Breite

Zwölf Keile, 1–6 senkrecht und 7–12 waagerecht. Jeder besteht aus zwei Balken, die langsam
auseinanderlaufen. Lies an der Skala ab, wo zwischen ihnen **zum ersten Mal Stoff** zu sehen ist:

- Vom geschlossenen Ende an zählen. Der erste Strich ist 0, der lange 5, der längste 10.
- Halbe Striche sind erlaubt.
- Ist der Spalt schon ganz am Anfang offen: 0. Bleibt er bis zum Ende zu: 14.

Ein Strich sind 0,1 mm Breite, auf dem Stoff aber 2,2 mm Weg. Deshalb reicht das Auge.

Sticke Platte 2 möglichst ein zweites Mal, neu eingespannt, und trage auch diese Werte ein.
TrueStitch rechnet mit dem Mittelwert und sagt, wenn beide Versuche zu weit auseinanderliegen. Auf der Kommandozeile
kommt der zweite Versuch erst dran, wenn die Kontrolle nicht bestanden ist, oder wenn du ihn verlangst.

## Platte 3: Kontrolle

Hier sind deine Messwerte schon eingerechnet, mit anderen Linienbreiten. Der Spalt sollte überall
beim **längsten Strich 10** aufgehen. TrueStitch zeigt den Fehler je Keil. Bis 0,2 mm ist gut.

Bestanden ist die Kontrolle erst, wenn auf Platte 2 alle zwölf Keile und hier alle sechs eingetragen
sind. Vorher würde sie zum Teil nur geschätzte Werte prüfen. Geprüft werden Linien, keine Flächen.

Ändern sich später Werte einer früheren Platte, löscht TrueStitch die Werte der folgenden Platten,
wenn sie nicht mehr dazu passen, und sagt es.

## Danach

Zurück auf *Motiv* klicken. Unter dem Stoff steht dann „Mit Messwerten vom …“, und dein Motiv ist
damit neu berechnet. Steht dort „Zum Teil gemessen“, fehlen noch Keile von Platte 2 oder der Keil 1 auf
Platte 1. Die Werte gelten nur für diesen Stoff mit diesem Vlies und Garn. Zum Verwerfen alle Felder auf
allen drei Platten leeren, auch *Womit gestickt?*, und speichern.

**Prüfe das Ergebnis mit einem echten Motiv.** Die Keile sagen, wie breit Linien werden. Ecken,
Verbindungen und Balkenenden messen sie nicht.

## So wird gerechnet

Zwei Balken mit der Nadelbreite `b_nadel` berühren sich, wenn der Abstand ihrer Mitten gleich der
sichtbaren Breite `b_ist` ist. Dieser Abstand ist an jedem Strich bekannt:

```text
b_ist - b_nadel = (strich - 10) × 0,1 mm
```

Strich 10 heißt also: Die Linie wird genau so breit wie gestickt. Darunter wird sie schmaler und
bekommt eine Zugabe, darüber breiter und bekommt einen Abzug. Flächen bekommen nie einen Abzug,
das kann Ink/Stitch nicht. Mehr dazu:
[05-digitaler-zwilling.md](05-digitaler-zwilling.md#rückrechnung).

Grenzen der Methode:

- Der zweite Balken zieht am selben Stoff wie der erste und kann den Spalt etwas verändern.
- Je Unterlage gibt es zwei Breiten, dazwischen wird linear gerechnet, außerhalb gilt der Randwert.
  Fehlt ein Keil einer Unterlage, gilt dort weiter der geschätzte Wert.
- Änderst du unter *Feineinstellungen* den Satinabstand, rechnet TrueStitch weiter mit deinen Messwerten,
  sie passen dann aber nur ungefähr. Ohne Unterlage gelten für Linien und Flächen wieder geschätzte Werte.
- Der Keil für Flächen wird mit dem Reihenabstand gestickt, der gerade gilt. Wählst du danach einen ganz
  anderen, sticke Platte 1 noch einmal.
- Schräge Linien werden zwischen senkrecht und waagerecht gemittelt.

Gespeichert werden die Ablesungen je Stoff im Benutzerordner:

| System | Ordner |
|---|---|
| Windows | `%LOCALAPPDATA%\truestitch\kalibrierung` |
| Mac | `~/Library/Application Support/truestitch/kalibrierung` |
| Linux | `~/.local/share/truestitch/kalibrierung` |

Ist eine Datei beschädigt oder widerspricht sie sich, rechnet TrueStitch mit den geschätzten Werten und
sagt es unter dem Stoff. Beim nächsten Speichern bleibt die alte Datei mit der Endung `.defekt` liegen.

Sind zwei Fenster offen, überschreibt keines unbemerkt die Werte des anderen: TrueStitch zeigt erst, was
dort gespeichert wurde. Deine eigenen Eingaben bleiben stehen und werden erst gespeichert, wenn du noch
einmal auf *Speichern* klickst. Gelöscht werden sie nur, wenn sich im anderen Fenster eine frühere Platte
so geändert hat, dass du die aktuelle neu sticken musst. Dasselbe gilt, wenn inzwischen die Kommandozeile etwas
eingetragen hat.

Ändern sich mit einer neuen Version von TrueStitch die Testplatten oder die Werte des Stoffs, gelten alte
Messwerte nicht mehr. Dann löscht TrueStitch auch Eingaben, die du noch nicht gespeichert hast, bis auf
*Womit gestickt?*, und sagt es.

Aufbau: [beispiel.json](../profile/kalibrierung/beispiel.json) mit erfundenen Zahlen.
