import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict

from fastapi import HTTPException

from src.config import GOOGLE_CLIENT_ID
from src.validators import nettoyer_texte_utilisateur


def verifier_id_token_google(credential: str) -> Dict[str, str]:
    """
    Vérifie cryptographiquement un ID Token Google côté serveur via l'endpoint officiel
    https://oauth2.googleapis.com/tokeninfo et contrôle strictement `iss`, `aud` et `email_verified`.
    """
    client_id = GOOGLE_CLIENT_ID
    if not client_id:
        raise HTTPException(
            status_code=503,
            detail="La connexion avec Google est temporairement indisponible.",
        )

    token_brut = (credential or "").strip()
    if not token_brut or len(token_brut) > 4096:
        raise HTTPException(status_code=400, detail="Jeton d'authentification Google invalide.")

    url_verif = f"https://oauth2.googleapis.com/tokeninfo?id_token={urllib.parse.quote(token_brut, safe='')}"
    try:
        req = urllib.request.Request(url_verif, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as resp:  # nosec B310 - URL https fixe (oauth2.googleapis.com)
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
        raise HTTPException(status_code=401, detail="Ce jeton Google n'est pas destiné à TrackDeck.")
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
