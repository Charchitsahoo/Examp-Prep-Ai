#!/usr/bin/env bash
# Restore uploaded PDFs and the search index from a backup folder.
# The database is NOT touched; see docs/ORACLE.md.
#   sudo ./deploy/oracle/restore.sh /opt/examprep/backups/20260101-120000
set -euo pipefail
source_dir=$(realpath "${1:?usage: restore.sh <backup folder>}")
cd "$(dirname "$0")/../.."

setting() { sed -n "s/^$1=//p" .env | tail -1 | tr -d '\r'; }
DATA_DIR=${DATA_DIR:-$(setting DATA_DIR)}
DATA_DIR=${DATA_DIR:-/opt/examprep/data}
compose="docker compose -f docker-compose.oracle.yml"
archive="$source_dir/files.tar.gz"
tar -tzf "$archive" >/dev/null

if [ "${CONFIRM:-}" != "restore" ]; then
  read -r -p "Replace uploads and search index in $DATA_DIR? Type 'restore': " CONFIRM
  [ "$CONFIRM" = "restore" ] || { echo "Cancelled."; exit 1; }
fi

$compose stop backend qdrant
# Current data is set aside, not deleted.
aside="$DATA_DIR/before-restore-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$aside"
for name in uploads qdrant; do
  [ -e "$DATA_DIR/$name" ] && mv "$DATA_DIR/$name" "$aside/"
done
tar -C "$DATA_DIR" -xzf "$archive"
$compose start qdrant backend
echo "Restored. The previous files are in $aside; delete that folder once you are satisfied."
