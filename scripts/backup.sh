#!/usr/bin/env bash
# One zip per month of dados/ in backup/, for the manual copy to Google Drive. Each zip holds the
# month's raw files (same layout as the vault: <agency>/AAAA-MM/...), a copy of the registry and
# SHA256SUMS.txt, so a downloaded zip can be checked with `sha256sum -c SHA256SUMS.txt`.
set -euo pipefail
cd "$(dirname "$0")/.."
.venv/bin/python -m tcc_data verify --root dados
mkdir -p backup
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
months=$(find dados -mindepth 2 -maxdepth 2 -type d -not -path 'dados/.*' \
    -name '[0-9][0-9][0-9][0-9]-[0-9][0-9]' -printf '%f\n' | sort -u)
for m in $months; do
    out="$PWD/backup/tcc-data_$m.zip"
    rm -f "$out"
    (cd dados && find . -path "./*/$m/*" -not -path './.*' -type f -printf '%P\n' | sort) > "$tmp/files"
    (cd dados && zip -q -X "$out" -@ < "$tmp/files" && xargs -d '\n' sha256sum < "$tmp/files") > "$tmp/SHA256SUMS.txt"
    zip -q -X -j "$out" "$tmp/SHA256SUMS.txt" registro/extracoes.csv
    echo "$out: $(wc -l < "$tmp/files") files, $(du -h "$out" | cut -f1)"
done
