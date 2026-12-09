#!/usr/bin/env bash
# Backup diário do banco SQLite (cópia consistente mesmo com o app rodando).
# Agende no crontab do usuário renan:
#   15 3 * * * /home/renan/apps/share-finance/deploy/backup.sh
set -euo pipefail
APP=/home/renan/apps/share-finance
DEST=/home/renan/backups/share-finance
KEEP_DAYS=60
mkdir -p "$DEST"
OUT="$DEST/share_finance-$(date +%Y%m%d-%H%M).db"
"$APP/backend/venv/bin/python" - "$APP/backend/share_finance.db" "$OUT" <<'PY'
import sqlite3, sys
src, dst = sqlite3.connect(sys.argv[1]), sqlite3.connect(sys.argv[2])
with dst:
    src.backup(dst)
PY
gzip "$OUT"
find "$DEST" -name 'share_finance-*.db.gz' -mtime +$KEEP_DAYS -delete
