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
from sqlalchemy import text, func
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
        "ALTER TABLE utilisateurs ADD COLUMN est_artiste BOOLEAN DEFAULT FALSE",
        "ALTER TABLE utilisateurs ADD COLUMN statut_demande_artiste VARCHAR(30) DEFAULT 'aucune'",
        "ALTER TABLE utilisateurs ADD COLUMN lien_reseau_artiste VARCHAR(300) NULL",
        "ALTER TABLE utilisateurs ADD COLUMN dedicaces_ouvertes BOOLEAN DEFAULT FALSE",
        "ALTER TABLE utilisateurs ADD COLUMN message_dedicaces VARCHAR(180) NULL",
        "ALTER TABLE fichiers_audio ADD COLUMN artiste_certifie_id INT NULL",
        "ALTER TABLE fichiers_audio ADD COLUMN nb_echanges_generes INT DEFAULT 0",
        "ALTER TABLE fichiers_audio ADD COLUMN nb_livraisons_initiales INT DEFAULT 0",
        "ALTER TABLE utilisateurs ADD COLUMN date_acceptation_cgu DATETIME NULL",
        "ALTER TABLE utilisateurs ADD COLUMN premium_jusqu_au DATETIME NULL",
        "ALTER TABLE utilisateurs ADD COLUMN code_parrainage VARCHAR(20) NULL",
        "ALTER TABLE utilisateurs ADD COLUMN parrain_id INT NULL",
        "ALTER TABLE utilisateurs ADD COLUMN parrainage_valide BOOLEAN DEFAULT FALSE",
        "ALTER TABLE utilisateurs ADD COLUMN paliers_parrainage_recompenses INT DEFAULT 0",
    ]
    premiere_bascule_offre_gratuite = False
    with engine.connect() as conn:
        try:
            conn.execute(text("ALTER TABLE utilisateurs ADD COLUMN premium_permanent BOOLEAN DEFAULT FALSE"))
            conn.commit()
            premiere_bascule_offre_gratuite = True
        except Exception:
            pass

        for sql in migrations:
            try:
                conn.execute(text(sql))
                conn.commit()
            except Exception:
                pass

        try:
            conn.execute(text("ALTER TABLE utilisateurs MODIFY COLUMN est_premium BOOLEAN DEFAULT FALSE"))
            conn.commit()
        except Exception:
            pass

        try:
            if premiere_bascule_offre_gratuite:
                conn.execute(text("UPDATE utilisateurs SET premium_permanent = TRUE, est_premium = TRUE WHERE est_admin = TRUE OR est_artiste = TRUE"))
                conn.execute(text("UPDATE utilisateurs SET premium_permanent = FALSE, est_premium = FALSE WHERE (est_admin = FALSE OR est_admin IS NULL) AND (est_artiste = FALSE OR est_artiste IS NULL)"))
            conn.execute(text("UPDATE utilisateurs SET est_premium = FALSE, premium_permanent = FALSE WHERE est_invite = TRUE"))
            conn.execute(text("UPDATE utilisateurs SET bibliotheque_publique = TRUE WHERE bibliotheque_publique IS NULL"))
            conn.execute(text("UPDATE utilisateurs SET est_artiste = FALSE WHERE est_artiste IS NULL"))
            conn.execute(text("UPDATE utilisateurs SET statut_demande_artiste = 'aucune' WHERE statut_demande_artiste IS NULL"))
            conn.execute(text("UPDATE utilisateurs SET dedicaces_ouvertes = FALSE WHERE dedicaces_ouvertes IS NULL"))
            conn.execute(text("UPDATE utilisateurs SET est_premium = TRUE, premium_permanent = TRUE WHERE est_artiste = TRUE OR est_admin = TRUE"))
            conn.execute(text("UPDATE utilisateurs SET parrainage_valide = FALSE WHERE parrainage_valide IS NULL"))
            conn.execute(text("UPDATE utilisateurs SET paliers_parrainage_recompenses = 0 WHERE paliers_parrainage_recompenses IS NULL"))
            conn.execute(text("UPDATE fichiers_audio SET nb_echanges_generes = 0 WHERE nb_echanges_generes IS NULL"))
            conn.execute(text("UPDATE fichiers_audio SET nb_livraisons_initiales = 0 WHERE nb_livraisons_initiales IS NULL"))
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


def purger_tchats_expires_sans_signalement(db: Session, delai_jours: int = 30) -> int:
    """
    Confidentialité RGPD :
    Supprime automatiquement les messages archivés des salles d'échange datant de plus de
    `delai_jours` jours lorsqu'AUCUN signalement n'a été ouvert sur l'échange concerné.
    """
    seuil = datetime.now(timezone.utc) - timedelta(days=delai_jours)
    echanges_signales_ids = {
        row[0]
        for row in db.query(models.Signalement.echange_id).filter(
            models.Signalement.echange_id.isnot(None)
        ).all()
    }

    anciens_messages = db.query(models.MessageEchange).all()
    nb_supprimes = 0
    for msg in anciens_messages:
        if msg.echange_id in echanges_signales_ids:
            continue
        dt_msg = normaliser_utc(msg.date_creation)
        if dt_msg and dt_msg < seuil:
            db.delete(msg)
            nb_supprimes += 1

    if nb_supprimes > 0:
        db.commit()
    return nb_supprimes


@asynccontextmanager
async def lifespan(app_instance: FastAPI):
    models.Base.metadata.create_all(bind=engine)
    migrer_colonnes_et_deduplication_bdd()
    db_init = SessionLocal()
    try:
        purger_tchats_expires_sans_signalement(db_init)
    except Exception:
        pass
    finally:
        db_init.close()
    yield


