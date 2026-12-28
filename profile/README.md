# Profile

Diese JSON-Dateien sind die **maßgebliche Quelle** für Zahlenwerte im Code. Die Doku
erklärt sie nur. Bei Widerspruch gilt die JSON-Datei.

| Ordner | Inhalt |
|---|---|
| `maschine/` | Rahmen (`available`: selbst vorhanden), Formate, Grenzen der 880 E |
| `material/` | je Stoff: Vlies, Garn, Nadel, Tempo, Dichte der Füllung, Startwerte der Kompensation |
| `digitalisierung/` | `standard.json`: Sticharten, Unterlage; `pruefregeln.json`: Grenzwerte |
| `kalibrierung/` | Messwerte je Kombination; bisher nur ein Beispiel mit erfundenen Zahlen |

Testmotiv: `../beispiele/truestitch.svg` (eigener Entwurf). Beispiele:
`../beispiele/projekt.json` (Projekt mit Stickobjekten) und
`../beispiele/messung.json` (Rohmessungen, erfunden).

## Regeln

- `null` heißt: unbekannt oder noch nicht festgelegt. Der Code darf nicht raten.
- Einheiten stehen im Feldnamen (`_mm`, `_deg`, `_spm`).
- `material.id` gleich Dateiname ohne Endung.
- `status: startwert` heißt: noch nicht gemessen. Ob eine Kalibrierung vorliegt, erkennt
  der Code an einer passenden Datei in `kalibrierung/`.
- Dateien mit `"example": true` lehnt der Code für echte Exporte ab.
- `fallback_pull_comp`: zwischen den Punkten linear interpolieren, außerhalb gilt der
  Randwert.
- Kalibrierung: eigene Tabelle je `underlay`. Außerhalb der Punkte gilt der
  Startwert des Stoffs.
- `conditions` muss mit den aktuellen Profilen übereinstimmen, sonst gilt die
  Kalibrierung nicht.
- Unterlage: Der erste Eintrag, dessen `below_mm` größer als die Sollbreite ist,
  gilt; `null` gilt für alles darüber.
- Rückrechnung: `needle_width + deviation = target_width`, Kompensation je Seite ist
  `(needle_width - target_width) / 2`.
- Ändert sich der Aufbau, steigt `schema_version`.
