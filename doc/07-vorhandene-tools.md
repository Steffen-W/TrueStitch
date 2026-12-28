# Vorhandene Tools

Grundsatz: vorhandene Bausteine verwenden, nur die Lücke selbst entwickeln.
Grundlage sind READMEs und Quellcode vom 28.12.2026. **Ausprobiert wurde noch keines
der Programme.**

## Vergleich

| Projekt | Lizenz | Stärke | Schwäche für uns |
|---|---|---|---|
| [Ink/Stitch](https://github.com/inkstitch/inkstitch) | GPL-3.0 | ausgereift, seit 2016, aktiv | keine einfache Oberfläche |
| [Embroidery Magic](https://github.com/9valleb9/embroidery-magic) | MIT | Stoffprofile, Prüfung, Ink/Stitch in Docker | verändert die Geometrie, siehe unten |
| [LumaStitch](https://github.com/Cretezy/LumaStitch) | GPL-3.0 | SVG bleibt Vektor, Simulator | eigene Stich-Engine; Tabelle der Sticktests ist noch leer |
| [Needle & Pixel](https://github.com/jagantoe/embroidery) | GPL-3.0 | Vergleich mit handgemachter Datei | rastert SVG, laut README nie gestickt |
| [Lilo](https://github.com/Kadwood/lilo) | GPL-3.0 | WLAN-Versand an Brother | Desktop-App, größer als nötig |
| [tatami.ninja](https://github.com/theanam/tatami.ninja) | im README „open source“, Lizenz auf GitHub nicht erkannt | viele Objektfunktionen | eigene Stich-Engine |

Alle außer Ink/Stitch gibt es erst seit Oktober 2026.

## Entscheidung

- **Ink/Stitch** ist die Stich-Engine.
- **Embroidery Magic** ist Fundgrube und Vergleich, **nicht** die Basis. Einzelne
  Teile dürfen wir wegen der MIT-Lizenz übernehmen: Aufruf von Ink/Stitch,
  Docker-Aufbau, Stoffprofile, Rücklesen der PES.
- **LumaStitch** dient als zweiter Vergleich.
- Selbst entwickelt werden Objektmodell, Zwilling, Kalibrierung und Oberfläche.

### Warum Embroidery Magic nicht die Basis ist [Quellcode]

SVGs werden dort in Pixel umgewandelt (20 je mm) und neu nachgezeichnet. Die
Auflösung von 0,05 mm wäre noch gut genug, die Schritte danach sind das Problem:

- Löcher unter 0,8 mm² werden geschlossen. Das betrifft runde Löcher bis etwa
  1,0 mm Durchmesser.
- Kleinteile unter 1 mm² entfallen, schmale Farbstreifen gehen in Nachbarn auf.
- Konturen werden vereinfacht, Farbflächen wachsen um einen Pixel.
- Bei Satin werden Linien unter 1 mm auf 1 mm verbreitert.

Für bunte Logos ist das sinnvoll. Für Formen mit festen Maßen ginge aber
der Bezug zum Soll verloren, den der Zwilling braucht.

## Nützliche Funktionen in Ink/Stitch

| Funktion | Nutzen |
|---|---|
| Generate Test Swatches | schnelle Testfelder für einen Parameter |
| Density Map | zu dichte Stellen anzeigen |
| Troubleshoot Objects | fehlerhafte Formen finden |
| Lettering | fertige Schriften, besser als kleine Schrift selbst zu zerlegen |

## Übernommene Faustregeln

Alles **Startwerte** für die Automatik, keine festen Regeln.

| Regel | Einschränkung |
|---|---|
| unter 1 mm Laufstich, 1–7 mm Satin, darüber Füllstich | Form und Stoff können anders entscheiden |
| feine Linien als dreifacher Laufstich | mehr Einstiche an derselben Stelle |
| Stichrichtung quer zum Strich | an Ecken und Verzweigungen gesondert festlegen |
| pro Buchstabenstrich eine Spalte | – |
| Flächen unter schmale Konturen laufen lassen | Lagen zählen, Brother warnt ab drei |
| Nachbarfarben 0,3 mm überlappen | nur, wo sie sich berühren |
| gleicher Füllwinkel für gleichmäßigen Glanz | Garn und Licht wirken mit |
| helles Garn auf dunkel: Unterlage und dichter | nicht bei feinen Laufstichen |
| Striche unter 1,2 mm auf Maschenware verbreitern | nur als Vorschlag, nie automatisch |

Embroidery Magic verwendet für Satin auf Jersey 0,48 mm Abstand und nur bei hellem
Garn auf dunklem Stoff 0,40 mm [Quellcode]. Unser Startwert 0,40 mm passt also für
helle Motive auf dunklem Stoff.

Nicht übernommen: „jede Farbe nur ein Block“. Lagen gehen vor.

Geprüfter Stand Embroidery Magic: Commit `360489d`, Dateien `vectorize.py`,
`export.py`, `fabrics.py`, `svg_out.py`.
