from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import database
import migrations
import models
from routers import (
    admin,
    amis,
    artistes,
    bibliotheque,
    communaute,
    echanges,
    transferts,
    utilisateurs,
)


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
    yield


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


@app.get("/")
def lire_racine():
    return {
        "message": "Le moteur modulaire FastAPI de TransferExclus (SHA-256 & Messagerie Éphémère) est en ligne."
    }


# Montage des modules de routes métier
app.include_router(utilisateurs.router, tags=["Utilisateurs & Parrainage"])
app.include_router(bibliotheque.router, tags=["Bibliothèque"])
app.include_router(echanges.router, tags=["Salles d'Échange"])
app.include_router(transferts.router, tags=["Transferts Simples"])
app.include_router(communaute.router, tags=["Annuaire & Recherches"])
app.include_router(artistes.router, tags=["Espace Artiste & Livraisons"])
app.include_router(amis.router, tags=["Amis & Messagerie Éphémère"])
app.include_router(admin.router, tags=["Administration & Signalements"])
