# Guide de mise en production — TrackDeck

Deux méthodes :

- **A. Docker (recommandée)** : un seul prérequis (Docker), HTTPS automatique, sauvegardes et mises à jour en une commande.
- **B. Installation manuelle** (systemd + Nginx + Certbot), en annexe.

---

## A. Déploiement Docker

### A.1 Prérequis

- Un serveur Linux (Ubuntu/Debian…), 2 Go de RAM minimum, ports **80** et **443** ouverts.
- Un nom de domaine dont l'enregistrement DNS **A** (et AAAA si IPv6) pointe vers le serveur.
- Docker Engine + plugin Compose : `curl -fsSL https://get.docker.com | sh`

Tout le reste (MySQL 8.4, Python, ffmpeg, build du site, certificat Let's Encrypt) est fourni par les conteneurs.

### A.2 Installation (5 minutes)

```bash
git clone <url-du-depot> /opt/trackdeck && cd /opt/trackdeck
chmod +x prod.sh
./prod.sh init      # demande le domaine + l'email Let's Encrypt, génère .env et tous les secrets
nano .env           # SMTP_* (indispensable : code de confirmation à l'inscription), GOOGLE_CLIENT_ID (optionnel)
./prod.sh up        # construit, applique les migrations, démarre ; HTTPS actif en ~1 minute
```

Puis créez votre compte sur le site et donnez-lui les droits administrateur :

```bash
./prod.sh admin votre@email.fr
```

### A.3 Ce qui tourne

| Service | Rôle | Exposé |
|---|---|---|
| `caddy` | HTTPS automatique (Let's Encrypt), HTTP→HTTPS, compression, limite d'upload | 80, 443 |
| `api` | FastAPI + site Vue compilé, migrations Alembic au démarrage, 1 worker | réseau interne |
| `db` | MySQL 8.4, compte applicatif dédié (pas root) | **jamais** (réseau isolé sans Internet) |

Données persistantes (volumes Docker) : `trackdeck_db_data`, `trackdeck_uploads`, `trackdeck_logs`, `trackdeck_caddy_data` (certificats).

### A.4 Exploitation

| Commande | Effet |
|---|---|
| `./prod.sh status` | état et santé des conteneurs |
| `./prod.sh logs [api\|db\|caddy]` | journaux en direct |
| `./prod.sh backup` | dump MySQL + archive des fichiers audio dans `./backups` (rétention 14 j) |
| `./prod.sh restore-db backups/db_….sql.gz` | restaure la base (confirmation demandée) |
| `./prod.sh update` | `git pull` → sauvegarde → reconstruction → redémarrage (migrations incluses) |
| `./prod.sh restart` / `./prod.sh down` | redémarre / arrête (données conservées) |

Sauvegarde quotidienne automatique (`crontab -e`) — copiez aussi `backups/` hors du serveur :

```cron
0 4 * * * cd /opt/trackdeck && ./prod.sh backup >> /var/log/trackdeck-backup.log 2>&1
```

Supervision : `https://votre-domaine/api/health` (processus) et `/api/health/ready` (base de données).

### A.5 Tester la pile de production en local

Dans `.env` : `DOMAIN=localhost`, `HTTP_PORT=8080`, `HTTPS_PORT=8443`, puis `./prod.sh up` et
`https://localhost:8443` (certificat local auto-signé : avertissement du navigateur attendu).

### A.6 Cloudflare

Si le domaine passe par le proxy Cloudflare (nuage orange), mettez `TRUST_CF_CONNECTING_IP=true` dans `.env`
(sinon tous les visiteurs auraient l'IP de Cloudflare pour le limiteur anti-bruteforce) et le mode SSL **Full (strict)**.

---

## Checklist avant ouverture au public

1. **Google Auth Platform** :
   - Ajoutez `https://votre-domaine.fr` dans *Clients → Origines JavaScript autorisées*.
   - Dans *Audience*, passez l'application en mode **Production** (sinon seuls vos comptes de test peuvent se connecter).
   - Dans *Google Groups* (`trackdeck-support@googlegroups.com`), autorisez *« Tous les internautes sur le Web »* à publier pour recevoir les emails de support.
2. **Mentions légales** : vérifiez le nom/adresse de votre hébergeur dans `frontend/src/views/LegalView.vue` (puis `./prod.sh up` pour reconstruire).
3. **Compte admin** : `./prod.sh admin votre@email.fr` (aucun compte n'est jamais promu automatiquement).
   Depuis `/admin`, **« Bloquer tout le Premium »** permet de lancer en mode 100 % gratuit.
4. **Sauvegardes** : cron ci-dessus + copie régulière hors serveur ; testez une restauration.
5. **SMTP** configuré : **obligatoire**. Chaque inscription par email exige un code de confirmation envoyé par mail ; sans SMTP l'inscription par email renvoie 503 (seul Google reste possible) et la réinitialisation par email est indisponible. Les comptes jamais confirmés sont supprimés après 48 h.
6. **Journaux d'audit** : volume `trackdeck_logs` (`docker compose exec api ls logs`), purge automatique après 365 jours.

---

## Migration depuis une ancienne installation

La migration baseline Alembic adopte une base existante sans supprimer de données (tables et colonnes
manquantes ajoutées, version enregistrée). **Sauvegardez la base et `backend/uploads/` avant.**

- Vers Docker : importez le dump avec `./prod.sh restore-db dump.sql.gz` puis copiez les fichiers audio dans le
  volume : `docker compose cp ./uploads/. api:/app/backend/uploads/`.
- En restant sur l'installation manuelle : voir B.7.

---

## B. Annexe — installation manuelle (systemd + Nginx)

### B.1 Prérequis serveur

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip nodejs npm mysql-server ffmpeg nginx certbot python3-certbot-nginx
```

> **`ffmpeg`** est indispensable pour les aperçus audio de 20 secondes, l'analyse TikTok et la veille YouTube.

---

### B.2 Base de données MySQL dédiée

Ne jamais utiliser `root` en production. Créez une base et un compte dédiés :

```sql
CREATE DATABASE trackdeck CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'trackdeck_app'@'localhost' IDENTIFIED BY 'REMPLACEZ_PAR_UN_MOT_DE_PASSE_FORT';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX ON trackdeck.* TO 'trackdeck_app'@'localhost';
FLUSH PRIVILEGES;
```

Le schéma est géré par **Alembic** : `python -m src.cli migrer` (exécuté automatiquement par le service systemd avant chaque démarrage) crée ou met à niveau toutes les tables. Une base existante créée par une ancienne version est adoptée sans perte de données.

---

### B.3 Installation du projet & compilation du site

```bash
sudo mkdir -p /opt/trackdeck
sudo chown -R $USER:$USER /opt/trackdeck
# Copiez ou clonez le projet dans /opt/trackdeck, puis :

# 1. Environnement Python backend
cd /opt/trackdeck/backend
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements/prod.txt
deactivate

# 2. Compilation du frontend Vue (produit frontend/dist/)
cd /opt/trackdeck/frontend
npm install
npm run build
```

---

### B.4 Configuration `backend/.env`

```bash
cp /opt/trackdeck/backend/.env.example /opt/trackdeck/backend/.env
nano /opt/trackdeck/backend/.env
```

Variables de production recommandées :

```env
ENVIRONMENT=production
DATABASE_URL=mysql+pymysql://trackdeck_app:REMPLACEZ_PAR_UN_MOT_DE_PASSE_FORT@localhost:3306/trackdeck?charset=utf8mb4

# Votre domaine final (sans slash final)
ALLOWED_ORIGINS=https://votre-domaine.fr,https://www.votre-domaine.fr
TRUSTED_PROXIES=127.0.0.1,::1

# OBLIGATOIRE (le serveur refuse de démarrer sans) :
#   python3 -c "import secrets; print(secrets.token_hex(48))"
JWT_SECRET_KEY=REMPLACEZ_PAR_UNE_CLE_ALEATOIRE_LONGUE
# Uniquement si TOUT le trafic passe par Cloudflare (sinon laisser false)
TRUST_CF_CONNECTING_IP=false

# ID client OAuth Web Google
GOOGLE_CLIENT_ID=VOTRE_ID_CLIENT_GOOGLE.apps.googleusercontent.com

# Emails de réinitialisation de mot de passe (ex. Brevo gratuit : 300 emails/jour)
SMTP_HOST=smtp-relay.brevo.com
SMTP_PORT=587
SMTP_USER=votre-identifiant-smtp
SMTP_PASSWORD=votre-cle-smtp
SMTP_FROM=trackdeck-support@googlegroups.com
```

Donnez les droits propres à `www-data` sur le stockage et les logs :

```bash
sudo mkdir -p /opt/trackdeck/backend/uploads /opt/trackdeck/backend/logs
sudo chown -R www-data:www-data /opt/trackdeck/backend/uploads /opt/trackdeck/backend/logs
sudo chmod 600 /opt/trackdeck/backend/.env
sudo chown www-data:www-data /opt/trackdeck/backend/.env
```

---

### B.5 Activation du service `systemd` & Nginx + HTTPS

```bash
# 1. Service backend (sert aussi frontend/dist/ automatiquement en production)
sudo cp /opt/trackdeck/deploy/trackdeck.service /etc/systemd/system/trackdeck.service
sudo systemctl daemon-reload
sudo systemctl enable --now trackdeck
curl http://127.0.0.1:8000/api/health

# 2. Reverse proxy Nginx (pensez à remplacer votre-domaine.fr dans le fichier)
sudo cp /opt/trackdeck/deploy/nginx-trackdeck.conf /etc/nginx/sites-available/trackdeck
sudo nano /etc/nginx/sites-available/trackdeck
sudo ln -s /etc/nginx/sites-available/trackdeck /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx

# 3. Certificat HTTPS gratuit Let's Encrypt
sudo certbot --nginx -d votre-domaine.fr -d www.votre-domaine.fr
```

---

### B.6 Admin, sauvegardes, checklist

```bash
cd /opt/trackdeck/backend && sudo -u www-data venv/bin/python -m src.cli promouvoir-admin votre@email.fr
chmod +x /opt/trackdeck/deploy/backup.sh   # puis cron : 0 4 * * * /opt/trackdeck/deploy/backup.sh
```

Puis suivez la *Checklist avant ouverture au public* ci-dessus.

---

### B.7 Mise à jour d'une installation existante

```bash
cd /opt/trackdeck && git pull
cd backend && source venv/bin/activate && pip install -r requirements/prod.txt && deactivate
# Vérifiez que JWT_SECRET_KEY est bien défini dans backend/.env (obligatoire désormais)
sudo cp /opt/trackdeck/deploy/trackdeck.service /etc/systemd/system/trackdeck.service
sudo systemctl daemon-reload && sudo systemctl restart trackdeck
curl http://127.0.0.1:8000/api/health/ready
```

Au premier démarrage, la migration baseline Alembic adopte la base existante (aucune donnée supprimée).
