# TrueStitch – Dokumentation

TrueStitch macht aus einer SVG eine PES-Datei für die **Brother Innov-is 880 E**. Es läuft auf dem
eigenen Rechner und wird im Browser bedient. Vorlage, Stiche und das voraussichtliche Ergebnis
(digitaler Zwilling) liegen dort übereinander.

Diese Seiten beschreiben, was das Programm heute tut. Was fehlt oder ungeprüft ist, steht nur in
[08-offen.md](08-offen.md). **Gestickt wurde noch nichts.**

| Datei | Inhalt |
|---|---|
| [01-maschine.md](01-maschine.md) | Daten der 880 E, Rahmen, Übertragung |
| [02-stickwissen.md](02-stickwissen.md) | Sticharten, Verzug, Unterlage, Material, Fehlersuche |
| [03-parameter.md](03-parameter.md) | Stichwerte, Zugabe, Prüfregeln, Profile |
| [04-technik.md](04-technik.md) | Von der SVG zur PES, Ink/Stitch, fertiges Programm |
| [05-digitaler-zwilling.md](05-digitaler-zwilling.md) | Garnbild, Rechenmodell, Kontrolle |
| [06-oberflaeche.md](06-oberflaeche.md) | Oberfläche, Kommandozeile, Umfang, Testmotiv |
| [07-vorhandene-tools.md](07-vorhandene-tools.md) | Andere Programme und was wir daraus nutzen |
| [08-offen.md](08-offen.md) | Was fehlt, was ungeprüft ist |
| [09-kalibrieren.md](09-kalibrieren.md) | Testplatten sticken, ablesen, eintragen |
| [10-erster-sticktest.md](10-erster-sticktest.md) | Checkliste für den ersten Tag an der Maschine |
| [installation-mit-python.md](installation-mit-python.md) | Installation ohne das fertige Programm |
| [../AGENTS.md](../AGENTS.md) | Kurzanleitung für KI-Agenten |
| [../profile/](../profile/README.md) | Zahlenwerte als JSON, maßgeblich für den Code |
| [../referenz/](../referenz/README.md) | Handbuch und Datenblatt (nur lokal) |

## Grundsätze

1. Die hochgeladene SVG bleibt unverändert. Korrekturen wirken nur auf die Stiche.
2. Ink/Stitch erzeugt die Stiche. Die PES ist Ausgabe- und Kontrollformat.
3. Genau **eine** Stelle berechnet die Zugabe für den Verzug.
4. Was sich nicht sticken lässt, fehlt und wird gemeldet. Der Rest wird trotzdem gestickt.
5. Erfahrungswerte führen nur zu Hinweisen. Sie verhindern nie den Download.
6. Eine Vorhersage gilt erst nach einem unabhängigen Stickversuch als geprüft.

## Kennzeichnung

| Zeichen | Bedeutung |
|---|---|
| [Hersteller] | Handbuch oder Datenblatt von Brother |
| [Quellcode] | in der genannten Version nachgelesen |
| [Literatur] | andere Fachquelle, verlinkt |
| [Startwert] | Erfahrungs- oder Schätzwert, ungeprüft |
| [Messwert] | eigene Messung am Rechner, mit Datum |

Quellcode belegt, was ein Programm *tut*, nicht dass es auf Stoff gut aussieht.

Stand: 29.12.2026.
