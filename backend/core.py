import ipaddress
import json
import os
import re
import secrets
import smtplib
import socket
import threading
import time
import urllib.parse
import urllib.request
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Dict, Optional

import jwt
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from passlib.context import CryptContext
from sqlalchemy.orm import Session

import models
from database import get_db

# Charge automatiquement backend/.env (pour GOOGLE_CLIENT_ID, JWT_SECRET_KEY, SMTP, etc.)
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

GOOGLE_CLIENT_ID = (os.getenv("GOOGLE_CLIENT_ID") or "").strip()

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def _charger_ou_generer_secret_jwt() -> str:
    env_secret = (os.getenv("JWT_SECRET_KEY") or "").strip()
    if len(env_secret) >= 32:
        return env_secret

    chemin_secret = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".jwt_secret")
    if os.path.exists(chemin_secret):
        try:
            contenu = open(chemin_secret, "r", encoding="utf-8").read().strip()
            if len(contenu) >= 32:
                return contenu
        except Exception:
            pass

    nouveau_secret = secrets.token_hex(48)
    try:
        with open(chemin_secret, "w", encoding="utf-8") as f:
            f.write(nouveau_secret)
    except Exception:
        pass
    return nouveau_secret


SECRET_KEY = _charger_ou_generer_secret_jwt()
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


# ==========================================
# ANTI-BRUTEFORCE (RATE LIMITER) & VALIDATEURS STRICTS
# ==========================================

_RATE_LIMIT_LOCK = threading.Lock()
_RATE_LIMIT_BUCKETS = defaultdict(deque)

REGEX_EMAIL_VALIDE = re.compile(r"^[a-zA-Z0-9._%+\-]{1,64}@[a-zA-Z0-9.\-]{1,190}\.[a-zA-Z]{2,24}$")
REGEX_PSEUDO_INTERDIT = re.compile(r'[<>"\'\\/\x00-\x1f\x7f]')


def extraire_ip_client(request: Optional[Request]) -> str:
    if not request:
        return "local"
    fwd = request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()[:64]
    if request.client and request.client.host:
        return str(request.client.host)[:64]
    return "local"


def verifier_limite_requetes(
    cle: str,
    max_essais: int,
    fenetre_secondes: int,
    message_erreur: str = "Trop de tentatives. Veuillez patienter quelques minutes avant de réessayer.",
):
    maintenant = time.monotonic()
    seuil = maintenant - fenetre_secondes
    with _RATE_LIMIT_LOCK:
        bucket = _RATE_LIMIT_BUCKETS[cle]
        while bucket and bucket[0] < seuil:
            bucket.popleft()
        if len(bucket) >= max_essais:
            raise HTTPException(status_code=429, detail=message_erreur)
        bucket.append(maintenant)


def nettoyer_texte_utilisateur(texte: Optional[str], max_len: int = 500) -> str:
    if not texte:
        return ""
    # Supprime octets nuls et caractères de contrôle invisibles (conserve sauts de ligne classiques)
    propre = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(texte))
    return propre.strip()[:max_len]


def valider_pseudo_securise(pseudo_brut: str) -> str:
    pseudo = nettoyer_texte_utilisateur(pseudo_brut, max_len=40)
    if len(pseudo) < 2 or len(pseudo) > 35:
        raise HTTPException(
            status_code=400,
            detail="Le pseudo doit contenir entre 2 et 35 caractères.",
        )
    if REGEX_PSEUDO_INTERDIT.search(pseudo):
        raise HTTPException(
            status_code=400,
            detail="Le pseudo contient des caractères non autorisés (<, >, guillemets ou slash).",
        )
    return pseudo


def valider_email_securise(email_brut: str) -> str:
    email = nettoyer_texte_utilisateur(email_brut, max_len=100).lower()
    if not REGEX_EMAIL_VALIDE.match(email):
        raise HTTPException(status_code=400, detail="Adresse email invalide.")
    return email


def est_hote_public_sur(hostname: str) -> bool:
    if not hostname:
        return False
    h = hostname.strip().lower().rstrip(".")
    if h in ("localhost", "localhost.localdomain") or h.endswith((".local", ".internal")):
        return False
    try:
        ip_obj = ipaddress.ip_address(h)
        return not (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
        )
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(h, None)
        for info in infos:
            ip_str = info[4][0]
            ip_obj = ipaddress.ip_address(ip_str)
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_multicast
                or ip_obj.is_reserved
            ):
                return False
    except Exception:
        # Si la résolution DNS échoue hors-ligne, on accepte le domaine public syntactiquement valide
        return "." in h
    return True


