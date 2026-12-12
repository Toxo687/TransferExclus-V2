# TrackDeck — Backend (FastAPI)

Architecture modulaire par domaine, inspirée de
[fastapi-best-practices](https://github.com/zhanymkanov/fastapi-best-practices).

## Structure

```
backend/
├── alembic/                  # Migrations de schéma (Alembic)
│   ├── env.py
│   └── versions/             # AAAA-MM-JJ_<slug>.py
├── requirements/
│   ├── base.txt              # dépendances communes
│   ├── dev.txt               # + ruff, pytest, httpx
│   └── prod.txt
├── src/
│   ├── <domaine>/            # utilisateurs, bibliotheque, dossiers, echanges, transferts,
│   │   │                     # communaute, artistes, amis, admin, notifications, youtube…
│   │   ├── router.py         # endpoints HTTP uniquement
│   │   ├── schemas.py        # modèles Pydantic (entrées bornées)
│   │   ├── models.py         # tables SQLAlchemy du domaine
│   │   ├── service.py        # logique métier réutilisable
│   │   ├── constants.py / utils.py
│   ├── auth/                 # JWT, dépendances (utilisateur, premium, artiste, admin), Google
│   ├── audio/                # FFmpeg + empreinte sonore (matcher)
│   ├── audit/                # journal d'audit (fichiers logs/AAAA-MM-JJ.log)
│   ├── plateforme/           # paramètres globaux (mode Premium)
│   ├── config.py             # Settings (pydantic-settings) — unique source de configuration
│   ├── constants.py          # Environment (development/testing/staging/production)
│   ├── database.py           # engine, session, Base + convention de nommage des contraintes
│   ├── models.py             # registre de tous les modèles (Alembic)
│   ├── schemas.py            # CustomModel + types bornés partagés
│   ├── security.py           # IP client derrière proxy, anti-SSRF, codes aléatoires
│   ├── rate_limit.py         # limiteur anti-bruteforce en mémoire
│   ├── validators.py         # pseudo, email, URL, filtre anti-liens
│   ├── tasks.py              # tâches de fond (veille YouTube, purges)
│   ├── cli.py                # commandes d'administration
│   └── main.py               # application FastAPI
└── tests/
```

Règles : un routeur n'importe jamais un autre routeur ; la logique partagée vit dans
`service.py`/`utils.py` ; les imports inter-domaines sont explicites
(`from src.bibliotheque.models import FichierAudio`).

## Développement

`npm run dev` à la racine installe tout automatiquement (venv, dépendances, `.env`, MySQL Docker).
Installation manuelle équivalente :

```bash
cd backend
python -m venv venv
venv/Scripts/activate            # Windows  (Linux/macOS : source venv/bin/activate)
pip install -r requirements/dev.txt
```

**Base de données : MySQL uniquement** (SQLite refusé au démarrage). Un MySQL 8.4 de
développement est fourni via Docker (`docker-compose.dev.yml`, exposé sur `127.0.0.1:3307`
pour ne pas gêner un MySQL local sur 3306) :

```bash
npm run db:up      # démarrer   (racine du dépôt)
npm run db:down    # arrêter (les données restent dans le volume Docker)
```

Depuis la racine du dépôt : `npm run dev` (ou `lancer.bat`) démarre l'API (rechargement auto)
et le frontend Vite. Au premier lancement, `backend/.env` est créé depuis `.env.example` et,
tant que `DATABASE_URL` vise le port 3307, le MySQL Docker est démarré automatiquement.
Pour utiliser votre propre MySQL, modifiez `DATABASE_URL` dans `backend/.env`. En développement :

- les migrations Alembic sont appliquées automatiquement au démarrage ;
- la documentation interactive est disponible sur http://localhost:8000/docs ;
- sans SMTP, les codes de réinitialisation s'affichent dans la console ;
- une clé JWT est générée dans `backend/.jwt_secret` si `JWT_SECRET_KEY` est absent.

Qualité :

```bash
ruff check src tests && ruff format src tests
pytest
```

Les tests tournent sur MySQL : par défaut la base `trackdeck_test` du MySQL Docker de
développement (`npm run db:up` d'abord). Elle est **supprimée puis recréée** à chaque lancement
(les tests de migration créent aussi des bases `trackdeck_test_*`), d'où le garde-fou : le nom
doit contenir `test`. Autre serveur :

```bash
TEST_DATABASE_URL="mysql+pymysql://user:mdp@127.0.0.1:3306/trackdeck_test?charset=utf8mb4" pytest
```

## Base de données & migrations

```bash
python -m src.cli migrer                                  # alembic upgrade head
alembic revision --autogenerate -m "ajout_colonne_x"     # après modification d'un models.py
```

La révision `0001` (baseline) est idempotente : sur une base existante créée avant Alembic,
elle n'ajoute que les tables/colonnes manquantes puis enregistre la version.
Le test `tests/test_migrations.py` échoue si un modèle diverge des migrations.

## Administration

```bash
python -m src.cli promouvoir-admin votre@email.fr
python -m src.cli revoquer-admin   votre@email.fr
python -m src.cli maintenance      # purges immédiates
```

Aucun compte n'est jamais promu administrateur automatiquement.

## Production

- `ENVIRONMENT=production` : `JWT_SECRET_KEY` obligatoire (refus de démarrer sinon),
  docs OpenAPI masquées, HSTS, CSP stricte, migrations appliquées par `python -m src.cli migrer`
  (commande de l'image Docker / `ExecStartPre` systemd).
- Un seul worker uvicorn (limiteur de débit et veille YouTube en mémoire).
- Lancer depuis `backend/` (les chemins de fichiers audio stockés en base sont relatifs).
- Santé : `/api/health` (processus), `/api/health/ready` (base de données).

Déploiement : `./prod.sh` à la racine — voir `../DEPLOIEMENT.md`.
