# Abgleich mit den externen Reviews

Am 28.12.2026 gab es zwei Reviews. Jede wichtige Aussage wurde an der Quelle
geprüft, bevor sie übernommen wurde.

# Erstes Review

## Bestätigt und übernommen

| Aussage | Geprüft an |
|---|---|
| Aus der PES sind Lage und Objekt nicht ablesbar | pystitch `PecReader.py` |
| Einzelne Stiche zu kürzen ist als Modell falsch | Geometrie: gemeinsame Einstiche |
| Garnbreite und Zug sind aus der Breite nicht trennbar | nachgerechnet |
| Vorwärts nach rückwärts gerechnet beweist nichts | nachgerechnet |
| Kompensation könnte doppelt wirken | Doku war nicht eindeutig |
| Wiederholungen brauchen neues Einspannen | Versuchsplanung |
| Brother bestätigt PES, PHC, PEN, DST | Handbuch S. 46 |
| Sprungstichlänge ist einstellbar | Handbuch S. 39 |
| 12,1 mm ist eine DST-Grenze | `export.py`, Kommentar im Code |
| „Eine Farbe, ein Block“ ist keine gute Regel | Handbuch S. 46, Hinweis zu Überlappung |
| Satin auch ohne Querlinien möglich | Ink/Stitch-Doku |
| Embroidery Magic schließt Löcher unter 0,8 mm² | `vectorize.py` |
| Jersey-Satin dort 0,48 mm, hell auf dunkel 0,40 mm | `vectorize.py`: 0,4 × 0,30 / 0,25 |
| Prüfgrenzen waren zu hart | jetzt Fehler, Warnung, Hinweis |
| Vorhandene Stickdateien zuerst untersuchen | Fahrplan umgestellt |

## Teilweise übernommen

| Aussage | Abweichung |
|---|---|
| Schnittfunktion geht nicht mit „small“, Zuordnung offen | geklärt: klein = 2 × 6 cm (S. 42), unsere Rahmen sind nicht betroffen |
| 12,1 mm ist nicht für Brother belegt | stimmt; derselbe Kommentar nennt für Brother 12,7 mm, ebenfalls ohne Beleg |
| Embroidery Magic verbreitert automatisch | gilt für feine Linien im Satinmodus; der Regler „Bolder“ ist nur ein Vorschlag |
| Füllstich ist kein Rückfall | gilt für schmale Formen, für Flächen bleibt er richtig |
| Fahrplan mit zehn Schritten, GUI als achter | fünf Schritte; der Betrachter kommt zuerst, weil er schon die Analyse trägt |
| Zehn Kennzeichnungen | auf sechs gekürzt |

## Nicht übernommen

| Vorschlag | Grund |
|---|---|
| Doku in 12 Dateien plus Unterordner aufteilen | zu viel Pflege, solange kein Code existiert; `versuche/` kommt mit dem ersten Versuch |
| Räumliches Verschiebungsfeld als feste Stufe | erst, wenn Messungen es verlangen |

## Bei der Prüfung zusätzlich gefunden

- PES rundet jeden Einstich auf 0,1 mm, die Hälfte unserer Toleranz.
- Ink/Stitch näht Wege bis 3 mm ohne Vorgabe durch statt zu springen. Kritisch
  zwischen Buchstaben.
- Ink/Stitch markiert Stiche intern nach Lage. Das ist ein aussichtsreicher Weg, um
  die in der PES fehlenden Angaben zu bekommen (Nachweis in Schritt 0).
- Der PES-Export versieht jeden Sprung nach dem ersten mit einer Schnittmarke.
- Brother verlangt für Buchstaben mit Sprungschnitt die goldfarbene Nadel 75/11 und
  warnt ab drei Stichlagen.
- LumaStitch verweist auf Sticktests, die Tabelle enthält aber keine Ergebnisse.

# Zweites Review

Fast alle Punkte trafen zu und sind eingearbeitet:

- Kalibrierung getrennt nach Unterlage, mit überlappenden Breiten
- Winkel zum Maschenlauf, Drehung und Stofffarbe im Datenmodell
- normalisierter PES-Vergleich statt Stich für Stich
- falsche Aussage zur Streuung zwischen Einspannungen entfernt, Fehler als Betrag (größter Wert statt P95, weil nur 12 Balken)
- stufenlose Kompensation statt Sprung bei 2 mm; Grenze bei exakt 4 mm einheitlich
- Rundung bei schrägen Spalten bis 0,14 mm
- nur vorhandene Rahmen, Dateiname nur als Empfehlung
- Rohmessungen je Balken und Einspannung, Messvorschrift, Platte B in zwei Teilen
- Schritt 0 als technischer Nachweis

Abweichend gelöst:

| Vorschlag | Lösung | Grund |
|---|---|---|
| `profile_version` zusätzlich zu `schema_version` | vollständige Kopie der Bedingungen in der Kalibrierung | eine vergessene Versionsnummer fällt nicht auf, eine geänderte Bedingung schon |
| 14 Breiten, drei Unterlagen, mehrere Winkel | 16 Balken: zwei Unterlagen, waagerecht und senkrecht | deckt Logo und Schrift ab und bleibt von Hand messbar; Rest wird als „geschätzt“ markiert |
| drei Statusstufen | in der GUI nur „geschätzt“ und „gemessen“ | leichter verständlich, der Fehler steht als Zahl dabei |
| Warnung nach Brother für alle Stichlagen | Deckflächen und Garnstapel getrennt, Grenze offen | normaler Satin mit Unterlage würde sonst immer warnen |

Beim Prüfen zusätzlich gefunden: Ink/Stitch berücksichtigt beim Erzeugen eines Objekts
die Nachbarobjekte. Der frühere „Weg B“ (Objekte einzeln exportieren) ist deshalb
gestrichen.
