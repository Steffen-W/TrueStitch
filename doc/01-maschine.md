# Brother Innov-is 880 E (NV880E)

Seitenangaben: gedruckte Seiten im deutschen Handbuch, siehe
[referenz](../referenz/README.md). „DB“ = Datenblatt.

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

## Sprungstiche abschneiden (S. 39)

- Ab Werk eingeschaltet, schneidet Fadensprünge **innerhalb** einer Farbe.
- Die Mindestlänge ist einstellbar. Bei „25 mm“ bleiben Sprünge bis
  einschließlich 25 mm stehen. Die Abbildung zeigt 5 mm. Der gesamte Bereich ist
  [offen].
- Geht nicht mit dem kleinen Rahmen (2 × 6 cm). Die drei mitgelieferten Rahmen
  sind davon nicht betroffen.
- Für Muster mit kurzen Sprüngen, etwa Buchstaben, verlangt Brother die
  **goldfarbene Nadel 75/11** (separat erhältlich). Mit anderen kann der Faden
  reißen.

**Folge:** Ob geschnitten wird, entscheidet am Ende die Maschine. Die GUI zeigt
deshalb Sprünge mit Länge an und nennt die passende Maschineneinstellung. Sie
verspricht keinen Schnitt.

## Warnungen von Brother

- Zu feine Dichte oder **drei und mehr Stiche übereinander** können zu Fadenriss
  oder Nadelbruch führen (S. 46). Wie wir das in Prüfregeln übersetzen, ist unsere
  eigene Auslegung, siehe [03-parameter.md](03-parameter.md).
- Bei Stretchstoffen immer Unterlegmaterial verwenden (S. 27).
- Die Farbsortierung nicht bei überlappenden Mustern verwenden (S. 46). Unsere
  Logos mit Schrift auf Fläche gehören dazu.
- Nur Rahmen verwenden, die die Maschine für das Muster anbietet (S. 42).

## USB

Nicht jeder Stick funktioniert. Laut Brothers Liste gehen zum Beispiel
Kingston DataTraveler 100 G3 32 GB, SanDisk Cruzer 8 GB (3DCZ36) und 32 GB
dagegen nicht. Dateisystem und maximale Größe: [offen].

## Weiterhin offen

- max. Stiche und Farbwechsel je Muster (es gibt nur eine Meldung „Datenmenge ist
  zu groß“ ohne Zahl, S. 54)
- max. Länge eines einzelnen Stichs
- Bereich der Sprungstich-Einstellung (an der Maschine ablesen)

## Nicht verwechseln

Die Onlinehandbücher `888p5x` und `888p6x` gehören zu Maschinen mit
360 × 200 mm Stickfeld. Ihre Grenzwerte gelten nicht für die 880 E.

## Praxisregeln

- Größe im Tool festlegen, nicht an der Maschine skalieren.
- Den kleinsten passenden Rahmen verwenden. [Startwert]
