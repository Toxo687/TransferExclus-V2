# Guide de mise en ligne — TrackDeck

Ce guide résume les étapes exactes pour déployer **TrackDeck** sur un serveur de production (VPS Linux Ubuntu/Debian recommandé, ex. OVHcloud, Hetzner, Scaleway).

---

## 1. Prérequis serveur

Installez les outils système nécessaires :

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip nodejs npm mysql-server ffmpeg nginx certbot python3-certbot-nginx
```

> **Important :** `ffmpeg` est indispensable pour générer les aperçus audio de 20 secondes, vérifier les extraits TikTok et analyser les sorties YouTube.

---

## 2. Base de données MySQL dédiée

Ne jamais utiliser le compte `root` en production. Créez une base et un utilisateur dédiés :

```sql
CREATE DATABASE trackdeck CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'trackdeck_app'@'localhost' IDENTIFIED BY 'REMPLACEZ_PAR_UN_MOT_DE_PASSE_FORT';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX ON trackdeck.* TO 'trackdeck_app'@'localhost';
FLUSH PRIVILEGES;
```

Les tables et migrations sont créées automatiquement au premier démarrage du backend.

---

## 3. Configuration `backend/.env`

Copiez le modèle puis éditez-le :

```bash
cp backend/.env.example backend/.env
nano backend/.env
```

Variables indispensables en production :

```env
ENVIRONMENT=production
DATABASE_URL=mysql+pymysql://trackdeck_app:REMPLACEZ_PAR_UN_MOT_DE_PASSE_FORT@localhost:3306/trackdeck

# Votre domaine final (sans slash à la fin)
ALLOWED_ORIGINS=https://votre-domaine.fr,https://www.votre-domaine.fr

# Reverse proxy local (Nginx / Caddy)
TRUSTED_PROXIES=127.0.0.1,::1

# Clé secrète aléatoire (>= 48 caractères) — générez-la avec :
# python3 -c "import secrets; print(secrets.token_hex(48))"
JWT_SECRET_KEY=REMPLACEZ_PAR_UNE_CLE_ALEATOIRE_LONGUE

# Connexion Google ("Continuer avec Google")
GOOGLE_CLIENT_ID=VOTRE_ID_CLIENT_GOOGLE.apps.googleusercontent.com

# Envoi d'emails (réinitialisation de mot de passe)
SMTP_HOST=smtp.votre-fournisseur.fr
SMTP_PORT=587
SMTP_USER=noreply@votre-domaine.fr
SMTP_PASSWORD=VOTRE_MOT_DE_PASSE_SMTP
SMTP_FROM=noreply@votre-domaine.fr
```

### Rappel Google Cloud Console (pour « Continuer avec Google »)

Dans **Google Cloud Console → Google Auth Platform → Clients → votre client Web** :
- Ajoutez `https://votre-domaine.fr` (et `https://www.votre-domaine.fr` si utilisé) dans **Origines JavaScript autorisées**.
- Dans **Audience**, passez l'application en mode **Production** (sinon seuls vos comptes de test peuvent se connecter).

### Personnalisation des mentions légales

Avant le lancement, pensez à vérifier dans `frontend/src/views/LegalView.vue` :
- `EMAIL_CONTACT` (par défaut `contact@trackdeck.fr`)
- `HEBERGEUR_NOM`, `HEBERGEUR_ADRESSE`, `HEBERGEUR_SITE` (selon votre hébergeur réel).

---

## 4. Installation des dépendances & compilation du site

```bash
# 1. Environnement Python backend
cd backend
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
deactivate
cd ..

# 2. Compilation du frontend Vue (produit frontend/dist/)
cd frontend
npm install
npm run build
cd ..
```

> En mode `ENVIRONMENT=production`, le serveur backend sert automatiquement les fichiers compilés de `frontend/dist/` ainsi que `/api/*` et `/api/health`.

---

## 5. Service système (`systemd`)

Créez `/etc/systemd/system/trackdeck.service` (adaptez `/opt/trackdeck` et `www-data` selon votre dossier/utilisateur) :

```ini
[Unit]
Description=TrackDeck Backend & Web Server
After=network.target mysql.service

[Service]
User=www-data
Group=www-data
WorkingDirectory=/opt/trackdeck/backend
EnvironmentFile=/opt/trackdeck/backend/.env
ExecStart=/opt/trackdeck/backend/venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000 --workers 1
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

> Utilisez `--workers 1` afin que la veille YouTube (toutes les 15 min) et les limites de requêtes en mémoire ne soient pas dupliquées.

Activez et démarrez le service :

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now trackdeck
sudo systemctl status trackdeck
curl http://127.0.0.1:8000/api/health
```

---

## 6. Reverse Proxy Nginx + HTTPS gratuit (Let's Encrypt)

Créez `/etc/nginx/sites-available/trackdeck` :

```nginx
server {
    listen 80;
    server_name votre-domaine.fr www.votre-domaine.fr;

    # Autorise l'upload de fichiers audio jusqu'à 105 Mo
    client_max_body_size 105M;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 180s;
    }
}
```

Activez le site et obtenez le certificat HTTPS :

```bash
sudo ln -s /etc/nginx/sites-available/trackdeck /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
sudo certbot --nginx -d votre-domaine.fr -d www.votre-domaine.fr
```

---

## 7. Journaux serveur & Maintenance

- **Journaux d'activité quotidiens** : créés automatiquement dans `backend/logs/YYYY-MM-DD.log` (connexions, IP, messagerie, échanges, transferts, actions artistes et modération). Les fichiers de plus de 365 jours sont purgés automatiquement.
- **Stockage audio** : sauvegardez régulièrement le dossier `backend/uploads/` et la base MySQL `trackdeck`.
- **Santé du service** : `GET https://votre-domaine.fr/api/health` retourne `{"status": "ok", "app": "TrackDeck"}`.
- **Compte Administrateur** : après création de votre compte sur le site, passez-le en administrateur via MySQL :
  ```sql
  UPDATE utilisateurs SET est_admin = 1, est_premium = 1, premium_permanent = 1 WHERE email = 'votre@email.fr';
  ```
