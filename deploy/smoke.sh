#!/usr/bin/env bash
# Check a running compose stack: register, upload a scanned PDF, wait until it is searchable.
set -euo pipefail

BASE=${BASE:-http://localhost:3000/api}
work=$(mktemp -d)
curl() { command curl -sS --fail-with-body -b "$work/jar" -c "$work/jar" -H 'X-Requested-With: smoke' "$@"; }

login() {
  curl -H 'Content-Type: application/json' -o /dev/null "$BASE/auth/login" \
    -d "{\"email\":\"smoke@example.com\",\"password\":\"$SMOKE_PASSWORD\"}"
}
search() {
  result=$(curl -H 'Content-Type: application/json' "$BASE/search" -d '{"query":"how are hash collisions resolved"}')
  echo "$result"
  grep -qi 'chaining' <<<"$result"
}
SMOKE_PASSWORD=${SMOKE_PASSWORD:-$(date +%s%N)}

for _ in $(seq 1 60); do curl "$BASE/health" >/dev/null 2>&1 && break; sleep 2; done
curl "$BASE/health"; echo

if [ "${1:-}" = "verify" ]; then
  login
  search
  curl "$BASE/documents" | grep -q '"index_status":"done"'
  # The stored file itself must still be downloadable.
  id=$(curl "$BASE/documents" | sed -n 's/.*"id":"\([^"]*\)".*/\1/p')
  curl "$BASE/documents/$id/file" | head -c 5 | grep -q '%PDF-'
  echo "Data survived."
  exit 0
fi

# An image-only page, so that OCR has to run inside the container.
docker compose exec -T backend python - >"$work/scan.pdf" <<'PY'
import sys
import pymupdf

with pymupdf.open() as text, pymupdf.open() as scan:
    page = text.new_page()
    page.insert_text((50, 80), "Hashing resolves collisions by separate chaining.", fontsize=14)
    scan.new_page().insert_image(page.rect, stream=page.get_pixmap(dpi=200).tobytes("png"))
    sys.stdout.buffer.write(scan.tobytes())
PY

curl -H 'Content-Type: application/json' -o /dev/null "$BASE/auth/register" \
  -d "{\"email\":\"smoke@example.com\",\"password\":\"$SMOKE_PASSWORD\",\"name\":\"Smoke\"}"
curl -o /dev/null "$BASE/documents/upload" \
  -F "file=@$work/scan.pdf;type=application/pdf" -F doc_type=study_material

# The first document downloads the search models, so allow several minutes.
for _ in $(seq 1 120); do
  docs=$(curl "$BASE/documents")
  case "$docs" in
    *'"index_status":"done"'*) break ;;
    *'"index_status":"failed"'* | *'"status":"failed"'*) echo "$docs"; exit 1 ;;
  esac
  sleep 5
done

search
echo "Smoke test passed."
