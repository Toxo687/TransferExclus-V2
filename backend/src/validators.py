import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

from fastapi import HTTPException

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

# Reconnaît une URL interne collée depuis le bouton « Copier le lien » de TrackDeck (/e/CODE ou /t/CODE)
REGEX_URL_INTERNE_TE = re.compile(r"(?:https?://[^\s/]+)?/(e|t)/([A-Za-z0-9]{6,12})\b")


def contient_lien_ou_contact_externe(texte: str) -> bool:
    return bool(REGEX_LIENS_INTERDITS.search(texte or ""))


REGEX_EMAIL_VALIDE = re.compile(r"^[a-zA-Z0-9._%+\-]{1,64}@[a-zA-Z0-9.\-]{1,190}\.[a-zA-Z]{2,24}$")
REGEX_PSEUDO_INTERDIT = re.compile(r'[<>"\'\\/\x00-\x1f\x7f]')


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
