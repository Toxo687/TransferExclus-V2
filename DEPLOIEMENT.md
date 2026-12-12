# Guide de mise en ligne — TrackDeck

Ce guide résume toutes les étapes pour déployer **TrackDeck** sur un VPS Linux Ubuntu/Debian (ex. OVHcloud, Hetzner, Scaleway).
Les fichiers de configuration prêts à l'emploi sont déjà disponibles dans le dossier `deploy/`.

---

## 1. Prérequis serveur

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip nodejs npm mysql-server ffmpeg nginx certbot python3-certbot-nginx
```

> **`ffmpeg`** est indispensable pour les aperçus audio de 20 secondes, l'analyse TikTok et la veille YouTube.

---

## 2. Base de données MySQL dédiée

Ne jamais utiliser `root` en production. Créez une base et un compte dédiés :

```sql
CREATE DATABASE trackdeck CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'trackdeck_app'@'localhost' IDENTIFIED BY 'REMPLACEZ_PAR_UN_MOT_DE_PASSE_FORT';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX ON trackdeck.* TO 'trackdeck_app'@'localhost';
FLUSH PRIVILEGES;
```

Toutes les tables (y compris `parametres_site`) sont créées automatiquement au premier démarrage.

---

## 3. Installation du projet & compilation du site

```bash
sudo mkdir -p /opt/trackdeck
sudo chown -R $USER:$USER /opt/trackdeck
# Copiez ou clonez le projet dans /opt/trackdeck, puis :

# 1. Environnement Python backend
cd /opt/trackdeck/backend
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
deactivate

# 2. Compilation du frontend Vue (produit frontend/dist/)
cd /opt/trackdeck/frontend
npm install
npm run build
```

---

## 4. Configuration `backend/.env`

```bash
cp /opt/trackdeck/backend/.env.example /opt/trackdeck/backend/.env
nano /opt/trackdeck/backend/.env
```

Variables de production recommandées :

```env
ENVIRONMENT=production
DATABASE_URL=mysql+pymysql://trackdeck_app:REMPLACEZ_PAR_UN_MOT_DE_PASSE_FORT@localhost:3306/trackdeck

# Votre domaine final (sans slash final)
ALLOWED_ORIGINS=https://votre-domaine.fr,https://www.votre-domaine.fr
TRUSTED_PROXIES=127.0.0.1,::1

# Générez une vraie clé secrète avec : python3 -c "import secrets; print(secrets.token_hex(48))"
JWT_SECRET_KEY=REMPLACEZ_PAR_UNE_CLE_ALEATOIRE_LONGUE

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

## 5. Activation du service `systemd` & Nginx + HTTPS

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

## 6. Checklist finale avant d'ouvrir au public

1. **Google Auth Platform** :
   - Ajoutez `https://votre-domaine.fr` dans *Clients → Origines JavaScript autorisées*.
   - Dans *Audience*, passez l'application en mode **Production** (sinon seuls vos comptes de test peuvent se connecter).
   - Dans *Google Groups* (`trackdeck-support@googlegroups.com`), autorisez *« Tous les internautes sur le Web »* à publier pour recevoir les emails de support.
2. **Mentions légales** : vérifiez le nom/adresse de votre hébergeur dans `frontend/src/views/LegalView.vue` (puis relancez `npm --prefix frontend run build` si modifié).
3. **Compte Admin & Mode 100 % gratuit** :
   - Créez votre compte sur le site puis passez-le Admin en base :
     ```sql
     UPDATE utilisateurs SET est_admin = 1, est_premium = 1, premium_permanent = 1 WHERE email = 'votre@email.fr';
     ```
   - Ouvrez `/admin` et cliquez sur **« Bloquer tout le Premium »** si vous souhaitez lancer en mode **100 % gratuit** (Explorer affichera « Bientôt disponible » aux membres et seul votre compte Admin y aura accès).
4. **Sauvegardes automatiques** : rendez `deploy/backup.sh` exécutable (`chmod +x /opt/trackdeck/deploy/backup.sh`) et ajoutez-le à `crontab -e` :
   ```cron
   0 4 * * * /opt/trackdeck/deploy/backup.sh >> /var/log/trackdeck-backup.log 2>&1
   ```
5. **Journaux d'audit** : consultables à tout moment dans `/opt/trackdeck/backend/logs/AAAA-MM-JJ.log` (purge automatique après 365 jours).
