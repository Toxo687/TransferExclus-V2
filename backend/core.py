import os
import random
import re
import smtplib
import uuid
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Optional

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from passlib.context import CryptContext
from sqlalchemy.orm import Session

import models
from database import get_db

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
SECRET_KEY = "Cle_Secrete_TransferExclus_Super_Securisee"
ALGORITHM = "HS256"
MAX_UPLOAD_BYTES = 100 * 1024 * 1024  # 100 Mo max par piste

DOSSIER_UPLOADS = "uploads"
DOSSIER_PREVIEWS = os.path.join("uploads", "previews")
DOSSIER_FINGERPRINTS = os.path.join("uploads", "fingerprints")

VISIBILITES_AUTORISEES = {"publique_echangeable", "cachee", "visible_non_echangeable"}
PALIER_AMIS_PARRAINAGE = 3
JOURS_OFFERTS_PAR_PALIER = 7
MAX_PISTES_SALLE_PREMIUM = 5

MOTIFS_SIGNALEMENT_AUTORISES = {
    "fichier_coupe_piege": "Fichier coupé, silencieux ou piégé après l'extrait",
    "enregistrement_ecran": "Enregistrement d'écran / mauvaise qualité volontaire",
    "mauvais_morceau": "Morceau différent de celui convenu",
    "comportement_abusif": "Tentative d'arnaque ou comportement abusif dans le tchat",
}

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/utilisateurs/connexion")

os.makedirs(DOSSIER_UPLOADS, exist_ok=True)
os.makedirs(DOSSIER_PREVIEWS, exist_ok=True)
os.makedirs(DOSSIER_FINGERPRINTS, exist_ok=True)


# ==========================================
# FILTRE ANTI-LIENS EXTERNES & DATES UTC
# ==========================================

REGEX_LIENS_INTERDITS = re.compile(
    r"(?:"
    r"https?://|ftp://|www\."
    r"|[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}"
    r"|\b(?:t\.me|wa\.me|discord\.gg|discord\.com|bit\.ly|tinyurl\.com|wetransfer\.com|mega\.nz|dropbox\.com|drive\.google\.com|instagram\.com|snapchat\.com|tiktok\.com|paypal\.me)\b"
    r"|\b[a-z0-9\-]{2,}\.(?:com|fr|net|org|io|gg|me|tv|co|be|ch|ly|xyz|app|link|to|ru|uk|de|es|it)(?:/|\b)"
    r")",
    re.IGNORECASE,
)

# Reconnaît une URL interne collée depuis le bouton « Copier le lien » de TransferExclus (/e/CODE ou /t/CODE)
REGEX_URL_INTERNE_TE = re.compile(
    r"(?:https?://[^\s/]+)?/(e|t)/([A-Za-z0-9]{6,10})\b"
)


def contient_lien_ou_contact_externe(texte: str) -> bool:
    return bool(REGEX_LIENS_INTERDITS.search(texte or ""))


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


# ==========================================
# NOTIFICATIONS, EMAILS & MOTEUR PREMIUM / PARRAINAGE
# ==========================================

def creer_notification(
    db: Session,
    utilisateur_id: int,
    titre: str,
    message: str,
    lien: Optional[str] = "/bibliotheque",
):
    db.add(
        models.Notification(
            utilisateur_id=utilisateur_id,
            titre=titre,
            message=message,
            lien=lien,
            est_lue=False,
        )
    )


def envoyer_email_reset_si_configure(destinataire: str, pseudo: str, code: str) -> bool:
    smtp_host = os.getenv("SMTP_HOST")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = os.getenv("SMTP_PASSWORD")
    smtp_from = os.getenv("SMTP_FROM", smtp_user or "noreply@transferexclus.local")

    print("\n" + "=" * 60)
    print("[TransferExclus - RÉINITIALISATION MOT DE PASSE]")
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


def generer_code_parrainage_unique(db: Session, pseudo: str = "") -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    racine = re.sub(r"[^A-Z0-9]", "", (pseudo or "").upper())[:4]
    for _ in range(25):
        suffixe = "".join(random.choice(alphabet) for _ in range(8 - len(racine)))
        candidat = f"{racine}{suffixe}"
        if len(candidat) < 6:
            candidat += "".join(random.choice(alphabet) for _ in range(6 - len(candidat)))
        existe = (
            db.query(models.Utilisateur)
            .filter(models.Utilisateur.code_parrainage == candidat)
            .first()
        )
        if not existe:
            return candidat
    return uuid.uuid4().hex[:8].upper()


def synchroniser_statut_premium(
    db: Session, user: Optional[models.Utilisateur], commit: bool = False
) -> bool:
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

    actif = bool(
        user.est_admin
        or user.est_artiste
        or user.premium_permanent
        or premium_temporaire_actif
    )
    if bool(user.est_premium) != actif:
        user.est_premium = actif
        modifie = True

    if modifie and commit:
        db.commit()
    return actif


