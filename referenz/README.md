# Referenzdokumente

Die PDFs liegen nur lokal und stehen in `.gitignore`: Das Urheberrecht liegt bei
Brother. Versioniert sind die Quellen und Prüfsummen.

Nachladen: `./referenz/laden.sh`

| Datei | Inhalt | Quelle |
|---|---|---|
| `nv880e-handbuch-de.pdf` | Bedienungsanleitung, Produktcode 888-G60/G70/G72, 68 Seiten | [Brother-Supportseite](https://support.brother.com/g/b/manualtop.aspx?c=de&lang=de&prod=hf_inovnv880eeuk) |
| `brother-usb-kompatibilitaet.pdf` | geprüfte USB-Sticks, Stand 12/2024 | dieselbe Seite |
| `nv880e-datenblatt.pdf` | Datenblatt, Stand 2021.08 | Kopie bei einem Händler |

In der Doku stehen immer die **gedruckten** Seitenzahlen des Handbuchs. Im
PDF-Betrachter ist es jeweils die Seite + 2 (gedruckt 46 = PDF 48).

Text durchsuchen: `pdftotext -layout referenz/nv880e-handbuch-de.pdf - | less`
