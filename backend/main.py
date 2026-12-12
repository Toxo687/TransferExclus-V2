import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import core
import database
import migrations
import models
import youtube_scanner
from routers import (
    admin,
    amis,
    artistes,
    bibliotheque,
    communaute,
    dossiers,
    echanges,
    transferts,
    utilisateurs,
)


def _executer_passe_youtube_arriere_plan():
    db_bg = database.SessionLocal()
    try:
        nb_actives = (
            db_bg.query(models.ChaineYoutubeSurveillee)
            .filter(models.ChaineYoutubeSurveillee.active == True)
            .count()
        )
        if nb_actives > 0:
            youtube_scanner.executer_scan_youtube(db_bg, limite_par_chaine=8)
    except Exception as err:
        print(f"[Bot Scanner YouTube Info] {err}")
    finally:
        db_bg.close()


async def _boucle_veille_youtube():
    """
    Vérifie automatiquement toutes les 15 minutes s'il y a une nouvelle sortie vidéo
    sur les chaînes YouTube surveillées (ne télécharge l'audio et ne compare les empreintes
    que lorsqu'un nouvel identifiant vidéo apparaît).
    """
    await asyncio.sleep(15)
    while True:
        try:
            await asyncio.to_thread(_executer_passe_youtube_arriere_plan)
        except asyncio.CancelledError:
            break
        except Exception:
            pass
        await asyncio.sleep(900)


@asynccontextmanager
async def lifespan(app_instance: FastAPI):
    if core.IS_PRODUCTION:
        import shutil as _shutil
        avertissements = []
        if not (os.getenv("JWT_SECRET_KEY") or "").strip():
            avertissements.append("JWT_SECRET_KEY non défini dans backend/.env (clé auto-générée utilisée)")
        if not (os.getenv("SMTP_HOST") or "").strip():
            avertissements.append("SMTP_HOST non configuré (les emails de réinitialisation de mot de passe ne seront pas envoyés)")
        if not (os.getenv("GOOGLE_CLIENT_ID") or "").strip():
            avertissements.append("GOOGLE_CLIENT_ID non défini (bouton Google désactivé)")
        if not _shutil.which("ffmpeg"):
            avertissements.append("FFmpeg introuvable dans le PATH (aperçus 20s / TikTok / YouTube indisponibles)")
        if avertissements:
            print("[TrackDeck PROD CHECK]")
            for av in avertissements:
                print(f"  - {av}")

    models.Base.metadata.create_all(bind=database.engine)
    migrations.migrer_colonnes_et_deduplication_bdd()
    db_init = database.SessionLocal()
    try:
        migrations.purger_tchats_expires_sans_signalement(db_init)
        migrations.purger_messages_amis_lus_48h(db_init)
        migrations.purger_invites_ephemeres_inactifs(db_init)
        migrations.purger_audit_logs_expires(db_init, delai_jours=365)
    except Exception:
        pass
    finally:
        db_init.close()

    tache_scanner = asyncio.create_task(_boucle_veille_youtube())
    try:
        yield
    finally:
        tache_scanner.cancel()
        try:
            await tache_scanner
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="TrackDeck API",
    version="1.0",
    description="Plateforme d'échanges audio sécurisés, de messagerie éphémère et de livraisons certifiées.",
    lifespan=lifespan,
    docs_url=None if core.IS_PRODUCTION else "/docs",
    redoc_url=None if core.IS_PRODUCTION else "/redoc",
    openapi_url=None if core.IS_PRODUCTION else "/openapi.json",
)

_allowed_origins = [
    o.strip()
    for o in (
        os.getenv("ALLOWED_ORIGINS")
        or "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if o.strip()
]
_enable_trycf_dev = (
    not core.IS_PRODUCTION
    and (os.getenv("ENABLE_TRYCLOUDFLARE_CORS") or "true").strip().lower() != "false"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_origin_regex=(
        r"^https://[a-z0-9-]+\.trycloudflare\.com$" if _enable_trycf_dev else None
    ),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)


@app.middleware("http")
async def ajouter_entetes_securite_http(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
    )
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://accounts.google.com/gsi/client; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://accounts.google.com/gsi/style; "
        "font-src 'self' https://fonts.gstatic.com data:; "
        "img-src 'self' data: blob: https://*.googleusercontent.com; "
        "media-src 'self' blob:; "
        "frame-src 'self' https://accounts.google.com https://www.tiktok.com; "
        "connect-src 'self' https://accounts.google.com https://oauth2.googleapis.com; "
        "frame-ancestors 'self'; "
        "base-uri 'self'; "
        "object-src 'none'",
    )
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "").lower()
    if proto == "https":
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    return response


@app.get("/api/health")
def verifier_sante():
    return {"status": "ok", "app": "TrackDeck"}


# Montage des modules de routes métier
app.include_router(utilisateurs.router, tags=["Utilisateurs & Parrainage"])
app.include_router(bibliotheque.router, tags=["Bibliothèque"])
app.include_router(dossiers.router, tags=["Dossiers Bibliothèque"])
app.include_router(echanges.router, tags=["Salles d'Échange"])
app.include_router(transferts.router, tags=["Transferts Simples"])
app.include_router(communaute.router, tags=["Annuaire & Recherches"])
app.include_router(artistes.router, tags=["Espace Artiste & Livraisons"])
app.include_router(amis.router, tags=["Amis & Messagerie Éphémère"])
app.include_router(admin.router, tags=["Administration & Signalements"])

# En production (ou si SERVE_FRONTEND=true), sert le build compilé frontend/dist directement
_DOSSIER_DIST = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend", "dist")
)
_INDEX_DIST = os.path.join(_DOSSIER_DIST, "index.html")
_SERVIR_FRONTEND = (
    core.IS_PRODUCTION or (os.getenv("SERVE_FRONTEND") or "").strip().lower() == "true"
) and os.path.isfile(_INDEX_DIST)

if _SERVIR_FRONTEND:
    _DOSSIER_ASSETS = os.path.join(_DOSSIER_DIST, "assets")
    if os.path.isdir(_DOSSIER_ASSETS):
        app.mount("/assets", StaticFiles(directory=_DOSSIER_ASSETS), name="frontend_assets")

    @app.get("/")
    def servir_accueil_spa():
        return FileResponse(_INDEX_DIST)

    @app.get("/{chemin_spa:path}")
    def servir_fallback_spa(chemin_spa: str):
        if chemin_spa.startswith("api/") or chemin_spa == "api":
            raise HTTPException(status_code=404, detail="Ressource introuvable.")
        candidat = os.path.abspath(os.path.join(_DOSSIER_DIST, chemin_spa))
        if candidat.startswith(_DOSSIER_DIST + os.sep) and os.path.isfile(candidat):
            return FileResponse(candidat)
        return FileResponse(_INDEX_DIST)
else:
    @app.get("/")
    def lire_racine():
        return {"status": "ok", "app": "TrackDeck"}
