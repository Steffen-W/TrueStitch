# Brother Innov-is 880 E (NV880E)

Seitenangaben: gedruckte Seiten im deutschen Handbuch, siehe
[referenz](../referenz/README.md). „DB“ = Datenblatt. Was Brother nicht angibt, steht unter
[Offen](08-offen.md#unbekannte-daten-der-maschine).

## Daten

| Eigenschaft | Wert | Quelle |
|---|---|---|
| Max. Mustergröße | 260 × 160 mm | S. 46 |
| Formate | `.pes`, `.phc`, `.pen`, `.dst` | S. 46 |
| Geschwindigkeit | 70–850 Stiche/min | S. 57 |
| Höchsttempo begrenzen | ja, in den Stickeinstellungen | S. 12 |
| Mitgelieferte Rahmen | 260 × 160, 150 × 150, 100 × 100 mm | DB |
| Magnetrahmen (Zubehör) | 180 × 130 mm | DB |
| Max. Stoffdicke | 2 mm, sonst kann die Nadel brechen | S. 27 |
| Fadenspannung | automatisch (DB), zusätzlich von Hand einstellbar | S. 37 |
| Unterfaden | Stick-Unterfaden Gewichtsklasse 90 | S. 27 |
| Übertragung | USB; WLAN über Design Database Transfer (nur Windows) | DB |
| Dateinamen | A–Z, a–z, 0–9, `-`, `_` empfohlen | S. 46 |

Rahmenbezeichnungen im Handbuch (S. 42): extragroß 26 × 16 cm, groß 18 × 13 cm,
mittel 10 × 10 cm, **klein 2 × 6 cm**.

TrueStitch wählt den kleinsten passenden Rahmen aus den mitgelieferten. Welche vorhanden sind, steht im
[Maschinenprofil](../profile/maschine/brother_nv880e.json) unter `available`.

## Sprungstiche abschneiden (S. 39)

- Ab Werk eingeschaltet, schneidet Fadensprünge **innerhalb** einer Farbe.
- Die Mindestlänge ist einstellbar. Bei „25 mm“ bleiben Sprünge bis einschließlich 25 mm stehen. Die
  Abbildung zeigt 5 mm.
- Geht nicht mit dem kleinen Rahmen (2 × 6 cm). Die drei mitgelieferten Rahmen sind davon nicht
  betroffen.
- Für Muster mit kurzen Sprüngen, etwa Buchstaben, verlangt Brother die **goldfarbene Nadel 75/11**
  (separat erhältlich). Mit anderen kann der Faden reißen.

Ob geschnitten wird, entscheidet am Ende die Maschine. Die Oberfläche zeigt die *Sprungfäden* deshalb
nur an. Der Stickzettel nennt ihre Zahl und erinnert daran, das Abschneiden einzuschalten.

## Warnungen von Brother

- Zu feine Dichte oder **drei und mehr Stiche übereinander** können zu Fadenriss oder Nadelbruch führen
  (S. 46). Wie wir das in Prüfregeln übersetzen, ist unsere eigene Auslegung, siehe
  [03-parameter.md](03-parameter.md#prüfregeln).
- Bei Stretchstoffen immer Unterlegmaterial verwenden (S. 27).
- Die Farbsortierung nicht bei überlappenden Mustern verwenden (S. 46), zum Beispiel bei Schrift auf
  einer Fläche.
- Nur Rahmen verwenden, die die Maschine für das Muster anbietet (S. 42).

## USB

Nicht jeder Stick funktioniert. Laut Brothers Liste (Stand 12/2024) gehen zum Beispiel
Kingston DataTraveler 100 G3 32 GB, SanDisk Cruzer 8 GB (3DCZ36) und 32 GB dagegen nicht.

## Nicht verwechseln

Die Onlinehandbücher `888p5x` und `888p6x` gehören zu Maschinen mit 360 × 200 mm Stickfeld. Ihre
Grenzwerte gelten nicht für die 880 E.

## Praxisregel

Die Größe in TrueStitch festlegen, nicht an der Maschine skalieren.