def valider_url_externe_sure(
    url_brute: Optional[str],
    max_len: int = 300,
    autoriser_sans_schema: bool = False,
) -> Optional[str]:
    """
    Bloque toute injection de protocole malveillant (`javascript:`, `data:`, `vbscript:`)
    ainsi que les caractères de contrôle et URLs malformées.
    """
    texte = nettoyer_texte_utilisateur(url_brute, max_len=max_len)
    if not texte:
        return None
    if re.search(r"[\s<>\"']", texte):
        raise HTTPException(
            status_code=400,
            detail="Le lien fourni contient des caractères invalides.",
        )

    lower = texte.lower()
    if lower.startswith(("javascript:", "data:", "vbscript:", "file:")):
        raise HTTPException(
            status_code=400,
            detail="Seuls les liens web sécurisés (https://) sont autorisés.",
        )

    if not lower.startswith(("http://", "https://")):
        if autoriser_sans_schema:
            texte = "https://" + texte
        else:
            raise HTTPException(
                status_code=400,
                detail="Le lien doit commencer par https:// ou http://.",
            )

    parsed = urllib.parse.urlparse(texte)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or "." not in (parsed.hostname or ""):
        raise HTTPException(status_code=400, detail="Adresse web externe invalide.")

    return texte[:max_len]


def verifier_id_token_google(credential: str) -> Dict[str, str]:
    """
    Vérifie cryptographiquement un ID Token Google côté serveur via l'endpoint officiel
    https://oauth2.googleapis.com/tokeninfo et contrôle strictement `iss`, `aud` et `email_verified`.
    """
    client_id = (os.getenv("GOOGLE_CLIENT_ID") or GOOGLE_CLIENT_ID or "").strip()
    if not client_id:
        raise HTTPException(
            status_code=503,
            detail="La connexion Google n'est pas encore configurée sur le serveur (GOOGLE_CLIENT_ID manquant dans backend/.env).",
        )

    token_brut = (credential or "").strip()
    if not token_brut or len(token_brut) > 4096:
        raise HTTPException(status_code=400, detail="Jeton d'authentification Google invalide.")

    url_verif = f"https://oauth2.googleapis.com/tokeninfo?id_token={urllib.parse.quote(token_brut, safe='')}"
    try:
        req = urllib.request.Request(url_verif, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception:
        raise HTTPException(
            status_code=401,
            detail="Jeton Google expiré ou invalide. Veuillez réessayer.",
        )

    iss = str(payload.get("iss") or "")
    aud = str(payload.get("aud") or "")
    sub = str(payload.get("sub") or "").strip()
    email = str(payload.get("email") or "").strip().lower()
    email_verifie = str(payload.get("email_verified") or "").lower() == "true"

    if iss not in ("https://accounts.google.com", "accounts.google.com"):
        raise HTTPException(status_code=401, detail="Émetteur de jeton Google non reconnu.")
    if aud != client_id:
        raise HTTPException(status_code=401, detail="Ce jeton Google n'est pas destiné à TransferExclus.")
    if not sub or not email or not email_verifie:
        raise HTTPException(
            status_code=401,
            detail="Votre compte Google doit disposer d'une adresse email vérifiée.",
        )

    nom_complet = nettoyer_texte_utilisateur(
        payload.get("given_name") or payload.get("name") or email.split("@")[0],
        max_len=35,
    )
    return {
        "sub": sub[:64],
        "email": email[:100],
        "nom": nom_complet,
    }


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
        suffixe = "".join(secrets.choice(alphabet) for _ in range(8 - len(racine)))
        candidat = f"{racine}{suffixe}"
        if len(candidat) < 6:
            candidat += "".join(secrets.choice(alphabet) for _ in range(6 - len(candidat)))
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
        if user.est_premium or user.premium_permanent or user.est_admin:
            user.est_premium = False
            user.premium_permanent = False
            user.est_admin = False
            modifie = True
        if modifie and commit:
            db.commit()
        return False

    if not user.code_parrainage:
        user.code_parrainage = generer_code_parrainage_unique(db, user.pseudo)
        modifie = True

    # Sécurité : le rôle Administrateur dépend UNIQUEMENT de la colonne `est_admin` en base
    # (aucune élévation automatique par ID ou pseudo).
    if user.est_admin and not user.premium_permanent:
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
    if utilisateur_actuel.est_invite or not utilisateur_actuel.est_admin:
        raise HTTPException(status_code=403, detail="Accès réservé aux administrateurs.")
    return utilisateur_actuel
