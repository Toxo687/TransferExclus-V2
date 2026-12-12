#!/usr/bin/env bash
# Sauvegarde quotidienne MySQL + fichiers audio TrackDeck (retention 7 jours)
# A placer en cron : 0 4 * * * /opt/trackdeck/deploy/backup.sh
set -euo pipefail

BACKUP_DIR="/var/backups/trackdeck"
APP_DIR="/opt/trackdeck"
DB_NAME="trackdeck"
DB_USER="trackdeck_app"
# Renseignez DB_PASS via ~/.my.cnf (chmod 600) pour ne jamais exposer le mot de passe en ligne de commande
DATE_TAG="$(date +%Y-%m-%d_%H%M)"

mkdir -p "${BACKUP_DIR}"

# 1. Dump MySQL compresse
mysqldump --single-transaction --quick -u "${DB_USER}" "${DB_NAME}" | gzip > "${BACKUP_DIR}/db_${DATE_TAG}.sql.gz"

# 2. Archive des fichiers audio uploads (hors previews regenerables)
tar -czf "${BACKUP_DIR}/uploads_${DATE_TAG}.tar.gz" -C "${APP_DIR}/backend" --exclude='uploads/previews' uploads

# 3. Rotation : supprime les sauvegardes de plus de 7 jours
find "${BACKUP_DIR}" -type f -mtime +7 -delete

echo "[OK] Sauvegarde TrackDeck terminee : ${DATE_TAG}"
