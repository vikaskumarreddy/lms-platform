#!/usr/bin/env bash
set -euo pipefail
STAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="${1:-./backups}"
mkdir -p "$BACKUP_DIR"

echo "Backing up PostgreSQL database..."
docker compose exec -T postgres pg_dump -U "${POSTGRES_USER:-axisora}" "${POSTGRES_DB:-axisora_media}" | gzip > "$BACKUP_DIR/axisora_db_${STAMP}.sql.gz"

echo "Backing up persistent media volume..."
docker run --rm -v axisora-media-engine_media_data:/media:ro -v "$(pwd)/$BACKUP_DIR:/backup" alpine tar czf "/backup/axisora_media_${STAMP}.tar.gz" -C /media .

echo "Backup complete: $BACKUP_DIR/axisora_db_${STAMP}.sql.gz & axisora_media_${STAMP}.tar.gz"
