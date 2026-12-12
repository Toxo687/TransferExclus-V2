#!/usr/bin/env bash
# TrackDeck — gestion de la production (Docker requis, rien d'autre).
#
#   ./prod.sh init                 crée .env (domaine + secrets aléatoires)
#   ./prod.sh up                   construit et démarre (migrations appliquées automatiquement)
#   ./prod.sh status | logs [svc]  état des services / journaux
#   ./prod.sh admin <email>        donne les droits administrateur à un compte existant
#   ./prod.sh backup               sauvegarde base + fichiers audio dans ./backups
#   ./prod.sh restore-db <fichier> restaure un dump .sql.gz (écrase la base !)
#   ./prod.sh update               git pull + reconstruction + redémarrage
#   ./prod.sh down                 arrête tout (les données sont conservées)
set -euo pipefail
cd "$(dirname "$0")"

COMPOSE=(docker compose -f docker-compose.yml)
ENV_FILE=".env"
BACKUP_DIR="backups"
BACKUP_RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"

info() { printf '\033[36m[trackdeck]\033[0m %s\n' "$*"; }
die() { printf '\033[31m[trackdeck] ERREUR :\033[0m %s\n' "$*" >&2; exit 1; }

secret() {
  if command -v openssl >/dev/null 2>&1; then openssl rand -hex "$1"
  else head -c "$1" /dev/urandom | od -An -tx1 | tr -d ' \n'; fi
}

exiger_env() {
  [[ -f "$ENV_FILE" ]] || die "$ENV_FILE introuvable : lancez d'abord ./prod.sh init"
  command -v docker >/dev/null 2>&1 || die "Docker n'est pas installé (https://docs.docker.com/engine/install/)"
}

cmd_init() {
  [[ -f "$ENV_FILE" ]] && die "$ENV_FILE existe déjà (supprimez-le d'abord pour le régénérer)."
  local domain="${DOMAIN:-}" email="${ACME_EMAIL:-}"
  [[ -n "$domain" ]] || read -rp "Nom de domaine (ex. trackdeck.fr, ou localhost pour tester) : " domain
  [[ -n "$email" ]] || read -rp "Email pour Let's Encrypt : " email
  [[ -n "$domain" && -n "$email" ]] || die "domaine et email sont obligatoires."
  sed \
    -e "s|^DOMAIN=.*|DOMAIN=${domain}|" \
    -e "s|^ACME_EMAIL=.*|ACME_EMAIL=${email}|" \
    -e "s|^MYSQL_PASSWORD=.*|MYSQL_PASSWORD=$(secret 24)|" \
    -e "s|^MYSQL_ROOT_PASSWORD=.*|MYSQL_ROOT_PASSWORD=$(secret 24)|" \
    -e "s|^JWT_SECRET_KEY=.*|JWT_SECRET_KEY=$(secret 48)|" \
    deploy/prod.env.example > "$ENV_FILE"
  chmod 600 "$ENV_FILE"
  info "$ENV_FILE créé (secrets générés). Complétez si besoin GOOGLE_CLIENT_ID et SMTP_*, puis : ./prod.sh up"
}

cmd_up() {
  exiger_env
  info "Construction et démarrage…"
  "${COMPOSE[@]}" up -d --build --wait
  "${COMPOSE[@]}" ps
  local domain; domain="$(grep -E '^DOMAIN=' "$ENV_FILE" | cut -d= -f2-)"
  info "En ligne : https://${domain}"
}

cmd_admin() {
  exiger_env
  [[ -n "${1:-}" ]] || die "usage : ./prod.sh admin <email>"
  "${COMPOSE[@]}" exec api python -m src.cli promouvoir-admin "$1"
}

cmd_backup() {
  exiger_env
  mkdir -p "$BACKUP_DIR"
  local tag; tag="$(date +%Y-%m-%d_%H%M%S)"
  info "Dump MySQL…"
  "${COMPOSE[@]}" exec -T db sh -c \
    'exec mysqldump -uroot -p"$MYSQL_ROOT_PASSWORD" --single-transaction --quick --routines trackdeck' \
    | gzip > "$BACKUP_DIR/db_${tag}.sql.gz"
  info "Archive des fichiers audio (hors aperçus régénérables)…"
  "${COMPOSE[@]}" exec -T api sh -c 'exec tar -czf - -C /app/backend --exclude=uploads/previews uploads' \
    > "$BACKUP_DIR/uploads_${tag}.tar.gz"
  find "$BACKUP_DIR" -type f -mtime +"$BACKUP_RETENTION_DAYS" -delete
  info "Sauvegarde terminée : $BACKUP_DIR/*_${tag}.*  (rétention ${BACKUP_RETENTION_DAYS} j)"
}

cmd_restore_db() {
  exiger_env
  local fichier="${1:-}"
  [[ -f "$fichier" ]] || die "usage : ./prod.sh restore-db backups/db_XXXX.sql.gz"
  read -rp "Écraser la base de production avec $fichier ? (oui/non) " ok
  [[ "$ok" == "oui" ]] || die "annulé."
  gunzip -c "$fichier" | "${COMPOSE[@]}" exec -T db sh -c 'exec mysql -uroot -p"$MYSQL_ROOT_PASSWORD" trackdeck'
  "${COMPOSE[@]}" restart api
  info "Base restaurée."
}

cmd_update() {
  exiger_env
  git pull --ff-only
  cmd_backup
  cmd_up
  docker image prune -f >/dev/null
}

case "${1:-}" in
  init) cmd_init ;;
  up) cmd_up ;;
  down) exiger_env; "${COMPOSE[@]}" down ;;
  restart) exiger_env; "${COMPOSE[@]}" restart ;;
  status) exiger_env; "${COMPOSE[@]}" ps ;;
  logs) exiger_env; shift; "${COMPOSE[@]}" logs -f --tail=200 "$@" ;;
  admin) shift; cmd_admin "$@" ;;
  backup) cmd_backup ;;
  restore-db) shift; cmd_restore_db "$@" ;;
  update) cmd_update ;;
  *) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
