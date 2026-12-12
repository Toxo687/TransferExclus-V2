# TrackDeck

Plateforme d'échange sécurisé de sons et d'exclus entre DJs et artistes.

| Dossier | Contenu |
|---|---|
| `frontend/` | Site Vue 3 + Vite |
| `backend/` | API FastAPI modulaire, MySQL, migrations Alembic — voir [backend/README.md](backend/README.md) |
| `deploy/` | Caddy, systemd, Nginx, sauvegardes |
| `scripts/` | Lanceurs Node (setup, dev, contrôles) |

## Développement

Prérequis : **Node.js 22+**, **Python 3.11+**, **Docker Desktop** (pour MySQL), **ffmpeg** (recommandé).

```bash
npm run dev        # ou double-clic sur lancer.bat
```

C'est tout. Au premier lancement : création de `backend/venv`, installation des dépendances Python et
frontend, création de `backend/.env`, démarrage de MySQL (Docker, port 3307), migrations, puis :

- site : http://localhost:5173 (rechargement à chaud)
- API : http://localhost:8000 — documentation interactive sur http://localhost:8000/docs

Les dépendances ne sont réinstallées que si `requirements/*.txt` ou `package-lock.json` changent.

| Commande | Effet |
|---|---|
| `npm run setup` | installe / met à jour l'environnement sans lancer |
| `npm run lint` | ruff (backend) + oxlint/eslint (frontend) |
| `npm test` | tests backend sur une base MySQL jetable |
| `npm run check` | lint + tests + build de production : à lancer avant chaque mise en ligne |
| `npm run db:up` / `npm run db:down` | démarre / arrête le MySQL de développement |

Pour utiliser votre propre MySQL au lieu de Docker : modifiez `DATABASE_URL` dans `backend/.env`.

## Production

Prérequis serveur : **Docker** uniquement, et un nom de domaine pointant vers le serveur.

```bash
./prod.sh init     # domaine + secrets générés dans .env
./prod.sh up       # MySQL + API + site + HTTPS automatique (Caddy / Let's Encrypt)
./prod.sh admin votre@email.fr
```

Sauvegardes, mises à jour, restauration, Cloudflare, installation sans Docker : [DEPLOIEMENT.md](DEPLOIEMENT.md).
