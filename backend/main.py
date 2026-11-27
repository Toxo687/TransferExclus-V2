import hashlib
import os
import re
import shutil
import string
import random
import smtplib
import subprocess
import uuid
from contextlib import asynccontextmanager
from email.message import EmailMessage
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

import jwt
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form, Body, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer
from fastapi.responses import FileResponse
from sqlalchemy import text
from sqlalchemy.orm import Session
from passlib.context import CryptContext

import models
import schemas
import audio_matcher
from database import engine, SessionLocal, get_db

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
SECRET_KEY = "Cle_Secrete_TransferExclus_Super_Securisee"
ALGORITHM = "HS256"
MAX_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 Mo max par piste
DOSSIER_UPLOADS = "uploads"
DOSSIER_PREVIEWS = os.path.join("uploads", "previews")
DOSSIER_FINGERPRINTS = os.path.join("uploads", "fingerprints")

VISIBILITES_AUTORISEES = {"publique_echangeable", "cachee", "visible_non_echangeable"}

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/utilisateurs/connexion")

os.makedirs(DOSSIER_UPLOADS, exist_ok=True)
os.makedirs(DOSSIER_PREVIEWS, exist_ok=True)
os.makedirs(DOSSIER_FINGERPRINTS, exist_ok=True)


# ==========================================
# UTILITAIRES NOMS, SHA-256, AUDIO 20S & COMPTEUR DE RÉFÉRENCES
# ==========================================

def nettoyer_nom_premier_upload(nom_brut: str, retirer_prefixes_anciens: bool = False) -> str:
    """
    Conserve le nom exact du fichier tel qu'uploadé par le premier utilisateur
    (sans chemin système, et sans préfixe technique lors de la migration).
    """
    base = os.path.basename((nom_brut or "piste.mp3").strip())
    if retirer_prefixes_anciens:
        base = re.sub(r"^EXCLU_", "", base)
        base = re.sub(r"^\[AUDIT_ADMIN\]_", "", base)
        base = re.sub(r"^user_\d+_(?:\d+_)?", "", base)
    return base or "piste.mp3"


def flags_depuis_visibilite(visibilite: str) -> Tuple[bool, bool]:
    if visibilite == "publique_echangeable":
        return True, True
    if visibilite == "visible_non_echangeable":
        return True, False
    return False, False


def calculer_sha256_disque(chemin_fichier: str) -> str:
    h = hashlib.sha256()
    with open(chemin_fichier, "rb") as f:
        while True:
            bloc = f.read(1024 * 1024)
            if not bloc:
                break
            h.update(bloc)
    return h.hexdigest()


def obtenir_duree_audio_ffmpeg(chemin_fichier: str) -> float:
    try:
        proc = subprocess.run(
            ["ffmpeg", "-i", chemin_fichier],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=15
        )
        match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr or "")
        if match:
            heures = int(match.group(1))
            minutes = int(match.group(2))
            secondes = float(match.group(3))
            return heures * 3600 + minutes * 60 + secondes
    except Exception:
        pass
    return 0.0


def generer_extrait_20s_fichier(chemin_source: str, chemin_preview: str) -> str:
    if not chemin_source or not os.path.exists(chemin_source):
        raise HTTPException(status_code=404, detail="Fichier audio source introuvable.")

    if os.path.exists(chemin_preview) and os.path.getsize(chemin_preview) > 1024:
        return chemin_preview

    duree_totale = obtenir_duree_audio_ffmpeg(chemin_source)
    debut = 30 if duree_totale >= 50.0 else 0

    def executer_decoupe(seconde_debut: int) -> bool:
        try:
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-ss", str(seconde_debut),
                    "-t", "20",
                    "-i", chemin_source,
                    "-vn",
                    "-acodec", "libmp3lame",
                    "-b:a", "128k",
                    chemin_preview,
                ],
                capture_output=True,
                timeout=60,
                check=False
            )
            return os.path.exists(chemin_preview) and os.path.getsize(chemin_preview) > 1024
        except FileNotFoundError:
            raise HTTPException(
                status_code=500,
                detail="FFmpeg n'est pas installé sur le serveur : impossible de générer l'extrait sécurisé."
            )
        except Exception:
            return False

    succes = executer_decoupe(debut)
    if not succes and debut > 0:
        succes = executer_decoupe(0)

    if not succes:
        if os.path.exists(chemin_preview):
            try:
                os.remove(chemin_preview)
            except Exception:
                pass
        raise HTTPException(
            status_code=500,
            detail="Impossible de générer l'extrait audio de 20 secondes (fichier invalide ou corrompu)."
        )

    return chemin_preview


def obtenir_ou_creer_extrait_20s(fichier_audio: models.FichierAudio, db: Optional[Session] = None) -> str:
    if not fichier_audio or not os.path.exists(fichier_audio.chemin_disque):
        raise HTTPException(status_code=404, detail="Fichier audio introuvable dans le coffre-fort.")

    chemin_preview = fichier_audio.chemin_extrait_20s or os.path.join(DOSSIER_PREVIEWS, f"{fichier_audio.hash_sha256}.mp3")
    generer_extrait_20s_fichier(fichier_audio.chemin_disque, chemin_preview)
    if db and fichier_audio.chemin_extrait_20s != chemin_preview:
        fichier_audio.chemin_extrait_20s = chemin_preview
        db.commit()
    return chemin_preview


def migrer_colonnes_et_deduplication_bdd():
    """
    1. Met à jour les colonnes SQL existantes sans perte de données.
    2. Si l'ancienne table `pistes` existe encore, migre automatiquement tous les fichiers
       vers `fichiers_audio` (dédupliqués par SHA-256) + `bibliotheque`, met à jour les clés
       dans `echanges` / `transferts` / `propositions_quetes` et archive `pistes`.
    """
    migrations = [
        "ALTER TABLE utilisateurs ADD COLUMN est_admin BOOLEAN DEFAULT FALSE",
        "ALTER TABLE utilisateurs ADD COLUMN en_quarantaine BOOLEAN DEFAULT FALSE",
        "ALTER TABLE utilisateurs ADD COLUMN est_invite BOOLEAN DEFAULT FALSE",
        "ALTER TABLE utilisateurs ADD COLUMN est_premium BOOLEAN DEFAULT TRUE",
        "ALTER TABLE utilisateurs ADD COLUMN bibliotheque_publique BOOLEAN DEFAULT TRUE",
        "ALTER TABLE utilisateurs ADD COLUMN code_reset_hash VARCHAR(255) NULL",
        "ALTER TABLE utilisateurs ADD COLUMN expiration_reset DATETIME NULL",
        "ALTER TABLE utilisateurs ADD COLUMN cle_secours_hash VARCHAR(255) NULL",
        "ALTER TABLE echanges ADD COLUMN nom VARCHAR(150) NULL",
        "ALTER TABLE transferts ADD COLUMN date_expiration DATETIME NULL",
        "ALTER TABLE transferts ADD COLUMN max_telechargements INT NULL",
        "ALTER TABLE propositions_quetes ADD COLUMN fichier_propose_id INT NULL",
        "ALTER TABLE propositions_quetes MODIFY COLUMN chemin_fichier_propose VARCHAR(500) NULL",
    ]
    with engine.connect() as conn:
        for sql in migrations:
            try:
                conn.execute(text(sql))
                conn.commit()
            except Exception:
                pass

        try:
            conn.execute(text("UPDATE utilisateurs SET est_premium = FALSE WHERE est_invite = TRUE"))
            conn.execute(text("UPDATE utilisateurs SET est_premium = TRUE WHERE est_invite = FALSE AND est_premium IS NULL"))
            conn.execute(text("UPDATE utilisateurs SET bibliotheque_publique = TRUE WHERE bibliotheque_publique IS NULL"))
            conn.commit()
        except Exception:
            pass

        # Vérifie si l'ancienne table `pistes` est encore active
        table_pistes_existe = False
        try:
            res = conn.execute(text("SHOW TABLES LIKE 'pistes'")).fetchone()
            table_pistes_existe = res is not None
        except Exception:
            table_pistes_existe = False

        if not table_pistes_existe:
            return

        # Suppression propre des anciennes contraintes FK pointant vers `pistes`
        try:
            fks = conn.execute(text(
                "SELECT TABLE_NAME, CONSTRAINT_NAME "
                "FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE "
                "WHERE TABLE_SCHEMA = DATABASE() AND REFERENCED_TABLE_NAME = 'pistes'"
            )).fetchall()
            for tbl_name, constraint_name in fks:
                try:
                    conn.execute(text(f"ALTER TABLE `{tbl_name}` DROP FOREIGN KEY `{constraint_name}`"))
                    conn.commit()
                except Exception:
                    pass
        except Exception:
            pass

    # Migration des données de `pistes` vers `fichiers_audio` + `bibliotheque`
    db = SessionLocal()
    try:
        try:
            anciennes_pistes = db.execute(text(
                "SELECT id, nom_fichier, chemin_fichier, utilisateur_id, visibilite FROM pistes ORDER BY id ASC"
            )).fetchall()
        except Exception:
            anciennes_pistes = [
                (*row, "publique_echangeable")
                for row in db.execute(text(
                    "SELECT id, nom_fichier, chemin_fichier, utilisateur_id FROM pistes ORDER BY id ASC"
                )).fetchall()
            ]

        correspondance_ids = {}  # old_piste_id -> nouveau fichier_audio.id

        for old_id, nom_fich, chemin_fich, user_id, vis in anciennes_pistes:
            if not chemin_fich or not os.path.exists(chemin_fich):
                continue

            sha = calculer_sha256_disque(chemin_fich)
            ext = os.path.splitext(chemin_fich)[1].lower() or ".mp3"
            fichier_obj = db.query(models.FichierAudio).filter(models.FichierAudio.hash_sha256 == sha).first()

            if not fichier_obj:
                nouveau_chemin = os.path.join(DOSSIER_UPLOADS, f"{sha}{ext}")
                if os.path.abspath(chemin_fich) != os.path.abspath(nouveau_chemin):
                    if not os.path.exists(nouveau_chemin):
                        shutil.move(chemin_fich, nouveau_chemin)
                    else:
                        try:
                            os.remove(chemin_fich)
                        except Exception:
                            pass

                chemin_prev = os.path.join(DOSSIER_PREVIEWS, f"{sha}.mp3")
                ancienne_prev = os.path.join(DOSSIER_PREVIEWS, f"preview_{old_id}.mp3")
                if os.path.exists(ancienne_prev) and not os.path.exists(chemin_prev):
                    try:
                        shutil.move(ancienne_prev, chemin_prev)
                    except Exception:
                        pass

                nom_propre = nettoyer_nom_premier_upload(nom_fich, retirer_prefixes_anciens=True)
                taille_octets = os.path.getsize(nouveau_chemin) if os.path.exists(nouveau_chemin) else 0

                fichier_obj = models.FichierAudio(
                    hash_sha256=sha,
                    nom_original=nom_propre,
                    chemin_disque=nouveau_chemin,
                    chemin_extrait_20s=chemin_prev if os.path.exists(chemin_prev) else None,
                    taille_octets=taille_octets,
                    premier_uploadeur_id=user_id
                )
                db.add(fichier_obj)
                db.flush()
            else:
                # Doublon physique détecté pendant la migration : on libère immédiatement l'espace disque !
                if os.path.abspath(chemin_fich) != os.path.abspath(fichier_obj.chemin_disque):
                    try:
                        os.remove(chemin_fich)
                    except Exception:
                        pass
                ancienne_prev = os.path.join(DOSSIER_PREVIEWS, f"preview_{old_id}.mp3")
                if os.path.exists(ancienne_prev):
                    try:
                        os.remove(ancienne_prev)
                    except Exception:
                        pass

            correspondance_ids[old_id] = fichier_obj.id

            vis_valide = vis if vis in VISIBILITES_AUTORISEES else "publique_echangeable"
            est_pub, ech_aut = flags_depuis_visibilite(vis_valide)

            deja_lie = db.query(models.EntreeBibliotheque).filter(
                models.EntreeBibliotheque.utilisateur_id == user_id,
                models.EntreeBibliotheque.fichier_id == fichier_obj.id
            ).first()
            if not deja_lie:
                db.add(models.EntreeBibliotheque(
                    utilisateur_id=user_id,
                    fichier_id=fichier_obj.id,
                    nom_affiche=fichier_obj.nom_original,
                    est_public=est_pub,
                    echange_autorise=ech_aut,
                    visibilite=vis_valide
                ))
                db.flush()

        # Mise à jour des références existantes dans `echanges`, `transferts` et `propositions_quetes`
        for ech in db.query(models.Echange).all():
            if ech.piste_createur_id is not None:
                ech.piste_createur_id = correspondance_ids.get(ech.piste_createur_id)
            if ech.piste_invite_id is not None:
                ech.piste_invite_id = correspondance_ids.get(ech.piste_invite_id)

        for tr in db.query(models.Transfert).all():
            nouveau_fid = correspondance_ids.get(tr.piste_id)
            if nouveau_fid is None:
                db.delete(tr)
            else:
                tr.piste_id = nouveau_fid

        for pr in db.query(models.PropositionQuete).all():
            if pr.piste_recompense_id is not None:
                pr.piste_recompense_id = correspondance_ids.get(pr.piste_recompense_id)

        db.commit()

        # Archivage de l'ancienne table `pistes` pour ne plus jamais rejouer la migration
        db.execute(text("RENAME TABLE pistes TO pistes_archive_v2"))
        db.commit()
    except Exception as err:
        db.rollback()
        print(f"[Migration SHA-256 Info] {err}")
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app_instance: FastAPI):
    models.Base.metadata.create_all(bind=engine)
    migrer_colonnes_et_deduplication_bdd()
    yield


