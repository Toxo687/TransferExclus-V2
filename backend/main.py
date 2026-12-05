import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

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
            youtube_scanner.executer_scan_youtube(db_bg, limite_par_chaine=4)
    except Exception as err:
        print(f"[Bot Scanner YouTube Info] {err}")
    finally:
        db_bg.close()


async def _boucle_veille_youtube():
    """
    Vérifie automatiquement toutes les 4 minutes s'il y a une nouvelle sortie vidéo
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
        await asyncio.sleep(240)


@asynccontextmanager
async def lifespan(app_instance: FastAPI):
    models.Base.metadata.create_all(bind=database.engine)
    migrations.migrer_colonnes_et_deduplication_bdd()
    db_init = database.SessionLocal()
    try:
        migrations.purger_tchats_expires_sans_signalement(db_init)
        migrations.purger_messages_amis_lus_48h(db_init)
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
    title="TransferExclus API",
    version="3.2",
    description="API modulaire d'échanges audio sécurisés, de messagerie éphémère et de livraisons certifiées.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_origin_regex=r"https://.*\.trycloudflare\.com",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def ajouter_entetes_securite_http(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response


@app.get("/")
def lire_racine():
    return {
        "message": "Le moteur modulaire FastAPI de TransferExclus (SHA-256 & Messagerie Éphémère) est en ligne."
    }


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
