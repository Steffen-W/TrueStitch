# Stickwissen

Eine Vektorgrafik beschreibt, wie etwas aussieht. Eine Stickdatei beschreibt,
wie die Maschine es herstellt. Das Verhältnis ist wie CAD zu CAM.
Zahlenwerte stehen in [03-parameter.md](03-parameter.md).

## Sticharten

| Art | Wofür | Grenze |
|---|---|---|
| Laufstich | feine Linien, Unterlage, verdeckte Wege | wirkt dünn |
| Satin | Schrift, Balken, Rahmen | zu schmal: unruhig; zu breit: lose Fäden |
| Füllstich (Tatami) | größere Flächen | große, dichte Flächen verziehen den Stoff |

## Verzug

- **Pull:** Der Faden zieht den Stoff *in Stichrichtung* zusammen. Eine
  Satinspalte wird schmaler als geplant.
- **Push:** *Quer dazu* wird Stoff verdrängt. Die Spalte wird an ihren Enden
  etwas länger.

Wie stark der Verzug ist, hängt von Fläche, Dichte, Stichlänge, Unterlage,
Stoff, Vlies und Reihenfolge ab, nicht allein von der Stichart.

Drei Richtungen auseinanderhalten:

1. Verlauf der Satinspalte
2. Stichrichtung, meist quer dazu
3. Maschenlauf des Stoffs. Wie das Shirt im Rahmen liegt, gehört deshalb zu jedem
   Versuch.

Gleich breite waagerechte und senkrechte Striche können nach dem Sticken
unterschiedlich dick sein. Eine gute Stickdatei darf bewusst vom Soll abweichen.

## Unterlage (Underlay)

Liegt unter den Deckstichen, verbindet Stoff und Vlies und verhindert, dass
Garn einsinkt.

| Art | Typischer Einsatz |
|---|---|
| Mittellinie (center walk) | schmale Satinspalten |
| Kontur (contour / edge walk) | mittlere Spalten, saubere Kanten |
| Zickzack | breite Spalten, zusätzlich zur Kontur |

## Reihenfolge

- Das Unterste zuerst. Was sich nicht berührt, ordnet TrueStitch nach Farbe und kurzen Sprüngen, siehe
  [Technik](04-technik.md#reihenfolge).
- Die richtige Lage geht vor wenigen Farbwechseln: Weiße Schrift auf blauer Fläche
  muss nach dem Blau kommen, auch wenn Weiß schon vorher dran war.
- Möglichst von der Mitte nach außen sticken, damit sich keine Falten sammeln.
- Aneinanderstoßende Objekte leicht überlappen lassen, sonst entstehen Lücken.
- Verbindungswege möglichst als Laufstich unter späteren Deckstichen führen. Das
  sind echte Einstiche und zählen zur Dichte. Freie Zwischenräume mit Sprung
  überbrücken.
- Anfang und Ende jedes Fadens vernähen.

## Material für T-Shirts

- **Vlies:** Schneidvlies (cut-away), bei dünnem Jersey weiches PolyMesh [1].
- **Nadel:** 75/11 [1]; für Maschenware eine dafür geeignete Nadel [2]. Brother
  verlangt für Buchstaben mit Sprungschnitt die goldfarbene 75/11, siehe
  [01-maschine.md](01-maschine.md).
- **Einspannen:** glatt, aber nicht gedehnt. Zu locker führt zu Wellen [3],
  gedehnter Stoff zieht sich nach dem Ausspannen zurück.
- **Folie:** wasserlösliche Folie obenauf bei strukturierter Oberfläche (Piqué,
  Sweat, Frottee).

Vlies und Einspannen beeinflussen das Ergebnis oft stärker als kleine
Änderungen an der Datei.

Zu jedem Versuch notieren: Stoff mit g/m², Maschenlauf im Rahmen, Vliesart,
Gewicht und Lagen, Ober- und Unterfaden, Nadel, Tempo, Rahmen, Messzeitpunkt.

## Fehlersuche

Mögliche Ursachen, keine sicheren Diagnosen. **Immer zuerst die Datei prüfen**
(Nadelbreite, Dichte, Stichwinkel), dann erst Parameter ändern.

| Bild | Mögliche Ursachen | Prüfen |
|---|---|---|
| Linien zu dünn | schon in der Datei zu schmal, zu wenig Kompensation, Garn sinkt ein | Nadelbreite, dann Kompensation, Unterlage, Folie |
| Stoff scheint durch | Unterlage fehlt, Garn sinkt ein, Abstand zu groß | Unterlage und Folie zuerst, Dichte zuletzt |
| Stoff wellt sich | Vlies zu schwach, Dichte zu hoch, gedehnt eingespannt | Vlies, Dichte |
| Lücke zwischen Objekten | Pull, Einspannung, Reihenfolge | Überlappung, Vlies |
| Unruhige Kanten | Spalte zu schmal, Unterlage fehlt, schlechte Satinführung | Stichrichtung, Konturunterlage |
| Harte Knoten | Einstiche häufen sich innen, Vernähstiche liegen übereinander | Ecke teilen, Vernähpunkte verlegen |
| Fadenriss | falsch eingefädelt, Nadel, Dichte, 3+ Lagen, Tempo, Garn | in dieser Reihenfolge |

## Quellen

1. <https://weallsew.com/embroider-along-part-9-how-to-embroider-a-t-shirt/>,
   <https://support.oesd.com/article/47-how-to-embroider-a-t-shirt>
2. <https://www.brother-usa.com/blogs/stitching-sewcial/eight-tips-for-embroidery-on-knit-fabrics>
3. <https://graphics-pro.com/?p=465914>

Vlies, Nadel und Einspannen stammen aus Suchauszügen dieser Seiten. Der Rest
ist allgemeines Stickwissen ohne Einzelbeleg.