app = FastAPI(title="TransferExclus API", version="3.1", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==========================================
# MOTEUR DE DÉDUPLICATION SHA-256 & COMPTAGE DE RÉFÉRENCES
# ==========================================

def recevoir_fichier_temporaire_et_hasher(request: Request, fichier: UploadFile) -> Tuple[str, str, str, int]:
    """
    Écrit le flux entrant dans un fichier temporaire (limité à 100 Mo) tout en calculant
    son empreinte SHA-256 en une seule passe mémoire.
    Retourne : (nom_premier_upload, chemin_temp, sha256_hex, taille_octets)
    """
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_UPLOAD_BYTES + (2 * 1024 * 1024):
                raise HTTPException(
                    status_code=413,
                    detail="Fichier trop volumineux. La limite maximale est fixée à 100 Mo par piste."
                )
        except ValueError:
            pass

    nom_propre = nettoyer_nom_premier_upload(fichier.filename or "piste.mp3")
    extensions_valides = [".mp3", ".wav", ".flac"]
    ext = os.path.splitext(nom_propre)[1].lower()
    if ext not in extensions_valides:
        raise HTTPException(status_code=400, detail="Format non autorisé. MP3, WAV et FLAC uniquement.")

    chemin_temp = os.path.join(DOSSIER_UPLOADS, f"tmp_{uuid.uuid4().hex}{ext}")
    hasher = hashlib.sha256()
    taille_totale = 0

    try:
        with open(chemin_temp, "wb") as buffer:
            while True:
                chunk = fichier.file.read(1024 * 1024)
                if not chunk:
                    break
                taille_totale += len(chunk)
                if taille_totale > MAX_UPLOAD_BYTES:
                    buffer.close()
                    if os.path.exists(chemin_temp):
                        os.remove(chemin_temp)
                    raise HTTPException(
                        status_code=413,
                        detail="Fichier trop volumineux. La limite maximale est fixée à 100 Mo par piste."
                    )
                hasher.update(chunk)
                buffer.write(chunk)
    except HTTPException:
        raise
    except Exception:
        if os.path.exists(chemin_temp):
            try:
                os.remove(chemin_temp)
            except Exception:
                pass
        raise HTTPException(status_code=500, detail="Erreur lors de la réception du fichier sur le serveur.")

    if taille_totale < 1024:
        if os.path.exists(chemin_temp):
            os.remove(chemin_temp)
        raise HTTPException(status_code=400, detail="Le fichier audio envoyé est vide.")

    return nom_propre, chemin_temp, hasher.hexdigest(), taille_totale


def enregistrer_dans_coffre_fort_sha256(
    db: Session,
    nom_premier_upload: str,
    chemin_temp: str,
    sha256_hex: str,
    taille_octets: int,
    uploadeur_id: int
) -> Tuple[models.FichierAudio, bool]:
    """
    Intègre un fichier temporaire dans le coffre-fort `fichiers_audio` :
    - Si le hash SHA-256 existe déjà sur le serveur : supprime immédiatement `chemin_temp`
      (0 octet supplémentaire, pas de recalcul d'extrait 20s) et retourne `(fichier_existant, True)`.
    - Sinon : déplace vers `uploads/{sha256}{ext}`, génère l'extrait 20s `previews/{sha256}.mp3`
      et crée l'entrée unique `FichierAudio` avec le nom du premier uploadeur.
    """
    existant = db.query(models.FichierAudio).filter(models.FichierAudio.hash_sha256 == sha256_hex).first()

    if existant and os.path.exists(existant.chemin_disque):
        if os.path.exists(chemin_temp):
            try:
                os.remove(chemin_temp)
            except Exception:
                pass
        obtenir_ou_creer_extrait_20s(existant)
        return existant, True

    ext = os.path.splitext(nom_premier_upload)[1].lower() or ".mp3"
    chemin_definitif = os.path.join(DOSSIER_UPLOADS, f"{sha256_hex}{ext}")
    chemin_preview = os.path.join(DOSSIER_PREVIEWS, f"{sha256_hex}.mp3")

    try:
        if os.path.exists(chemin_definitif):
            os.remove(chemin_temp)
        else:
            shutil.move(chemin_temp, chemin_definitif)
    except Exception:
        if os.path.exists(chemin_temp):
            try:
                os.remove(chemin_temp)
            except Exception:
                pass
        raise HTTPException(status_code=500, detail="Impossible d'archiver le fichier dans le coffre-fort.")

    # Validation audio et création unique de l'extrait de 20 secondes
    try:
        generer_extrait_20s_fichier(chemin_definitif, chemin_preview)
    except HTTPException as exc:
        if os.path.exists(chemin_definitif):
            try:
                os.remove(chemin_definitif)
            except Exception:
                pass
        raise HTTPException(status_code=400, detail=exc.detail)

    if existant:
        # Cas rare où la ligne BDD existait mais le fichier disque manquait
        existant.chemin_disque = chemin_definitif
        existant.chemin_extrait_20s = chemin_preview
        existant.taille_octets = taille_octets
        db.flush()
        return existant, False

    nouveau_fichier = models.FichierAudio(
        hash_sha256=sha256_hex,
        nom_original=nom_premier_upload,
        chemin_disque=chemin_definitif,
        chemin_extrait_20s=chemin_preview,
        taille_octets=taille_octets,
        premier_uploadeur_id=uploadeur_id
    )
    db.add(nouveau_fichier)
    db.flush()
    return nouveau_fichier, False


def lier_fichier_a_bibliotheque_dj(
    db: Session,
    utilisateur_id: int,
    fichier_audio: models.FichierAudio,
    visibilite: str = "publique_echangeable"
) -> Tuple[models.EntreeBibliotheque, bool]:
    """
    Ajoute une référence dans `bibliotheque` sans copier aucun fichier sur le disque.
    Conserve le nom d'origine du premier uploadeur (`fichier_audio.nom_original`).
    Retourne `(entree_biblio, deja_possede_par_ce_dj)`.
    """
    deja = db.query(models.EntreeBibliotheque).filter(
        models.EntreeBibliotheque.utilisateur_id == utilisateur_id,
        models.EntreeBibliotheque.fichier_id == fichier_audio.id
    ).first()
    if deja:
        return deja, True

    vis_propre = visibilite if visibilite in VISIBILITES_AUTORISEES else "publique_echangeable"
    est_pub, ech_aut = flags_depuis_visibilite(vis_propre)

    nouvelle_entree = models.EntreeBibliotheque(
        utilisateur_id=utilisateur_id,
        fichier_id=fichier_audio.id,
        nom_affiche=fichier_audio.nom_original,
        est_public=est_pub,
        echange_autorise=ech_aut,
        visibilite=vis_propre
    )
    db.add(nouvelle_entree)
    db.flush()
    return nouvelle_entree, False


def supprimer_fichiers_physiques_coffre(fichier_audio: models.FichierAudio):
    if fichier_audio and fichier_audio.chemin_disque and os.path.exists(fichier_audio.chemin_disque):
        try:
            os.remove(fichier_audio.chemin_disque)
        except Exception:
            pass
    if fichier_audio and fichier_audio.chemin_extrait_20s and os.path.exists(fichier_audio.chemin_extrait_20s):
        try:
            os.remove(fichier_audio.chemin_extrait_20s)
        except Exception:
            pass


def compter_references_et_purger_si_orphelin(db: Session, fichier_id: int) -> bool:
    """
    Cas C — Comptage de références :
    Vérifie si au moins 1 DJ dans `bibliotheque`, 1 salle active, 1 transfert actif
    ou 1 proposition active pointe encore vers `fichier_id`.
    Si le compteur total tombe à 0, supprime le fichier physique et son extrait 20s !
    """
    fichier_audio = db.query(models.FichierAudio).filter(models.FichierAudio.id == fichier_id).first()
    if not fichier_audio:
        return False

    nb_biblio = db.query(models.EntreeBibliotheque).filter(
        models.EntreeBibliotheque.fichier_id == fichier_id
    ).count()

    nb_salles_actives = db.query(models.Echange).filter(
        models.Echange.statut != "termine",
        (models.Echange.piste_createur_id == fichier_id) | (models.Echange.piste_invite_id == fichier_id)
    ).count()

    # Nettoyage préalable des transferts expirés pointant sur ce fichier
    transferts_lies = db.query(models.Transfert).filter(models.Transfert.piste_id == fichier_id).all()
    nb_transferts_actifs = 0
    for t in transferts_lies:
        if verifier_expiration_transfert(t) is not None:
            db.delete(t)
        else:
            nb_transferts_actifs += 1

    nb_props_actives = db.query(models.PropositionQuete).filter(
        models.PropositionQuete.statut.in_(["verifiee_choix_recompense", "en_attente_createur"]),
        (models.PropositionQuete.fichier_propose_id == fichier_id) |
        (models.PropositionQuete.piste_recompense_id == fichier_id)
    ).count()

    total_references = nb_biblio + nb_salles_actives + nb_transferts_actifs + nb_props_actives
    if total_references > 0:
        return False

    # Compteur == 0 : détachement des archives terminées et suppression physique du disque
    db.query(models.Echange).filter(models.Echange.piste_createur_id == fichier_id).update({"piste_createur_id": None})
    db.query(models.Echange).filter(models.Echange.piste_invite_id == fichier_id).update({"piste_invite_id": None})
    db.query(models.PropositionQuete).filter(models.PropositionQuete.fichier_propose_id == fichier_id).update({"fichier_propose_id": None})
    db.query(models.PropositionQuete).filter(models.PropositionQuete.piste_recompense_id == fichier_id).update({"piste_recompense_id": None})

    supprimer_fichiers_physiques_coffre(fichier_audio)
    db.delete(fichier_audio)
    return True


def resoudre_possession_dj(
    db: Session,
    utilisateur_id: int,
    identifiant_piste: int
) -> Optional[Tuple[models.EntreeBibliotheque, models.FichierAudio]]:
    """Résout une possession DJ par `bibliotheque.id` (ou `fichier_id` en fallback)."""
    entree = db.query(models.EntreeBibliotheque).filter(
        models.EntreeBibliotheque.id == identifiant_piste,
        models.EntreeBibliotheque.utilisateur_id == utilisateur_id
    ).first()
    if not entree:
        entree = db.query(models.EntreeBibliotheque).filter(
            models.EntreeBibliotheque.fichier_id == identifiant_piste,
            models.EntreeBibliotheque.utilisateur_id == utilisateur_id
        ).first()
    if not entree:
        return None
    fichier_audio = db.query(models.FichierAudio).filter(models.FichierAudio.id == entree.fichier_id).first()
    if not fichier_audio or not os.path.exists(fichier_audio.chemin_disque):
        return None
    return entree, fichier_audio


# ==========================================
# NOTIFICATIONS, EXPIRATION & AUTHENTIFICATION
# ==========================================

def creer_notification(db: Session, utilisateur_id: int, titre: str, message: str, lien: Optional[str] = "/bibliotheque"):
    db.add(models.Notification(
        utilisateur_id=utilisateur_id,
        titre=titre,
        message=message,
        lien=lien,
        est_lue=False
    ))


def normaliser_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def verifier_expiration_transfert(transfert: models.Transfert) -> Optional[str]:
    if transfert.date_expiration is not None:
        maintenant = datetime.now(timezone.utc)
        exp_utc = normaliser_utc(transfert.date_expiration)
        if exp_utc and maintenant >= exp_utc:
            return "Ce lien de transfert a expiré."

    if transfert.max_telechargements is not None:
        if transfert.telechargements >= transfert.max_telechargements:
            return "Ce lien de transfert a atteint sa limite maximale de téléchargements."

    return None


def formater_date_expiration(dt: Optional[datetime]) -> Optional[str]:
    if not dt:
        return None
    exp_utc = normaliser_utc(dt)
    return exp_utc.strftime("%Y-%m-%d %H:%M UTC") if exp_utc else None


def envoyer_email_reset_si_configure(destinataire: str, pseudo: str, code: str) -> bool:
    smtp_host = os.getenv("SMTP_HOST")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = os.getenv("SMTP_PASSWORD")
    smtp_from = os.getenv("SMTP_FROM", smtp_user or "noreply@transferexclus.local")

    print("\n" + "=" * 60)
    print(f"[TransferExclus - RÉINITIALISATION MOT DE PASSE]")
    print(f"Compte : {pseudo} ({destinataire})")
    print(f"Code à 6 chiffres (valable 15 min) : {code}")
    print("=" * 60 + "\n")

    if not smtp_host or not smtp_user or not smtp_password:
        return False

    try:
        msg = EmailMessage()
        msg["Subject"] = "TransferExclus — Votre code de réinitialisation"
        msg["From"] = smtp_from
        msg["To"] = destinataire
        msg.set_content(
            f"Bonjour {pseudo},\n\n"
            f"Voici votre code de réinitialisation TransferExclus (valable 15 minutes) :\n\n"
            f"    {code}\n\n"
            f"Si vous n'êtes pas à l'origine de cette demande, ignorez simplement cet email."
        )
        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(msg)
        return True
    except Exception as err:
        print(f"[SMTP Warning] Échec d'envoi email : {err}")
        return False


def get_utilisateur_actuel(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Passeport invalide.")
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Passeport expiré ou corrompu.")

    user = db.query(models.Utilisateur).filter(models.Utilisateur.id == int(user_id)).first()
    if user is None:
        raise HTTPException(status_code=401, detail="Utilisateur introuvable.")

    if user.en_quarantaine:
        raise HTTPException(status_code=403, detail="Votre compte a été placé en quarantaine par un administrateur.")

    return user


def get_premium_actuel(utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel)):
    if utilisateur_actuel.est_invite or not utilisateur_actuel.est_premium:
        raise HTTPException(
            status_code=403,
            detail="Cette fonctionnalité est réservée aux membres TransferExclus Premium."
        )
    return utilisateur_actuel


def get_admin_actuel(utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel)):
    if not utilisateur_actuel.est_admin:
        raise HTTPException(status_code=403, detail="Accès réservé aux administrateurs.")
    return utilisateur_actuel


