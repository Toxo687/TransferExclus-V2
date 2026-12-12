import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

import src.models  # noqa: F401  (enregistre toutes les tables avant usage)
from src.admin.router import router as admin_router
from src.amis.router import router as amis_router
from src.artistes.router import router as artistes_router
from src.audio.ffmpeg import ffmpeg_disponible
from src.bibliotheque.router import router as bibliotheque_router
from src.communaute.router import router as communaute_router
from src.config import app_configs, preparer_dossiers_stockage, settings
from src.database import engine
from src.dossiers.router import router as dossiers_router
from src.echanges.router import router as echanges_router
from src.logging_config import configurer_logging
from src.migrations_runner import appliquer_migrations
from src.rate_limit import verifier_limite_requetes
from src.security import extraire_ip_client
from src.tasks import arreter_taches_de_fond, demarrer_taches_de_fond
from src.transferts.router import router as transferts_router
from src.utilisateurs.router import router as utilisateurs_router

configurer_logging(settings.LOG_LEVEL)
logger = logging.getLogger("trackdeck")


def _verifications_production() -> None:
    avertissements = []
    if not settings.smtp_configure:
        avertissements.append(
            "SMTP non configuré : inscription par email impossible (code de confirmation) et aucun email de réinitialisation"
        )
    if not settings.GOOGLE_CLIENT_ID:
        avertissements.append("GOOGLE_CLIENT_ID non défini : bouton Google désactivé")
    if not ffmpeg_disponible():
        avertissements.append("FFmpeg introuvable dans le PATH : aperçus 20s / TikTok / YouTube indisponibles")
    for av in avertissements:
        logger.warning("[PROD CHECK] %s", av)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    preparer_dossiers_stockage()
    if settings.is_production:
        _verifications_production()
    if settings.auto_migrate:
        appliquer_migrations()
    taches = [] if settings.ENVIRONMENT.is_testing else demarrer_taches_de_fond()
    try:
        yield
    finally:
        await arreter_taches_de_fond(taches)


app = FastAPI(lifespan=lifespan, **app_configs())

_trycloudflare_dev = not settings.is_production and settings.ENABLE_TRYCLOUDFLARE_CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_origin_regex=r"^https://[a-z0-9-]+\.trycloudflare\.com$" if _trycloudflare_dev else None,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)

_CSP = (
    "default-src 'self'; "
    "script-src 'self' https://accounts.google.com/gsi/client; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://accounts.google.com/gsi/style; "
    "font-src 'self' https://fonts.gstatic.com data:; "
    "img-src 'self' data: blob: https://*.googleusercontent.com; "
    "media-src 'self' blob:; "
    "frame-src 'self' https://accounts.google.com https://www.tiktok.com; "
    "connect-src 'self' https://accounts.google.com https://oauth2.googleapis.com; "
    "frame-ancestors 'self'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "object-src 'none'"
)

_CHEMINS_DOCS = {"/docs", "/docs/oauth2-redirect", "/redoc"}

# Seuls ces endpoints reçoivent des fichiers (multipart) : les autres refusent les gros corps
_CHEMINS_UPLOAD = ("/api/bibliotheque/upload", "/api/artiste/livrer-upload")
_SUFFIXES_UPLOAD = ("/verifier-audio", "/proposer-manuel")


def _est_chemin_upload(chemin: str) -> bool:
    return chemin in _CHEMINS_UPLOAD or (chemin.startswith("/api/quetes/") and chemin.endswith(_SUFFIXES_UPLOAD))


