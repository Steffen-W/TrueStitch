#!/usr/bin/env bash
# Lädt die Referenz-PDFs und vergleicht sie mit SHA256SUMS.
set -euo pipefail
cd "$(dirname "$0")"

lade() {
  if [[ -s "$1" ]]; then
    echo "vorhanden: $1"
  else
    curl -fL -sS -A "Mozilla/5.0" -o "$1" "$2"
    echo "geladen:   $1"
  fi
}

lade nv880e-handbuch-de.pdf \
  "https://download.brother.com/welcome/doch102372/888g60_g70_g72_om01de.pdf"
lade brother-usb-kompatibilitaet.pdf \
  "https://download.brother.com/welcome/doch100185/usbmedia_888g0x_g1x_g2x_g3x_g6x_g7x_g8x_g9x_en_r24-12.pdf"
lade nv880e-datenblatt.pdf \
  "https://cdn.shopify.com/s/files/1/0400/9279/5035/files/NV880E.pdf"

# Abweichung heißt: Hersteller hat das Dokument geändert, Seitenzahlen prüfen.
sha256sum -c SHA256SUMS