@app.get("/")
def lire_racine():
    return {"message": "Le moteur FastAPI de TransferExclus (Déduplication SHA-256) est en ligne."}


# ==========================================
# UTILISATEURS, PARAMÈTRES & MOT DE PASSE OUBLIÉ
# ==========================================

@app.post("/api/utilisateurs/inscription", response_model=schemas.UtilisateurResponse)
def inscrire_utilisateur(user: schemas.UtilisateurCreate, db: Session = Depends(get_db)):
    pseudo_propre = user.pseudo.strip()
    email_propre = user.email.strip().lower()
    if len(user.mot_de_passe) < 6:
        raise HTTPException(status_code=400, detail="Le mot de passe doit contenir au moins 6 caractères.")

    utilisateur_existant = db.query(models.Utilisateur).filter(
        (models.Utilisateur.pseudo == pseudo_propre) | (models.Utilisateur.email == email_propre)
    ).first()
    if utilisateur_existant:
        raise HTTPException(status_code=400, detail="Ce pseudo ou cet email est déjà utilisé.")

    mot_de_passe_crypte = pwd_context.hash(user.mot_de_passe)
    est_admin_initial = (pseudo_propre.lower() == "toxo687")
    nouvel_utilisateur = models.Utilisateur(
        pseudo=pseudo_propre,
        email=email_propre,
        mot_de_passe=mot_de_passe_crypte,
        est_admin=est_admin_initial,
        est_invite=False,
        est_premium=True,
        bibliotheque_publique=True
    )
    db.add(nouvel_utilisateur)
    db.commit()
    db.refresh(nouvel_utilisateur)
    return nouvel_utilisateur


@app.post("/api/utilisateurs/connexion")
def connecter_utilisateur(user: schemas.UtilisateurLogin, db: Session = Depends(get_db)):
    email_propre = user.email.strip().lower()
    db_user = db.query(models.Utilisateur).filter(models.Utilisateur.email == email_propre).first()
    if not db_user:
        db_user = db.query(models.Utilisateur).filter(models.Utilisateur.email == user.email.strip()).first()

    if not db_user or not pwd_context.verify(user.mot_de_passe, db_user.mot_de_passe):
        raise HTTPException(status_code=401, detail="Email ou mot de passe incorrect.")

    if db_user.en_quarantaine:
        raise HTTPException(status_code=403, detail="Ce compte est actuellement en quarantaine.")

    if db_user.id == 1 or db_user.pseudo.lower() == "toxo687":
        if not db_user.est_admin or not db_user.est_premium:
            db_user.est_admin = True
            db_user.est_premium = True
            db.commit()

    expiration = datetime.now(timezone.utc) + timedelta(minutes=1440)
    donnees_token = {
        "sub": str(db_user.id),
        "pseudo": db_user.pseudo,
        "est_admin": db_user.est_admin,
        "est_premium": bool(db_user.est_premium),
        "exp": expiration
    }
    token = jwt.encode(donnees_token, SECRET_KEY, algorithm=ALGORITHM)
    return {
        "access_token": token,
        "token_type": "bearer",
        "pseudo": db_user.pseudo,
        "est_admin": db_user.est_admin,
        "est_premium": bool(db_user.est_premium)
    }


