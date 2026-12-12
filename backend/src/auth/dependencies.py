from typing import Optional

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from src.auth.utils import decoder_jeton
from src.database import get_db
from src.plateforme.service import est_premium_actif_plateforme
from src.utilisateurs.models import Utilisateur
from src.utilisateurs.service import synchroniser_statut_premium

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/utilisateurs/connexion")


def _charger_utilisateur_depuis_payload_session(payload: dict, db: Session) -> Optional[Utilisateur]:
    if payload.get("typ") == "media":
        return None
    uid = payload.get("sub")
    if not uid or not str(uid).isdigit():
        return None
    user = db.query(Utilisateur).filter(Utilisateur.id == int(uid)).first()
    if not user or user.en_quarantaine:
        return None
    token_tv = int(payload.get("tv", 1) or 1)
    user_tv = int(getattr(user, "token_version", 1) or 1)
    if token_tv != user_tv:
        return None
    return user


def verifier_appelant_media(
    request: Request,
    db: Session,
    scope: str,
    resource_id: str,
    media_token: Optional[str] = None,
) -> Optional[Utilisateur]:
    """
    Authentifie un flux audio (<audio src>) soit via l'en-tête `Authorization: Bearer <session_jwt>`,
    soit via un jeton média éphémère `?mt=<media_token>` strictement scopé à `(scope, resource_id)`.
    Refuse tout JWT de session complet passé en paramètre d'URL.
    """
    auth_header = request.headers.get("authorization") or request.headers.get("Authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        brut = auth_header.split(" ", 1)[1].strip()
        try:
            payload = decoder_jeton(brut)
            return _charger_utilisateur_depuis_payload_session(payload, db)
        except Exception:
            return None

    if media_token:
        try:
            payload = decoder_jeton(media_token.strip())
            if payload.get("typ") != "media":
                return None
            if payload.get("scp") != scope or str(payload.get("rid")) != str(resource_id):
                return None
            uid = payload.get("sub")
            if not uid:
                return None
            user = db.query(Utilisateur).filter(Utilisateur.id == int(uid)).first()
            if not user or user.en_quarantaine:
                return None
            if int(payload.get("tv", 1) or 1) != int(getattr(user, "token_version", 1) or 1):
                return None
            return user
        except Exception:
            return None

    return None


def obtenir_utilisateur_optionnel(
    request: Request,
    db: Session,
    token_query: Optional[str] = None,
) -> Optional[Utilisateur]:
    brut = None
    auth_header = request.headers.get("authorization") or request.headers.get("Authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        brut = auth_header.split(" ", 1)[1].strip()
    if not brut:
        return None
    try:
        payload = decoder_jeton(brut)
        return _charger_utilisateur_depuis_payload_session(payload, db)
    except Exception:
        return None


def get_utilisateur_actuel(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    try:
        payload = decoder_jeton(token)
        if payload.get("typ") == "media":
            raise HTTPException(status_code=401, detail="Jeton média non autorisé sur l'API.")
        user_id = payload.get("sub")
        if user_id is None or not str(user_id).isdigit():
            raise HTTPException(status_code=401, detail="Passeport invalide.")
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Passeport expiré ou corrompu.")

    user = db.query(Utilisateur).filter(Utilisateur.id == int(user_id)).first()
    if user is None:
        raise HTTPException(status_code=401, detail="Utilisateur introuvable.")

    token_tv = int(payload.get("tv", 1) or 1)
    user_tv = int(getattr(user, "token_version", 1) or 1)
    if token_tv != user_tv:
        raise HTTPException(
            status_code=401,
            detail="Votre session a été révoquée suite à une mise à jour de sécurité. Veuillez vous reconnecter.",
        )

    if user.en_quarantaine:
        raise HTTPException(
            status_code=403,
            detail="Votre compte a été placé en quarantaine par un administrateur.",
        )

    synchroniser_statut_premium(db, user, commit=True)
    return user


def get_premium_actuel(
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    if not est_premium_actif_plateforme(db) and not utilisateur_actuel.est_admin:
        raise HTTPException(
            status_code=403,
            detail="PREMIUM_DESACTIVE: Cette fonctionnalité sera bientôt disponible sur TrackDeck.",
        )
    est_prem = synchroniser_statut_premium(db, utilisateur_actuel, commit=True)
    if utilisateur_actuel.est_invite or not est_prem:
        raise HTTPException(
            status_code=403,
            detail="Cette fonctionnalité fait partie des avantages TrackDeck Premium.",
        )
    return utilisateur_actuel


def get_artiste_actuel(
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
):
    if utilisateur_actuel.est_invite or not utilisateur_actuel.est_artiste:
        raise HTTPException(
            status_code=403,
            detail="Cet espace est réservé aux comptes Artistes Vérifiés.",
        )
    return utilisateur_actuel


def get_admin_actuel(
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
):
    if utilisateur_actuel.est_invite or not utilisateur_actuel.est_admin:
        raise HTTPException(status_code=403, detail="Accès réservé aux administrateurs.")
    return utilisateur_actuel
