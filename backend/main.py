import os
import re
import shutil
import string
import random
import smtplib
import subprocess
from email.message import EmailMessage
from datetime import datetime, timedelta, timezone
from typing import List, Optional

import jwt
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Body, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer
from fastapi.responses import FileResponse
from sqlalchemy import text
from sqlalchemy.orm import Session
from passlib.context import CryptContext

import models
import schemas
from database import engine, get_db

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
SECRET_KEY = "Cle_Secrete_TransferExclus_Super_Securisee"
ALGORITHM = "HS256"
MAX_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 Mo max par piste
DOSSIER_UPLOADS = "uploads"
DOSSIER_PREVIEWS = os.path.join("uploads", "previews")

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/utilisateurs/connexion")

models.Base.metadata.create_all(bind=engine)
os.makedirs(DOSSIER_UPLOADS, exist_ok=True)
os.makedirs(DOSSIER_PREVIEWS, exist_ok=True)


def mettre_a_jour_colonnes_bdd():
    migrations = [
        "ALTER TABLE utilisateurs ADD COLUMN est_admin BOOLEAN DEFAULT FALSE",
        "ALTER TABLE utilisateurs ADD COLUMN en_quarantaine BOOLEAN DEFAULT FALSE",
        "ALTER TABLE utilisateurs ADD COLUMN est_invite BOOLEAN DEFAULT FALSE",
        "ALTER TABLE utilisateurs ADD COLUMN code_reset_hash VARCHAR(255) NULL",
        "ALTER TABLE utilisateurs ADD COLUMN expiration_reset DATETIME NULL",
        "ALTER TABLE utilisateurs ADD COLUMN cle_secours_hash VARCHAR(255) NULL",
        "ALTER TABLE echanges ADD COLUMN nom VARCHAR(150) NULL",
        "ALTER TABLE transferts ADD COLUMN date_expiration DATETIME NULL",
        "ALTER TABLE transferts ADD COLUMN max_telechargements INT NULL",
    ]
    with engine.connect() as conn:
        for sql in migrations:
            try:
                conn.execute(text(sql))
                conn.commit()
            except Exception:
                pass


mettre_a_jour_colonnes_bdd()

app = FastAPI(title="TransferExclus API", version="2.2")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==========================================
# UTILITAIRES SÉCURITÉ, AUDIO 20S & EXPIRATION
# ==========================================

def obtenir_duree_audio_ffmpeg(chemin_fichier: str) -> float:
    """Lit la durée totale du fichier audio via ffmpeg sans charger le fichier en mémoire."""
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


def obtenir_ou_creer_extrait_20s(piste: models.Piste) -> str:
    """
    Génère physiquement un fichier MP3 tronqué de 20 secondes maximum dans uploads/previews/ :
    - De 0:30 à 0:50 si le morceau dure au moins 50 secondes.
    - De 0:00 à 0:20 si le morceau dure moins de 50 secondes.
    Ne renvoie JAMAIS le fichier audio complet.
    """
    if not piste or not os.path.exists(piste.chemin_fichier):
        raise HTTPException(status_code=404, detail="Fichier audio source introuvable.")

    chemin_preview = os.path.join(DOSSIER_PREVIEWS, f"preview_{piste.id}.mp3")
    if os.path.exists(chemin_preview) and os.path.getsize(chemin_preview) > 1024:
        return chemin_preview

    duree_totale = obtenir_duree_audio_ffmpeg(piste.chemin_fichier)
    debut = 30 if duree_totale >= 50.0 else 0

    def executer_decoupe(seconde_debut: int) -> bool:
        try:
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-ss", str(seconde_debut),
                    "-t", "20",
                    "-i", piste.chemin_fichier,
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


def supprimer_fichiers_physiques_piste(piste: models.Piste):
    """Supprime le fichier maître ET son extrait 20s du disque."""
    if piste and piste.chemin_fichier and os.path.exists(piste.chemin_fichier):
        try:
            os.remove(piste.chemin_fichier)
        except Exception:
            pass

    if piste:
        chemin_preview = os.path.join(DOSSIER_PREVIEWS, f"preview_{piste.id}.mp3")
        if os.path.exists(chemin_preview):
            try:
                os.remove(chemin_preview)
            except Exception:
                pass


