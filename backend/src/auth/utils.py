from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from fastapi import HTTPException
from passlib.context import CryptContext

from src.config import ALGORITHM, SECRET_KEY
from src.utilisateurs.models import Utilisateur

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def valider_mot_de_passe_nouveau(mot_de_passe: Optional[str]) -> str:
    """
    Valide un nouveau mot de passe :
    - Minimum 8 caractères (robustesse).
    - Maximum 72 octets UTF-8 (limite stricte de bcrypt, évite toute troncature silencieuse).
    """
    mdp = str(mot_de_passe or "")
    if len(mdp) < 8:
        raise HTTPException(
            status_code=400,
            detail="Le mot de passe doit contenir au moins 8 caractères.",
        )
    if len(mdp.encode("utf-8")) > 72:
        raise HTTPException(
            status_code=400,
            detail="Le mot de passe ne doit pas dépasser 72 caractères.",
        )
    return mdp


# ==========================================
# DÉPENDANCES D'AUTHENTIFICATION & JETONS MÉDIA ÉPHÉMÈRES
# ==========================================


def creer_jeton_session(user: Utilisateur, duree_minutes: int = 1440) -> str:
    expiration = datetime.now(timezone.utc) + timedelta(minutes=duree_minutes)
    donnees_token = {
        "sub": str(user.id),
        "typ": "session",
        "tv": int(getattr(user, "token_version", 1) or 1),
        "pseudo": user.pseudo,
        "est_admin": bool(user.est_admin),
        "est_invite": bool(user.est_invite),
        "est_premium": bool(user.est_premium),
        "est_artiste": bool(user.est_artiste),
        "iat": datetime.now(timezone.utc),
        "exp": expiration,
    }
    return jwt.encode(donnees_token, SECRET_KEY, algorithm=ALGORITHM)


def creer_jeton_media(
    user: Utilisateur,
    scope: str,
    resource_id: str,
    ttl_seconds: int = 300,
) -> str:
    """
    Émet un jeton éphémère (5 min max) strictement scopé à UNE ressource audio.
    Inutilisable sur les routes d'API REST : évite d'exposer le JWT de session/Admin dans les URL.
    """
    expiration = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)
    payload = {
        "sub": str(user.id),
        "typ": "media",
        "tv": int(getattr(user, "token_version", 1) or 1),
        "scp": scope,
        "rid": str(resource_id),
        "iat": datetime.now(timezone.utc),
        "exp": expiration,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decoder_jeton(brut: str) -> dict:
    """Décode un JWT signé par TrackDeck (algorithme figé, `exp` et `sub` obligatoires)."""
    return jwt.decode(
        brut,
        SECRET_KEY,
        algorithms=[ALGORITHM],
        options={"require": ["exp", "sub"]},
        leeway=10,
    )


# Hash factice : `verify` est exécuté même si le compte n'existe pas (temps de réponse constant)
_HASH_FACTICE = pwd_context.hash("trackdeck-anti-enumeration")


def verifier_mot_de_passe(mot_de_passe: Optional[str], hash_stocke: Optional[str]) -> bool:
    if not hash_stocke:
        pwd_context.verify("x", _HASH_FACTICE)
        return False
    try:
        return pwd_context.verify(mot_de_passe or "", hash_stocke)
    except (ValueError, TypeError):
        return False