app = FastAPI(title="TransferExclus API", version="3.1", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_origin_regex=r"https://.*\.trycloudflare\.com",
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
    extensions_valides = [".mp3", ".wav", ".flac", ".m4a", ".aac"]
    ext = os.path.splitext(nom_propre)[1].lower()
    if ext not in extensions_valides:
        raise HTTPException(status_code=400, detail="Format non autorisé. MP3, WAV, FLAC, M4A et AAC uniquement.")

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


def obtenir_pseudo_artiste_certifie(
    db: Session,
    fichier_audio: Optional[models.FichierAudio],
    cache_pseudos: Optional[dict] = None
) -> Optional[str]:
    """
    Retourne le pseudo officiel de l'Artiste Vérifié ayant certifié ce fichier SHA-256
    (uniquement si le compte possède toujours le statut `est_artiste == True`).
    """
    if not fichier_audio or not fichier_audio.artiste_certifie_id:
        return None
    aid = fichier_audio.artiste_certifie_id
    if cache_pseudos is not None and aid in cache_pseudos:
        return cache_pseudos[aid]
    art = db.query(models.Utilisateur).filter(models.Utilisateur.id == aid).first()
    pseudo = art.pseudo if (art and art.est_artiste) else None
    if cache_pseudos is not None:
        cache_pseudos[aid] = pseudo
    return pseudo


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
    - Si l'uploadeur est un Artiste Vérifié (`est_artiste == True`), active automatiquement
      le Tampon « Original Certifié » (`artiste_certifie_id`) sur l'empreinte SHA-256.
    """
    uploadeur = db.query(models.Utilisateur).filter(models.Utilisateur.id == uploadeur_id).first()
    id_certification = uploadeur.id if (uploadeur and uploadeur.est_artiste) else None

    existant = db.query(models.FichierAudio).filter(models.FichierAudio.hash_sha256 == sha256_hex).first()

    if existant and os.path.exists(existant.chemin_disque):
        if os.path.exists(chemin_temp):
            try:
                os.remove(chemin_temp)
            except Exception:
                pass
        if id_certification and existant.artiste_certifie_id is None:
            existant.artiste_certifie_id = id_certification
            db.flush()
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
        if id_certification and existant.artiste_certifie_id is None:
            existant.artiste_certifie_id = id_certification
        db.flush()
        return existant, False

    nouveau_fichier = models.FichierAudio(
        hash_sha256=sha256_hex,
        nom_original=nom_premier_upload,
        chemin_disque=chemin_definitif,
        chemin_extrait_20s=chemin_preview,
        taille_octets=taille_octets,
        premier_uploadeur_id=uploadeur_id,
        artiste_certifie_id=id_certification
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
        models.Echange.statut == "en_attente",
        (models.Echange.piste_createur_id == fichier_id) | (models.Echange.piste_invite_id == fichier_id)
    ).count()

    nb_pistes_salles_actives = db.query(models.PisteEchange).join(
        models.Echange,
        models.Echange.id == models.PisteEchange.echange_id
    ).filter(
        models.Echange.statut == "en_attente",
        models.PisteEchange.fichier_id == fichier_id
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

    nb_livraisons_actives = db.query(models.LivraisonArtisteLien).filter(
        models.LivraisonArtisteLien.fichier_id == fichier_id,
        models.LivraisonArtisteLien.est_consomme == False
    ).count()

    total_references = nb_biblio + nb_salles_actives + nb_pistes_salles_actives + nb_transferts_actifs + nb_props_actives + nb_livraisons_actives
    if total_references > 0:
        return False

    # Compteur == 0 : détachement des archives terminées et suppression physique du disque
    db.query(models.LivraisonArtisteLien).filter(models.LivraisonArtisteLien.fichier_id == fichier_id).delete()
    db.query(models.PisteEchange).filter(models.PisteEchange.fichier_id == fichier_id).delete()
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


def obtenir_utilisateur_optionnel(
    request: Request,
    db: Session,
    token_query: Optional[str] = None
) -> Optional[models.Utilisateur]:
    """
    Identifie silencieusement l'appelant s'il fournit un jeton JWT (header Authorization ou query `token`).
    Permet notamment d'appliquer l'invisibilité fantôme totale des administrateurs sur les liens publics.
    """
    brut = None
    auth_header = request.headers.get("authorization") or request.headers.get("Authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        brut = auth_header.split(" ", 1)[1].strip()
    elif token_query:
        brut = token_query.strip()
    if not brut:
        return None
    try:
        payload = jwt.decode(brut, SECRET_KEY, algorithms=[ALGORITHM])
        uid = payload.get("sub")
        if not uid:
            return None
        return db.query(models.Utilisateur).filter(models.Utilisateur.id == int(uid)).first()
    except Exception:
        return None


def generer_code_parrainage_unique(db: Session, pseudo: str = "") -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    racine = re.sub(r"[^A-Z0-9]", "", (pseudo or "").upper())[:4]
    for _ in range(25):
        suffixe = "".join(random.choice(alphabet) for _ in range(8 - len(racine)))
        candidat = f"{racine}{suffixe}"
        if len(candidat) < 6:
            candidat += "".join(random.choice(alphabet) for _ in range(6 - len(candidat)))
        existe = db.query(models.Utilisateur).filter(models.Utilisateur.code_parrainage == candidat).first()
        if not existe:
            return candidat
    return uuid.uuid4().hex[:8].upper()


def synchroniser_statut_premium(db: Session, user: Optional[models.Utilisateur], commit: bool = False) -> bool:
    """
    Calcule et synchronise dynamiquement le statut Premium d'un utilisateur :
    - Toujours `False` pour un compte invité éphémère (`est_invite`).
    - Toujours `True` (permanent) pour un Administrateur, un Artiste Vérifié ou `premium_permanent == True`.
    - `True` si `premium_jusqu_au` (jours offerts par Parrainage) est dans le futur, sinon repasse automatiquement à `False`.
    """
    if not user:
        return False

    modifie = False
    if user.est_invite:
        if user.est_premium or user.premium_permanent:
            user.est_premium = False
            user.premium_permanent = False
            modifie = True
        if modifie and commit:
            db.commit()
        return False

    if not user.code_parrainage:
        user.code_parrainage = generer_code_parrainage_unique(db, user.pseudo)
        modifie = True

    if user.id == 1 or (user.pseudo and user.pseudo.lower() == "toxo687"):
        if not user.est_admin or not user.premium_permanent:
            user.est_admin = True
            user.premium_permanent = True
            modifie = True

    if user.est_artiste and not user.premium_permanent:
        user.premium_permanent = True
        modifie = True

    maintenant = datetime.now(timezone.utc)
    exp_utc = normaliser_utc(user.premium_jusqu_au)
    premium_temporaire_actif = bool(exp_utc and exp_utc > maintenant)

    actif = bool(user.est_admin or user.est_artiste or user.premium_permanent or premium_temporaire_actif)
    if bool(user.est_premium) != actif:
        user.est_premium = actif
        modifie = True

    if modifie and commit:
        db.commit()
    return actif


def calculer_jours_premium_restants(user: Optional[models.Utilisateur]) -> Optional[int]:
    """Retourne `None` si Premium permanent, le nombre entier de jours restants si temporaire, ou `0` si Gratuit."""
    if not user or user.est_invite:
        return 0
    if user.est_admin or user.est_artiste or user.premium_permanent:
        return None
    exp_utc = normaliser_utc(user.premium_jusqu_au)
    maintenant = datetime.now(timezone.utc)
    if not exp_utc or exp_utc <= maintenant:
        return 0
    secondes = (exp_utc - maintenant).total_seconds()
    return max(1, int((secondes + 86399) // 86400))


def compter_echanges_reussis_utilisateur(db: Session, user_id: Optional[int]) -> int:
    """
    Calcule le compteur discret de fiabilité d'un membre (« X échanges réussis ») :
    somme des échanges en salle terminés et des recherches musicales conclues,
    en excluant les audits fantômes d'administrateurs.
    """
    if not user_id:
        return 0
    user = db.query(models.Utilisateur).filter(models.Utilisateur.id == user_id).first()
    if not user:
        return 0

    admins_ids = {
        r.id for r in db.query(models.Utilisateur).filter(models.Utilisateur.est_admin == True).all()
    }

    salles_terminees = db.query(models.Echange).filter(
        models.Echange.statut == "termine",
        (models.Echange.createur_id == user_id) | (models.Echange.invite_id == user_id)
    ).all()
    nb_salles = 0
    for s in salles_terminees:
        if user.est_admin:
            nb_salles += 1
        elif s.createur_id not in admins_ids and (s.invite_id not in admins_ids):
            nb_salles += 1

    nb_recherches = db.query(models.PropositionQuete).join(
        models.Quete,
        models.Quete.id == models.PropositionQuete.quete_id
    ).filter(
        models.PropositionQuete.statut == "acceptee",
        (models.Quete.createur_id == user_id) | (models.PropositionQuete.repondant_id == user_id)
    ).count()

    return nb_salles + nb_recherches


PALIER_AMIS_PARRAINAGE = 3
JOURS_OFFERTS_PAR_PALIER = 7


def verifier_et_recompenser_parrainage_utilisateur(db: Session, utilisateur: Optional[models.Utilisateur]):
    """
    Valide le parrainage d'un filleul dès son tout premier échange complet :
    tous les 3 amis validés, le parrain reçoit automatiquement +7 jours de Premium cumulables
    ainsi qu'une notification dans sa cloche.
    """
    if not utilisateur or utilisateur.est_invite or utilisateur.en_quarantaine:
        return
    if not utilisateur.parrain_id or utilisateur.parrainage_valide:
        return
    if utilisateur.parrain_id == utilisateur.id:
        return

    parrain = db.query(models.Utilisateur).filter(models.Utilisateur.id == utilisateur.parrain_id).first()
    if not parrain or parrain.est_invite or parrain.en_quarantaine:
        return

    utilisateur.parrainage_valide = True
    db.flush()

    nb_valides = db.query(models.Utilisateur).filter(
        models.Utilisateur.parrain_id == parrain.id,
        models.Utilisateur.parrainage_valide == True,
        models.Utilisateur.est_invite == False,
        models.Utilisateur.en_quarantaine == False
    ).count()

    paliers_atteints = nb_valides // PALIER_AMIS_PARRAINAGE
    deja_recompenses = parrain.paliers_parrainage_recompenses or 0

    if paliers_atteints > deja_recompenses:
        nouveaux_paliers = paliers_atteints - deja_recompenses
        jours_gagnes = nouveaux_paliers * JOURS_OFFERTS_PAR_PALIER
        parrain.paliers_parrainage_recompenses = paliers_atteints

        maintenant = datetime.now(timezone.utc)
        exp_actuelle = normaliser_utc(parrain.premium_jusqu_au)
        point_depart = exp_actuelle if (exp_actuelle and exp_actuelle > maintenant) else maintenant
        parrain.premium_jusqu_au = point_depart + timedelta(days=jours_gagnes)
        parrain.est_premium = True

        creer_notification(
            db=db,
            utilisateur_id=parrain.id,
            titre=f"{jours_gagnes} jours de Premium offerts",
            message=(
                f"{utilisateur.pseudo} vient de terminer son premier échange ! "
                f"Vos {PALIER_AMIS_PARRAINAGE} amis invités sont validés : vous bénéficiez de {jours_gagnes} jours de TransferExclus Premium offerts."
            ),
            lien="/premium"
        )
    else:
        reste_palier = nb_valides % PALIER_AMIS_PARRAINAGE
        creer_notification(
            db=db,
            utilisateur_id=parrain.id,
            titre=f"Parrainage : {reste_palier}/{PALIER_AMIS_PARRAINAGE} ami validé",
            message=(
                f"{utilisateur.pseudo} a réussi son premier échange ! "
                f"Encore {PALIER_AMIS_PARRAINAGE - reste_palier} ami(s) actif(s) pour débloquer {JOURS_OFFERTS_PAR_PALIER} jours de Premium offerts."
            ),
            lien="/premium"
        )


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

    synchroniser_statut_premium(db, user, commit=True)
    return user


def get_premium_actuel(utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    est_prem = synchroniser_statut_premium(db, utilisateur_actuel, commit=True)
    if utilisateur_actuel.est_invite or not est_prem:
        raise HTTPException(
            status_code=403,
            detail="Cette fonctionnalité fait partie des avantages TransferExclus Premium."
        )
    return utilisateur_actuel


def get_artiste_actuel(utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel)):
    if utilisateur_actuel.est_invite or not utilisateur_actuel.est_artiste:
        raise HTTPException(
            status_code=403,
            detail="Cet espace est réservé aux comptes Artistes Vérifiés."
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
    if not user.accepte_cgu:
        raise HTTPException(
            status_code=400,
            detail="Vous devez accepter les Conditions Générales d'Utilisation et la Politique de confidentialité."
        )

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
    demande_art = bool(user.demande_artiste)
    lien_reseau_propre = (
        user.lien_reseau_artiste.strip()[:300]
        if (user.lien_reseau_artiste and user.lien_reseau_artiste.strip())
        else None
    )
    parrain = None
    if user.code_parrainage and user.code_parrainage.strip():
        code_ref = user.code_parrainage.strip().upper()
        candidat_parrain = db.query(models.Utilisateur).filter(
            models.Utilisateur.code_parrainage == code_ref,
            models.Utilisateur.est_invite == False,
            models.Utilisateur.en_quarantaine == False
        ).first()
        if candidat_parrain and candidat_parrain.email.lower() != email_propre:
            parrain = candidat_parrain

    mon_code_parrainage = generer_code_parrainage_unique(db, pseudo_propre)

    nouvel_utilisateur = models.Utilisateur(
        pseudo=pseudo_propre,
        email=email_propre,
        mot_de_passe=mot_de_passe_crypte,
        est_admin=est_admin_initial,
        est_invite=False,
        est_premium=est_admin_initial,
        premium_permanent=est_admin_initial,
        premium_jusqu_au=None,
        bibliotheque_publique=True,
        code_parrainage=mon_code_parrainage,
        parrain_id=parrain.id if parrain else None,
        parrainage_valide=False,
        paliers_parrainage_recompenses=0,
        est_artiste=False,
        statut_demande_artiste="en_attente" if demande_art else "aucune",
        lien_reseau_artiste=lien_reseau_propre,
        dedicaces_ouvertes=False,
        date_acceptation_cgu=datetime.now(timezone.utc)
    )
    db.add(nouvel_utilisateur)
    db.flush()

    if parrain:
        creer_notification(
            db,
            parrain.id,
            "Nouvel ami inscrit via votre lien",
            f"{pseudo_propre} a rejoint TransferExclus grâce à votre invitation ! Dès qu'il aura terminé son premier échange, il comptera pour vos 7 jours de Premium offerts.",
            "/premium"
        )

    if demande_art:
        admins = db.query(models.Utilisateur).filter(models.Utilisateur.est_admin == True).all()
        for adm in admins:
            if adm.id != nouvel_utilisateur.id:
                creer_notification(
                    db,
                    adm.id,
                    "Nouvelle demande Artiste Vérifié",
                    f"{pseudo_propre} a coché « Je suis artiste » à l'inscription et attend votre validation.",
                    "/admin"
                )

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

    synchroniser_statut_premium(db, db_user, commit=True)

    expiration = datetime.now(timezone.utc) + timedelta(minutes=1440)
    donnees_token = {
        "sub": str(db_user.id),
        "pseudo": db_user.pseudo,
        "est_admin": bool(db_user.est_admin),
        "est_premium": bool(db_user.est_premium),
        "est_artiste": bool(db_user.est_artiste),
        "exp": expiration
    }
    token = jwt.encode(donnees_token, SECRET_KEY, algorithm=ALGORITHM)
    return {
        "access_token": token,
        "token_type": "bearer",
        "pseudo": db_user.pseudo,
        "est_admin": bool(db_user.est_admin),
        "est_premium": bool(db_user.est_premium),
        "est_artiste": bool(db_user.est_artiste),
        "code_parrainage": db_user.code_parrainage or "",
        "statut_demande_artiste": db_user.statut_demande_artiste or "aucune"
    }


@app.get("/api/utilisateurs/moi")
def obtenir_profil(utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    est_prem = synchroniser_statut_premium(db, utilisateur_actuel, commit=True)
    return {
        "id": utilisateur_actuel.id,
        "pseudo": utilisateur_actuel.pseudo,
        "email": utilisateur_actuel.email,
        "est_admin": bool(utilisateur_actuel.est_admin),
        "est_invite": bool(utilisateur_actuel.est_invite),
        "est_premium": bool(est_prem),
        "premium_permanent": bool(utilisateur_actuel.premium_permanent or utilisateur_actuel.est_admin or utilisateur_actuel.est_artiste),
        "jours_premium_restants": calculer_jours_premium_restants(utilisateur_actuel),
        "premium_jusqu_au": formater_date_expiration(utilisateur_actuel.premium_jusqu_au),
        "code_parrainage": utilisateur_actuel.code_parrainage or "",
        "nb_echanges_reussis": compter_echanges_reussis_utilisateur(db, utilisateur_actuel.id),
        "est_artiste": bool(utilisateur_actuel.est_artiste),
        "statut_demande_artiste": utilisateur_actuel.statut_demande_artiste or "aucune",
        "lien_reseau_artiste": utilisateur_actuel.lien_reseau_artiste or "",
        "dedicaces_ouvertes": bool(utilisateur_actuel.dedicaces_ouvertes),
        "message_dedicaces": utilisateur_actuel.message_dedicaces or "",
        "bibliotheque_publique": bool(utilisateur_actuel.bibliotheque_publique),
        "a_cle_secours": bool(utilisateur_actuel.cle_secours_hash),
        "date_creation": str(utilisateur_actuel.date_creation).split()[0] if utilisateur_actuel.date_creation else ""
    }


@app.get("/api/parrainage/verifier/{code}")
def verifier_code_parrainage_public(code: str, db: Session = Depends(get_db)):
    code_propre = (code or "").strip().upper()
    if not code_propre:
        raise HTTPException(status_code=404, detail="Code de parrainage invalide.")
    parrain = db.query(models.Utilisateur).filter(
        models.Utilisateur.code_parrainage == code_propre,
        models.Utilisateur.est_invite == False,
        models.Utilisateur.en_quarantaine == False
    ).first()
    if not parrain:
        raise HTTPException(status_code=404, detail="Code de parrainage introuvable.")
    return {
        "valide": True,
        "code": parrain.code_parrainage,
        "parrain_pseudo": parrain.pseudo,
        "parrain_est_artiste": bool(parrain.est_artiste)
    }


@app.get("/api/parrainage/mon-espace")
def obtenir_mon_espace_parrainage(
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    if utilisateur_actuel.est_invite:
        raise HTTPException(status_code=403, detail="Créez un compte gratuit pour obtenir votre lien de parrainage personnel.")

    est_prem = synchroniser_statut_premium(db, utilisateur_actuel, commit=True)
    filleuls = db.query(models.Utilisateur).filter(
        models.Utilisateur.parrain_id == utilisateur_actuel.id,
        models.Utilisateur.est_invite == False
    ).order_by(models.Utilisateur.date_creation.desc()).all()

    nb_valides = sum(1 for f in filleuls if f.parrainage_valide and not f.en_quarantaine)
    progression = nb_valides % PALIER_AMIS_PARRAINAGE
    paliers_gagnes = utilisateur_actuel.paliers_parrainage_recompenses or 0

    return {
        "code_parrainage": utilisateur_actuel.code_parrainage,
        "est_premium": bool(est_prem),
        "premium_permanent": bool(utilisateur_actuel.premium_permanent or utilisateur_actuel.est_admin or utilisateur_actuel.est_artiste),
        "est_artiste": bool(utilisateur_actuel.est_artiste),
        "est_admin": bool(utilisateur_actuel.est_admin),
        "jours_premium_restants": calculer_jours_premium_restants(utilisateur_actuel),
        "premium_jusqu_au": formater_date_expiration(utilisateur_actuel.premium_jusqu_au),
        "nb_invites_total": len(filleuls),
        "nb_invites_valides": nb_valides,
        "progression_palier": progression,
        "restant_pour_prochain_palier": PALIER_AMIS_PARRAINAGE - progression,
        "objectif_palier": PALIER_AMIS_PARRAINAGE,
        "jours_par_palier": JOURS_OFFERTS_PAR_PALIER,
        "jours_totaux_gagnes": paliers_gagnes * JOURS_OFFERTS_PAR_PALIER,
        "filleuls": [
            {
                "id": f.id,
                "pseudo": f.pseudo,
                "date": str(f.date_creation).split()[0] if f.date_creation else "Récente",
                "valide": bool(f.parrainage_valide and not f.en_quarantaine)
            }
            for f in filleuls
        ]
    }


@app.post("/api/utilisateurs/demander-statut-artiste")
def demander_statut_artiste(
    donnees: schemas.DemandeStatutArtisteRequest,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    if utilisateur_actuel.est_invite:
        raise HTTPException(status_code=403, detail="Action indisponible en mode invité.")
    if utilisateur_actuel.est_artiste:
        return {
            "statut": "succès",
            "statut_demande_artiste": "verifie",
            "message": "Votre compte possède déjà le statut Artiste Vérifié."
        }

    lien_propre = (
        donnees.lien_reseau_artiste.strip()[:300]
        if (donnees.lien_reseau_artiste and donnees.lien_reseau_artiste.strip())
        else None
    )
    utilisateur_actuel.statut_demande_artiste = "en_attente"
    if lien_propre is not None:
        utilisateur_actuel.lien_reseau_artiste = lien_propre

    admins = db.query(models.Utilisateur).filter(models.Utilisateur.est_admin == True).all()
    for adm in admins:
        if adm.id != utilisateur_actuel.id:
            creer_notification(
                db,
                adm.id,
                "Demande Artiste Vérifié",
                f"{utilisateur_actuel.pseudo} a soumis une demande de statut Artiste Vérifié.",
                "/admin"
            )

    db.commit()
    return {
        "statut": "succès",
        "statut_demande_artiste": "en_attente",
        "lien_reseau_artiste": utilisateur_actuel.lien_reseau_artiste or "",
        "message": "Votre demande de certification Artiste a été transmise à l'administration."
    }


@app.post("/api/utilisateurs/supprimer-compte")
def supprimer_mon_compte(
    donnees: schemas.SuppressionCompteRequest,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    """
    Suppression RGPD libre du compte et des pistes personnelles depuis `/parametres` :
    - Refusée si un dossier de signalement est ouvert contre l'utilisateur (préservation de preuve).
    - Supprime la bibliothèque, les liens, les recherches actives et nettoie les fichiers physiques orphelins.
    """
    if utilisateur_actuel.est_invite:
        raise HTTPException(status_code=403, detail="Action indisponible en mode invité.")
    if utilisateur_actuel.est_admin:
        raise HTTPException(status_code=400, detail="Un compte administrateur ne peut pas être supprimé ici.")
    if not pwd_context.verify(donnees.mot_de_passe, utilisateur_actuel.mot_de_passe):
        raise HTTPException(status_code=401, detail="Mot de passe incorrect.")

    signalement_en_cours = db.query(models.Signalement).filter(
        models.Signalement.accuse_id == utilisateur_actuel.id,
        models.Signalement.statut == "ouvert"
    ).first()
    if signalement_en_cours:
        raise HTTPException(
            status_code=403,
            detail="Un signalement concernant un échange récent est en cours d'examen. La suppression est suspendue jusqu'à sa clôture."
        )

    uid = utilisateur_actuel.id
    fichiers_lies = set()

    for ent in db.query(models.EntreeBibliotheque).filter(models.EntreeBibliotheque.utilisateur_id == uid).all():
        fichiers_lies.add(ent.fichier_id)
        db.delete(ent)

    for tr in db.query(models.Transfert).filter(models.Transfert.createur_id == uid).all():
        fichiers_lies.add(tr.piste_id)
        db.delete(tr)

    for liv in db.query(models.LivraisonArtisteLien).filter(models.LivraisonArtisteLien.artiste_id == uid).all():
        fichiers_lies.add(liv.fichier_id)
        db.delete(liv)

    db.query(models.LivraisonArtisteLien).filter(
        models.LivraisonArtisteLien.reclame_par_utilisateur_id == uid
    ).update({"reclame_par_utilisateur_id": None})

    db.query(models.MembreCercleProche).filter(
        (models.MembreCercleProche.artiste_id == uid) | (models.MembreCercleProche.membre_id == uid)
    ).delete()
    db.query(models.Notification).filter(models.Notification.utilisateur_id == uid).delete()

    for q in db.query(models.Quete).filter(models.Quete.createur_id == uid, models.Quete.statut == "active").all():
        q.statut = "annulee"
        if q.chemin_signature and os.path.exists(q.chemin_signature):
            try:
                os.remove(q.chemin_signature)
            except Exception:
                pass

    for ech in db.query(models.Echange).filter(
        models.Echange.statut == "en_attente",
        (models.Echange.createur_id == uid) | (models.Echange.invite_id == uid)
    ).all():
        ech.statut = "annule"

    db.query(models.FichierAudio).filter(models.FichierAudio.premier_uploadeur_id == uid).update({"premier_uploadeur_id": None})
    db.query(models.FichierAudio).filter(models.FichierAudio.artiste_certifie_id == uid).update({"artiste_certifie_id": None})
    db.query(models.Utilisateur).filter(models.Utilisateur.parrain_id == uid).update({"parrain_id": None})
    db.query(models.PisteEchange).filter(models.PisteEchange.utilisateur_id == uid).delete()
    db.flush()

    for fid in fichiers_lies:
        compter_references_et_purger_si_orphelin(db, fid)

    # Anonymisation irréversible s'il existe un historique d'échanges ou de signalements, sinon suppression directe
    a_historique = (
        db.query(models.Echange).filter((models.Echange.createur_id == uid) | (models.Echange.invite_id == uid)).count() > 0
        or db.query(models.PropositionQuete).filter(models.PropositionQuete.repondant_id == uid).count() > 0
        or db.query(models.Quete).filter(models.Quete.createur_id == uid).count() > 0
        or db.query(models.Signalement).filter((models.Signalement.plaignant_id == uid) | (models.Signalement.accuse_id == uid)).count() > 0
    )

    if a_historique:
        jeton_anonyme = uuid.uuid4().hex[:8]
        utilisateur_actuel.pseudo = f"CompteSupprimé_{uid}"
        utilisateur_actuel.email = f"deleted_{uid}_{jeton_anonyme}@deleted.local"
        utilisateur_actuel.mot_de_passe = pwd_context.hash(uuid.uuid4().hex)
        utilisateur_actuel.est_invite = True
        utilisateur_actuel.est_premium = False
        utilisateur_actuel.est_artiste = False
        utilisateur_actuel.statut_demande_artiste = "aucune"
        utilisateur_actuel.lien_reseau_artiste = None
        utilisateur_actuel.dedicaces_ouvertes = False
        utilisateur_actuel.message_dedicaces = None
        utilisateur_actuel.bibliotheque_publique = False
        utilisateur_actuel.en_quarantaine = True
    else:
        db.query(models.MessageEchange).filter(models.MessageEchange.auteur_id == uid).update({"auteur_id": None})
        db.delete(utilisateur_actuel)

    db.commit()
    return {"statut": "succès", "message": "Votre compte et vos données personnelles ont été supprimés."}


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
    mode_lot: bool = Form(False),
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
    if deja_possede and not autoriser_reutilisation and not mode_lot:
        db.commit()
        raise HTTPException(
            status_code=409,
            detail=f"Vous possédez déjà cette musique dans votre bibliothèque (« {fichier_audio.nom_original} »)."
        )

    db.commit()
    db.refresh(entree_biblio)
    pseudo_certif = obtenir_pseudo_artiste_certifie(db, fichier_audio)

    return {
        "statut": "doublon" if (deja_possede and mode_lot) else "succès",
        "message": (
            f"Déjà présente dans votre bibliothèque (« {fichier_audio.nom_original} »)."
            if (deja_possede and mode_lot)
            else (
                f"Musique reconnue par empreinte SHA-256 et liée instantanément (« {fichier_audio.nom_original} »)."
                if deja_sur_serveur
                else "Piste sauvegardée dans le coffre-fort !"
            )
        ),
        "id_piste": entree_biblio.id,
        "fichier_id": fichier_audio.id,
        "nom_fichier": fichier_audio.nom_original,
        "artiste_certifie_pseudo": pseudo_certif,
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

    cache_artistes = {}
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
            "artiste_certifie_pseudo": obtenir_pseudo_artiste_certifie(db, fich, cache_artistes),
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

    # Supprime uniquement les transferts directs et liens de livraison créés par CE DJ pour ce fichier
    db.query(models.Transfert).filter(
        models.Transfert.createur_id == utilisateur_actuel.id,
        models.Transfert.piste_id == fichier_id
    ).delete()
    db.query(models.LivraisonArtisteLien).filter(
        models.LivraisonArtisteLien.artiste_id == utilisateur_actuel.id,
        models.LivraisonArtisteLien.fichier_id == fichier_id
    ).delete()

    # Retire ce fichier des éventuelles salles NON terminées où CE DJ l'avait déposé
    salles_touchees_ids = {
        r.echange_id for r in db.query(models.PisteEchange).join(
            models.Echange, models.Echange.id == models.PisteEchange.echange_id
        ).filter(
            models.Echange.statut != "termine",
            models.PisteEchange.utilisateur_id == utilisateur_actuel.id,
            models.PisteEchange.fichier_id == fichier_id
        ).all()
    }
    if salles_touchees_ids:
        db.query(models.PisteEchange).filter(
            models.PisteEchange.echange_id.in_(salles_touchees_ids),
            models.PisteEchange.utilisateur_id == utilisateur_actuel.id,
            models.PisteEchange.fichier_id == fichier_id
        ).delete(synchronize_session=False)
        db.query(models.Echange).filter(
            models.Echange.id.in_(salles_touchees_ids)
        ).update({"validation_createur": False, "validation_invite": False}, synchronize_session=False)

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
        (models.Utilisateur.bibliotheque_publique == True) | (models.Utilisateur.est_artiste == True)
    ).order_by(models.Utilisateur.est_artiste.desc(), models.Utilisateur.pseudo.asc()).all()

    mes_fichiers_ids = {
        r.fichier_id for r in db.query(models.EntreeBibliotheque).filter(
            models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id
        ).all()
    }

    cache_artistes = {}
    terme = q.strip().lower() if (q and q.strip()) else ""
    catalogue = []

    for dj in djs_publics:
        entrees_visibles = []
        if dj.bibliotheque_publique:
            entrees_visibles = db.query(models.EntreeBibliotheque).filter(
                models.EntreeBibliotheque.utilisateur_id == dj.id,
                models.EntreeBibliotheque.est_public == True
            ).order_by(models.EntreeBibliotheque.date_ajout.desc()).all()

        if not entrees_visibles and not dj.est_artiste and not terme:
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
                "artiste_certifie_pseudo": obtenir_pseudo_artiste_certifie(db, fich, cache_artistes),
                "echangeable": bool(ent.echange_autorise),
                "deja_possede": (fich.id in mes_fichiers_ids) and (dj.id != utilisateur_actuel.id)
            })

        if not titres_formates and not dj.est_artiste and not terme:
            continue

        if terme:
            match_pseudo = terme in dj.pseudo.lower() or (
                dj.est_artiste and terme in (dj.message_dedicaces or "").lower()
            )
            titres_filtres = [
                t for t in titres_formates
                if terme in t["nom_fichier"].lower() or (
                    t["artiste_certifie_pseudo"] and terme in t["artiste_certifie_pseudo"].lower()
                )
            ]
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
            "est_artiste": bool(dj.est_artiste),
            "dedicaces_ouvertes": bool(dj.dedicaces_ouvertes),
            "message_dedicaces": dj.message_dedicaces or "",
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

    cache_artistes = {}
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
            "artiste_certifie_pseudo": obtenir_pseudo_artiste_certifie(db, fich_propose, cache_artistes),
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

    cache_artistes = {}
    recompenses = []
    for ent in entrees:
        fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == ent.fichier_id).first()
        if not fich:
            continue
        recompenses.append({
            "id": fich.id,  # fichier_id unique dans le coffre-fort
            "fichier_id": fich.id,
            "nom_fichier": fich.nom_original,
            "artiste_certifie_pseudo": obtenir_pseudo_artiste_certifie(db, fich, cache_artistes),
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

    # Compteur de propagation Artiste + Validation de Parrainage (invisibles si un Admin participe à l'échange)
    if not demandeur.est_admin and not repondant.est_admin:
        fichier_propose.nb_echanges_generes = (fichier_propose.nb_echanges_generes or 0) + 1
        if fichier_recompense.id != fichier_propose.id:
            fichier_recompense.nb_echanges_generes = (fichier_recompense.nb_echanges_generes or 0) + 1
        verifier_et_recompenser_parrainage_utilisateur(db, demandeur)
        verifier_et_recompenser_parrainage_utilisateur(db, repondant)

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


@app.get("/api/quetes/historique/mes-echanges-auto")
def recuperer_historique_echanges_recherches(
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    """
    Liste les échanges terminés issus des Recherches musicales (automatiques ou validées par 20s)
    auxquels l'utilisateur a participé, afin de les afficher dans `/mes-echanges` et de permettre
    d'ouvrir un signalement en cas de fichier piégé / mauvais morceau.
    """
    if utilisateur_actuel.est_invite:
        return []

    props_acceptees = db.query(models.PropositionQuete).join(
        models.Quete,
        models.Quete.id == models.PropositionQuete.quete_id
    ).filter(
        models.PropositionQuete.statut == "acceptee",
        (models.Quete.createur_id == utilisateur_actuel.id) |
        (models.PropositionQuete.repondant_id == utilisateur_actuel.id)
    ).order_by(models.PropositionQuete.date_creation.desc()).all()

    mes_signalements = {
        s.proposition_quete_id: s.statut
        for s in db.query(models.Signalement).filter(
            models.Signalement.plaignant_id == utilisateur_actuel.id,
            models.Signalement.proposition_quete_id.isnot(None)
        ).all()
    }

    cache_artistes = {}
    sortie = []
    for prop in props_acceptees:
        annonce = db.query(models.Quete).filter(models.Quete.id == prop.quete_id).first()
        if not annonce:
            continue
        est_demandeur = (annonce.createur_id == utilisateur_actuel.id)
        autre_id = prop.repondant_id if est_demandeur else annonce.createur_id
        autre_user = db.query(models.Utilisateur).filter(models.Utilisateur.id == autre_id).first()

        fich_propose = db.query(models.FichierAudio).filter(models.FichierAudio.id == prop.fichier_propose_id).first() if prop.fichier_propose_id else None
        fich_recompense = db.query(models.FichierAudio).filter(models.FichierAudio.id == prop.piste_recompense_id).first() if prop.piste_recompense_id else None

        fich_recu = fich_propose if est_demandeur else fich_recompense
        fich_envoye = fich_recompense if est_demandeur else fich_propose

        sortie.append({
            "proposition_id": prop.id,
            "quete_id": annonce.id,
            "quete_titre": annonce.titre_recherche,
            "verification_auto": bool(annonce.verification_auto),
            "mon_role": "Demandeur" if est_demandeur else "Répondant",
            "autre_dj": autre_user.pseudo if autre_user else "DJ",
            "piste_recue_nom": fich_recu.nom_original if fich_recu else prop.nom_fichier_propose,
            "piste_recue_artiste_certifie": obtenir_pseudo_artiste_certifie(db, fich_recu, cache_artistes),
            "piste_envoyee_nom": fich_envoye.nom_original if fich_envoye else "Piste échangée",
            "date": str(prop.date_creation).split()[0] if prop.date_creation else "Récente",
            "peut_signaler": True,
            "deja_signale": prop.id in mes_signalements,
            "statut_signalement": mes_signalements.get(prop.id)
        })

    return sortie


# ==========================================
# SALLE D'ÉCHANGE EN DIRECT + TCHAT ÉPHÉMÈRE ANTI-LIENS
# ==========================================

REGEX_LIENS_INTERDITS = re.compile(
    r"(?:"
    r"https?://|ftp://|www\."
    r"|[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}"
    r"|\b(?:t\.me|wa\.me|discord\.gg|discord\.com|bit\.ly|tinyurl\.com|wetransfer\.com|mega\.nz|dropbox\.com|drive\.google\.com|instagram\.com|snapchat\.com|tiktok\.com|paypal\.me)\b"
    r"|\b[a-z0-9\-]{2,}\.(?:com|fr|net|org|io|gg|me|tv|co|be|ch|ly|xyz|app|link|to|ru|uk|de|es|it)(?:/|\b)"
    r")",
    re.IGNORECASE
)


def contient_lien_ou_contact_externe(texte: str) -> bool:
    return bool(REGEX_LIENS_INTERDITS.search(texte or ""))


def ajouter_message_systeme_echange(db: Session, echange_id: int, contenu: str):
    db.add(models.MessageEchange(
        echange_id=echange_id,
        auteur_id=None,
        auteur_pseudo="Suivi Salle",
        type_message="systeme",
        contenu=contenu[:600]
    ))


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
    db.flush()
    ajouter_message_systeme_echange(
        db,
        nouvel_echange.id,
        f"Salle ouverte par {utilisateur_actuel.pseudo}. Le tchat disparaîtra automatiquement dès la fin de l'échange."
    )
    db.commit()
    db.refresh(nouvel_echange)
    return nouvel_echange


MAX_PISTES_SALLE_PREMIUM = 5


def assurer_pistes_echange_synchronisees(db: Session, echange: models.Echange) -> Tuple[List[models.PisteEchange], List[models.PisteEchange]]:
    """
    Garantit la rétrocompatibilité entre les colonnes historiques (`piste_createur_id` / `piste_invite_id`)
    et la table multi-pistes `echanges_pistes` (jusqu'à 5 morceaux par côté).
    """
    items = db.query(models.PisteEchange).filter(
        models.PisteEchange.echange_id == echange.id
    ).order_by(models.PisteEchange.ordre.asc(), models.PisteEchange.id.asc()).all()

    pistes_c = [it for it in items if it.role == "createur"]
    pistes_i = [it for it in items if it.role == "invite"]
    modifie = False

    if not pistes_c and echange.piste_createur_id:
        it_c = models.PisteEchange(
            echange_id=echange.id,
            role="createur",
            utilisateur_id=echange.createur_id,
            fichier_id=echange.piste_createur_id,
            ordre=1
        )
        db.add(it_c)
        db.flush()
        pistes_c = [it_c]
        modifie = True

    if not pistes_i and echange.piste_invite_id and echange.invite_id:
        it_i = models.PisteEchange(
            echange_id=echange.id,
            role="invite",
            utilisateur_id=echange.invite_id,
            fichier_id=echange.piste_invite_id,
            ordre=1
        )
        db.add(it_i)
        db.flush()
        pistes_i = [it_i]
        modifie = True

    premier_c = pistes_c[0].fichier_id if pistes_c else None
    premier_i = pistes_i[0].fichier_id if pistes_i else None
    if echange.piste_createur_id != premier_c:
        echange.piste_createur_id = premier_c
        modifie = True
    if echange.piste_invite_id != premier_i:
        echange.piste_invite_id = premier_i
        modifie = True

    if modifie:
        db.flush()

    return pistes_c, pistes_i


def salle_autorise_multi_pistes(db: Session, createur: Optional[models.Utilisateur], invite: Optional[models.Utilisateur]) -> bool:
    """
    Règle produit : si au moins l'un des deux participants présents dans la salle est Premium,
    le mode multi-pistes (jusqu'à 5 sons de chaque côté) est débloqué pour toute la salle.
    """
    prem_c = synchroniser_statut_premium(db, createur, commit=False) if createur else False
    prem_i = synchroniser_statut_premium(db, invite, commit=False) if invite else False
    return bool(prem_c or prem_i)


@app.get("/api/echanges/historique/mes-salles")
def recuperer_historique(utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    echanges = db.query(models.Echange).filter(
        (models.Echange.createur_id == utilisateur_actuel.id) |
        (models.Echange.invite_id == utilisateur_actuel.id)
    ).order_by(models.Echange.date_creation.desc()).all()

    mes_signalements = {
        s.echange_id: s.statut
        for s in db.query(models.Signalement).filter(
            models.Signalement.plaignant_id == utilisateur_actuel.id,
            models.Signalement.echange_id.isnot(None)
        ).all()
    }

    cache_artistes = {}
    resultat = []
    for e in echanges:
        mon_role = "Créateur" if e.createur_id == utilisateur_actuel.id else "Invité"
        autre_id = e.invite_id if mon_role == "Créateur" else e.createur_id
        autre_dj = "En attente..."
        if autre_id:
            autre_user = db.query(models.Utilisateur).filter(models.Utilisateur.id == autre_id).first()
            if autre_user:
                autre_dj = autre_user.pseudo

        pistes_c, pistes_i = assurer_pistes_echange_synchronisees(db, e)
        items_recus = pistes_i if mon_role == "Créateur" else pistes_c
        items_envoyes = pistes_c if mon_role == "Créateur" else pistes_i

        noms_recus = []
        premier_fich_recu = None
        if e.statut == "termine":
            for it in items_recus:
                f = db.query(models.FichierAudio).filter(models.FichierAudio.id == it.fichier_id).first()
                if f:
                    if premier_fich_recu is None:
                        premier_fich_recu = f
                    noms_recus.append(f.nom_original)

        peut_signaler = (
            not utilisateur_actuel.est_invite
            and autre_id is not None
            and e.statut in ("termine", "annule")
        )

        resume_recu = None
        if noms_recus:
            resume_recu = noms_recus[0] if len(noms_recus) == 1 else f"{noms_recus[0]} (+{len(noms_recus) - 1} autre(s))"

        resultat.append({
            "id": e.id,
            "code": e.code,
            "nom": e.nom,
            "statut": e.statut,
            "date": str(e.date_creation).split()[0] if e.date_creation else "Récente",
            "mon_role": mon_role,
            "autre_dj": autre_dj,
            "nb_pistes_envoyees": len(items_envoyes),
            "nb_pistes_recues": len(items_recus),
            "pistes_recues_noms": noms_recus,
            "piste_recue_nom": resume_recu,
            "piste_recue_artiste_certifie": obtenir_pseudo_artiste_certifie(db, premier_fich_recu, cache_artistes) if premier_fich_recu else None,
            "peut_signaler": peut_signaler,
            "deja_signale": e.id in mes_signalements,
            "statut_signalement": mes_signalements.get(e.id)
        })
    db.commit()
    return resultat


@app.get("/api/echanges/{code}")
def obtenir_echange(code: str, utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Cette salle n'existe pas.")

    if echange.createur_id != utilisateur_actuel.id:
        if echange.invite_id is None:
            if echange.statut != "en_attente":
                raise HTTPException(status_code=403, detail="Cette salle d'échange est fermée.")
            echange.invite_id = utilisateur_actuel.id
            ajouter_message_systeme_echange(db, echange.id, f"{utilisateur_actuel.pseudo} a rejoint la salle.")
            db.commit()
        elif echange.invite_id != utilisateur_actuel.id:
            raise HTTPException(status_code=403, detail="Cette salle est déjà pleine.")

    createur = db.query(models.Utilisateur).filter(models.Utilisateur.id == echange.createur_id).first()
    invite = db.query(models.Utilisateur).filter(models.Utilisateur.id == echange.invite_id).first() if echange.invite_id else None

    pistes_c_rows, pistes_i_rows = assurer_pistes_echange_synchronisees(db, echange)
    db.commit()

    mon_role = "createur" if echange.createur_id == utilisateur_actuel.id else "invite"
    multi_debloque = salle_autorise_multi_pistes(db, createur, invite)

    mes_possessions_ids = set()
    if echange.statut != "termine":
        mes_possessions_ids = {
            r.fichier_id for r in db.query(models.EntreeBibliotheque).filter(
                models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id
            ).all()
        }

    cache_artistes = {}

    def formater_liste_pistes(rows: List[models.PisteEchange], est_cote_adverse: bool):
        sortie = []
        for idx, it in enumerate(rows, start=1):
            f = db.query(models.FichierAudio).filter(models.FichierAudio.id == it.fichier_id).first()
            if not f:
                continue
            sortie.append({
                "item_id": it.id,
                "ordre": idx,
                "fichier_id": f.id,
                "nom_fichier": f.nom_original,
                "taille_mo": round((f.taille_octets or 0) / (1024 * 1024), 2),
                "artiste_certifie_pseudo": obtenir_pseudo_artiste_certifie(db, f, cache_artistes),
                "deja_possedee": bool(est_cote_adverse and echange.statut != "termine" and (f.id in mes_possessions_ids))
            })
        return sortie

    liste_createur = formater_liste_pistes(pistes_c_rows, mon_role == "invite")
    liste_invite = formater_liste_pistes(pistes_i_rows, mon_role == "createur")
    liste_adverse = liste_invite if mon_role == "createur" else liste_createur
    nb_doublons_adverses = sum(1 for p in liste_adverse if p["deja_possedee"])

    fich_c = db.query(models.FichierAudio).filter(models.FichierAudio.id == echange.piste_createur_id).first() if echange.piste_createur_id else None
    fich_i = db.query(models.FichierAudio).filter(models.FichierAudio.id == echange.piste_invite_id).first() if echange.piste_invite_id else None

    return {
        "id": echange.id,
        "code": echange.code,
        "nom": echange.nom,
        "statut": echange.statut,
        "createur_pseudo": createur.pseudo if createur else "Inconnu",
        "createur_est_artiste": bool(createur and createur.est_artiste),
        "createur_est_premium": bool(createur and createur.est_premium),
        "createur_est_invite_ephemere": bool(createur and createur.est_invite),
        "createur_echanges_reussis": compter_echanges_reussis_utilisateur(db, createur.id) if createur else 0,
        "invite_pseudo": invite.pseudo if invite else None,
        "invite_est_artiste": bool(invite and invite.est_artiste),
        "invite_est_premium": bool(invite and invite.est_premium),
        "invite_est_invite_ephemere": bool(invite and invite.est_invite) if invite else False,
        "invite_echanges_reussis": compter_echanges_reussis_utilisateur(db, invite.id) if invite else 0,
        "mon_role": mon_role,
        "multi_pistes_debloque": multi_debloque,
        "max_pistes_par_cote": MAX_PISTES_SALLE_PREMIUM if multi_debloque else 1,
        "pistes_createur": liste_createur,
        "pistes_invite": liste_invite,
        "nb_doublons_adverses": nb_doublons_adverses,
        "piste_createur_id": echange.piste_createur_id,
        "piste_invite_id": echange.piste_invite_id,
        "piste_createur_nom": fich_c.nom_original if fich_c else None,
        "piste_invite_nom": fich_i.nom_original if fich_i else None,
        "piste_createur_artiste_certifie": obtenir_pseudo_artiste_certifie(db, fich_c, cache_artistes),
        "piste_invite_artiste_certifie": obtenir_pseudo_artiste_certifie(db, fich_i, cache_artistes),
        "piste_adverse_deja_possedee": nb_doublons_adverses > 0,
        "validation_createur": echange.validation_createur,
        "validation_invite": echange.validation_invite
    }


@app.post("/api/echanges/{code}/pistes")
def ajouter_piste_echange(
    code: str,
    choix: schemas.ChoixPiste,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    """
    Ajoute un morceau au lot du participant (jusqu'à 5 par côté si au moins 1 DJ de la salle est Premium,
    sinon limité au 1 contre 1 gratuit). Toute modification réinitialise immédiatement les deux validations.
    """
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")
    if echange.statut != "en_attente":
        raise HTTPException(status_code=400, detail="Cet échange n'est plus actif.")

    if echange.createur_id == utilisateur_actuel.id:
        mon_role = "createur"
    elif echange.invite_id == utilisateur_actuel.id:
        mon_role = "invite"
    else:
        raise HTTPException(status_code=403, detail="Vous n'êtes pas participant de cette salle.")

    resolu = resoudre_possession_dj(db, utilisateur_actuel.id, choix.piste_id)
    if not resolu:
        raise HTTPException(status_code=404, detail="Piste introuvable dans votre bibliothèque.")
    _, fichier_audio = resolu

    createur = db.query(models.Utilisateur).filter(models.Utilisateur.id == echange.createur_id).first()
    invite = db.query(models.Utilisateur).filter(models.Utilisateur.id == echange.invite_id).first() if echange.invite_id else None
    multi_debloque = salle_autorise_multi_pistes(db, createur, invite)

    pistes_c, pistes_i = assurer_pistes_echange_synchronisees(db, echange)
    mes_items = pistes_c if mon_role == "createur" else pistes_i

    if any(it.fichier_id == fichier_audio.id for it in mes_items):
        raise HTTPException(status_code=400, detail="Ce morceau est déjà déposé de votre côté.")

    if len(mes_items) >= MAX_PISTES_SALLE_PREMIUM:
        raise HTTPException(
            status_code=400,
            detail=f"Vous avez atteint la limite maximale de {MAX_PISTES_SALLE_PREMIUM} morceaux par côté."
        )

    if len(mes_items) >= 1 and not multi_debloque:
        raise HTTPException(
            status_code=403,
            detail="MULTI_PISTES_PREMIUM_REQUIS: Les échanges multi-pistes (jusqu'à 5 morceaux par côté) font partie des avantages TransferExclus Premium."
        )

    nouvel_ordre = (max((it.ordre for it in mes_items), default=0) + 1)
    nouvel_item = models.PisteEchange(
        echange_id=echange.id,
        role=mon_role,
        utilisateur_id=utilisateur_actuel.id,
        fichier_id=fichier_audio.id,
        ordre=nouvel_ordre
    )
    db.add(nouvel_item)
    db.flush()

    assurer_pistes_echange_synchronisees(db, echange)
    avait_validations = bool(echange.validation_createur or echange.validation_invite)
    echange.validation_createur = False
    echange.validation_invite = False

    nb_total_cote = len(mes_items) + 1
    suffixe_reset = " (validations réinitialisées)" if avait_validations else ""
    ajouter_message_systeme_echange(
        db,
        echange.id,
        f"{utilisateur_actuel.pseudo} a déposé « {fichier_audio.nom_original} » ({nb_total_cote} piste(s) de son côté){suffixe_reset}."
    )

    db.commit()
    return {
        "statut": "succès",
        "item_id": nouvel_item.id,
        "nb_pistes_cote": nb_total_cote,
        "validations_reinitialisees": avait_validations
    }


@app.delete("/api/echanges/{code}/pistes/{item_id}")
def retirer_piste_echange(
    code: str,
    item_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")
    if echange.statut != "en_attente":
        raise HTTPException(status_code=400, detail="Impossible de modifier un échange clôturé.")

    mon_role = "createur" if echange.createur_id == utilisateur_actuel.id else ("invite" if echange.invite_id == utilisateur_actuel.id else None)
    if not mon_role:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    assurer_pistes_echange_synchronisees(db, echange)
    item = db.query(models.PisteEchange).filter(
        models.PisteEchange.id == item_id,
        models.PisteEchange.echange_id == echange.id,
        models.PisteEchange.role == mon_role
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Piste introuvable dans votre sélection.")

    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == item.fichier_id).first()
    nom_retire = fich.nom_original if fich else "une piste"
    fid_retire = item.fichier_id

    db.delete(item)
    db.flush()

    restants = db.query(models.PisteEchange).filter(
        models.PisteEchange.echange_id == echange.id,
        models.PisteEchange.role == mon_role
    ).order_by(models.PisteEchange.ordre.asc(), models.PisteEchange.id.asc()).all()
    for idx, r in enumerate(restants, start=1):
        r.ordre = idx

    echange.piste_createur_id = restants[0].fichier_id if (mon_role == "createur" and restants) else (None if mon_role == "createur" else echange.piste_createur_id)
    echange.piste_invite_id = restants[0].fichier_id if (mon_role == "invite" and restants) else (None if mon_role == "invite" else echange.piste_invite_id)
    echange.validation_createur = False
    echange.validation_invite = False

    ajouter_message_systeme_echange(
        db,
        echange.id,
        f"{utilisateur_actuel.pseudo} a retiré « {nom_retire} » de la salle (validations réinitialisées)."
    )
    db.flush()
    compter_references_et_purger_si_orphelin(db, fid_retire)
    db.commit()
    return {"statut": "succès", "validations_reinitialisees": True}


@app.put("/api/echanges/{code}/choisir-piste")
def choisir_piste_echange(
    code: str,
    choix: schemas.ChoixPiste,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    """Route rétrocompatible de remplacement direct (1 contre 1) ou premier dépôt."""
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")

    if echange.statut != "en_attente":
        raise HTTPException(status_code=400, detail="Cet échange n'est plus actif.")

    resolu = resoudre_possession_dj(db, utilisateur_actuel.id, choix.piste_id)
    if not resolu:
        raise HTTPException(status_code=404, detail="Piste introuvable dans votre bibliothèque.")
    _, fichier_audio = resolu

    if echange.createur_id == utilisateur_actuel.id:
        mon_role = "createur"
    elif echange.invite_id == utilisateur_actuel.id:
        mon_role = "invite"
    else:
        raise HTTPException(status_code=403, detail="Vous n'êtes pas participant de cette salle.")

    pistes_c, pistes_i = assurer_pistes_echange_synchronisees(db, echange)
    mes_items = pistes_c if mon_role == "createur" else pistes_i
    etait_remplacement = len(mes_items) > 0

    anciens_fids = [it.fichier_id for it in mes_items]
    for it in mes_items:
        db.delete(it)
    db.flush()

    nouvel_item = models.PisteEchange(
        echange_id=echange.id,
        role=mon_role,
        utilisateur_id=utilisateur_actuel.id,
        fichier_id=fichier_audio.id,
        ordre=1
    )
    db.add(nouvel_item)
    if mon_role == "createur":
        echange.piste_createur_id = fichier_audio.id
    else:
        echange.piste_invite_id = fichier_audio.id

    echange.validation_createur = False
    echange.validation_invite = False
    db.flush()

    for afid in anciens_fids:
        if afid != fichier_audio.id:
            compter_references_et_purger_si_orphelin(db, afid)

    if etait_remplacement:
        ajouter_message_systeme_echange(
            db,
            echange.id,
            f"{utilisateur_actuel.pseudo} a remplacé sa piste par « {fichier_audio.nom_original} » (validations réinitialisées)."
        )
    else:
        ajouter_message_systeme_echange(
            db,
            echange.id,
            f"{utilisateur_actuel.pseudo} a déposé la piste « {fichier_audio.nom_original} »."
        )

    db.commit()
    return {"statut": "succès", "validations_reinitialisees": True}


@app.put("/api/echanges/{code}/valider")
def valider_echange(code: str, utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")

    if echange.statut == "termine":
        return {"statut": "succès"}
    if echange.statut == "annule":
        raise HTTPException(status_code=400, detail="Cet échange a été annulé.")

    pistes_c, pistes_i = assurer_pistes_echange_synchronisees(db, echange)
    if not pistes_c or not pistes_i:
        raise HTTPException(
            status_code=400,
            detail="Chaque participant doit déposer au moins une piste avant de pouvoir verrouiller l'échange."
        )

    deja_valide = False
    if echange.createur_id == utilisateur_actuel.id:
        deja_valide = bool(echange.validation_createur)
        echange.validation_createur = True
    elif echange.invite_id == utilisateur_actuel.id:
        deja_valide = bool(echange.validation_invite)
        echange.validation_invite = True
    else:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    if not deja_valide:
        ajouter_message_systeme_echange(db, echange.id, f"{utilisateur_actuel.pseudo} a verrouillé son accord.")

    if echange.validation_createur and echange.validation_invite and echange.statut != "termine":
        echange.statut = "termine"
        ajouter_message_systeme_echange(db, echange.id, "Double validation confirmée — l'ensemble des pistes est déverrouillé et le tchat est clôturé.")

        createur = db.query(models.Utilisateur).filter(models.Utilisateur.id == echange.createur_id).first()
        invite = db.query(models.Utilisateur).filter(models.Utilisateur.id == echange.invite_id).first()

        fichiers_c = [
            db.query(models.FichierAudio).filter(models.FichierAudio.id == it.fichier_id).first()
            for it in pistes_c
        ]
        fichiers_c = [f for f in fichiers_c if f is not None]

        fichiers_i = [
            db.query(models.FichierAudio).filter(models.FichierAudio.id == it.fichier_id).first()
            for it in pistes_i
        ]
        fichiers_i = [f for f in fichiers_i if f is not None]

        est_echange_fantome_admin = bool((createur and createur.est_admin) or (invite and invite.est_admin))
        if not est_echange_fantome_admin:
            deja_incrementes = set()
            for f in (fichiers_c + fichiers_i):
                if f.id not in deja_incrementes:
                    f.nb_echanges_generes = (f.nb_echanges_generes or 0) + 1
                    deja_incrementes.add(f.id)

        if createur and not createur.est_invite and fichiers_i:
            for fi in fichiers_i:
                lier_fichier_a_bibliotheque_dj(db, createur.id, fi, "publique_echangeable")
            resume_i = f"« {fichiers_i[0].nom_original} »" if len(fichiers_i) == 1 else f"{len(fichiers_i)} pistes (dont « {fichiers_i[0].nom_original} »)"
            creer_notification(
                db,
                createur.id,
                "Échange terminé",
                f"Vous avez reçu {resume_i} dans votre bibliothèque suite à l'échange en salle {echange.code}.",
                "/bibliotheque"
            )

        if invite and not invite.est_invite and fichiers_c:
            for fc in fichiers_c:
                lier_fichier_a_bibliotheque_dj(db, invite.id, fc, "publique_echangeable")
            resume_c = f"« {fichiers_c[0].nom_original} »" if len(fichiers_c) == 1 else f"{len(fichiers_c)} pistes (dont « {fichiers_c[0].nom_original} »)"
            creer_notification(
                db,
                invite.id,
                "Échange terminé",
                f"Vous avez reçu {resume_c} dans votre bibliothèque suite à l'échange en salle {echange.code}.",
                "/bibliotheque"
            )

        if not est_echange_fantome_admin:
            verifier_et_recompenser_parrainage_utilisateur(db, createur)
            verifier_et_recompenser_parrainage_utilisateur(db, invite)

    db.commit()
    return {"statut": "succès"}


@app.get("/api/echanges/{code}/telecharger")
def telecharger_piste_echange(code: str, utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange or echange.statut != "termine":
        raise HTTPException(status_code=403, detail="Échange non terminé.")

    pistes_c, pistes_i = assurer_pistes_echange_synchronisees(db, echange)
    if echange.createur_id == utilisateur_actuel.id:
        fichier_id = pistes_i[0].fichier_id if pistes_i else echange.piste_invite_id
    elif echange.invite_id == utilisateur_actuel.id:
        fichier_id = pistes_c[0].fichier_id if pistes_c else echange.piste_createur_id
    else:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    fichier_audio = db.query(models.FichierAudio).filter(models.FichierAudio.id == fichier_id).first()
    if not fichier_audio or not os.path.exists(fichier_audio.chemin_disque):
        raise HTTPException(status_code=404, detail="La musique n'existe plus sur le serveur.")

    return FileResponse(
        path=fichier_audio.chemin_disque,
        filename=fichier_audio.nom_original,
        media_type="application/octet-stream"
    )


@app.get("/api/echanges/{code}/telecharger-piste/{item_id}")
def telecharger_piste_multi_echange(
    code: str,
    item_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    """Télécharge un morceau précis déverrouillé à l'issue d'un échange (1 contre 1 ou multi-pistes)."""
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange or echange.statut != "termine":
        raise HTTPException(status_code=403, detail="Échange non terminé.")

    if echange.createur_id == utilisateur_actuel.id:
        role_autorise = "invite"
    elif echange.invite_id == utilisateur_actuel.id:
        role_autorise = "createur"
    else:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    assurer_pistes_echange_synchronisees(db, echange)
    item = db.query(models.PisteEchange).filter(
        models.PisteEchange.id == item_id,
        models.PisteEchange.echange_id == echange.id,
        models.PisteEchange.role == role_autorise
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Piste introuvable dans cet échange.")

    fichier_audio = db.query(models.FichierAudio).filter(models.FichierAudio.id == item.fichier_id).first()
    if not fichier_audio or not os.path.exists(fichier_audio.chemin_disque):
        raise HTTPException(status_code=404, detail="La musique n'existe plus sur le serveur.")

    return FileResponse(
        path=fichier_audio.chemin_disque,
        filename=fichier_audio.nom_original,
        media_type="application/octet-stream"
    )


@app.get("/api/echanges/{code}/ecouter-piste/{item_id}")
def ecouter_piste_multi_echange(code: str, item_id: int, token: str, db: Session = Depends(get_db)):
    """Renvoie strictement l'extrait tronqué de 20 secondes côté serveur pour chaque piste déposée."""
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

    assurer_pistes_echange_synchronisees(db, echange)
    item = db.query(models.PisteEchange).filter(
        models.PisteEchange.id == item_id,
        models.PisteEchange.echange_id == echange.id
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Piste introuvable.")

    fichier_audio = db.query(models.FichierAudio).filter(models.FichierAudio.id == item.fichier_id).first()
    chemin_extrait = obtenir_ou_creer_extrait_20s(fichier_audio, db)
    return FileResponse(
        path=chemin_extrait,
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store"}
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


@app.put("/api/echanges/{code}/annuler")
def annuler_echange(
    code: str,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")
    if utilisateur_actuel.id not in (echange.createur_id, echange.invite_id):
        raise HTTPException(status_code=403, detail="Non autorisé.")
    if echange.statut == "termine":
        raise HTTPException(status_code=400, detail="Impossible d'annuler un échange déjà terminé.")
    if echange.statut == "annule":
        return {"statut": "annule"}

    pistes_c, pistes_i = assurer_pistes_echange_synchronisees(db, echange)
    fids = {it.fichier_id for it in (pistes_c + pistes_i)}
    if echange.piste_createur_id:
        fids.add(echange.piste_createur_id)
    if echange.piste_invite_id:
        fids.add(echange.piste_invite_id)

    echange.statut = "annule"
    echange.validation_createur = False
    echange.validation_invite = False
    ajouter_message_systeme_echange(db, echange.id, f"Échange annulé par {utilisateur_actuel.pseudo}.")
    db.flush()

    for fid in fids:
        compter_references_et_purger_si_orphelin(db, fid)

    db.commit()
    return {"statut": "annule", "message": "L'échange a été annulé et le tchat a été fermé."}


@app.get("/api/echanges/{code}/messages")
def lister_messages_echange_ephemere(
    code: str,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    """
    Règle d'éphémérité stricte :
    Dès que l'échange est `termine` ou `annule`, cette route ne renvoie plus AUCUN message
    aux participants (même en appelant l'API manuellement).
    """
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")
    if utilisateur_actuel.id not in (echange.createur_id, echange.invite_id):
        raise HTTPException(status_code=403, detail="Non autorisé.")

    if echange.statut != "en_attente":
        return {"actif": False, "messages": []}

    messages = db.query(models.MessageEchange).filter(
        models.MessageEchange.echange_id == echange.id
    ).order_by(models.MessageEchange.id.asc()).limit(200).all()

    return {
        "actif": True,
        "messages": [
            {
                "id": m.id,
                "auteur_id": m.auteur_id,
                "auteur_pseudo": m.auteur_pseudo,
                "est_moi": m.auteur_id == utilisateur_actuel.id,
                "type_message": m.type_message,
                "contenu": m.contenu,
                "heure": m.date_creation.strftime("%H:%M") if m.date_creation else ""
            }
            for m in messages
        ]
    }


@app.post("/api/echanges/{code}/messages")
def envoyer_message_echange_ephemere(
    code: str,
    donnees: schemas.MessageEchangeCreate,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")
    if utilisateur_actuel.id not in (echange.createur_id, echange.invite_id):
        raise HTTPException(status_code=403, detail="Non autorisé.")
    if echange.statut != "en_attente":
        raise HTTPException(status_code=403, detail="Le tchat est fermé car l'échange n'est plus en cours.")

    texte = re.sub(r"\s+", " ", (donnees.contenu or "")).strip()
    if not texte:
        raise HTTPException(status_code=400, detail="Le message ne peut pas être vide.")
    if len(texte) > 450:
        raise HTTPException(status_code=400, detail="Message trop long (450 caractères maximum).")

    if contient_lien_ou_contact_externe(texte):
        raise HTTPException(
            status_code=400,
            detail="Les liens externes, adresses email et contacts hors plateforme sont interdits dans le tchat sécurisé."
        )

    nouveau_msg = models.MessageEchange(
        echange_id=echange.id,
        auteur_id=utilisateur_actuel.id,
        auteur_pseudo=utilisateur_actuel.pseudo,
        type_message="texte",
        contenu=texte
    )
    db.add(nouveau_msg)
    db.commit()
    db.refresh(nouveau_msg)

    return {
        "id": nouveau_msg.id,
        "auteur_id": nouveau_msg.auteur_id,
        "auteur_pseudo": nouveau_msg.auteur_pseudo,
        "est_moi": True,
        "type_message": nouveau_msg.type_message,
        "contenu": nouveau_msg.contenu,
        "heure": nouveau_msg.date_creation.strftime("%H:%M") if nouveau_msg.date_creation else ""
    }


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

    if utilisateur_actuel.est_artiste and not utilisateur_actuel.est_admin:
        if fichier_audio.artiste_certifie_id is None:
            fichier_audio.artiste_certifie_id = utilisateur_actuel.id
        if fichier_audio.artiste_certifie_id == utilisateur_actuel.id:
            fichier_audio.nb_livraisons_initiales = (fichier_audio.nb_livraisons_initiales or 0) + 1

    db.commit()
    db.refresh(nouveau_transfert)
    return nouveau_transfert


@app.get("/api/transferts/historique/mes-transferts")
def recuperer_mes_transferts(utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    transferts = db.query(models.Transfert).filter(
        models.Transfert.createur_id == utilisateur_actuel.id
    ).order_by(models.Transfert.date_creation.desc()).all()

    cache_artistes = {}
    resultat = []
    for t in transferts:
        fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == t.piste_id).first()
        motif_exp = verifier_expiration_transfert(t)
        resultat.append({
            "id": t.id,
            "code": t.code,
            "nom_fichier": fich.nom_original if fich else "Fichier supprimé",
            "artiste_certifie_pseudo": obtenir_pseudo_artiste_certifie(db, fich, cache_artistes),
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
        "createur_est_artiste": bool(createur and createur.est_artiste),
        "createur_dedicaces_ouvertes": bool(createur and createur.dedicaces_ouvertes),
        "createur_message_dedicaces": (createur.message_dedicaces or "") if createur else "",
        "nom_fichier": fich.nom_original,
        "artiste_certifie_pseudo": obtenir_pseudo_artiste_certifie(db, fich),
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
def telecharger_transfert(
    code: str,
    request: Request,
    token: Optional[str] = None,
    db: Session = Depends(get_db)
):
    transfert = db.query(models.Transfert).filter(models.Transfert.code == code).first()
    if not transfert:
        raise HTTPException(status_code=404, detail="Transfert introuvable.")

    motif_exp = verifier_expiration_transfert(transfert)
    if motif_exp:
        raise HTTPException(status_code=410, detail=motif_exp)

    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == transfert.piste_id).first()
    if not fich or not os.path.exists(fich.chemin_disque):
        raise HTTPException(status_code=404, detail="Fichier introuvable.")

    # Règle d'or — Invisibilité Fantôme Admin : aucun incrément ni destruction de lien à usage unique
    visiteur = obtenir_utilisateur_optionnel(request, db, token)
    if not (visiteur and visiteur.est_admin):
        transfert.telechargements += 1
        db.commit()

    return FileResponse(path=fich.chemin_disque, filename=fich.nom_original, media_type="application/octet-stream")


# ==========================================
# ESPACE ARTISTE VÉRIFIÉ & LIENS DE LIVRAISON SANS COMPTE
# ==========================================

def _compter_recherches_actives_pour_piste(
    quetes_actives_publiques: list,
    nom_original: str,
    pseudo_artiste: str
) -> int:
    """
    Mesure la « Température des Recherches » : nombre de recherches actives (hors Admin)
    correspondant au titre du morceau certifié.
    """
    base = os.path.splitext(nom_original or "")[0].strip().lower()
    base = re.sub(r"[_\-]+", " ", base)
    base = re.sub(r"\s+", " ", base).strip()
    if not base or len(base) < 3:
        return 0

    pseudo_low = (pseudo_artiste or "").strip().lower()
    sans_pseudo = base
    if pseudo_low and sans_pseudo.startswith(pseudo_low):
        sans_pseudo = sans_pseudo[len(pseudo_low):].strip()

    mots_cles = [
        m for m in re.findall(r"[a-z0-9àâäéèêëîïôöùûüç]{3,}", sans_pseudo or base)
        if m not in {"mp3", "wav", "flac", "vip", "edit", "remix", "exclu", "dedicace", "feat"}
    ]

    total = 0
    for q in quetes_actives_publiques:
        txt = f"{q.titre_recherche or ''} {q.description or ''}".lower()
        txt_norm = re.sub(r"[_\-]+", " ", txt)
        if base in txt_norm:
            total += 1
        elif sans_pseudo and len(sans_pseudo) >= 4 and sans_pseudo in txt_norm:
            total += 1
        elif len(mots_cles) >= 2 and all(m in txt_norm for m in mots_cles):
            total += 1
    return total


def _executer_livraison_studio_artiste(
    db: Session,
    artiste: models.Utilisateur,
    fichier_audio: models.FichierAudio,
    pseudos_bruts: List[str],
    creer_lien_externe: bool,
    nom_destinataire_lien: Optional[str],
    lien_usage_unique: bool,
    autoriser_depot_seul: bool = False
) -> dict:
    # 1. Certification officielle sur l'empreinte SHA-256
    if fichier_audio.artiste_certifie_id is None:
        fichier_audio.artiste_certifie_id = artiste.id

    # 2. Conservation dans le coffre de l'artiste en mode Privé (`cachee`) par défaut
    lier_fichier_a_bibliotheque_dj(db, artiste.id, fichier_audio, visibilite="cachee")

    # 3. Résolution et vérification stricte des destinataires `@pseudo`
    pseudos_uniques = []
    vus = set()
    for p in (pseudos_bruts or []):
        net = (p or "").strip().lstrip("@").strip()
        if net and net.lower() not in vus:
            vus.add(net.lower())
            pseudos_uniques.append(net)

    destinataires_resolus = []
    for p in pseudos_uniques:
        if p.lower() == artiste.pseudo.lower():
            continue
        cible = db.query(models.Utilisateur).filter(
            func.lower(models.Utilisateur.pseudo) == p.lower(),
            models.Utilisateur.est_invite == False
        ).first()
        if not cible:
            raise HTTPException(
                status_code=404,
                detail=f"Utilisateur introuvable : @{p}. Vérifiez l'orthographe ou générez un lien sans compte."
            )
        destinataires_resolus.append(cible)

    if not destinataires_resolus and not creer_lien_externe and not autoriser_depot_seul:
        raise HTTPException(
            status_code=400,
            detail="Sélectionnez au moins un destinataire (@pseudo ou Cercle Proche) ou activez le lien de livraison."
        )

    pseudos_livres = []
    for dest in destinataires_resolus:
        # Livraison directe en mode Privé (`cachee`) par défaut !
        _, deja_possede = lier_fichier_a_bibliotheque_dj(
            db=db,
            utilisateur_id=dest.id,
            fichier_audio=fichier_audio,
            visibilite="cachee"
        )
        if not deja_possede and not dest.est_admin:
            fichier_audio.nb_livraisons_initiales = (fichier_audio.nb_livraisons_initiales or 0) + 1

        creer_notification(
            db=db,
            utilisateur_id=dest.id,
            titre=f"Livraison officielle de {artiste.pseudo}",
            message=(
                f"{artiste.pseudo} vous a envoyé « {fichier_audio.nom_original} » (Original Certifié). "
                f"Le morceau est rangé en mode Privé dans votre bibliothèque."
            ),
            lien="/bibliotheque"
        )
        pseudos_livres.append(dest.pseudo)

    infos_lien = None
    if creer_lien_externe:
        alphabet = string.ascii_uppercase + string.digits
        code_livraison = ""
        for _ in range(10):
            cand = ''.join(random.choice(alphabet) for _ in range(10))
            if not db.query(models.LivraisonArtisteLien).filter(models.LivraisonArtisteLien.code == cand).first():
                code_livraison = cand
                break

        nom_dest_propre = (
            nom_destinataire_lien.strip()[:100]
            if (nom_destinataire_lien and nom_destinataire_lien.strip())
            else None
        )
        nouvelle_livraison = models.LivraisonArtisteLien(
            code=code_livraison,
            artiste_id=artiste.id,
            fichier_id=fichier_audio.id,
            nom_destinataire=nom_dest_propre,
            usage_unique=bool(lien_usage_unique),
            telechargements=0,
            est_consomme=False
        )
        db.add(nouvelle_livraison)
        if not artiste.est_admin:
            fichier_audio.nb_livraisons_initiales = (fichier_audio.nb_livraisons_initiales or 0) + 1
        db.flush()

        infos_lien = {
            "id": nouvelle_livraison.id,
            "code": nouvelle_livraison.code,
            "nom_destinataire": nouvelle_livraison.nom_destinataire or "",
            "usage_unique": bool(nouvelle_livraison.usage_unique)
        }

    db.commit()
    return {
        "statut": "succès",
        "fichier_id": fichier_audio.id,
        "nom_fichier": fichier_audio.nom_original,
        "artiste_certifie_pseudo": artiste.pseudo,
        "destinataires_livres": pseudos_livres,
        "lien_livraison": infos_lien
    }


@app.put("/api/artiste/dedicaces")
def modifier_disponibilite_dedicaces(
    donnees: schemas.StatutDedicacesRequest,
    artiste: models.Utilisateur = Depends(get_artiste_actuel),
    db: Session = Depends(get_db)
):
    artiste.dedicaces_ouvertes = bool(donnees.dedicaces_ouvertes)
    artiste.message_dedicaces = (
        donnees.message_dedicaces.strip()[:180]
        if (donnees.message_dedicaces and donnees.message_dedicaces.strip())
        else None
    )
    db.commit()
    return {
        "statut": "succès",
        "dedicaces_ouvertes": bool(artiste.dedicaces_ouvertes),
        "message_dedicaces": artiste.message_dedicaces or ""
    }


@app.get("/api/artiste/cercle-proche")
def lister_cercle_proche(
    artiste: models.Utilisateur = Depends(get_artiste_actuel),
    db: Session = Depends(get_db)
):
    entrees = db.query(models.MembreCercleProche).filter(
        models.MembreCercleProche.artiste_id == artiste.id
    ).order_by(models.MembreCercleProche.date_ajout.asc()).all()

    sortie = []
    for ent in entrees:
        membre = db.query(models.Utilisateur).filter(models.Utilisateur.id == ent.membre_id).first()
        if not membre or membre.est_invite:
            continue
        sortie.append({
            "id": ent.id,
            "membre_id": membre.id,
            "pseudo": membre.pseudo,
            "est_artiste": bool(membre.est_artiste)
        })
    return sortie


@app.post("/api/artiste/cercle-proche")
def ajouter_membre_cercle_proche(
    donnees: schemas.AjouterCercleProcheRequest,
    artiste: models.Utilisateur = Depends(get_artiste_actuel),
    db: Session = Depends(get_db)
):
    pseudo_cible = (donnees.pseudo or "").strip().lstrip("@").strip()
    if not pseudo_cible:
        raise HTTPException(status_code=400, detail="Veuillez saisir un pseudo.")

    membre = db.query(models.Utilisateur).filter(
        func.lower(models.Utilisateur.pseudo) == pseudo_cible.lower(),
        models.Utilisateur.est_invite == False
    ).first()
    if not membre:
        raise HTTPException(status_code=404, detail=f"Aucun compte trouvé pour @{pseudo_cible}.")
    if membre.id == artiste.id:
        raise HTTPException(status_code=400, detail="Vous ne pouvez pas vous ajouter vous-même.")

    deja = db.query(models.MembreCercleProche).filter(
        models.MembreCercleProche.artiste_id == artiste.id,
        models.MembreCercleProche.membre_id == membre.id
    ).first()
    if deja:
        raise HTTPException(status_code=409, detail=f"@{membre.pseudo} fait déjà partie de votre Cercle Proche.")

    nouvelle_entree = models.MembreCercleProche(artiste_id=artiste.id, membre_id=membre.id)
    db.add(nouvelle_entree)
    db.commit()
    db.refresh(nouvelle_entree)
    return {
        "statut": "succès",
        "id": nouvelle_entree.id,
        "membre_id": membre.id,
        "pseudo": membre.pseudo,
        "est_artiste": bool(membre.est_artiste)
    }


@app.delete("/api/artiste/cercle-proche/{entree_id}")
def retirer_membre_cercle_proche(
    entree_id: int,
    artiste: models.Utilisateur = Depends(get_artiste_actuel),
    db: Session = Depends(get_db)
):
    entree = db.query(models.MembreCercleProche).filter(
        models.MembreCercleProche.id == entree_id,
        models.MembreCercleProche.artiste_id == artiste.id
    ).first()
    if not entree:
        raise HTTPException(status_code=404, detail="Membre introuvable dans votre Cercle Proche.")
    db.delete(entree)
    db.commit()
    return {"statut": "succès"}


@app.post("/api/artiste/livrer-upload")
def livrer_nouvelle_piste_artiste(
    request: Request,
    fichier: UploadFile = File(...),
    pseudos_destinataires: str = Form(""),
    creer_lien_externe: bool = Form(False),
    nom_destinataire_lien: str = Form(""),
    lien_usage_unique: bool = Form(True),
    autoriser_depot_seul: bool = Form(False),
    artiste: models.Utilisateur = Depends(get_artiste_actuel),
    db: Session = Depends(get_db)
):
    nom_premier_upload, chemin_temp, sha256_hex, taille_octets = recevoir_fichier_temporaire_et_hasher(
        request, fichier
    )
    fichier_audio, _ = enregistrer_dans_coffre_fort_sha256(
        db=db,
        nom_premier_upload=nom_premier_upload,
        chemin_temp=chemin_temp,
        sha256_hex=sha256_hex,
        taille_octets=taille_octets,
        uploadeur_id=artiste.id
    )

    liste_pseudos = [
        morceau.strip()
        for morceau in re.split(r"[,;\n]+", pseudos_destinataires or "")
        if morceau.strip()
    ]

    return _executer_livraison_studio_artiste(
        db=db,
        artiste=artiste,
        fichier_audio=fichier_audio,
        pseudos_bruts=liste_pseudos,
        creer_lien_externe=bool(creer_lien_externe),
        nom_destinataire_lien=nom_destinataire_lien,
        lien_usage_unique=bool(lien_usage_unique),
        autoriser_depot_seul=bool(autoriser_depot_seul)
    )


@app.post("/api/artiste/livrer-existant")
def livrer_piste_certifiee_existante(
    donnees: schemas.LivrerDepuisCoffreArtisteRequest,
    artiste: models.Utilisateur = Depends(get_artiste_actuel),
    db: Session = Depends(get_db)
):
    fichier_audio = db.query(models.FichierAudio).filter(
        models.FichierAudio.id == donnees.fichier_id
    ).first()
    if not fichier_audio or not os.path.exists(fichier_audio.chemin_disque):
        raise HTTPException(status_code=404, detail="Morceau introuvable dans le coffre-fort.")

    possede = db.query(models.EntreeBibliotheque).filter(
        models.EntreeBibliotheque.utilisateur_id == artiste.id,
        models.EntreeBibliotheque.fichier_id == fichier_audio.id
    ).first()
    if fichier_audio.artiste_certifie_id != artiste.id and not possede:
        raise HTTPException(status_code=403, detail="Vous ne pouvez livrer que vos propres morceaux.")

    if fichier_audio.artiste_certifie_id not in (None, artiste.id):
        raise HTTPException(status_code=403, detail="Ce morceau est déjà certifié par un autre artiste.")

    return _executer_livraison_studio_artiste(
        db=db,
        artiste=artiste,
        fichier_audio=fichier_audio,
        pseudos_bruts=donnees.pseudos_destinataires,
        creer_lien_externe=bool(donnees.creer_lien_externe),
        nom_destinataire_lien=donnees.nom_destinataire_lien,
        lien_usage_unique=bool(donnees.lien_usage_unique),
        autoriser_depot_seul=False
    )


@app.get("/api/artiste/mes-statistiques")
def obtenir_statistiques_privees_artiste(
    artiste: models.Utilisateur = Depends(get_artiste_actuel),
    db: Session = Depends(get_db)
):
    """
    Statistiques 100 % privées de propagation des morceaux certifiés par l'artiste.
    Invisibilité Fantôme Admin totale : les comptes `est_admin == True` ainsi que la copie
    personnelle de l'artiste sont strictement exclus de tous les compteurs.
    """
    mes_fichiers = db.query(models.FichierAudio).filter(
        models.FichierAudio.artiste_certifie_id == artiste.id
    ).order_by(models.FichierAudio.date_creation.desc()).all()

    quetes_actives_publiques = db.query(models.Quete).join(
        models.Utilisateur,
        models.Utilisateur.id == models.Quete.createur_id
    ).filter(
        models.Quete.statut == "active",
        models.Utilisateur.est_admin == False,
        models.Utilisateur.est_invite == False
    ).all()

    pseudo_low = artiste.pseudo.lower()
    recherches_globales_artiste = sum(
        1 for q in quetes_actives_publiques
        if pseudo_low in f"{q.titre_recherche or ''} {q.description or ''}".lower()
    )

    maintenant = datetime.now(timezone.utc)
    cartes_pistes = []

    for fich in mes_fichiers:
        # 1. Téléchargements directs des liens initiaux (Transferts + Livraisons Artiste)
        dl_transferts = db.query(func.coalesce(func.sum(models.Transfert.telechargements), 0)).filter(
            models.Transfert.piste_id == fich.id,
            models.Transfert.createur_id == artiste.id
        ).scalar() or 0

        dl_livraisons = db.query(func.coalesce(func.sum(models.LivraisonArtisteLien.telechargements), 0)).filter(
            models.LivraisonArtisteLien.fichier_id == fich.id,
            models.LivraisonArtisteLien.artiste_id == artiste.id
        ).scalar() or 0

        nb_telechargements_directs = int(dl_transferts) + int(dl_livraisons)

        # 2. Présence réelle sur la plateforme (hors Admin, hors invités éphémères, hors coffre de l'artiste)
        nb_bibliotheques = db.query(models.EntreeBibliotheque).join(
            models.Utilisateur,
            models.Utilisateur.id == models.EntreeBibliotheque.utilisateur_id
        ).filter(
            models.EntreeBibliotheque.fichier_id == fich.id,
            models.Utilisateur.est_admin == False,
            models.Utilisateur.est_invite == False,
            models.Utilisateur.id != artiste.id
        ).count()

        # 3. Échanges générés (Salles d'échange + Recherches automatisées, hors Admin)
        nb_echanges = int(fich.nb_echanges_generes or 0)

        # 4. Vitesse de propagation
        dt_crea = normaliser_utc(fich.date_creation)
        nb_jours = max(1, (maintenant - dt_crea).days + 1) if dt_crea else 1
        nb_liv_init = int(fich.nb_livraisons_initiales or 0)
        if nb_liv_init == 0 and (nb_bibliotheques > 0 or nb_telechargements_directs > 0):
            nb_liv_init = 1

        # 5. Température des Recherches actives sur ce titre
        demande_recherches = _compter_recherches_actives_pour_piste(
            quetes_actives_publiques, fich.nom_original, artiste.pseudo
        )

        mot_liv = "livraison" if nb_liv_init <= 1 else "livraisons"
        mot_bib = "bibliothèque" if nb_bibliotheques <= 1 else "bibliothèques"
        mot_jour = "jour" if nb_jours <= 1 else "jours"

        if nb_liv_init == 0 and nb_bibliotheques == 0:
            phrase_prop = "Certifié dans votre coffre privé — prêt à être livré"
        else:
            phrase_prop = (
                f"Parti de {nb_liv_init} {mot_liv} — présent dans "
                f"{nb_bibliotheques} {mot_bib} en {nb_jours} {mot_jour}"
            )

        cartes_pistes.append({
            "fichier_id": fich.id,
            "nom_fichier": fich.nom_original,
            "taille_mo": round((fich.taille_octets or 0) / (1024 * 1024), 2),
            "date": str(fich.date_creation).split()[0] if fich.date_creation else "Récente",
            "nb_telechargements_directs": nb_telechargements_directs,
            "nb_bibliotheques": nb_bibliotheques,
            "nb_echanges_generes": nb_echanges,
            "nb_livraisons_initiales": nb_liv_init,
            "nb_jours": nb_jours,
            "demande_recherches": demande_recherches,
            "phrase_propagation": phrase_prop
        })

    mes_liens = db.query(models.LivraisonArtisteLien).filter(
        models.LivraisonArtisteLien.artiste_id == artiste.id
    ).order_by(models.LivraisonArtisteLien.date_creation.desc()).limit(40).all()

    fichiers_map = {f.id: f.nom_original for f in mes_fichiers}
    liens_formates = []
    for l in mes_liens:
        nom_f = fichiers_map.get(l.fichier_id)
        if not nom_f:
            f_obj = db.query(models.FichierAudio).filter(models.FichierAudio.id == l.fichier_id).first()
            nom_f = f_obj.nom_original if f_obj else "Morceau"
        liens_formates.append({
            "id": l.id,
            "code": l.code,
            "nom_fichier": nom_f,
            "nom_destinataire": l.nom_destinataire or "",
            "usage_unique": bool(l.usage_unique),
            "telechargements": l.telechargements,
            "est_consomme": bool(l.est_consomme),
            "date": str(l.date_creation).split()[0] if l.date_creation else "Récente"
        })

    return {
        "artiste": {
            "pseudo": artiste.pseudo,
            "dedicaces_ouvertes": bool(artiste.dedicaces_ouvertes),
            "message_dedicaces": artiste.message_dedicaces or ""
        },
        "recherches_globales_artiste": recherches_globales_artiste,
        "pistes": cartes_pistes,
        "liens_livraison": liens_formates
    }


@app.delete("/api/artiste/livraisons/{livraison_id}")
def supprimer_lien_livraison_artiste(
    livraison_id: int,
    artiste: models.Utilisateur = Depends(get_artiste_actuel),
    db: Session = Depends(get_db)
):
    lien = db.query(models.LivraisonArtisteLien).filter(
        models.LivraisonArtisteLien.id == livraison_id,
        models.LivraisonArtisteLien.artiste_id == artiste.id
    ).first()
    if not lien:
        raise HTTPException(status_code=404, detail="Lien de livraison introuvable.")
    fid = lien.fichier_id
    db.delete(lien)
    db.flush()
    compter_references_et_purger_si_orphelin(db, fid)
    db.commit()
    return {"statut": "succès"}


# Routes publiques & de réclamation pour `/livraison/:code` (client sans compte)

@app.get("/api/livraisons/{code}")
def consulter_lien_livraison_artiste(code: str, db: Session = Depends(get_db)):
    livraison = db.query(models.LivraisonArtisteLien).filter(models.LivraisonArtisteLien.code == code).first()
    if not livraison:
        raise HTTPException(status_code=404, detail="Ce lien de livraison n'existe pas ou a été révoqué.")

    if livraison.est_consomme:
        raise HTTPException(status_code=410, detail="Ce lien à usage unique a déjà été utilisé.")

    artiste = db.query(models.Utilisateur).filter(models.Utilisateur.id == livraison.artiste_id).first()
    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == livraison.fichier_id).first()
    if not fich or not os.path.exists(fich.chemin_disque):
        raise HTTPException(status_code=404, detail="Le fichier audio n'est plus disponible.")

    return {
        "code": livraison.code,
        "nom_fichier": fich.nom_original,
        "taille_mo": round((fich.taille_octets or 0) / (1024 * 1024), 2),
        "artiste_pseudo": artiste.pseudo if artiste else "Artiste",
        "artiste_certifie_pseudo": obtenir_pseudo_artiste_certifie(db, fich) or (artiste.pseudo if artiste else None),
        "dedicaces_ouvertes": bool(artiste and artiste.dedicaces_ouvertes),
        "message_dedicaces": (artiste.message_dedicaces or "") if artiste else "",
        "nom_destinataire": livraison.nom_destinataire or "",
        "usage_unique": bool(livraison.usage_unique),
        "telechargements": livraison.telechargements,
        "date_creation": str(livraison.date_creation).split()[0] if livraison.date_creation else "Récente"
    }


@app.get("/api/livraisons/{code}/ecouter")
def ecouter_extrait_livraison_artiste(code: str, db: Session = Depends(get_db)):
    livraison = db.query(models.LivraisonArtisteLien).filter(models.LivraisonArtisteLien.code == code).first()
    if not livraison:
        raise HTTPException(status_code=404, detail="Livraison introuvable.")
    if livraison.est_consomme:
        raise HTTPException(status_code=410, detail="Ce lien à usage unique a déjà été utilisé.")

    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == livraison.fichier_id).first()
    chemin_extrait = obtenir_ou_creer_extrait_20s(fich, db)
    return FileResponse(
        path=chemin_extrait,
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store"}
    )


@app.get("/api/livraisons/{code}/telecharger")
def telecharger_livraison_artiste(
    code: str,
    request: Request,
    token: Optional[str] = None,
    db: Session = Depends(get_db)
):
    livraison = db.query(models.LivraisonArtisteLien).filter(models.LivraisonArtisteLien.code == code).first()
    if not livraison:
        raise HTTPException(status_code=404, detail="Livraison introuvable.")
    if livraison.est_consomme:
        raise HTTPException(status_code=410, detail="Ce lien à usage unique a déjà été utilisé.")

    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == livraison.fichier_id).first()
    if not fich or not os.path.exists(fich.chemin_disque):
        raise HTTPException(status_code=404, detail="Fichier audio introuvable.")

    # Invisibilité Fantôme Admin : ne consomme jamais le lien et n'incrémente pas les stats
    visiteur = obtenir_utilisateur_optionnel(request, db, token)
    if not (visiteur and visiteur.est_admin):
        livraison.telechargements += 1
        if livraison.usage_unique:
            livraison.est_consomme = True
        db.commit()

    return FileResponse(path=fich.chemin_disque, filename=fich.nom_original, media_type="application/octet-stream")


@app.post("/api/livraisons/{code}/reclamer")
def reclamer_livraison_dans_bibliotheque(
    code: str,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    if utilisateur_actuel.est_invite:
        raise HTTPException(
            status_code=403,
            detail="Créez un compte gratuit ou connectez-vous pour ranger cette livraison dans votre bibliothèque privée."
        )

    livraison = db.query(models.LivraisonArtisteLien).filter(models.LivraisonArtisteLien.code == code).first()
    if not livraison:
        raise HTTPException(status_code=404, detail="Ce lien de livraison n'existe pas.")
    if livraison.est_consomme:
        raise HTTPException(status_code=410, detail="Ce lien à usage unique a déjà été utilisé.")

    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == livraison.fichier_id).first()
    if not fich or not os.path.exists(fich.chemin_disque):
        raise HTTPException(status_code=404, detail="Le fichier audio n'est plus disponible.")

    # Se range en mode Privé (`cachee`) par défaut avec son Tampon Certifié intact
    entree, _ = lier_fichier_a_bibliotheque_dj(
        db=db,
        utilisateur_id=utilisateur_actuel.id,
        fichier_audio=fich,
        visibilite="cachee"
    )

    if not utilisateur_actuel.est_admin:
        livraison.reclame_par_utilisateur_id = utilisateur_actuel.id
        if livraison.usage_unique:
            livraison.est_consomme = True

    db.commit()
    return {
        "statut": "succès",
        "id_piste": entree.id,
        "nom_fichier": fich.nom_original,
        "visibilite": entree.visibilite,
        "message": f"« {fich.nom_original} » a été rangé en mode Privé dans votre bibliothèque."
    }


# ==========================================
# SIGNALEMENTS (STRICTEMENT LIMITÉS AUX ÉCHANGES)
# ==========================================

MOTIFS_SIGNALEMENT_AUTORISES = {
    "fichier_coupe_piege": "Fichier coupé, incomplet ou piégé",
    "enregistrement_ecran": "Enregistrement d'écran / rip dégradé",
    "mauvais_morceau": "Mauvais morceau livré",
    "comportement_abusif": "Comportement abusif ou tentative d'arnaque"
}


@app.post("/api/signalements/creer")
def creer_signalement_echange(
    donnees: schemas.SignalementCreate,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    """
    Ouvre un dossier de signalement UNIQUEMENT sur un échange sécurisé :
    - `echange_direct` (Salle d'échange en direct)
    - `recherche_auto` (Échange conclu sur les Recherches musicales)
    Aucun signalement n'est possible sur un Transfert Simple.
    """
    if utilisateur_actuel.est_invite:
        raise HTTPException(status_code=403, detail="Action indisponible en mode invité.")

    if donnees.type_source not in ("echange_direct", "recherche_auto"):
        raise HTTPException(
            status_code=400,
            detail="Les signalements sont strictement réservés aux échanges sécurisés (jamais aux transferts directs)."
        )

    if donnees.motif not in MOTIFS_SIGNALEMENT_AUTORISES:
        raise HTTPException(status_code=400, detail="Veuillez sélectionner un motif de signalement valide.")

    details_propres = (donnees.details or "").strip()[:1200] or None

    echange_id = None
    proposition_id = None
    accuse_id = None
    fichier_recu_id = None
    fichier_vole_id = None

    if donnees.type_source == "echange_direct":
        ech = db.query(models.Echange).filter(models.Echange.id == donnees.source_id).first()
        if not ech:
            raise HTTPException(status_code=404, detail="Échange introuvable.")
        if utilisateur_actuel.id not in (ech.createur_id, ech.invite_id):
            raise HTTPException(status_code=403, detail="Vous n'avez pas participé à cet échange.")
        if ech.statut not in ("termine", "annule"):
            raise HTTPException(status_code=400, detail="Vous ne pouvez signaler un échange qu'une fois terminé ou clôturé.")

        deja = db.query(models.Signalement).filter(
            models.Signalement.plaignant_id == utilisateur_actuel.id,
            models.Signalement.echange_id == ech.id
        ).first()
        if deja:
            raise HTTPException(status_code=409, detail="Vous avez déjà ouvert un signalement pour cet échange.")

        echange_id = ech.id
        if utilisateur_actuel.id == ech.createur_id:
            accuse_id = ech.invite_id
            fichier_recu_id = ech.piste_invite_id
            fichier_vole_id = ech.piste_createur_id
        else:
            accuse_id = ech.createur_id
            fichier_recu_id = ech.piste_createur_id
            fichier_vole_id = ech.piste_invite_id

        if not accuse_id:
            raise HTTPException(status_code=400, detail="Aucun participant adverse n'avait rejoint cette salle.")

    else:
        prop = db.query(models.PropositionQuete).filter(
            models.PropositionQuete.id == donnees.source_id,
            models.PropositionQuete.statut == "acceptee"
        ).first()
        if not prop:
            raise HTTPException(status_code=404, detail="Échange de recherche introuvable.")
        annonce = db.query(models.Quete).filter(models.Quete.id == prop.quete_id).first()
        if not annonce or utilisateur_actuel.id not in (annonce.createur_id, prop.repondant_id):
            raise HTTPException(status_code=403, detail="Vous n'avez pas participé à cet échange.")

        deja = db.query(models.Signalement).filter(
            models.Signalement.plaignant_id == utilisateur_actuel.id,
            models.Signalement.proposition_quete_id == prop.id
        ).first()
        if deja:
            raise HTTPException(status_code=409, detail="Vous avez déjà ouvert un signalement pour cet échange.")

        proposition_id = prop.id
        if utilisateur_actuel.id == annonce.createur_id:
            accuse_id = prop.repondant_id
            fichier_recu_id = prop.fichier_propose_id
            fichier_vole_id = prop.piste_recompense_id
        else:
            accuse_id = annonce.createur_id
            fichier_recu_id = prop.piste_recompense_id
            fichier_vole_id = prop.fichier_propose_id

    accuse = db.query(models.Utilisateur).filter(models.Utilisateur.id == accuse_id).first()
    if not accuse:
        raise HTTPException(status_code=404, detail="Compte mis en cause introuvable.")

    nouveau_sig = models.Signalement(
        type_source=donnees.type_source,
        echange_id=echange_id,
        proposition_quete_id=proposition_id,
        plaignant_id=utilisateur_actuel.id,
        accuse_id=accuse_id,
        fichier_recu_par_plaignant_id=fichier_recu_id,
        fichier_obtenu_par_accuse_id=fichier_vole_id,
        motif=donnees.motif,
        details=details_propres,
        statut="ouvert"
    )
    db.add(nouveau_sig)
    db.flush()

    libelle_motif = MOTIFS_SIGNALEMENT_AUTORISES[donnees.motif]
    admins = db.query(models.Utilisateur).filter(models.Utilisateur.est_admin == True).all()
    for adm in admins:
        if adm.id != utilisateur_actuel.id:
            creer_notification(
                db,
                adm.id,
                "Nouveau signalement d'échange",
                f"{utilisateur_actuel.pseudo} signale {accuse.pseudo} : {libelle_motif}.",
                "/admin"
            )

    db.commit()
    return {
        "statut": "succès",
        "id": nouveau_sig.id,
        "message": "Votre signalement a été transmis à l'administration avec les preuves de l'échange."
    }


# ==========================================
# PANNEAU D'ADMINISTRATION (COFFRE-FORT + ENQUÊTE INVISIBLE & SANCTION 1 CLIC)
# ==========================================

@app.get("/api/admin/dashboard")
def obtenir_donnees_admin(admin: models.Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)):
    purger_tchats_expires_sans_signalement(db)

    utilisateurs = db.query(models.Utilisateur).order_by(models.Utilisateur.date_creation.desc()).all()
    fichiers_uniques = db.query(models.FichierAudio).order_by(models.FichierAudio.date_creation.desc()).all()
    possessions = db.query(models.EntreeBibliotheque).all()
    echanges = db.query(models.Echange).order_by(models.Echange.date_creation.desc()).all()
    transferts = db.query(models.Transfert).order_by(models.Transfert.date_creation.desc()).all()
    quetes = db.query(models.Quete).order_by(models.Quete.date_creation.desc()).all()
    signalements = db.query(models.Signalement).order_by(models.Signalement.date_creation.desc()).all()

    users_dict = {u.id: u.pseudo for u in utilisateurs}
    fichiers_dict = {f.id: f.nom_original for f in fichiers_uniques}
    echanges_dict = {e.id: e.code for e in echanges}

    possesseurs_par_fichier = {}
    for pos in possessions:
        possesseurs_par_fichier.setdefault(pos.fichier_id, []).append(users_dict.get(pos.utilisateur_id, "Inconnu"))

    nb_djs_inscrits = sum(1 for u in utilisateurs if not u.est_invite)
    nb_quetes_actives = sum(1 for q in quetes if q.statut == "active")
    nb_demandes_artistes = sum(
        1 for u in utilisateurs if u.statut_demande_artiste == "en_attente" and not u.est_artiste
    )
    nb_signalements_ouverts = sum(1 for s in signalements if s.statut == "ouvert")
    espace_total_mo = round(sum((f.taille_octets or 0) for f in fichiers_uniques) / (1024 * 1024), 1)

    artistes_verifies_dict = {u.id: u.pseudo for u in utilisateurs if u.est_artiste}

    return {
        "stats": {
            "total_utilisateurs": nb_djs_inscrits,
            "total_pistes": len(fichiers_uniques),
            "espace_total_mo": espace_total_mo,
            "total_echanges": len(echanges),
            "total_transferts": len(transferts),
            "total_quetes_actives": nb_quetes_actives,
            "demandes_artistes_attente": nb_demandes_artistes,
            "signalements_ouverts": nb_signalements_ouverts
        },
        "signalements": [
            {
                "id": s.id,
                "type_source": s.type_source,
                "reference": (
                    f"Salle #{echanges_dict.get(s.echange_id, '?')}"
                    if s.type_source == "echange_direct"
                    else f"Recherche #{s.proposition_quete_id}"
                ),
                "plaignant": users_dict.get(s.plaignant_id, "Inconnu"),
                "accuse": users_dict.get(s.accuse_id, "Inconnu"),
                "motif": s.motif,
                "motif_libelle": MOTIFS_SIGNALEMENT_AUTORISES.get(s.motif, s.motif),
                "statut": s.statut,
                "date": str(s.date_creation).split()[0] if s.date_creation else ""
            } for s in signalements
        ],
        "utilisateurs": [
            {
                "id": u.id,
                "pseudo": u.pseudo,
                "email": u.email,
                "est_admin": bool(u.est_admin),
                "est_invite": bool(u.est_invite),
                "est_premium": bool(synchroniser_statut_premium(db, u, commit=False)),
                "premium_permanent": bool(u.premium_permanent or u.est_admin or u.est_artiste),
                "jours_premium_restants": calculer_jours_premium_restants(u),
                "est_artiste": bool(u.est_artiste),
                "statut_demande_artiste": u.statut_demande_artiste or "aucune",
                "lien_reseau_artiste": u.lien_reseau_artiste or "",
                "en_quarantaine": bool(u.en_quarantaine),
                "date": str(u.date_creation).split()[0] if u.date_creation else ""
            } for u in utilisateurs
        ],
        "pistes": [
            {
                "id": f.id,
                "nom_fichier": f.nom_original,
                "artiste_certifie_pseudo": artistes_verifies_dict.get(f.artiste_certifie_id) if f.artiste_certifie_id else None,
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


@app.get("/api/admin/pistes/{fichier_id}/ecouter-complet")
def ecouter_piste_complete_admin_invisible(
    fichier_id: int,
    request: Request,
    token: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Écoute intégrale (du début à la fin, sans découpe 20s) réservée à l'Admin en mode 100 % fantôme :
    permet de détecter immédiatement un fichier coupé/silencieux après 0:50 sans toucher à aucune statistique.
    """
    appelant = obtenir_utilisateur_optionnel(request, db, token)
    if not appelant or not appelant.est_admin:
        raise HTTPException(status_code=403, detail="Accès réservé aux administrateurs.")

    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == fichier_id).first()
    if not fich or not os.path.exists(fich.chemin_disque):
        raise HTTPException(status_code=404, detail="Fichier audio introuvable sur le serveur.")

    ext = os.path.splitext(fich.chemin_disque)[1].lower()
    mime = "audio/wav" if ext == ".wav" else ("audio/flac" if ext == ".flac" else "audio/mpeg")
    return FileResponse(
        path=fich.chemin_disque,
        media_type=mime,
        headers={"Cache-Control": "no-store"}
    )


@app.get("/api/admin/signalements/{sig_id}")
def consulter_dossier_signalement_admin(
    sig_id: int,
    admin: models.Utilisateur = Depends(get_admin_actuel),
    db: Session = Depends(get_db)
):
    """
    Ouvre le dossier complet d'enquête Admin :
    - Motif, détails, plaignant et accusé
    - Archive intégrale du tchat de la salle (déverrouillée uniquement dans le cadre d'un signalement)
    - Métadonnées des deux pistes pour écoute complète 100 % invisible
    """
    sig = db.query(models.Signalement).filter(models.Signalement.id == sig_id).first()
    if not sig:
        raise HTTPException(status_code=404, detail="Dossier de signalement introuvable.")

    plaignant = db.query(models.Utilisateur).filter(models.Utilisateur.id == sig.plaignant_id).first()
    accuse = db.query(models.Utilisateur).filter(models.Utilisateur.id == sig.accuse_id).first()

    def decrire_fichier(fid: Optional[int], verifier_possession_accuse: bool = False):
        if not fid:
            return None
        f = db.query(models.FichierAudio).filter(models.FichierAudio.id == fid).first()
        if not f:
            return None
        encore_possede = False
        if verifier_possession_accuse and accuse:
            encore_possede = db.query(models.EntreeBibliotheque).filter(
                models.EntreeBibliotheque.utilisateur_id == accuse.id,
                models.EntreeBibliotheque.fichier_id == f.id
            ).first() is not None
        return {
            "id": f.id,
            "nom_fichier": f.nom_original,
            "taille_mo": round((f.taille_octets or 0) / (1024 * 1024), 2),
            "artiste_certifie_pseudo": obtenir_pseudo_artiste_certifie(db, f),
            "disponible": bool(f.chemin_disque and os.path.exists(f.chemin_disque)),
            "encore_dans_biblio_accuse": encore_possede
        }

    contexte = {}
    messages_archives = []

    if sig.type_source == "echange_direct" and sig.echange_id:
        ech = db.query(models.Echange).filter(models.Echange.id == sig.echange_id).first()
        if ech:
            contexte = {
                "code": ech.code,
                "nom": ech.nom or "",
                "statut_echange": ech.statut
            }
        msgs = db.query(models.MessageEchange).filter(
            models.MessageEchange.echange_id == sig.echange_id
        ).order_by(models.MessageEchange.id.asc()).all()
        messages_archives = [
            {
                "id": m.id,
                "auteur_id": m.auteur_id,
                "auteur_pseudo": m.auteur_pseudo,
                "est_accuse": bool(accuse and m.auteur_id == accuse.id),
                "type_message": m.type_message,
                "contenu": m.contenu,
                "horodatage": m.date_creation.strftime("%d/%m/%Y %H:%M:%S") if m.date_creation else ""
            }
            for m in msgs
        ]
    elif sig.type_source == "recherche_auto" and sig.proposition_quete_id:
        prop = db.query(models.PropositionQuete).filter(models.PropositionQuete.id == sig.proposition_quete_id).first()
        annonce = db.query(models.Quete).filter(models.Quete.id == prop.quete_id).first() if prop else None
        contexte = {
            "quete_titre": annonce.titre_recherche if annonce else "Recherche supprimée",
            "lien_tiktok": annonce.lien_tiktok if annonce else None,
            "verification_auto": bool(annonce and annonce.verification_auto),
            "score_confiance": round(float(prop.score_confiance or 0.0), 1) if prop else 0.0
        }

    return {
        "id": sig.id,
        "type_source": sig.type_source,
        "motif": sig.motif,
        "motif_libelle": MOTIFS_SIGNALEMENT_AUTORISES.get(sig.motif, sig.motif),
        "details": sig.details or "",
        "statut": sig.statut,
        "note_admin": sig.note_admin or "",
        "date": sig.date_creation.strftime("%d/%m/%Y %H:%M") if sig.date_creation else "",
        "date_traitement": sig.date_traitement.strftime("%d/%m/%Y %H:%M") if sig.date_traitement else None,
        "plaignant": {
            "id": plaignant.id if plaignant else sig.plaignant_id,
            "pseudo": plaignant.pseudo if plaignant else "Inconnu",
            "email": plaignant.email if plaignant else ""
        },
        "accuse": {
            "id": accuse.id if accuse else sig.accuse_id,
            "pseudo": accuse.pseudo if accuse else "Inconnu",
            "email": accuse.email if accuse else "",
            "en_quarantaine": bool(accuse and accuse.en_quarantaine)
        },
        "contexte": contexte,
        "piste_suspecte_recue": decrire_fichier(sig.fichier_recu_par_plaignant_id, False),
        "piste_victime_obtenue": decrire_fichier(sig.fichier_obtenu_par_accuse_id, True),
        "messages_archives": messages_archives
    }


@app.post("/api/admin/signalements/{sig_id}/sanctionner")
def sanctionner_arnaqueur_en_un_clic(
    sig_id: int,
    donnees: Optional[schemas.DecisionSignalementAdmin] = Body(default=None),
    admin: models.Utilisateur = Depends(get_admin_actuel),
    db: Session = Depends(get_db)
):
    """
    Sanction directe en 1 clic :
    1. Retire immédiatement la musique obtenue frauduleusement de la bibliothèque de l'arnaqueur
       (ainsi que tout lien de transfert ou salle en cours qu'il aurait ouverts avec).
    2. Place le compte de l'arnaqueur en quarantaine / bannissement immédiat (et clôture ses recherches actives).
    3. Marque le dossier comme `sanctionne` et notifie la victime.
    """
    sig = db.query(models.Signalement).filter(models.Signalement.id == sig_id).first()
    if not sig:
        raise HTTPException(status_code=404, detail="Dossier de signalement introuvable.")

    accuse = db.query(models.Utilisateur).filter(models.Utilisateur.id == sig.accuse_id).first()
    if accuse and accuse.est_admin:
        raise HTTPException(status_code=400, detail="Impossible d'appliquer une sanction automatique sur un administrateur.")

    piste_retiree = False
    fids_voles = set()
    if sig.fichier_obtenu_par_accuse_id:
        fids_voles.add(sig.fichier_obtenu_par_accuse_id)
    if sig.type_source == "echange_direct" and sig.echange_id:
        for it in db.query(models.PisteEchange).filter(
            models.PisteEchange.echange_id == sig.echange_id,
            models.PisteEchange.utilisateur_id == sig.plaignant_id
        ).all():
            fids_voles.add(it.fichier_id)

    if accuse and fids_voles:
        for fid_vole in fids_voles:
            nb_del = db.query(models.EntreeBibliotheque).filter(
                models.EntreeBibliotheque.utilisateur_id == accuse.id,
                models.EntreeBibliotheque.fichier_id == fid_vole
            ).delete()
            if nb_del > 0:
                piste_retiree = True

            db.query(models.Transfert).filter(
                models.Transfert.createur_id == accuse.id,
                models.Transfert.piste_id == fid_vole
            ).delete()
            db.query(models.LivraisonArtisteLien).filter(
                models.LivraisonArtisteLien.artiste_id == accuse.id,
                models.LivraisonArtisteLien.fichier_id == fid_vole
            ).delete()
            db.query(models.PisteEchange).filter(
                models.PisteEchange.utilisateur_id == accuse.id,
                models.PisteEchange.fichier_id == fid_vole
            ).delete()

            db.query(models.Echange).filter(
                models.Echange.statut == "en_attente",
                models.Echange.createur_id == accuse.id,
                models.Echange.piste_createur_id == fid_vole
            ).update({"piste_createur_id": None, "validation_createur": False, "validation_invite": False})
            db.query(models.Echange).filter(
                models.Echange.statut == "en_attente",
                models.Echange.invite_id == accuse.id,
                models.Echange.piste_invite_id == fid_vole
            ).update({"piste_invite_id": None, "validation_createur": False, "validation_invite": False})
            db.flush()
            compter_references_et_purger_si_orphelin(db, fid_vole)

    if accuse:
        accuse.en_quarantaine = True
        db.query(models.Quete).filter(
            models.Quete.createur_id == accuse.id,
            models.Quete.statut == "active"
        ).update({"statut": "annulee"})

    sig.statut = "sanctionne"
    sig.date_traitement = datetime.now(timezone.utc)
    if donnees and donnees.note_admin:
        sig.note_admin = donnees.note_admin.strip()[:400]

    creer_notification(
        db,
        sig.plaignant_id,
        "Signalement traité et sanction appliquée",
        "Après vérification par l'administration, la piste issue de l'échange a été retirée de la bibliothèque du compte mis en cause et ce dernier a été banni.",
        "/mes-echanges"
    )

    db.commit()
    return {
        "statut": "succès",
        "piste_retiree": piste_retiree,
        "compte_banni": bool(accuse and accuse.en_quarantaine),
        "message": "Piste retirée de la bibliothèque du fraudeur et compte banni avec succès."
    }


@app.post("/api/admin/signalements/{sig_id}/classer")
def classer_signalement_sans_suite(
    sig_id: int,
    donnees: Optional[schemas.DecisionSignalementAdmin] = Body(default=None),
    admin: models.Utilisateur = Depends(get_admin_actuel),
    db: Session = Depends(get_db)
):
    sig = db.query(models.Signalement).filter(models.Signalement.id == sig_id).first()
    if not sig:
        raise HTTPException(status_code=404, detail="Dossier de signalement introuvable.")

    sig.statut = "classe"
    sig.date_traitement = datetime.now(timezone.utc)
    if donnees and donnees.note_admin:
        sig.note_admin = donnees.note_admin.strip()[:400]
    db.commit()
    return {"statut": "succès", "message": "Signalement classé sans suite."}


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
    if user.est_admin or user.est_artiste:
        raise HTTPException(
            status_code=400,
            detail="Les comptes Administrateur et Artiste Vérifié bénéficient automatiquement du Premium."
        )

    actuel = synchroniser_statut_premium(db, user, commit=False)
    if actuel:
        user.est_premium = False
        user.premium_permanent = False
        user.premium_jusqu_au = None
    else:
        user.est_premium = True
        user.premium_permanent = True
        creer_notification(
            db,
            user.id,
            "Statut Premium activé",
            "Votre compte bénéficie désormais des avantages TransferExclus Premium (multi-pistes jusqu'à 5 sons, Annuaire et Recherches).",
            "/premium"
        )

    db.commit()
    return {
        "statut": "succès",
        "est_premium": bool(user.est_premium),
        "premium_permanent": bool(user.premium_permanent)
    }


@app.put("/api/admin/utilisateurs/{user_id}/artiste")
def gerer_statut_artiste_admin(
    user_id: int,
    action: str = Body(..., embed=True),
    admin: models.Utilisateur = Depends(get_admin_actuel),
    db: Session = Depends(get_db)
):
    """
    Validation manuelle des comptes Artistes par l'administrateur :
    - `valider` : active `est_artiste = True`, `statut_demande_artiste = 'verifie'` ET `est_premium = True` par défaut.
    - `refuser` : refuse une demande en attente (`est_artiste = False`, `statut_demande_artiste = 'refuse'`).
    - `retirer` : retire le statut Artiste Vérifié d'un compte.
    """
    user = db.query(models.Utilisateur).filter(models.Utilisateur.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")

    if action == "valider":
        user.est_artiste = True
        user.statut_demande_artiste = "verifie"
        user.premium_permanent = True
        user.est_premium = True
        creer_notification(
            db,
            user.id,
            "Statut Artiste Vérifié activé",
            "Votre compte Artiste Officiel et votre statut Premium sont actifs. Ouvrez votre Espace Artiste pour livrer vos morceaux certifiés.",
            "/espace-artiste"
        )
    elif action == "refuser":
        user.est_artiste = False
        user.statut_demande_artiste = "refuse"
        synchroniser_statut_premium(db, user, commit=False)
        creer_notification(
            db,
            user.id,
            "Demande Artiste non retenue",
            "Votre demande de statut Artiste Vérifié n'a pas pu être confirmée. Vous pouvez préciser votre profil réseau depuis vos paramètres.",
            "/parametres"
        )
    elif action == "retirer":
        user.est_artiste = False
        user.statut_demande_artiste = "aucune"
        if not user.est_admin:
            user.premium_permanent = False
        synchroniser_statut_premium(db, user, commit=False)
    else:
        raise HTTPException(status_code=400, detail="Action invalide (valider, refuser ou retirer).")

    db.commit()
    return {
        "statut": "succès",
        "est_artiste": bool(user.est_artiste),
        "est_premium": bool(user.est_premium),
        "statut_demande_artiste": user.statut_demande_artiste
    }


@app.delete("/api/admin/pistes/{fichier_id}")
def supprimer_piste_admin(fichier_id: int, admin: models.Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)):
    """Suppression Admin globale : retire le fichier physique du serveur pour TOUS les DJs."""
    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == fichier_id).first()
    if not fich:
        raise HTTPException(status_code=404, detail="Fichier introuvable.")

    db.query(models.EntreeBibliotheque).filter(models.EntreeBibliotheque.fichier_id == fichier_id).delete()
    db.query(models.Transfert).filter(models.Transfert.piste_id == fichier_id).delete()
    db.query(models.LivraisonArtisteLien).filter(models.LivraisonArtisteLien.fichier_id == fichier_id).delete()
    db.query(models.PisteEchange).filter(models.PisteEchange.fichier_id == fichier_id).delete()
    db.query(models.PropositionQuete).filter(models.PropositionQuete.fichier_propose_id == fichier_id).delete()
    db.query(models.PropositionQuete).filter(models.PropositionQuete.piste_recompense_id == fichier_id).update({"piste_recompense_id": None})
    db.query(models.Echange).filter(models.Echange.piste_createur_id == fichier_id).update({"piste_createur_id": None})
    db.query(models.Echange).filter(models.Echange.piste_invite_id == fichier_id).update({"piste_invite_id": None})
    db.query(models.Signalement).filter(models.Signalement.fichier_recu_par_plaignant_id == fichier_id).update({"fichier_recu_par_plaignant_id": None})
    db.query(models.Signalement).filter(models.Signalement.fichier_obtenu_par_accuse_id == fichier_id).update({"fichier_obtenu_par_accuse_id": None})

    supprimer_fichiers_physiques_coffre(fich)
    db.delete(fich)
    db.commit()
    return {"statut": "succès"}


@app.delete("/api/admin/echanges/{echange_id}")
def supprimer_echange_admin(echange_id: int, admin: models.Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)):
    echange = db.query(models.Echange).filter(models.Echange.id == echange_id).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")
    fids = {
        r.fichier_id for r in db.query(models.PisteEchange).filter(models.PisteEchange.echange_id == echange_id).all()
    }
    if echange.piste_createur_id:
        fids.add(echange.piste_createur_id)
    if echange.piste_invite_id:
        fids.add(echange.piste_invite_id)

    db.query(models.PisteEchange).filter(models.PisteEchange.echange_id == echange_id).delete()
    db.query(models.MessageEchange).filter(models.MessageEchange.echange_id == echange_id).delete()
    db.query(models.Signalement).filter(models.Signalement.echange_id == echange_id).update({"echange_id": None})
    db.delete(echange)
    db.flush()
    for fid in fids:
        compter_references_et_purger_si_orphelin(db, fid)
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
