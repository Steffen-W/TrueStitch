# Vorhandene Tools

Grundsatz: vorhandene Bausteine verwenden, nur die Lücke selbst entwickeln. TrueStitch benutzt
**Ink/Stitch** für die Stiche. Selbst entwickelt sind das Aufbereiten der SVG, die Zerlegung schmaler Flächen,
Zwilling, Kalibrierung, Prüfregeln und Oberfläche.

## Vergleich

Grundlage sind READMEs und Quellcode vom 28.12.2026. **Außer Ink/Stitch wurde keines der Programme
ausprobiert.**

| Projekt | Lizenz | Stärke | Schwäche für uns |
|---|---|---|---|
| [Ink/Stitch](https://github.com/inkstitch/inkstitch) | GPL-3.0 | ausgereift, seit 2016, aktiv | keine einfache Oberfläche |
| [Embroidery Magic](https://github.com/9valleb9/embroidery-magic) | MIT | Stoffprofile, Prüfung, Ink/Stitch in Docker | verändert die Geometrie, siehe unten |
| [LumaStitch](https://github.com/Cretezy/LumaStitch) | GPL-3.0 | SVG bleibt Vektor, Simulator | eigene Stich-Engine; Tabelle der Sticktests ist noch leer |
| [Needle & Pixel](https://github.com/jagantoe/embroidery) | GPL-3.0 | Vergleich mit handgemachter Datei | rastert SVG, laut README nie gestickt |
| [Lilo](https://github.com/Kadwood/lilo) | GPL-3.0 | WLAN-Versand an Brother | Desktop-App, größer als nötig |
| [tatami.ninja](https://github.com/theanam/tatami.ninja) | im README „open source“, Lizenz auf GitHub nicht erkannt | viele Objektfunktionen | eigene Stich-Engine |

Alle außer Ink/Stitch gibt es erst seit Oktober 2026.

## Warum Embroidery Magic nicht die Basis ist [Quellcode]

SVGs werden dort in Pixel umgewandelt (20 je mm) und neu nachgezeichnet. Die
Auflösung von 0,05 mm wäre noch gut genug, die Schritte danach sind das Problem:

- Löcher unter 0,8 mm² werden geschlossen. Das betrifft runde Löcher bis etwa
  1,0 mm Durchmesser.
- Kleinteile unter 1 mm² entfallen, schmale Farbstreifen gehen in Nachbarn auf.
- Konturen werden vereinfacht, Farbflächen wachsen um einen Pixel.
- Bei Satin werden Linien unter 1 mm auf 1 mm verbreitert.

Für bunte Logos ist das sinnvoll. Für Formen mit festen Maßen ginge aber
der Bezug zum Soll verloren, den der Zwilling braucht.

## Was wir daraus nutzen

Aus Embroidery Magic stammen Startwerte für Reihenabstand und Zugabe je Stoff und die Grenze von
25.000 Stichen, siehe [03-parameter.md](03-parameter.md). Für Satin auf Jersey verwendet es 0,48 mm Abstand
und nur bei hellem Garn auf dunklem Stoff 0,40 mm [Quellcode]. Unser Startwert von 0,40 mm ist für dunkles
Garn also eher dicht.

Übliche Faustregeln und wie TrueStitch damit umgeht:

| Faustregel | In TrueStitch |
|---|---|
| unter 1 mm Laufstich, 1–7 mm Satin, darüber Füllstich | Satin bis 6 mm, damit die Nadelbreite unter 7 mm bleibt |
| Stichrichtung quer zum Strich | ja, bei jedem Satin |
| pro Buchstabenstrich eine Spalte | ja, was geradeaus oder in einem Bogen weitergeht, bleibt zusammen |
| gleicher Füllwinkel für gleichmäßigen Glanz | ja, einstellbar |
| feine Linien als dreifacher Laufstich | nein, einfacher Laufstich |
| Striche unter 1,2 mm auf Maschenware verbreitern | nein, die Vorlage bleibt, wie sie ist |
| jede Farbe nur ein Block | nein, die Lagen gehen vor; ein Hinweis nennt vermeidbare Farbwechsel |

Geprüfter Stand Embroidery Magic: Commit `360489d`, Dateien `vectorize.py`,
`export.py`, `fabrics.py`, `svg_out.py`.
