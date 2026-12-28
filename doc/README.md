# TrueStitch – Dokumentation

Ziel: ein lokales, aufgeräumtes Web-Tool, das aus einer SVG eine für die
**Brother Innov-is 880 E** optimierte PES-Datei macht. Soll, Stickdatei und
vorhergesagtes Ergebnis (digitaler Zwilling) lassen sich übereinanderlegen.

| Datei | Inhalt |
|---|---|
| [01-maschine.md](01-maschine.md) | Daten der 880 E, Rahmen, Übertragung |
| [02-stickwissen.md](02-stickwissen.md) | Sticharten, Verzug, Unterlage, Material, Fehlersuche |
| [03-parameter.md](03-parameter.md) | Startwerte, Prüfregeln, Profile |
| [04-technik.md](04-technik.md) | Architektur, Datenmodell, Ink/Stitch |
| [05-digitaler-zwilling.md](05-digitaler-zwilling.md) | Ebenen, Modell, Kalibrierung, Prüfung |
| [06-gui-und-fahrplan.md](06-gui-und-fahrplan.md) | Oberfläche, Umfang, Reihenfolge |
| [07-vorhandene-tools.md](07-vorhandene-tools.md) | Fertige Programme und was wir daraus nutzen |
| [08-review-abgleich.md](08-review-abgleich.md) | Was vom externen Review übernommen wurde und was nicht |
| [installation-mit-python.md](installation-mit-python.md) | Installation ohne das fertige Programm |
| [../profile/](../profile/README.md) | Zahlenwerte als JSON, maßgeblich für den Code |
| [../referenz/](../referenz/README.md) | Handbuch und Datenblatt (nur lokal) |

## Grundsätze

1. Die SVG-Geometrie bleibt unverändert. Korrekturen sind eigene Daten.
2. Ink/Stitch erzeugt die Stiche. Die PES ist Ausgabe- und Kontrollformat.
3. Genau **eine** Stelle berechnet die Zugkompensation.
4. Fehler, Warnung und Hinweis sind getrennt. Erfahrungswerte sind nie Fehler.
5. Eine Vorhersage gilt erst nach einem unabhängigen Stickversuch als geprüft.

## Kennzeichnung

| Zeichen | Bedeutung |
|---|---|
| [Hersteller] | Handbuch oder Datenblatt von Brother |
| [Quellcode] | in der genannten Version nachgelesen |
| [Literatur] | andere Fachquelle, verlinkt |
| [Startwert] | Erfahrungs- oder Schätzwert, ungeprüft |
| [Messwert] | eigene Messung, mit Datum und Bedingungen |
| [offen] | nicht gefunden oder nicht geprüft |

Quellcode belegt, was ein Programm *tut*, nicht dass es auf Stoff gut aussieht.

Stand: 28.12.2026. Schritt 0 und 1 des Fahrplans sind umgesetzt, gestickt wurde noch nichts.
