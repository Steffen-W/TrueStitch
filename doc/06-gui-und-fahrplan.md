# Oberfläche und Fahrplan

## Oberfläche

Drei Schritte: **Datei hineinziehen, Breite und Stoff wählen, herunterladen.** Alles
andere hat einen brauchbaren Standard.

```text
+----------------------+-------------------------------------+
| Datei   [logo.svg  ] |                                     |
| Breite  [ 60 mm    ] |                                     |
| Stoff   [T-Shirt  v] |         Vorschau im Rahmen          |
|  geschätzt           |                                     |
| > Experte            |                                     |
|                      |                                     |
| 2 Warnungen          +-------------------------------------+
| [ PES herunterladen ]| Vorlage --o-- Stiche  [x]Zwilling   |
|                      | [ ]Fehlende Stellen   Zoom          |
+----------------------+-------------------------------------+
```

- Rahmen wird automatisch gewählt, nur aus den vorhandenen. Gedreht wird nur, wenn das
  Motiv sonst nicht passt.
- Stofffarbe wählbar, sie steuert die Regel „hell auf dunkel“.
- Annahme: Das Shirt ist gerade eingespannt, Maschenlauf senkrecht. Der Stickzettel
  sagt das dazu. Änderbar unter „Experte“.
- Klick auf eine Warnung zoomt zur Stelle.
- Klick auf ein Element: Satin, Füllstich, Laufstich oder Automatik.
- „Experte“: Dichte, Kompensation, Unterlage, Stichwinkel.
- Zwilling mit Angabe „geschätzt“ oder „gemessen“.
- Warnungen in Alltagssprache mit Lösung, höchstens drei auf einmal, die wichtigste
  zuerst.
- Arbeitsschritte mit Fortschritt sind immer sichtbar.
- Kalibrieren als eigener Knopf: Platte herunterladen, sticken, Werte eintragen.
- Warnungen sperren den Download nicht, Fehler schon.
- Beim Herunterladen dazu: Stickzettel mit Farbfolge, Nadel, Vlies, Folie, Tempo und
  Sprungstich-Einstellung.

## Nicht im Umfang

- Fotos in Stickdateien umwandeln
- Stiche einzeln von Hand bearbeiten
- Cloud, Benutzerkonten, andere Maschinen
- neuronale Netze, Finite-Elemente-Simulation

## Fahrplan

| Schritt | Aufgabe | Fertig, wenn |
|---|---|---|
| 0 Schnittstelle | Ink/Stitch 3.3.0 mit kleiner Testdatei als Python-Code aufrufen | erledigt, siehe unten |
| 1 Betrachter | SVG und beliebige PES übereinanderlegen, Nadelbreiten messen (Stufe 0) | erledigt am 28.12.2026: Ebenen, Messen, Vergleich mit anderer Stickdatei |
| 2 Referenz | [Testmotiv](../beispiele/truestitch.svg) als Satinspalten, Stiche aus Ink/Stitch; Stichplan mit Lagen | gestickt und mit dem Soll verglichen |
| 3 Kalibrierung | Platte A (16 Balken) zweimal, Tabelle, Platte B | alle Balken von Platte B höchstens 0,2 mm daneben, oder Grund bekannt |
| 4 GUI | Hochladen, Profil, Prüfung, Ebenen, Download | Testmotiv komplett über die GUI erzeugbar |
| 5 Automatik | Umrisse selbst in Spalten zerlegen; mit Embroidery Magic und LumaStitch vergleichen | nah an der Referenz aus Schritt 2 |

Der Betrachter aus Schritt 1 ist bereits der Kern der späteren GUI. Er wird
weiterverwendet, nicht weggeworfen.

Der Betrachter kommt früh, weil sich damit Fehler in der Datei von Verzug auf dem
Stoff unterscheiden lassen.

## Schritt 0: Ink/Stitch-Schnittstelle, erledigt am 28.12.2026

Testdatei: [schnittstelle.svg](../tests/daten/schnittstelle.svg) mit zwei Satinbalken
(Unterlage Mittellinie und Kontur), Füllfläche, Lücke unter 3 mm, Schnitt und Farbwechsel.
Die [Tests](../tests/test_schnittstelle.py) laufen vor jedem Commit.

- [x] Ink/Stitch 3.3.0 als Python-Code aufrufbar, mit pystitch 1.0.0
- [x] Objekt-ID bis in den Stichplan verfolgbar
- [x] Unterlage und Deckstiche unterscheidbar
- [x] JSON und PES aus demselben Stichplan
- [x] normalisierter Vergleich mit der zurückgelesenen PES besteht
- [x] Umrechnung SVG → mm → PES nachvollzogen
- [x] zweimal exportiert, gleiches Ergebnis
- [x] Laufzeit: Testmotiv 0,2 s, einmalig 0,2 s zum Laden

Belegt ist damit, dass die Datei dem Plan entspricht. Wie sie auf Stoff aussieht, zeigt
erst Schritt 2.

## Das Testmotiv

Eigener Entwurf, 60 × 32 mm, zwei Farben. Es enthält absichtlich die schwierigen Fälle:

| Teil | Prüft |
|---|---|
| Spulenränder, T | waagerecht gegen senkrecht, T-Verbindung |
| Wicklung | schräge, eng stehende Linien |
| S | gebogene Satinspalte |
| Nadelöhr | kleiner Innenraum, 1,6 mm breit |
| Nadelschaft | schmaler Satin, 1,2 mm |
| Faden | Laufstich |

## Private Dateien

Eigene oder fremde Logos, Stickdateien und Fotos gehören in `privat/`. Der Ordner ist
per `.gitignore` ausgeschlossen. Ins Repo kommen nur selbst erstellte Beispiele.