def normaliser_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def verifier_expiration_transfert(transfert: models.Transfert) -> Optional[str]:
    """Retourne un message si le transfert est expiré, sinon None."""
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
    """Envoie le code par SMTP si configuré, sinon affiche clairement le code dans la console serveur."""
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


def get_admin_actuel(utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel)):
    if not utilisateur_actuel.est_admin:
        raise HTTPException(status_code=403, detail="Accès réservé aux administrateurs.")
    return utilisateur_actuel


@app.get("/")
def lire_racine():
    return {"message": "Le moteur FastAPI de TransferExclus est en ligne !"}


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
        est_admin=est_admin_initial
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
        # Compatibilité avec d'anciens emails contenant des majuscules
        db_user = db.query(models.Utilisateur).filter(models.Utilisateur.email == user.email.strip()).first()

    if not db_user or not pwd_context.verify(user.mot_de_passe, db_user.mot_de_passe):
        raise HTTPException(status_code=401, detail="Email ou mot de passe incorrect.")

    if db_user.en_quarantaine:
        raise HTTPException(status_code=403, detail="Ce compte est actuellement en quarantaine.")

    if db_user.id == 1 or db_user.pseudo.lower() == "toxo687":
        if not db_user.est_admin:
            db_user.est_admin = True
            db.commit()

    expiration = datetime.now(timezone.utc) + timedelta(minutes=1440)
    donnees_token = {
        "sub": str(db_user.id),
        "pseudo": db_user.pseudo,
        "est_admin": db_user.est_admin,
        "exp": expiration
    }
    token = jwt.encode(donnees_token, SECRET_KEY, algorithm=ALGORITHM)
    return {
        "access_token": token,
        "token_type": "bearer",
        "pseudo": db_user.pseudo,
        "est_admin": db_user.est_admin
    }