@app.get("/api/utilisateurs/moi")
def obtenir_profil(utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    if (utilisateur_actuel.id == 1 or utilisateur_actuel.pseudo.lower() == "toxo687") and not utilisateur_actuel.est_admin:
        utilisateur_actuel.est_admin = True
        utilisateur_actuel.est_premium = True
        db.commit()
    return {
        "id": utilisateur_actuel.id,
        "pseudo": utilisateur_actuel.pseudo,
        "email": utilisateur_actuel.email,
        "est_admin": bool(utilisateur_actuel.est_admin),
        "est_invite": bool(utilisateur_actuel.est_invite),
        "est_premium": bool(utilisateur_actuel.est_premium),
        "bibliotheque_publique": bool(utilisateur_actuel.bibliotheque_publique),
        "a_cle_secours": bool(utilisateur_actuel.cle_secours_hash),
        "date_creation": str(utilisateur_actuel.date_creation).split()[0] if utilisateur_actuel.date_creation else ""
    }


@app.put("/api/utilisateurs/modifier-email")
def modifier_email(
    donnees: schemas.ModifierEmailRequest,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    if utilisateur_actuel.est_invite:
        raise HTTPException(status_code=403, detail="Action indisponible en mode invité.")

    if not pwd_context.verify(donnees.mot_de_passe_actuel, utilisateur_actuel.mot_de_passe):
        raise HTTPException(status_code=401, detail="Mot de passe actuel incorrect.")

    nouvel_email = donnees.nouvel_email.strip().lower()
    if not nouvel_email or "@" not in nouvel_email:
        raise HTTPException(status_code=400, detail="Adresse email invalide.")

    deja_pris = db.query(models.Utilisateur).filter(
        models.Utilisateur.email == nouvel_email,
        models.Utilisateur.id != utilisateur_actuel.id
    ).first()
    if deja_pris:
        raise HTTPException(status_code=400, detail="Cette adresse email est déjà utilisée par un autre compte.")

    utilisateur_actuel.email = nouvel_email
    db.commit()
    return {"statut": "succès", "email": nouvel_email, "message": "Adresse email mise à jour avec succès."}


@app.put("/api/utilisateurs/modifier-mot-de-passe")
def modifier_mot_de_passe(
    donnees: schemas.ModifierMotDePasseRequest,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    if utilisateur_actuel.est_invite:
        raise HTTPException(status_code=403, detail="Action indisponible en mode invité.")

    if not pwd_context.verify(donnees.mot_de_passe_actuel, utilisateur_actuel.mot_de_passe):
        raise HTTPException(status_code=401, detail="Mot de passe actuel incorrect.")

    if len(donnees.nouveau_mot_de_passe) < 6:
        raise HTTPException(status_code=400, detail="Le nouveau mot de passe doit contenir au moins 6 caractères.")

    utilisateur_actuel.mot_de_passe = pwd_context.hash(donnees.nouveau_mot_de_passe)
    db.commit()
    return {"statut": "succès", "message": "Votre mot de passe a été modifié avec succès."}


@app.post("/api/utilisateurs/cle-secours/generer")
def generer_cle_secours(
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    if utilisateur_actuel.est_invite:
        raise HTTPException(status_code=403, detail="Action indisponible en mode invité.")

    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    bloc1 = ''.join(random.choice(alphabet) for _ in range(4))
    bloc2 = ''.join(random.choice(alphabet) for _ in range(4))
    cle_claire = f"DJ-{bloc1}-{bloc2}"

    utilisateur_actuel.cle_secours_hash = pwd_context.hash(cle_claire)
    db.commit()
    return {
        "statut": "succès",
        "cle_secours": cle_claire,
        "message": "Conservez précieusement cette clé : elle vous permet de récupérer votre compte à tout moment."
    }


@app.post("/api/utilisateurs/mot-de-passe-oublie/demander")
def demander_reset_mot_de_passe(donnees: schemas.DemandeResetMotDePasse, db: Session = Depends(get_db)):
    email_propre = donnees.email.strip().lower()
    user = db.query(models.Utilisateur).filter(models.Utilisateur.email == email_propre).first()
    if not user:
        user = db.query(models.Utilisateur).filter(models.Utilisateur.email == donnees.email.strip()).first()

    if user and not user.est_invite:
        code_6_chiffres = ''.join(random.choice(string.digits) for _ in range(6))
        user.code_reset_hash = pwd_context.hash(code_6_chiffres)
        user.expiration_reset = datetime.now(timezone.utc) + timedelta(minutes=15)
        db.commit()
        envoye_smtp = envoyer_email_reset_si_configure(user.email, user.pseudo, code_6_chiffres)
        return {
            "statut": "succès",
            "mode_envoi": "email" if envoye_smtp else "console_serveur",
            "message": (
                "Un code à 6 chiffres a été envoyé sur votre adresse email."
                if envoye_smtp
                else "Code de sécurité généré (valable 15 min). En mode local sans SMTP, consultez le terminal FastAPI."
            )
        }

    return {
        "statut": "succès",
        "mode_envoi": "neutre",
        "message": "Si un compte correspond à cet email, un code de réinitialisation valable 15 minutes a été généré."
    }


@app.post("/api/utilisateurs/mot-de-passe-oublie/confirmer-code")
def confirmer_reset_par_code(donnees: schemas.ConfirmerResetCode, db: Session = Depends(get_db)):
    if len(donnees.nouveau_mot_de_passe) < 6:
        raise HTTPException(status_code=400, detail="Le nouveau mot de passe doit contenir au moins 6 caractères.")

    email_propre = donnees.email.strip().lower()
    user = db.query(models.Utilisateur).filter(models.Utilisateur.email == email_propre).first()
    if not user:
        user = db.query(models.Utilisateur).filter(models.Utilisateur.email == donnees.email.strip()).first()

    if not user or not user.code_reset_hash or not user.expiration_reset:
        raise HTTPException(status_code=400, detail="Code invalide ou aucune demande en cours.")

    exp_utc = normaliser_utc(user.expiration_reset)
    if not exp_utc or datetime.now(timezone.utc) > exp_utc:
        raise HTTPException(status_code=400, detail="Ce code a expiré (validité 15 minutes). Demandez-en un nouveau.")

    if not pwd_context.verify(donnees.code.strip(), user.code_reset_hash):
        raise HTTPException(status_code=400, detail="Code à 6 chiffres incorrect.")

    user.mot_de_passe = pwd_context.hash(donnees.nouveau_mot_de_passe)
    user.code_reset_hash = None
    user.expiration_reset = None
    db.commit()
    return {"statut": "succès", "message": "Mot de passe réinitialisé avec succès."}


@app.post("/api/utilisateurs/mot-de-passe-oublie/confirmer-cle")
def confirmer_reset_par_cle_secours(donnees: schemas.ConfirmerResetCleSecours, db: Session = Depends(get_db)):
    if len(donnees.nouveau_mot_de_passe) < 6:
        raise HTTPException(status_code=400, detail="Le nouveau mot de passe doit contenir au moins 6 caractères.")

    email_propre = donnees.email.strip().lower()
    user = db.query(models.Utilisateur).filter(models.Utilisateur.email == email_propre).first()
    if not user:
        user = db.query(models.Utilisateur).filter(models.Utilisateur.email == donnees.email.strip()).first()

    cle_normalisee = donnees.cle_secours.strip().upper()
    if not user or not user.cle_secours_hash or not pwd_context.verify(cle_normalisee, user.cle_secours_hash):
        raise HTTPException(status_code=400, detail="Email ou Clé de Secours DJ invalide.")

    user.mot_de_passe = pwd_context.hash(donnees.nouveau_mot_de_passe)
    user.code_reset_hash = None
    user.expiration_reset = None
    db.commit()
    return {"statut": "succès", "message": "Mot de passe réinitialisé via votre Clé de Secours."}


@app.post("/api/utilisateurs/invite")
def creer_session_invite(db: Session = Depends(get_db)):
    pseudo_invite = "Invité"
    email_invite = ""
    for _ in range(10):
        suffixe = ''.join(random.choice(string.digits) for _ in range(4))
        sel = ''.join(random.choice(string.ascii_lowercase) for _ in range(4))
        pseudo_candidat = f"Invité_{suffixe}"
        existe = db.query(models.Utilisateur).filter(models.Utilisateur.pseudo == pseudo_candidat).first()
        if not existe:
            pseudo_invite = pseudo_candidat
            email_invite = f"invite_{suffixe}_{sel}@invite.local"
            break

    mot_de_passe_crypte = pwd_context.hash(os.urandom(16).hex())
    invite_user = models.Utilisateur(
        pseudo=pseudo_invite,
        email=email_invite,
        mot_de_passe=mot_de_passe_crypte,
        est_admin=False,
        est_invite=True,
        est_premium=False,
        bibliotheque_publique=False
    )
    db.add(invite_user)
    db.commit()
    db.refresh(invite_user)

    expiration = datetime.now(timezone.utc) + timedelta(minutes=1440)
    donnees_token = {
        "sub": str(invite_user.id),
        "pseudo": invite_user.pseudo,
        "est_admin": False,
        "est_invite": True,
        "est_premium": False,
        "exp": expiration
    }
    token = jwt.encode(donnees_token, SECRET_KEY, algorithm=ALGORITHM)
    return {
        "access_token": token,
        "token_type": "bearer",
        "pseudo": invite_user.pseudo,
        "est_invite": True,
        "est_premium": False
    }


# ==========================================
# CLOCHE DE NOTIFICATIONS EN TEMPS RÉEL
# ==========================================

@app.get("/api/notifications")
def lister_notifications(
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    if utilisateur_actuel.est_invite:
        return {"non_lues": 0, "notifications": []}

    notifs = db.query(models.Notification).filter(
        models.Notification.utilisateur_id == utilisateur_actuel.id
    ).order_by(models.Notification.date_creation.desc()).limit(30).all()

    non_lues = db.query(models.Notification).filter(
        models.Notification.utilisateur_id == utilisateur_actuel.id,
        models.Notification.est_lue == False
    ).count()

    return {
        "non_lues": non_lues,
        "notifications": [
            {
                "id": n.id,
                "titre": n.titre,
                "message": n.message,
                "lien": n.lien,
                "est_lue": bool(n.est_lue),
                "date": n.date_creation.strftime("%d/%m %H:%M") if n.date_creation else ""
            }
            for n in notifs
        ]
    }


@app.put("/api/notifications/tout-lire")
def marquer_toutes_notifications_lues(
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    db.query(models.Notification).filter(
        models.Notification.utilisateur_id == utilisateur_actuel.id,
        models.Notification.est_lue == False
    ).update({"est_lue": True})
    db.commit()
    return {"statut": "succès"}


@app.put("/api/notifications/{notif_id}/lire")
def marquer_notification_lue(
    notif_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    notif = db.query(models.Notification).filter(
        models.Notification.id == notif_id,
        models.Notification.utilisateur_id == utilisateur_actuel.id
    ).first()
    if notif:
        notif.est_lue = True
        db.commit()
    return {"statut": "succès"}


# ==========================================
# BIBLIOTHÈQUE DÉDUPLIQUÉE (SHA-256 + COMPTAGE DE RÉFÉRENCES)
# ==========================================

@app.post("/api/bibliotheque/upload")
def uploader_piste(
    request: Request,
    fichier: UploadFile = File(...),
    est_publique: bool = Form(True),
    autoriser_reutilisation: bool = Form(False),
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    nom_premier_upload, chemin_temp, sha256_hex, taille_octets = recevoir_fichier_temporaire_et_hasher(
        request, fichier
    )

    fichier_audio, deja_sur_serveur = enregistrer_dans_coffre_fort_sha256(
        db=db,
        nom_premier_upload=nom_premier_upload,
        chemin_temp=chemin_temp,
        sha256_hex=sha256_hex,
        taille_octets=taille_octets,
        uploadeur_id=utilisateur_actuel.id
    )

    visibilite_initiale = "publique_echangeable" if est_publique else "cachee"
    entree_biblio, deja_possede = lier_fichier_a_bibliotheque_dj(
        db=db,
        utilisateur_id=utilisateur_actuel.id,
        fichier_audio=fichier_audio,
        visibilite=visibilite_initiale
    )

    # Cas A.3 : Le DJ possède déjà ce fichier_id dans sa propre bibliothèque
    if deja_possede and not autoriser_reutilisation:
        db.commit()
        raise HTTPException(
            status_code=409,
            detail=f"Vous possédez déjà cette musique dans votre bibliothèque (« {fichier_audio.nom_original} »)."
        )

    db.commit()
    db.refresh(entree_biblio)

    return {
        "statut": "succès",
        "message": (
            f"Musique reconnue par empreinte SHA-256 et liée instantanément (« {fichier_audio.nom_original} »)."
            if deja_sur_serveur
            else "Piste sauvegardée dans le coffre-fort !"
        ),
        "id_piste": entree_biblio.id,
        "fichier_id": fichier_audio.id,
        "nom_fichier": fichier_audio.nom_original,
        "deduplique": deja_sur_serveur,
        "deja_possede": deja_possede,
        "visibilite": entree_biblio.visibilite
    }


@app.get("/api/bibliotheque/mes-pistes", response_model=List[schemas.PisteResponse])
def recuperer_mes_pistes(
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    possessions = db.query(models.EntreeBibliotheque).filter(
        models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id
    ).order_by(models.EntreeBibliotheque.date_ajout.desc()).all()

    sortie = []
    for entree in possessions:
        fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == entree.fichier_id).first()
        if not fich:
            continue
        sortie.append({
            "id": entree.id,
            "fichier_id": fich.id,
            "nom_fichier": fich.nom_original,
            "taille_mo": round((fich.taille_octets or 0) / (1024 * 1024), 2),
            "visibilite": entree.visibilite,
            "est_public": bool(entree.est_public),
            "echange_autorise": bool(entree.echange_autorise),
            "date_ajout": entree.date_ajout
        })
    return sortie


@app.put("/api/bibliotheque/reglages-visibilite")
def modifier_statut_global_bibliotheque(
    donnees: schemas.ReglagesBibliothequeRequest,
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    utilisateur_actuel.bibliotheque_publique = bool(donnees.bibliotheque_publique)
    db.commit()
    return {
        "statut": "succès",
        "bibliotheque_publique": bool(utilisateur_actuel.bibliotheque_publique)
    }


@app.put("/api/bibliotheque/pistes/{piste_id}/visibilite")
def modifier_visibilite_piste(
    piste_id: int,
    donnees: schemas.VisibilitePisteRequest,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    if donnees.visibilite not in VISIBILITES_AUTORISEES:
        raise HTTPException(status_code=400, detail="État de visibilité invalide.")

    entree = db.query(models.EntreeBibliotheque).filter(
        models.EntreeBibliotheque.id == piste_id,
        models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id
    ).first()
    if not entree:
        raise HTTPException(status_code=404, detail="Piste introuvable dans votre bibliothèque.")

    est_pub, ech_aut = flags_depuis_visibilite(donnees.visibilite)
    entree.visibilite = donnees.visibilite
    entree.est_public = est_pub
    entree.echange_autorise = ech_aut
    db.commit()
    return {"statut": "succès", "visibilite": entree.visibilite}


@app.get("/api/bibliotheque/telecharger/{piste_id}")
def telecharger_piste(
    piste_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    resolu = resoudre_possession_dj(db, utilisateur_actuel.id, piste_id)
    if not resolu:
        raise HTTPException(status_code=404, detail="Piste introuvable.")
    _, fichier_audio = resolu
    # Nom 100 % pur tel qu'uploadé par le premier utilisateur (sans ID ni préfixe)
    return FileResponse(
        path=fichier_audio.chemin_disque,
        filename=fichier_audio.nom_original,
        media_type="application/octet-stream"
    )


@app.delete("/api/bibliotheque/pistes/{piste_id}")
def supprimer_ma_piste(
    piste_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    """
    Cas C — Suppression individuelle avec comptage de références :
    1. Supprime uniquement l'accès du DJ dans `bibliotheque` (et ses propres liens directs associés).
    2. Vérifie combien de références pointent encore vers `fichier_id`.
    3. Ne supprime le fichier physique sur disque QUE si plus aucun DJ, salle active ou transfert n'y pointe.
    """
    entree = db.query(models.EntreeBibliotheque).filter(
        models.EntreeBibliotheque.id == piste_id,
        models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id
    ).first()
    if not entree:
        raise HTTPException(status_code=404, detail="Piste introuvable dans votre bibliothèque.")

    fichier_id = entree.fichier_id

    # Supprime uniquement les transferts directs créés par CE DJ pour ce fichier
    db.query(models.Transfert).filter(
        models.Transfert.createur_id == utilisateur_actuel.id,
        models.Transfert.piste_id == fichier_id
    ).delete()

    # Retire ce fichier des éventuelles salles NON terminées où CE DJ l'avait déposé
    db.query(models.Echange).filter(
        models.Echange.statut != "termine",
        models.Echange.createur_id == utilisateur_actuel.id,
        models.Echange.piste_createur_id == fichier_id
    ).update({"piste_createur_id": None, "validation_createur": False, "validation_invite": False})

    db.query(models.Echange).filter(
        models.Echange.statut != "termine",
        models.Echange.invite_id == utilisateur_actuel.id,
        models.Echange.piste_invite_id == fichier_id
    ).update({"piste_invite_id": None, "validation_createur": False, "validation_invite": False})

    db.delete(entree)
    db.flush()

    disque_libere = compter_references_et_purger_si_orphelin(db, fichier_id)
    db.commit()

    return {
        "statut": "succès",
        "fichier_physique_supprime": disque_libere,
        "message": "Piste retirée de votre bibliothèque."
    }


# ==========================================
# ANNUAIRE DES BIBLIOTHÈQUES PUBLIQUES
# ==========================================

@app.get("/api/annuaire")
def consulter_annuaire_djs(
    q: Optional[str] = None,
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    djs_publics = db.query(models.Utilisateur).filter(
        models.Utilisateur.est_invite == False,
        models.Utilisateur.en_quarantaine == False,
        models.Utilisateur.bibliotheque_publique == True
    ).order_by(models.Utilisateur.pseudo.asc()).all()

    mes_fichiers_ids = {
        r.fichier_id for r in db.query(models.EntreeBibliotheque).filter(
            models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id
        ).all()
    }

    terme = q.strip().lower() if (q and q.strip()) else ""
    catalogue = []

    for dj in djs_publics:
        entrees_visibles = db.query(models.EntreeBibliotheque).filter(
            models.EntreeBibliotheque.utilisateur_id == dj.id,
            models.EntreeBibliotheque.est_public == True
        ).order_by(models.EntreeBibliotheque.date_ajout.desc()).all()

        if not entrees_visibles and not terme:
            continue

        titres_formates = []
        for ent in entrees_visibles:
            fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == ent.fichier_id).first()
            if not fich:
                continue
            titres_formates.append({
                "id": ent.id,
                "fichier_id": fich.id,
                "nom_fichier": fich.nom_original,
                "echangeable": bool(ent.echange_autorise),
                "deja_possede": (fich.id in mes_fichiers_ids) and (dj.id != utilisateur_actuel.id)
            })

        if not titres_formates and not terme:
            continue

        if terme:
            match_pseudo = terme in dj.pseudo.lower()
            titres_filtres = [t for t in titres_formates if terme in t["nom_fichier"].lower()]
            if not match_pseudo and not titres_filtres:
                continue
            titres_affiches = titres_formates if match_pseudo else titres_filtres
        else:
            titres_affiches = titres_formates

        nb_recherches_actives = db.query(models.Quete).filter(
            models.Quete.createur_id == dj.id,
            models.Quete.statut == "active"
        ).count()

        catalogue.append({
            "dj_id": dj.id,
            "pseudo": dj.pseudo,
            "est_moi": dj.id == utilisateur_actuel.id,
            "total_visibles": len(titres_formates),
            "total_echangeables": sum(1 for t in titres_formates if t["echangeable"]),
            "quetes_actives": nb_recherches_actives,
            "pistes": titres_affiches
        })

    return catalogue


# ==========================================
# RECHERCHES MUSICALES & ÉCHANGE AUTOMATIQUE (0 OCTET COPIÉ)
# ==========================================

@app.get("/api/quetes")
def lister_recherches_actives(
    q: Optional[str] = None,
    createur_id: Optional[int] = None,
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    query = db.query(models.Quete).filter(models.Quete.statut == "active")
    if createur_id is not None:
        query = query.filter(models.Quete.createur_id == createur_id)

    annonces = query.order_by(models.Quete.date_creation.desc()).all()
    terme = q.strip().lower() if (q and q.strip()) else ""

    resultat = []
    for annonce in annonces:
        createur = db.query(models.Utilisateur).filter(models.Utilisateur.id == annonce.createur_id).first()
        if not createur or createur.en_quarantaine:
            continue

        nb_recompenses = db.query(models.EntreeBibliotheque).filter(
            models.EntreeBibliotheque.utilisateur_id == createur.id,
            models.EntreeBibliotheque.est_public == True,
            models.EntreeBibliotheque.echange_autorise == True
        ).count() if createur.bibliotheque_publique else 0

        if terme:
            texte_concat = f"{annonce.titre_recherche} {annonce.description or ''} {createur.pseudo}".lower()
            if terme not in texte_concat:
                continue

        nb_propositions_attente = 0
        if annonce.createur_id == utilisateur_actuel.id:
            nb_propositions_attente = db.query(models.PropositionQuete).filter(
                models.PropositionQuete.quete_id == annonce.id,
                models.PropositionQuete.statut == "en_attente_createur"
            ).count()

        resultat.append({
            "id": annonce.id,
            "createur_id": annonce.createur_id,
            "createur_pseudo": createur.pseudo,
            "est_ma_quete": annonce.createur_id == utilisateur_actuel.id,
            "titre_recherche": annonce.titre_recherche,
            "lien_tiktok": annonce.lien_tiktok,
            "tiktok_video_id": annonce.tiktok_video_id,
            "description": annonce.description,
            "verification_auto": bool(annonce.verification_auto),
            "nb_recompenses_dispo": nb_recompenses,
            "nb_propositions_attente": nb_propositions_attente,
            "date": annonce.date_creation.strftime("%d/%m/%Y %H:%M") if annonce.date_creation else "Récente"
        })

    return resultat


@app.get("/api/quetes/mes-propositions-a-valider")
def lister_propositions_a_valider(
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    mes_annonces = db.query(models.Quete).filter(
        models.Quete.createur_id == utilisateur_actuel.id,
        models.Quete.statut == "active"
    ).all()
    annonces_map = {a.id: a for a in mes_annonces}
    if not annonces_map:
        return []

    mes_fichiers_ids = {
        r.fichier_id for r in db.query(models.EntreeBibliotheque).filter(
            models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id
        ).all()
    }

    propositions = db.query(models.PropositionQuete).filter(
        models.PropositionQuete.quete_id.in_(list(annonces_map.keys())),
        models.PropositionQuete.statut == "en_attente_createur"
    ).order_by(models.PropositionQuete.date_creation.desc()).all()

    sortie = []
    for prop in propositions:
        repondant = db.query(models.Utilisateur).filter(models.Utilisateur.id == prop.repondant_id).first()
        fich_recompense = db.query(models.FichierAudio).filter(models.FichierAudio.id == prop.piste_recompense_id).first() if prop.piste_recompense_id else None
        fich_propose = db.query(models.FichierAudio).filter(models.FichierAudio.id == prop.fichier_propose_id).first() if prop.fichier_propose_id else None
        a_obj = annonces_map[prop.quete_id]
        sortie.append({
            "id": prop.id,
            "quete_id": prop.quete_id,
            "quete_titre": a_obj.titre_recherche,
            "repondant_pseudo": repondant.pseudo if repondant else "DJ",
            "nom_fichier_propose": fich_propose.nom_original if fich_propose else prop.nom_fichier_propose,
            "deja_possede": bool(prop.fichier_propose_id and prop.fichier_propose_id in mes_fichiers_ids),
            "recompense_demandee": fich_recompense.nom_original if fich_recompense else "Piste indisponible",
            "date": prop.date_creation.strftime("%d/%m %H:%M") if prop.date_creation else ""
        })

    return sortie


@app.post("/api/quetes/publier")
def publier_recherche(
    donnees: schemas.QueteCreate,
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    titre = donnees.titre_recherche.strip()
    if not titre:
        raise HTTPException(status_code=400, detail="Le titre recherché est obligatoire.")

    if not utilisateur_actuel.bibliotheque_publique:
        raise HTTPException(
            status_code=400,
            detail="Votre bibliothèque est en Mode Privé. Activez le Mode Public pour permettre l'échange."
        )

    nb_echangeables = db.query(models.EntreeBibliotheque).filter(
        models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id,
        models.EntreeBibliotheque.est_public == True,
        models.EntreeBibliotheque.echange_autorise == True
    ).count()
    if nb_echangeables == 0:
        raise HTTPException(
            status_code=400,
            detail="Vous devez avoir au moins 1 piste « Publique et échangeable » dans votre bibliothèque."
        )

    lien_propre = donnees.lien_tiktok.strip() if (donnees.lien_tiktok and donnees.lien_tiktok.strip()) else None
    description_propre = donnees.description.strip() if (donnees.description and donnees.description.strip()) else None

    if lien_propre and not audio_matcher.est_url_tiktok_valide(lien_propre):
        raise HTTPException(status_code=400, detail="Veuillez entrer une adresse TikTok valide.")

    nouvelle_annonce = models.Quete(
        createur_id=utilisateur_actuel.id,
        titre_recherche=titre,
        lien_tiktok=lien_propre,
        description=description_propre,
        verification_auto=False,
        statut="active"
    )
    db.add(nouvelle_annonce)
    db.commit()
    db.refresh(nouvelle_annonce)

    avertissement = None
    if lien_propre:
        chemin_sig = os.path.join(DOSSIER_FINGERPRINTS, f"quest_{nouvelle_annonce.id}.json")
        try:
            video_id, sig_ok, msg_sig = audio_matcher.extraire_et_sauvegarder_signature_tiktok(lien_propre, chemin_sig)
            nouvelle_annonce.tiktok_video_id = video_id
            if sig_ok:
                nouvelle_annonce.chemin_signature = chemin_sig
                nouvelle_annonce.verification_auto = True
            else:
                avertissement = msg_sig
            db.commit()
        except ValueError as err:
            db.delete(nouvelle_annonce)
            db.commit()
            raise HTTPException(status_code=400, detail=str(err))

    return {
        "statut": "succès",
        "id": nouvelle_annonce.id,
        "verification_auto": bool(nouvelle_annonce.verification_auto),
        "tiktok_video_id": nouvelle_annonce.tiktok_video_id,
        "avertissement": avertissement,
        "message": (
            "Recherche publiée avec vérification sonore automatique active."
            if nouvelle_annonce.verification_auto
            else "Recherche publiée (validation par extrait de 20s)."
        )
    }


@app.delete("/api/quetes/{quete_id}")
def supprimer_ma_recherche(
    quete_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    annonce = db.query(models.Quete).filter(models.Quete.id == quete_id).first()
    if not annonce:
        raise HTTPException(status_code=404, detail="Recherche introuvable.")
    if annonce.createur_id != utilisateur_actuel.id and not utilisateur_actuel.est_admin:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    propositions = db.query(models.PropositionQuete).filter(models.PropositionQuete.quete_id == annonce.id).all()
    fichiers_a_verifier = set()
    for p in propositions:
        if p.fichier_propose_id:
            fichiers_a_verifier.add(p.fichier_propose_id)
        db.delete(p)
    db.flush()

    for fid in fichiers_a_verifier:
        compter_references_et_purger_si_orphelin(db, fid)

    if annonce.chemin_signature and os.path.exists(annonce.chemin_signature):
        try:
            os.remove(annonce.chemin_signature)
        except Exception:
            pass

    db.delete(annonce)
    db.commit()
    return {"statut": "succès"}


@app.get("/api/quetes/{quete_id}/recompenses")
def obtenir_recompenses_recherche(
    quete_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    """
    Cas B.4 — Bonus anti-doublon à l'échange :
    Signale via `deja_possede: True` tout morceau dont DJ B possède déjà le `fichier_id`
    (même s'il l'avait obtenu sous un autre contexte) !
    """
    annonce = db.query(models.Quete).filter(models.Quete.id == quete_id, models.Quete.statut == "active").first()
    if not annonce:
        raise HTTPException(status_code=404, detail="Cette recherche n'est plus active.")

    createur = db.query(models.Utilisateur).filter(models.Utilisateur.id == annonce.createur_id).first()
    if not createur or not createur.bibliotheque_publique:
        return []

    mes_fichiers_ids = {
        r.fichier_id for r in db.query(models.EntreeBibliotheque).filter(
            models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id
        ).all()
    }

    entrees = db.query(models.EntreeBibliotheque).filter(
        models.EntreeBibliotheque.utilisateur_id == createur.id,
        models.EntreeBibliotheque.est_public == True,
        models.EntreeBibliotheque.echange_autorise == True
    ).all()

    recompenses = []
    for ent in entrees:
        fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == ent.fichier_id).first()
        if not fich:
            continue
        recompenses.append({
            "id": fich.id,  # fichier_id unique dans le coffre-fort
            "fichier_id": fich.id,
            "nom_fichier": fich.nom_original,
            "deja_possede": fich.id in mes_fichiers_ids
        })

    recompenses.sort(key=lambda x: (x["deja_possede"], x["nom_fichier"].lower()))
    return recompenses


@app.post("/api/quetes/{quete_id}/verifier-audio")
def verifier_audio_pour_recherche_automatique(
    quete_id: int,
    request: Request,
    fichier: UploadFile = File(...),
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    annonce = db.query(models.Quete).filter(models.Quete.id == quete_id, models.Quete.statut == "active").first()
    if not annonce:
        raise HTTPException(status_code=404, detail="Cette recherche vient d'être complétée ou n'existe plus.")

    if annonce.createur_id == utilisateur_actuel.id:
        raise HTTPException(status_code=400, detail="Vous ne pouvez pas répondre à votre propre recherche.")

    if not annonce.verification_auto or not annonce.chemin_signature or not os.path.exists(annonce.chemin_signature):
        raise HTTPException(status_code=400, detail="Cette recherche utilise la validation manuelle par extrait.")

    nom_premier_upload, chemin_temp, sha256_hex, taille_octets = recevoir_fichier_temporaire_et_hasher(
        request, fichier
    )

    try:
        verdict = audio_matcher.comparer_piste_avec_signature(chemin_temp, annonce.chemin_signature)
    except Exception as err:
        if os.path.exists(chemin_temp):
            os.remove(chemin_temp)
        raise HTTPException(status_code=400, detail=f"Fichier audio invalide : {err}")

    if not verdict["correspondance"]:
        if os.path.exists(chemin_temp):
            os.remove(chemin_temp)
        raise HTTPException(
            status_code=400,
            detail=f"Vérification sonore refusée : votre fichier ne correspond pas à la musique du TikTok. {verdict['detail']}"
        )

    # Correspondance confirmée -> déduplication SHA-256 immédiate dans `fichiers_audio`
    fichier_audio, _ = enregistrer_dans_coffre_fort_sha256(
        db=db,
        nom_premier_upload=nom_premier_upload,
        chemin_temp=chemin_temp,
        sha256_hex=sha256_hex,
        taille_octets=taille_octets,
        uploadeur_id=utilisateur_actuel.id
    )

    jeton = os.urandom(20).hex()
    prop = models.PropositionQuete(
        quete_id=annonce.id,
        repondant_id=utilisateur_actuel.id,
        fichier_propose_id=fichier_audio.id,
        nom_fichier_propose=fichier_audio.nom_original,
        score_confiance=verdict["confiance"],
        jeton_validation=jeton,
        statut="verifiee_choix_recompense"
    )
    db.add(prop)
    db.commit()
    db.refresh(prop)

    recompenses = obtenir_recompenses_recherche(quete_id, utilisateur_actuel, db)
    return {
        "statut": "confirmé",
        "proposition_id": prop.id,
        "jeton_validation": jeton,
        "confiance": verdict["confiance"],
        "message": verdict["detail"],
        "recompenses": recompenses
    }


def executer_echange_sans_copie_disque(
    db: Session,
    annonce: models.Quete,
    prop: models.PropositionQuete,
    fichier_propose: models.FichierAudio,
    fichier_recompense: models.FichierAudio,
    demandeur: models.Utilisateur,
    repondant: models.Utilisateur
) -> models.EntreeBibliotheque:
    """
    Cas B — Échange 100 % dédupliqué (0 octet copié sur le disque dur) :
    Ajoute uniquement les deux références dans la table `bibliotheque` en une milliseconde !
    """
    annonce.statut = "terminee"
    prop.statut = "acceptee"
    prop.piste_recompense_id = fichier_recompense.id

    # 1. Référence vers le fichier livré pour le demandeur (DJ A)
    lier_fichier_a_bibliotheque_dj(
        db=db,
        utilisateur_id=demandeur.id,
        fichier_audio=fichier_propose,
        visibilite="publique_echangeable"
    )

    # 2. Référence vers la récompense pour le répondant (DJ B)
    entree_repondant, _ = lier_fichier_a_bibliotheque_dj(
        db=db,
        utilisateur_id=repondant.id,
        fichier_audio=fichier_recompense,
        visibilite="publique_echangeable"
    )

    if annonce.chemin_signature and os.path.exists(annonce.chemin_signature):
        try:
            os.remove(annonce.chemin_signature)
        except Exception:
            pass

    # Décliner les autres propositions éventuelles et libérer leurs fichiers s'ils sont orphelins
    autres_props = db.query(models.PropositionQuete).filter(
        models.PropositionQuete.quete_id == annonce.id,
        models.PropositionQuete.id != prop.id
    ).all()
    orphelins_potentiels = set()
    for ap in autres_props:
        ap.statut = "refusee"
        if ap.fichier_propose_id:
            orphelins_potentiels.add(ap.fichier_propose_id)
    db.flush()

    for fid in orphelins_potentiels:
        compter_references_et_purger_si_orphelin(db, fid)

    creer_notification(
        db=db,
        utilisateur_id=demandeur.id,
        titre="Nouvel échange terminé",
        message=(
            f"Vous avez reçu « {fichier_propose.nom_original} » directement dans votre bibliothèque "
            f"(recherche complétée par {repondant.pseudo} contre « {fichier_recompense.nom_original} »)."
        ),
        lien="/bibliotheque"
    )

    return entree_repondant


@app.post("/api/quetes/{quete_id}/finaliser-echange")
def finaliser_echange_recherche_automatique(
    quete_id: int,
    donnees: schemas.FinaliserQueteAutoRequest,
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    annonce = db.query(models.Quete).filter(models.Quete.id == quete_id, models.Quete.statut == "active").first()
    if not annonce:
        raise HTTPException(status_code=404, detail="Cette recherche vient déjà d'être complétée.")

    prop = db.query(models.PropositionQuete).filter(
        models.PropositionQuete.id == donnees.proposition_id,
        models.PropositionQuete.quete_id == annonce.id,
        models.PropositionQuete.repondant_id == utilisateur_actuel.id,
        models.PropositionQuete.statut == "verifiee_choix_recompense"
    ).first()
    if not prop or prop.jeton_validation != donnees.jeton_validation:
        raise HTTPException(status_code=403, detail="Validation sonore introuvable ou expirée.")

    fichier_propose = db.query(models.FichierAudio).filter(models.FichierAudio.id == prop.fichier_propose_id).first()
    if not fichier_propose or not os.path.exists(fichier_propose.chemin_disque):
        raise HTTPException(status_code=404, detail="Le fichier vérifié n'est plus disponible, veuillez réessayer.")

    # Vérifier que la récompense est bien publique et échangeable chez le demandeur
    entree_recompense_createur = db.query(models.EntreeBibliotheque).filter(
        models.EntreeBibliotheque.utilisateur_id == annonce.createur_id,
        models.EntreeBibliotheque.fichier_id == donnees.piste_recompense_id,
        models.EntreeBibliotheque.est_public == True,
        models.EntreeBibliotheque.echange_autorise == True
    ).first()
    fichier_recompense = db.query(models.FichierAudio).filter(models.FichierAudio.id == donnees.piste_recompense_id).first()
    demandeur = db.query(models.Utilisateur).filter(models.Utilisateur.id == annonce.createur_id).first()

    if not demandeur or not entree_recompense_createur or not fichier_recompense or not os.path.exists(fichier_recompense.chemin_disque):
        raise HTTPException(status_code=404, detail="Le titre choisi en échange n'est plus disponible.")

    entree_gagnee = executer_echange_sans_copie_disque(
        db=db,
        annonce=annonce,
        prop=prop,
        fichier_propose=fichier_propose,
        fichier_recompense=fichier_recompense,
        demandeur=demandeur,
        repondant=utilisateur_actuel
    )
    db.commit()

    return {
        "statut": "succès",
        "piste_recue_id": entree_gagnee.id,
        "piste_recue_nom": fichier_recompense.nom_original,
        "message": f"Échange terminé ! « {fichier_recompense.nom_original} » a été ajoutée à votre bibliothèque."
    }


@app.post("/api/quetes/{quete_id}/proposer-manuel")
def proposer_piste_recherche_sans_tiktok(
    quete_id: int,
    request: Request,
    piste_recompense_id: int = Form(...),
    fichier: UploadFile = File(...),
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    annonce = db.query(models.Quete).filter(models.Quete.id == quete_id, models.Quete.statut == "active").first()
    if not annonce:
        raise HTTPException(status_code=404, detail="Cette recherche n'est plus active.")

    if annonce.createur_id == utilisateur_actuel.id:
        raise HTTPException(status_code=400, detail="Vous ne pouvez pas répondre à votre propre recherche.")

    entree_recompense = db.query(models.EntreeBibliotheque).filter(
        models.EntreeBibliotheque.utilisateur_id == annonce.createur_id,
        models.EntreeBibliotheque.fichier_id == piste_recompense_id,
        models.EntreeBibliotheque.est_public == True,
        models.EntreeBibliotheque.echange_autorise == True
    ).first()
    if not entree_recompense:
        raise HTTPException(status_code=404, detail="Titre demandé en échange invalide ou non échangeable.")

    nom_premier_upload, chemin_temp, sha256_hex, taille_octets = recevoir_fichier_temporaire_et_hasher(
        request, fichier
    )

    try:
        emp = audio_matcher.calculer_empreinte_fichier(chemin_temp)
        if emp["duree_sec"] < 15.0:
            raise ValueError("La piste doit durer au moins 15 secondes.")
    except Exception as err:
        if os.path.exists(chemin_temp):
            os.remove(chemin_temp)
        raise HTTPException(status_code=400, detail=f"Fichier refusé : {err}")

    fichier_audio, _ = enregistrer_dans_coffre_fort_sha256(
        db=db,
        nom_premier_upload=nom_premier_upload,
        chemin_temp=chemin_temp,
        sha256_hex=sha256_hex,
        taille_octets=taille_octets,
        uploadeur_id=utilisateur_actuel.id
    )

    prop = models.PropositionQuete(
        quete_id=annonce.id,
        repondant_id=utilisateur_actuel.id,
        fichier_propose_id=fichier_audio.id,
        nom_fichier_propose=fichier_audio.nom_original,
        piste_recompense_id=piste_recompense_id,
        statut="en_attente_createur"
    )
    db.add(prop)
    db.flush()

    creer_notification(
        db=db,
        utilisateur_id=annonce.createur_id,
        titre="Proposition reçue sur votre recherche",
        message=(
            f"{utilisateur_actuel.pseudo} propose « {fichier_audio.nom_original} » pour votre recherche "
            f"« {annonce.titre_recherche} ». Écoutez l'extrait de 20s pour valider l'échange."
        ),
        lien="/recherches"
    )
    db.commit()

    return {
        "statut": "en_attente",
        "message": "Proposition transmise ! Le demandeur écoutera l'extrait de 20s pour valider l'échange."
    }


@app.get("/api/quetes/propositions/{prop_id}/ecouter")
def ecouter_extrait_proposition_recherche(prop_id: int, token: str, db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except Exception:
        raise HTTPException(status_code=401, detail="Token invalide.")

    prop = db.query(models.PropositionQuete).filter(models.PropositionQuete.id == prop_id).first()
    if not prop or not prop.fichier_propose_id:
        raise HTTPException(status_code=404, detail="Proposition introuvable.")

    annonce = db.query(models.Quete).filter(models.Quete.id == prop.quete_id).first()
    if not annonce or annonce.createur_id != user_id:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    fichier_audio = db.query(models.FichierAudio).filter(models.FichierAudio.id == prop.fichier_propose_id).first()
    chemin_extrait = obtenir_ou_creer_extrait_20s(fichier_audio, db)
    return FileResponse(path=chemin_extrait, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@app.post("/api/quetes/propositions/{prop_id}/accepter")
def accepter_proposition_manuelle(
    prop_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    prop = db.query(models.PropositionQuete).filter(
        models.PropositionQuete.id == prop_id,
        models.PropositionQuete.statut == "en_attente_createur"
    ).first()
    if not prop:
        raise HTTPException(status_code=404, detail="Proposition introuvable ou déjà traitée.")

    annonce = db.query(models.Quete).filter(models.Quete.id == prop.quete_id, models.Quete.statut == "active").first()
    if not annonce or annonce.createur_id != utilisateur_actuel.id:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    repondant = db.query(models.Utilisateur).filter(models.Utilisateur.id == prop.repondant_id).first()
    fichier_propose = db.query(models.FichierAudio).filter(models.FichierAudio.id == prop.fichier_propose_id).first()
    fichier_recompense = db.query(models.FichierAudio).filter(models.FichierAudio.id == prop.piste_recompense_id).first()

    if not repondant or not fichier_propose or not fichier_recompense:
        raise HTTPException(status_code=404, detail="L'un des fichiers n'est plus disponible.")

    executer_echange_sans_copie_disque(
        db=db,
        annonce=annonce,
        prop=prop,
        fichier_propose=fichier_propose,
        fichier_recompense=fichier_recompense,
        demandeur=utilisateur_actuel,
        repondant=repondant
    )

    creer_notification(
        db=db,
        utilisateur_id=repondant.id,
        titre="Proposition validée",
        message=(
            f"{utilisateur_actuel.pseudo} a validé votre morceau ! Vous avez reçu "
            f"« {fichier_recompense.nom_original} » directement dans votre bibliothèque."
        ),
        lien="/bibliotheque"
    )
    db.commit()
    return {"statut": "succès", "message": "Échange validé ! Le morceau a été ajouté dans votre bibliothèque."}


@app.post("/api/quetes/propositions/{prop_id}/refuser")
def refuser_proposition_manuelle(
    prop_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    prop = db.query(models.PropositionQuete).filter(
        models.PropositionQuete.id == prop_id,
        models.PropositionQuete.statut == "en_attente_createur"
    ).first()
    if not prop:
        raise HTTPException(status_code=404, detail="Proposition introuvable.")

    annonce = db.query(models.Quete).filter(models.Quete.id == prop.quete_id).first()
    if not annonce or annonce.createur_id != utilisateur_actuel.id:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    prop.statut = "refusee"
    db.flush()

    if prop.fichier_propose_id:
        compter_references_et_purger_si_orphelin(db, prop.fichier_propose_id)

    creer_notification(
        db=db,
        utilisateur_id=prop.repondant_id,
        titre="Proposition non retenue",
        message=f"{utilisateur_actuel.pseudo} a décliné votre proposition sur la recherche « {annonce.titre_recherche} ».",
        lien="/recherches"
    )
    db.commit()
    return {"statut": "succès"}


# ==========================================
# SALLE D'ÉCHANGE EN DIRECT (0 OCTET COPIÉ + NOM D'ORIGINE PUR)
# ==========================================

@app.post("/api/echanges/creer", response_model=schemas.EchangeResponse)
def creer_echange(
    donnees: Optional[schemas.EchangeCreate] = Body(default=None),
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    lettres_chiffres = string.ascii_uppercase + string.digits
    code_unique = ''.join(random.choice(lettres_chiffres) for _ in range(6))
    nom_propre = donnees.nom.strip() if (donnees and donnees.nom and donnees.nom.strip()) else None

    nouvel_echange = models.Echange(
        code=code_unique,
        nom=nom_propre,
        createur_id=utilisateur_actuel.id
    )
    db.add(nouvel_echange)
    db.commit()
    db.refresh(nouvel_echange)
    return nouvel_echange


@app.get("/api/echanges/historique/mes-salles")
def recuperer_historique(utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    echanges = db.query(models.Echange).filter(
        (models.Echange.createur_id == utilisateur_actuel.id) |
        (models.Echange.invite_id == utilisateur_actuel.id)
    ).order_by(models.Echange.date_creation.desc()).all()

    resultat = []
    for e in echanges:
        mon_role = "Créateur" if e.createur_id == utilisateur_actuel.id else "Invité"
        autre_id = e.invite_id if mon_role == "Créateur" else e.createur_id
        autre_dj = "En attente..."
        if autre_id:
            autre_user = db.query(models.Utilisateur).filter(models.Utilisateur.id == autre_id).first()
            if autre_user:
                autre_dj = autre_user.pseudo
        resultat.append({
            "id": e.id,
            "code": e.code,
            "nom": e.nom,
            "statut": e.statut,
            "date": str(e.date_creation).split()[0] if e.date_creation else "Récente",
            "mon_role": mon_role,
            "autre_dj": autre_dj
        })
    return resultat


@app.get("/api/echanges/{code}")
def obtenir_echange(code: str, utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Cette salle n'existe pas.")

    if echange.createur_id != utilisateur_actuel.id:
        if echange.invite_id is None:
            echange.invite_id = utilisateur_actuel.id
            db.commit()
        elif echange.invite_id != utilisateur_actuel.id:
            raise HTTPException(status_code=403, detail="Cette salle est déjà pleine.")

    createur = db.query(models.Utilisateur).filter(models.Utilisateur.id == echange.createur_id).first()
    invite = db.query(models.Utilisateur).filter(models.Utilisateur.id == echange.invite_id).first() if echange.invite_id else None
    fich_c = db.query(models.FichierAudio).filter(models.FichierAudio.id == echange.piste_createur_id).first() if echange.piste_createur_id else None
    fich_i = db.query(models.FichierAudio).filter(models.FichierAudio.id == echange.piste_invite_id).first() if echange.piste_invite_id else None

    mon_role = "createur" if echange.createur_id == utilisateur_actuel.id else "invite"
    fichier_adverse_id = echange.piste_invite_id if mon_role == "createur" else echange.piste_createur_id

    adverse_deja_possedee = False
    if fichier_adverse_id and echange.statut != "termine":
        adverse_deja_possedee = db.query(models.EntreeBibliotheque).filter(
            models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id,
            models.EntreeBibliotheque.fichier_id == fichier_adverse_id
        ).first() is not None

    return {
        "id": echange.id,
        "code": echange.code,
        "nom": echange.nom,
        "statut": echange.statut,
        "createur_pseudo": createur.pseudo if createur else "Inconnu",
        "invite_pseudo": invite.pseudo if invite else None,
        "mon_role": mon_role,
        "piste_createur_id": echange.piste_createur_id,
        "piste_invite_id": echange.piste_invite_id,
        "piste_createur_nom": fich_c.nom_original if fich_c else None,
        "piste_invite_nom": fich_i.nom_original if fich_i else None,
        "piste_adverse_deja_possedee": adverse_deja_possedee,
        "validation_createur": echange.validation_createur,
        "validation_invite": echange.validation_invite
    }


@app.put("/api/echanges/{code}/choisir-piste")
def choisir_piste_echange(
    code: str,
    choix: schemas.ChoixPiste,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")

    if echange.statut == "termine":
        raise HTTPException(status_code=400, detail="Cet échange est déjà terminé et verrouillé.")

    resolu = resoudre_possession_dj(db, utilisateur_actuel.id, choix.piste_id)
    if not resolu:
        raise HTTPException(status_code=404, detail="Piste introuvable dans votre bibliothèque.")
    _, fichier_audio = resolu

    if echange.createur_id == utilisateur_actuel.id:
        echange.piste_createur_id = fichier_audio.id
    elif echange.invite_id == utilisateur_actuel.id:
        echange.piste_invite_id = fichier_audio.id
    else:
        raise HTTPException(status_code=403, detail="Vous n'êtes pas participant de cette salle.")

    echange.validation_createur = False
    echange.validation_invite = False

    db.commit()
    return {"statut": "succès", "validations_reinitialisees": True}


@app.put("/api/echanges/{code}/valider")
def valider_echange(code: str, utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")

    if echange.statut == "termine":
        return {"statut": "succès"}

    if not echange.piste_createur_id or not echange.piste_invite_id:
        raise HTTPException(
            status_code=400,
            detail="Les deux participants doivent déposer une piste avant de pouvoir verrouiller l'échange."
        )

    if echange.createur_id == utilisateur_actuel.id:
        echange.validation_createur = True
    elif echange.invite_id == utilisateur_actuel.id:
        echange.validation_invite = True
    else:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    if echange.validation_createur and echange.validation_invite and echange.statut != "termine":
        echange.statut = "termine"

        # Cas B : Ajout des références dans `bibliotheque` sans copier 1 seul octet sur le disque !
        createur = db.query(models.Utilisateur).filter(models.Utilisateur.id == echange.createur_id).first()
        invite = db.query(models.Utilisateur).filter(models.Utilisateur.id == echange.invite_id).first()
        fich_c = db.query(models.FichierAudio).filter(models.FichierAudio.id == echange.piste_createur_id).first()
        fich_i = db.query(models.FichierAudio).filter(models.FichierAudio.id == echange.piste_invite_id).first()

        if createur and not createur.est_invite and fich_i:
            lier_fichier_a_bibliotheque_dj(db, createur.id, fich_i, "publique_echangeable")
            creer_notification(
                db,
                createur.id,
                "Échange terminé",
                f"Vous avez reçu « {fich_i.nom_original} » dans votre bibliothèque suite à l'échange en salle {echange.code}.",
                "/bibliotheque"
            )

        if invite and not invite.est_invite and fich_c:
            lier_fichier_a_bibliotheque_dj(db, invite.id, fich_c, "publique_echangeable")
            creer_notification(
                db,
                invite.id,
                "Échange terminé",
                f"Vous avez reçu « {fich_c.nom_original} » dans votre bibliothèque suite à l'échange en salle {echange.code}.",
                "/bibliotheque"
            )

    db.commit()
    return {"statut": "succès"}


@app.get("/api/echanges/{code}/telecharger")
def telecharger_piste_echange(code: str, utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange or echange.statut != "termine":
        raise HTTPException(status_code=403, detail="Échange non terminé.")

    if echange.createur_id == utilisateur_actuel.id:
        fichier_id = echange.piste_invite_id
    elif echange.invite_id == utilisateur_actuel.id:
        fichier_id = echange.piste_createur_id
    else:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    fichier_audio = db.query(models.FichierAudio).filter(models.FichierAudio.id == fichier_id).first()
    if not fichier_audio or not os.path.exists(fichier_audio.chemin_disque):
        raise HTTPException(status_code=404, detail="La musique n'existe plus sur le serveur.")

    # Nom 100 % pur tel que le premier utilisateur l'a uploadé (sans EXCLU_ ni ID)
    return FileResponse(
        path=fichier_audio.chemin_disque,
        filename=fichier_audio.nom_original,
        media_type="application/octet-stream"
    )


@app.get("/api/echanges/{code}/ecouter/{role}")
def ecouter_piste_echange(code: str, role: str, token: str, db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except Exception:
        raise HTTPException(status_code=401, detail="Token invalide")

    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")

    if user_id not in [echange.createur_id, echange.invite_id]:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    fichier_id = echange.piste_createur_id if role == "createur" else echange.piste_invite_id
    if not fichier_id:
        raise HTTPException(status_code=404, detail="Piste non choisie.")

    fichier_audio = db.query(models.FichierAudio).filter(models.FichierAudio.id == fichier_id).first()
    chemin_extrait = obtenir_ou_creer_extrait_20s(fichier_audio, db)
    return FileResponse(
        path=chemin_extrait,
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store"}
    )


# ==========================================
# TRANSFERTS DIRECTS (RÉFÉRENCE VERS COFFRE-FORT UNIQUE)
# ==========================================

@app.post("/api/transferts/creer", response_model=schemas.TransfertResponse)
def creer_transfert(
    donnees: schemas.TransfertCreate,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    resolu = resoudre_possession_dj(db, utilisateur_actuel.id, donnees.piste_id)
    if not resolu:
        raise HTTPException(status_code=404, detail="Piste introuvable dans votre bibliothèque.")
    _, fichier_audio = resolu

    date_exp = None
    if donnees.duree_heures is not None and donnees.duree_heures > 0:
        date_exp = datetime.now(timezone.utc) + timedelta(hours=donnees.duree_heures)

    max_dl = None
    if donnees.max_telechargements is not None and donnees.max_telechargements > 0:
        max_dl = donnees.max_telechargements

    lettres_chiffres = string.ascii_uppercase + string.digits
    code_unique = ''.join(random.choice(lettres_chiffres) for _ in range(8))

    nouveau_transfert = models.Transfert(
        code=code_unique,
        createur_id=utilisateur_actuel.id,
        piste_id=fichier_audio.id,
        date_expiration=date_exp,
        max_telechargements=max_dl
    )
    db.add(nouveau_transfert)
    db.commit()
    db.refresh(nouveau_transfert)
    return nouveau_transfert


@app.get("/api/transferts/historique/mes-transferts")
def recuperer_mes_transferts(utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    transferts = db.query(models.Transfert).filter(
        models.Transfert.createur_id == utilisateur_actuel.id
    ).order_by(models.Transfert.date_creation.desc()).all()

    resultat = []
    for t in transferts:
        fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == t.piste_id).first()
        motif_exp = verifier_expiration_transfert(t)
        resultat.append({
            "id": t.id,
            "code": t.code,
            "nom_fichier": fich.nom_original if fich else "Fichier supprimé",
            "telechargements": t.telechargements,
            "max_telechargements": t.max_telechargements,
            "date_expiration": formater_date_expiration(t.date_expiration),
            "est_expire": motif_exp is not None,
            "date": str(t.date_creation).split()[0] if t.date_creation else "Récente"
        })
    return resultat


@app.delete("/api/transferts/{transfert_id}")
def supprimer_mon_transfert(transfert_id: int, utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    transfert = db.query(models.Transfert).filter(
        models.Transfert.id == transfert_id,
        models.Transfert.createur_id == utilisateur_actuel.id
    ).first()
    if not transfert:
        raise HTTPException(status_code=404, detail="Lien de transfert introuvable.")

    fichier_id = transfert.piste_id
    db.delete(transfert)
    db.flush()
    compter_references_et_purger_si_orphelin(db, fichier_id)
    db.commit()
    return {"statut": "succès"}


@app.get("/api/transferts/{code}")
def obtenir_transfert(code: str, db: Session = Depends(get_db)):
    transfert = db.query(models.Transfert).filter(models.Transfert.code == code).first()
    if not transfert:
        raise HTTPException(status_code=404, detail="Ce transfert n'existe pas ou a été supprimé.")

    motif_exp = verifier_expiration_transfert(transfert)
    if motif_exp:
        raise HTTPException(status_code=410, detail=motif_exp)

    createur = db.query(models.Utilisateur).filter(models.Utilisateur.id == transfert.createur_id).first()
    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == transfert.piste_id).first()

    if not fich or not os.path.exists(fich.chemin_disque):
        raise HTTPException(status_code=404, detail="Le fichier audio n'est plus disponible sur le serveur.")

    return {
        "id": transfert.id,
        "code": transfert.code,
        "createur_pseudo": createur.pseudo if createur else "DJ Anonyme",
        "nom_fichier": fich.nom_original,
        "telechargements": transfert.telechargements,
        "max_telechargements": transfert.max_telechargements,
        "date_expiration": formater_date_expiration(transfert.date_expiration),
        "date_creation": str(transfert.date_creation).split()[0] if transfert.date_creation else "Récente"
    }


@app.get("/api/transferts/{code}/ecouter")
def ecouter_transfert(code: str, db: Session = Depends(get_db)):
    transfert = db.query(models.Transfert).filter(models.Transfert.code == code).first()
    if not transfert:
        raise HTTPException(status_code=404, detail="Transfert introuvable.")

    motif_exp = verifier_expiration_transfert(transfert)
    if motif_exp:
        raise HTTPException(status_code=410, detail=motif_exp)

    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == transfert.piste_id).first()
    chemin_extrait = obtenir_ou_creer_extrait_20s(fich, db)
    return FileResponse(
        path=chemin_extrait,
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store"}
    )


@app.get("/api/transferts/{code}/telecharger")
def telecharger_transfert(code: str, db: Session = Depends(get_db)):
    transfert = db.query(models.Transfert).filter(models.Transfert.code == code).first()
    if not transfert:
        raise HTTPException(status_code=404, detail="Transfert introuvable.")

    motif_exp = verifier_expiration_transfert(transfert)
    if motif_exp:
        raise HTTPException(status_code=410, detail=motif_exp)

    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == transfert.piste_id).first()
    if not fich or not os.path.exists(fich.chemin_disque):
        raise HTTPException(status_code=404, detail="Fichier introuvable.")

    transfert.telechargements += 1
    db.commit()

    return FileResponse(path=fich.chemin_disque, filename=fich.nom_original, media_type="application/octet-stream")


# ==========================================
# PANNEAU D'ADMINISTRATION (COFFRE-FORT DÉDUPLIQUÉ + PURGE TOTALE)
# ==========================================

@app.get("/api/admin/dashboard")
def obtenir_donnees_admin(admin: models.Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)):
    utilisateurs = db.query(models.Utilisateur).order_by(models.Utilisateur.date_creation.desc()).all()
    fichiers_uniques = db.query(models.FichierAudio).order_by(models.FichierAudio.date_creation.desc()).all()
    possessions = db.query(models.EntreeBibliotheque).all()
    echanges = db.query(models.Echange).order_by(models.Echange.date_creation.desc()).all()
    transferts = db.query(models.Transfert).order_by(models.Transfert.date_creation.desc()).all()
    quetes = db.query(models.Quete).order_by(models.Quete.date_creation.desc()).all()

    users_dict = {u.id: u.pseudo for u in utilisateurs}
    fichiers_dict = {f.id: f.nom_original for f in fichiers_uniques}

    possesseurs_par_fichier = {}
    for pos in possessions:
        possesseurs_par_fichier.setdefault(pos.fichier_id, []).append(users_dict.get(pos.utilisateur_id, "Inconnu"))

    nb_djs_inscrits = sum(1 for u in utilisateurs if not u.est_invite)
    nb_quetes_actives = sum(1 for q in quetes if q.statut == "active")
    espace_total_mo = round(sum((f.taille_octets or 0) for f in fichiers_uniques) / (1024 * 1024), 1)

    return {
        "stats": {
            "total_utilisateurs": nb_djs_inscrits,
            "total_pistes": len(fichiers_uniques),
            "espace_total_mo": espace_total_mo,
            "total_echanges": len(echanges),
            "total_transferts": len(transferts),
            "total_quetes_actives": nb_quetes_actives
        },
        "utilisateurs": [
            {
                "id": u.id,
                "pseudo": u.pseudo,
                "email": u.email,
                "est_admin": bool(u.est_admin),
                "est_invite": bool(u.est_invite),
                "est_premium": bool(u.est_premium),
                "en_quarantaine": bool(u.en_quarantaine),
                "date": str(u.date_creation).split()[0] if u.date_creation else ""
            } for u in utilisateurs
        ],
        "pistes": [
            {
                "id": f.id,
                "nom_fichier": f.nom_original,
                "hash_court": f.hash_sha256[:12],
                "taille_mo": round((f.taille_octets or 0) / (1024 * 1024), 2),
                "proprietaire": users_dict.get(f.premier_uploadeur_id, "Inconnu"),
                "nb_possesseurs": len(possesseurs_par_fichier.get(f.id, [])),
                "possesseurs": ", ".join(possesseurs_par_fichier.get(f.id, [])) or "Aucun",
                "date": str(f.date_creation).split()[0] if f.date_creation else ""
            } for f in fichiers_uniques
        ],
        "echanges": [
            {
                "id": e.id,
                "code": e.code,
                "nom": e.nom,
                "createur": users_dict.get(e.createur_id, "Inconnu"),
                "invite": users_dict.get(e.invite_id, "En attente...") if e.invite_id else "En attente...",
                "statut": e.statut,
                "date": str(e.date_creation).split()[0] if e.date_creation else ""
            } for e in echanges
        ],
        "transferts": [
            {
                "id": t.id,
                "code": t.code,
                "createur": users_dict.get(t.createur_id, "Inconnu"),
                "nom_fichier": fichiers_dict.get(t.piste_id, "Fichier supprimé"),
                "telechargements": t.telechargements,
                "max_telechargements": t.max_telechargements,
                "est_expire": verifier_expiration_transfert(t) is not None,
                "date": str(t.date_creation).split()[0] if t.date_creation else ""
            } for t in transferts
        ],
        "quetes": [
            {
                "id": q.id,
                "titre_recherche": q.titre_recherche,
                "createur": users_dict.get(q.createur_id, "Inconnu"),
                "verification_auto": bool(q.verification_auto),
                "statut": q.statut,
                "date": str(q.date_creation).split()[0] if q.date_creation else ""
            } for q in quetes
        ]
    }


@app.get("/api/admin/pistes/{fichier_id}/telecharger")
def telecharger_piste_admin(fichier_id: int, admin: models.Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)):
    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == fichier_id).first()
    if not fich or not os.path.exists(fich.chemin_disque):
        raise HTTPException(status_code=404, detail="Fichier audio introuvable sur le serveur.")
    return FileResponse(path=fich.chemin_disque, filename=fich.nom_original, media_type="application/octet-stream")


@app.put("/api/admin/utilisateurs/{user_id}/quarantaine")
def basculer_quarantaine(user_id: int, admin: models.Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)):
    if user_id == admin.id:
        raise HTTPException(status_code=400, detail="Vous ne pouvez pas vous mettre vous-même en quarantaine.")
    user = db.query(models.Utilisateur).filter(models.Utilisateur.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")
    user.en_quarantaine = not user.en_quarantaine
    db.commit()
    return {"statut": "succès", "en_quarantaine": user.en_quarantaine}


@app.put("/api/admin/utilisateurs/{user_id}/premium")
def basculer_premium_admin(user_id: int, admin: models.Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)):
    user = db.query(models.Utilisateur).filter(models.Utilisateur.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")
    user.est_premium = not user.est_premium
    db.commit()
    return {"statut": "succès", "est_premium": bool(user.est_premium)}


@app.delete("/api/admin/pistes/{fichier_id}")
def supprimer_piste_admin(fichier_id: int, admin: models.Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)):
    """Suppression Admin globale : retire le fichier physique du serveur pour TOUS les DJs."""
    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == fichier_id).first()
    if not fich:
        raise HTTPException(status_code=404, detail="Fichier introuvable.")

    db.query(models.EntreeBibliotheque).filter(models.EntreeBibliotheque.fichier_id == fichier_id).delete()
    db.query(models.Transfert).filter(models.Transfert.piste_id == fichier_id).delete()
    db.query(models.PropositionQuete).filter(models.PropositionQuete.fichier_propose_id == fichier_id).delete()
    db.query(models.PropositionQuete).filter(models.PropositionQuete.piste_recompense_id == fichier_id).update({"piste_recompense_id": None})
    db.query(models.Echange).filter(models.Echange.piste_createur_id == fichier_id).update({"piste_createur_id": None})
    db.query(models.Echange).filter(models.Echange.piste_invite_id == fichier_id).update({"piste_invite_id": None})

    supprimer_fichiers_physiques_coffre(fich)
    db.delete(fich)
    db.commit()
    return {"statut": "succès"}


@app.delete("/api/admin/echanges/{echange_id}")
def supprimer_echange_admin(echange_id: int, admin: models.Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)):
    echange = db.query(models.Echange).filter(models.Echange.id == echange_id).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")
    f1, f2 = echange.piste_createur_id, echange.piste_invite_id
    db.delete(echange)
    db.flush()
    if f1:
        compter_references_et_purger_si_orphelin(db, f1)
    if f2:
        compter_references_et_purger_si_orphelin(db, f2)
    db.commit()
    return {"statut": "succès"}


@app.delete("/api/admin/transferts/{transfert_id}")
def supprimer_transfert_admin(transfert_id: int, admin: models.Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)):
    transfert = db.query(models.Transfert).filter(models.Transfert.id == transfert_id).first()
    if not transfert:
        raise HTTPException(status_code=404, detail="Transfert introuvable.")
    fid = transfert.piste_id
    db.delete(transfert)
    db.flush()
    if fid:
        compter_references_et_purger_si_orphelin(db, fid)
    db.commit()
    return {"statut": "succès"}