@app.middleware("http")
async def proteger_api_contre_abus(request: Request, call_next):
    """Plafond global par IP + refus des corps volumineux hors upload (anti-DoS mémoire/CPU)."""
    chemin = request.url.path
    if chemin.startswith("/api/") and not chemin.startswith("/api/health"):
        ecriture = request.method not in ("GET", "HEAD", "OPTIONS")
        if ecriture:
            declare = request.headers.get("content-length")
            plafond = (
                settings.plafond_requete_upload_octets
                if _est_chemin_upload(chemin)
                else settings.MAX_CORPS_JSON_KB * 1024
            )
            if declare and declare.isdigit() and int(declare) > plafond:
                return JSONResponse(status_code=413, content={"detail": "Requête trop volumineuse."})
        limite = settings.API_RATE_LIMIT_ECRITURE_PAR_MIN if ecriture else settings.API_RATE_LIMIT_LECTURE_PAR_MIN
        if limite > 0 and request.method != "OPTIONS":
            try:
                verifier_limite_requetes(
                    f"api_{'w' if ecriture else 'r'}:{extraire_ip_client(request)}",
                    max_essais=limite,
                    fenetre_secondes=60,
                    message_erreur="Trop de requêtes. Patientez quelques instants.",
                )
            except HTTPException as exc:
                return JSONResponse(
                    status_code=exc.status_code, content={"detail": exc.detail}, headers={"Retry-After": "30"}
                )
    return await call_next(request)


@app.middleware("http")
async def ajouter_entetes_securite_http(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin-allow-popups")
    response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    if request.url.path not in _CHEMINS_DOCS:  # Swagger/ReDoc (dev uniquement) chargent un CDN
        response.headers.setdefault("Content-Security-Policy", _CSP)
    chemin = request.url.path
    if chemin.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    elif chemin.startswith("/assets/"):
        # Fichiers Vite nommés par empreinte de contenu : cache navigateur/CDN permanent
        response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
    else:
        # index.html et fichiers publics : toujours revalidés (nouvelle version visible immédiatement)
        response.headers.setdefault("Cache-Control", "no-cache")
    if settings.is_production:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


@app.exception_handler(Exception)
async def gerer_erreur_inattendue(request: Request, exc: Exception):
    # Ne divulgue jamais de trace / détail interne au client
    logger.exception("Erreur non gérée sur %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Erreur interne du serveur."})


@app.get("/api/health", tags=["Supervision"])
def verifier_sante():
    """Liveness : le processus répond."""
    return {"status": "ok", "app": "TrackDeck"}


@app.get("/api/health/ready", tags=["Supervision"])
def verifier_disponibilite():
    """Readiness : la base de données est joignable."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Base de données injoignable")
        raise HTTPException(status_code=503, detail="Base de données indisponible.")
    return {"status": "ok", "database": "ok"}


app.include_router(utilisateurs_router, tags=["Utilisateurs & Parrainage"])
app.include_router(bibliotheque_router, tags=["Bibliothèque"])
app.include_router(dossiers_router, tags=["Dossiers Bibliothèque"])
app.include_router(echanges_router, tags=["Salles d'Échange"])
app.include_router(transferts_router, tags=["Transferts Simples"])
app.include_router(communaute_router, tags=["Annuaire & Recherches"])
app.include_router(artistes_router, tags=["Espace Artiste & Livraisons"])
app.include_router(amis_router, tags=["Amis & Messagerie Éphémère"])
app.include_router(admin_router, tags=["Administration & Signalements"])


# Sert le build frontend/dist (production, ou SERVE_FRONTEND=true)
if settings.serve_frontend:
    _DIST = os.path.realpath(settings.FRONTEND_DIST_DIR)
    _INDEX = os.path.join(_DIST, "index.html")
    _ASSETS = os.path.join(_DIST, "assets")
    if os.path.isdir(_ASSETS):
        app.mount("/assets", StaticFiles(directory=_ASSETS), name="frontend_assets")

    @app.get("/", include_in_schema=False)
    def servir_accueil_spa():
        return FileResponse(_INDEX)

    @app.get("/{chemin_spa:path}", include_in_schema=False)
    def servir_fallback_spa(chemin_spa: str):
        if chemin_spa == "api" or chemin_spa.startswith("api/"):
            raise HTTPException(status_code=404, detail="Ressource introuvable.")
        candidat = os.path.realpath(os.path.join(_DIST, chemin_spa))
        if candidat.startswith(_DIST + os.sep) and os.path.isfile(candidat):
            return FileResponse(candidat)
        return FileResponse(_INDEX)
else:

    @app.get("/", include_in_schema=False)
    def lire_racine():
        return {"status": "ok", "app": "TrackDeck"}
