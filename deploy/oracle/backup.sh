#!/usr/bin/env bash
# Back up uploaded PDFs, the search index and the database.
# Run from the project folder:  sudo ./deploy/oracle/backup.sh
set -euo pipefail
cd "$(dirname "$0")/../.."

setting() { sed -n "s/^$1=//p" .env | tail -1 | tr -d '\r' | sed 's/^["'\'']//; s/["'\'']$//'; }

DATA_DIR=${DATA_DIR:-$(setting DATA_DIR)}
DATA_DIR=${DATA_DIR:-/opt/examprep/data}
DATABASE_URL=${DATABASE_URL:-$(setting DATABASE_URL)}
base=${BACKUP_DIR:-/opt/examprep/backups}
target=$base/$(date +%Y%m%d-%H%M%S)
compose="docker compose -f docker-compose.oracle.yml"
mkdir -p "$base"
umask 077
mkdir "$target"

# Stopped briefly so that files, index and database agree with each other.
$compose stop backend qdrant
trap '$compose start qdrant backend' EXIT

tar -C "$DATA_DIR" -czf "$target/files.tar.gz" uploads qdrant
# The password reaches pg_dump through the environment, not the command line.
PGURL=${DATABASE_URL/+psycopg/} docker run --rm --network "${PG_NETWORK:-bridge}" -e PGURL postgres:18 \
  sh -c 'pg_dump --format=custom --no-owner "$PGURL"' >"$target/database.dump"

# Private, but owned by whoever owns the project folder, so it can be copied off the server.
chown -R --reference=. "$target"
echo "Backup written to $target"
ls -lh "$target"
