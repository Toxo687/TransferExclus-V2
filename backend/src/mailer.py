import logging
import smtplib
import ssl
import threading
from email.message import EmailMessage

from src.config import settings

logger = logging.getLogger(__name__)


def _envoyer(msg: EmailMessage) -> None:
    contexte = ssl.create_default_context()
    mot_de_passe = settings.SMTP_PASSWORD.get_secret_value()
    try:
        if settings.SMTP_PORT == 465:
            with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15, context=contexte) as serveur:
                serveur.login(settings.SMTP_USER, mot_de_passe)
                serveur.send_message(msg)
        else:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as serveur:
                if settings.SMTP_STARTTLS:
                    serveur.starttls(context=contexte)
                serveur.login(settings.SMTP_USER, mot_de_passe)
                serveur.send_message(msg)
    except Exception:
        logger.exception("Échec d'envoi d'email SMTP")


def envoyer_email_reset_si_configure(destinataire: str, pseudo: str, code: str) -> bool:
    """
    Envoie le code de réinitialisation. L'envoi SMTP se fait dans un thread séparé :
    la réponse HTTP a ainsi la même durée que le compte existe ou non (anti-énumération par timing).
    """
    if not settings.smtp_configure:
        # N'affiche le code en console qu'en développement (jamais en production)
        if not settings.is_production:
            logger.warning(
                "[DEV - RÉINITIALISATION MOT DE PASSE] Compte %s (%s) — code valable 15 min : %s",
                pseudo,
                destinataire,
                code,
            )
        return False

    msg = EmailMessage()
    msg["Subject"] = "TrackDeck — Votre code de réinitialisation"
    msg["From"] = settings.SMTP_FROM or settings.SMTP_USER
    msg["To"] = destinataire
    msg.set_content(
        f"Bonjour {pseudo},\n\n"
        f"Voici votre code de réinitialisation TrackDeck (valable 15 minutes) :\n\n"
        f"    {code}\n\n"
        f"Si vous n'êtes pas à l'origine de cette demande, ignorez simplement cet email."
    )
    threading.Thread(target=_envoyer, args=(msg,), daemon=True).start()
    return True