def calculer_jours_premium_restants(user: Optional[models.Utilisateur]) -> Optional[int]:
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
    if not user_id:
        return 0
    user = db.query(models.Utilisateur).filter(models.Utilisateur.id == user_id).first()
    if not user:
        return 0

    admins_ids = {
        r.id
        for r in db.query(models.Utilisateur)
        .filter(models.Utilisateur.est_admin == True)
        .all()
    }

    salles_terminees = (
        db.query(models.Echange)
        .filter(
            models.Echange.statut == "termine",
            (models.Echange.createur_id == user_id)
            | (models.Echange.invite_id == user_id),
        )
        .all()
    )
    nb_salles = 0
    for s in salles_terminees:
        if user.est_admin:
            nb_salles += 1
        elif s.createur_id not in admins_ids and (s.invite_id not in admins_ids):
            nb_salles += 1

    nb_recherches = (
        db.query(models.PropositionQuete)
        .join(models.Quete, models.Quete.id == models.PropositionQuete.quete_id)
        .filter(
            models.PropositionQuete.statut == "acceptee",
            (models.Quete.createur_id == user_id)
            | (models.PropositionQuete.repondant_id == user_id),
        )
        .count()
    )

    return nb_salles + nb_recherches


def verifier_et_recompenser_parrainage_utilisateur(
    db: Session, utilisateur: Optional[models.Utilisateur]
):
    if not utilisateur or utilisateur.est_invite or utilisateur.en_quarantaine:
        return
    if not utilisateur.parrain_id or utilisateur.parrainage_valide:
        return
    if utilisateur.parrain_id == utilisateur.id:
        return

    parrain = (
        db.query(models.Utilisateur)
        .filter(models.Utilisateur.id == utilisateur.parrain_id)
        .first()
    )
    if not parrain or parrain.est_invite or parrain.en_quarantaine:
        return

    utilisateur.parrainage_valide = True
    db.flush()

    nb_valides = (
        db.query(models.Utilisateur)
        .filter(
            models.Utilisateur.parrain_id == parrain.id,
            models.Utilisateur.parrainage_valide == True,
            models.Utilisateur.est_invite == False,
            models.Utilisateur.en_quarantaine == False,
        )
        .count()
    )

    paliers_atteints = nb_valides // PALIER_AMIS_PARRAINAGE
    deja_recompenses = parrain.paliers_parrainage_recompenses or 0

    if paliers_atteints > deja_recompenses:
        nouveaux_paliers = paliers_atteints - deja_recompenses
        jours_gagnes = nouveaux_paliers * JOURS_OFFERTS_PAR_PALIER
        parrain.paliers_parrainage_recompenses = paliers_atteints

        maintenant = datetime.now(timezone.utc)
        exp_actuelle = normaliser_utc(parrain.premium_jusqu_au)
        point_depart = (
            exp_actuelle if (exp_actuelle and exp_actuelle > maintenant) else maintenant
        )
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
            lien="/premium",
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
            lien="/premium",
        )


# ==========================================
# DÉPENDANCES D'AUTHENTIFICATION FASTAPI
# ==========================================

def obtenir_utilisateur_optionnel(
    request: Request,
    db: Session,
    token_query: Optional[str] = None,
) -> Optional[models.Utilisateur]:
    brut = None
    auth_header = request.headers.get("authorization") or request.headers.get(
        "Authorization"
    )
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
        return (
            db.query(models.Utilisateur)
            .filter(models.Utilisateur.id == int(uid))
            .first()
        )
    except Exception:
        return None


def get_utilisateur_actuel(
    token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Passeport invalide.")
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Passeport expiré ou corrompu.")

    user = (
        db.query(models.Utilisateur)
        .filter(models.Utilisateur.id == int(user_id))
        .first()
    )
    if user is None:
        raise HTTPException(status_code=401, detail="Utilisateur introuvable.")

    if user.en_quarantaine:
        raise HTTPException(
            status_code=403,
            detail="Votre compte a été placé en quarantaine par un administrateur.",
        )

    synchroniser_statut_premium(db, user, commit=True)
    return user


def get_premium_actuel(
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    est_prem = synchroniser_statut_premium(db, utilisateur_actuel, commit=True)
    if utilisateur_actuel.est_invite or not est_prem:
        raise HTTPException(
            status_code=403,
            detail="Cette fonctionnalité fait partie des avantages TransferExclus Premium.",
        )
    return utilisateur_actuel


def get_artiste_actuel(
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
):
    if utilisateur_actuel.est_invite or not utilisateur_actuel.est_artiste:
        raise HTTPException(
            status_code=403,
            detail="Cet espace est réservé aux comptes Artistes Vérifiés.",
        )
    return utilisateur_actuel


def get_admin_actuel(
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
):
    if not utilisateur_actuel.est_admin:
        raise HTTPException(status_code=403, detail="Accès réservé aux administrateurs.")
    return utilisateur_actuel