@app.get("/api/utilisateurs/moi")
def obtenir_profil(utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    if (utilisateur_actuel.id == 1 or utilisateur_actuel.pseudo.lower() == "toxo687") and not utilisateur_actuel.est_admin:
        utilisateur_actuel.est_admin = True
        db.commit()
    return {
        "id": utilisateur_actuel.id,
        "pseudo": utilisateur_actuel.pseudo,
        "email": utilisateur_actuel.email,
        "est_admin": utilisateur_actuel.est_admin,
        "est_invite": bool(utilisateur_actuel.est_invite),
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

    # Réponse neutre pour ne pas divulguer l'existence d'un email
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
    return {"statut": "succès", "message": "Mot de passe réinitialisé avec succès ! Vous pouvez vous connecter."}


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
    return {"statut": "succès", "message": "Mot de passe réinitialisé via votre Clé de Secours !"}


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
        est_invite=True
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
        "exp": expiration
    }
    token = jwt.encode(donnees_token, SECRET_KEY, algorithm=ALGORITHM)
    return {
        "access_token": token,
        "token_type": "bearer",
        "pseudo": invite_user.pseudo,
        "est_invite": True
    }


# ==========================================
# BIBLIOTHÈQUE PERSONNELLE (LIMITE 100 MO + PREVIEW 20S)
# ==========================================

@app.post("/api/bibliotheque/upload")
def uploader_piste(
    request: Request,
    fichier: UploadFile = File(...),
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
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

    nom_original = os.path.basename(fichier.filename or "piste.mp3")
    extensions_valides = [".mp3", ".wav", ".flac"]
    ext = os.path.splitext(nom_original)[1].lower()
    if ext not in extensions_valides:
        raise HTTPException(status_code=400, detail="Format non autorisé. MP3, WAV et FLAC uniquement.")

    horodatage = int(datetime.now(timezone.utc).timestamp())
    nom_stockage = f"user_{utilisateur_actuel.id}_{horodatage}_{nom_original.replace(' ', '_')}"
    chemin_complet = os.path.join(DOSSIER_UPLOADS, nom_stockage)

    taille_totale = 0
    try:
        with open(chemin_complet, "wb") as buffer:
            while True:
                chunk = fichier.file.read(1024 * 1024)  # Blocs de 1 Mo
                if not chunk:
                    break
                taille_totale += len(chunk)
                if taille_totale > MAX_UPLOAD_BYTES:
                    buffer.close()
                    if os.path.exists(chemin_complet):
                        os.remove(chemin_complet)
                    raise HTTPException(
                        status_code=413,
                        detail="Fichier trop volumineux. La limite maximale est fixée à 100 Mo par piste."
                    )
                buffer.write(chunk)
    except HTTPException:
        raise
    except Exception:
        if os.path.exists(chemin_complet):
            try:
                os.remove(chemin_complet)
            except Exception:
                pass
        raise HTTPException(status_code=500, detail="Erreur lors de l'écriture du fichier sur le serveur.")

    nouvelle_piste = models.Piste(
        nom_fichier=nom_original,
        chemin_fichier=chemin_complet,
        utilisateur_id=utilisateur_actuel.id
    )
    db.add(nouvelle_piste)
    db.commit()
    db.refresh(nouvelle_piste)

    # Génération immédiate du vrai extrait physique de 20 secondes (anti-vol F12)
    try:
        obtenir_ou_creer_extrait_20s(nouvelle_piste)
    except HTTPException as exc:
        # Si le fichier est corrompu et illisible par FFmpeg, on nettoie et on prévient l'utilisateur
        supprimer_fichiers_physiques_piste(nouvelle_piste)
        db.delete(nouvelle_piste)
        db.commit()
        raise HTTPException(status_code=400, detail=exc.detail)

    return {"statut": "succès", "message": "Piste sauvegardée !", "id_piste": nouvelle_piste.id}


@app.get("/api/bibliotheque/mes-pistes", response_model=List[schemas.PisteResponse])
def recuperer_mes_pistes(utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    return db.query(models.Piste).filter(models.Piste.utilisateur_id == utilisateur_actuel.id).order_by(models.Piste.date_ajout.desc()).all()


@app.get("/api/bibliotheque/telecharger/{piste_id}")
def telecharger_piste(piste_id: int, utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    piste = db.query(models.Piste).filter(models.Piste.id == piste_id, models.Piste.utilisateur_id == utilisateur_actuel.id).first()
    if not piste or not os.path.exists(piste.chemin_fichier):
        raise HTTPException(status_code=404, detail="Piste introuvable.")
    return FileResponse(path=piste.chemin_fichier, filename=piste.nom_fichier, media_type="application/octet-stream")


@app.delete("/api/bibliotheque/pistes/{piste_id}")
def supprimer_ma_piste(piste_id: int, utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    piste = db.query(models.Piste).filter(
        models.Piste.id == piste_id,
        models.Piste.utilisateur_id == utilisateur_actuel.id
    ).first()
    if not piste:
        raise HTTPException(status_code=404, detail="Piste introuvable dans votre bibliothèque.")

    supprimer_fichiers_physiques_piste(piste)

    db.query(models.Transfert).filter(models.Transfert.piste_id == piste_id).delete()
    db.query(models.Echange).filter(models.Echange.piste_createur_id == piste_id).update({"piste_createur_id": None})
    db.query(models.Echange).filter(models.Echange.piste_invite_id == piste_id).update({"piste_invite_id": None})

    db.delete(piste)
    db.commit()
    return {"statut": "succès", "message": "Piste supprimée."}


# ==========================================
# SALLE D'ÉCHANGE SÉCURISÉE (ANTI-ARNAQUE RENFORCÉ)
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
    piste_c = db.query(models.Piste).filter(models.Piste.id == echange.piste_createur_id).first() if echange.piste_createur_id else None
    piste_i = db.query(models.Piste).filter(models.Piste.id == echange.piste_invite_id).first() if echange.piste_invite_id else None

    return {
        "id": echange.id,
        "code": echange.code,
        "nom": echange.nom,
        "statut": echange.statut,
        "createur_pseudo": createur.pseudo if createur else "Inconnu",
        "invite_pseudo": invite.pseudo if invite else None,
        "mon_role": "createur" if echange.createur_id == utilisateur_actuel.id else "invite",
        "piste_createur_id": echange.piste_createur_id,
        "piste_invite_id": echange.piste_invite_id,
        "piste_createur_nom": piste_c.nom_fichier if piste_c else None,
        "piste_invite_nom": piste_i.nom_fichier if piste_i else None,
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

    # Vérifie que la piste appartient bien au DJ qui la sélectionne
    piste = db.query(models.Piste).filter(
        models.Piste.id == choix.piste_id,
        models.Piste.utilisateur_id == utilisateur_actuel.id
    ).first()
    if not piste:
        raise HTTPException(status_code=404, detail="Piste introuvable dans votre bibliothèque.")

    if echange.createur_id == utilisateur_actuel.id:
        echange.piste_createur_id = piste.id
    elif echange.invite_id == utilisateur_actuel.id:
        echange.piste_invite_id = piste.id
    else:
        raise HTTPException(status_code=403, detail="Vous n'êtes pas participant de cette salle.")

    # Sécurité anti-bait-and-switch : tout changement de piste réinitialise les deux validations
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

    # Exiger impérativement que les DEUX pistes soient déposées avant toute validation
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

    if echange.validation_createur and echange.validation_invite:
        echange.statut = "termine"

    db.commit()
    return {"statut": "succès"}


@app.get("/api/echanges/{code}/telecharger")
def telecharger_piste_echange(code: str, utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange or echange.statut != "termine":
        raise HTTPException(status_code=403, detail="Échange non terminé.")

    if echange.createur_id == utilisateur_actuel.id:
        piste_id = echange.piste_invite_id
    elif echange.invite_id == utilisateur_actuel.id:
        piste_id = echange.piste_createur_id
    else:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    piste = db.query(models.Piste).filter(models.Piste.id == piste_id).first()
    if not piste or not os.path.exists(piste.chemin_fichier):
        raise HTTPException(status_code=404, detail="La musique n'existe plus sur le serveur.")

    nom_propre = f"EXCLU_{piste.nom_fichier}"
    return FileResponse(path=piste.chemin_fichier, filename=nom_propre, media_type="application/octet-stream")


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

    piste_id = echange.piste_createur_id if role == "createur" else echange.piste_invite_id
    if not piste_id:
        raise HTTPException(status_code=404, detail="Piste non choisie.")

    piste = db.query(models.Piste).filter(models.Piste.id == piste_id).first()
    if not piste or not os.path.exists(piste.chemin_fichier):
        raise HTTPException(status_code=404, detail="Fichier introuvable.")

    chemin_extrait = obtenir_ou_creer_extrait_20s(piste)
    return FileResponse(
        path=chemin_extrait,
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store"}
    )


# ==========================================
# TRANSFERTS DIRECTS (8 CARACTÈRES + EXPIRATION + EXTRAIT 20S)
# ==========================================

@app.post("/api/transferts/creer", response_model=schemas.TransfertResponse)
def creer_transfert(
    donnees: schemas.TransfertCreate,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    piste = db.query(models.Piste).filter(
        models.Piste.id == donnees.piste_id,
        models.Piste.utilisateur_id == utilisateur_actuel.id
    ).first()
    if not piste:
        raise HTTPException(status_code=404, detail="Piste introuvable dans votre bibliothèque.")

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
        piste_id=piste.id,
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
        piste = db.query(models.Piste).filter(models.Piste.id == t.piste_id).first()
        motif_exp = verifier_expiration_transfert(t)
        resultat.append({
            "id": t.id,
            "code": t.code,
            "nom_fichier": piste.nom_fichier if piste else "Fichier supprimé",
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
    db.delete(transfert)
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
    piste = db.query(models.Piste).filter(models.Piste.id == transfert.piste_id).first()

    if not piste or not os.path.exists(piste.chemin_fichier):
        raise HTTPException(status_code=404, detail="Le fichier audio n'est plus disponible sur le serveur.")

    return {
        "id": transfert.id,
        "code": transfert.code,
        "createur_pseudo": createur.pseudo if createur else "DJ Anonyme",
        "nom_fichier": piste.nom_fichier,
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

    piste = db.query(models.Piste).filter(models.Piste.id == transfert.piste_id).first()
    if not piste or not os.path.exists(piste.chemin_fichier):
        raise HTTPException(status_code=404, detail="Fichier introuvable.")

    chemin_extrait = obtenir_ou_creer_extrait_20s(piste)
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

    piste = db.query(models.Piste).filter(models.Piste.id == transfert.piste_id).first()
    if not piste or not os.path.exists(piste.chemin_fichier):
        raise HTTPException(status_code=404, detail="Fichier introuvable.")

    transfert.telechargements += 1
    db.commit()

    return FileResponse(path=piste.chemin_fichier, filename=piste.nom_fichier, media_type="application/octet-stream")


# ==========================================
# PANNEAU D'ADMINISTRATION (INCLUANT TÉLÉCHARGEMENT SÉCURISÉ)
# ==========================================

@app.get("/api/admin/dashboard")
def obtenir_donnees_admin(admin: models.Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)):
    utilisateurs = db.query(models.Utilisateur).order_by(models.Utilisateur.date_creation.desc()).all()
    pistes = db.query(models.Piste).order_by(models.Piste.date_ajout.desc()).all()
    echanges = db.query(models.Echange).order_by(models.Echange.date_creation.desc()).all()
    transferts = db.query(models.Transfert).order_by(models.Transfert.date_creation.desc()).all()

    users_dict = {u.id: u.pseudo for u in utilisateurs}
    pistes_dict = {p.id: p.nom_fichier for p in pistes}
    nb_djs_inscrits = sum(1 for u in utilisateurs if not u.est_invite)

    return {
        "stats": {
            "total_utilisateurs": nb_djs_inscrits,
            "total_pistes": len(pistes),
            "total_echanges": len(echanges),
            "total_transferts": len(transferts)
        },
        "utilisateurs": [
            {
                "id": u.id,
                "pseudo": u.pseudo,
                "email": u.email,
                "est_admin": u.est_admin,
                "est_invite": bool(u.est_invite),
                "en_quarantaine": u.en_quarantaine,
                "date": str(u.date_creation).split()[0] if u.date_creation else ""
            } for u in utilisateurs
        ],
        "pistes": [
            {
                "id": p.id,
                "nom_fichier": p.nom_fichier,
                "proprietaire": users_dict.get(p.utilisateur_id, "Inconnu"),
                "date": str(p.date_ajout).split()[0] if p.date_ajout else ""
            } for p in pistes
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
                "nom_fichier": pistes_dict.get(t.piste_id, "Fichier supprimé"),
                "telechargements": t.telechargements,
                "max_telechargements": t.max_telechargements,
                "est_expire": verifier_expiration_transfert(t) is not None,
                "date": str(t.date_creation).split()[0] if t.date_creation else ""
            } for t in transferts
        ]
    }


@app.get("/api/admin/pistes/{piste_id}/telecharger")
def telecharger_piste_admin(piste_id: int, admin: models.Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)):
    piste = db.query(models.Piste).filter(models.Piste.id == piste_id).first()
    if not piste or not os.path.exists(piste.chemin_fichier):
        raise HTTPException(status_code=404, detail="Fichier audio introuvable sur le serveur.")
    return FileResponse(path=piste.chemin_fichier, filename=piste.nom_fichier, media_type="application/octet-stream")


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


@app.delete("/api/admin/pistes/{piste_id}")
def supprimer_piste_admin(piste_id: int, admin: models.Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)):
    piste = db.query(models.Piste).filter(models.Piste.id == piste_id).first()
    if not piste:
        raise HTTPException(status_code=404, detail="Piste introuvable.")

    supprimer_fichiers_physiques_piste(piste)

    db.query(models.Transfert).filter(models.Transfert.piste_id == piste_id).delete()
    db.query(models.Echange).filter(models.Echange.piste_createur_id == piste_id).update({"piste_createur_id": None})
    db.query(models.Echange).filter(models.Echange.piste_invite_id == piste_id).update({"piste_invite_id": None})

    db.delete(piste)
    db.commit()
    return {"statut": "succès"}


@app.delete("/api/admin/echanges/{echange_id}")
def supprimer_echange_admin(echange_id: int, admin: models.Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)):
    echange = db.query(models.Echange).filter(models.Echange.id == echange_id).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")
    db.delete(echange)
    db.commit()
    return {"statut": "succès"}


@app.delete("/api/admin/transferts/{transfert_id}")
def supprimer_transfert_admin(transfert_id: int, admin: models.Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)):
    transfert = db.query(models.Transfert).filter(models.Transfert.id == transfert_id).first()
    if not transfert:
        raise HTTPException(status_code=404, detail="Transfert introuvable.")
    db.delete(transfert)
    db.commit()
    return {"statut": "succès"}
