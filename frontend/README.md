# TrackDeck — Frontend (Vue 3 + Vite)

Lancé avec le backend depuis la racine du dépôt : `npm run dev` (voir [../README.md](../README.md)).
En développement, Vite (port 5173) redirige `/api` vers l'API (`VITE_API_TARGET`, défaut `http://127.0.0.1:8000`).
En production, `npm run build` produit `dist/`, servi par l'API FastAPI (image Docker).

```bash
npm run lint:check   # oxlint + eslint, sans modifier les fichiers
npm run lint         # idem avec corrections automatiques
npm run build
```

Règles : pas de script inline (la CSP de production l'interdit — utiliser `public/*.js` ou un module),
chaque page est chargée à la demande (`src/router/index.js`).
