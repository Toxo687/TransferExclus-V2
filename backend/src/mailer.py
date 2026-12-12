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


def _envoyer_code(destinataire: str, pseudo: str, code: str, sujet: str, corps: str, libelle_dev: str) -> bool:
    """
    Envoie un code par email. L'envoi SMTP se fait dans un thread séparé : la réponse HTTP a ainsi
    la même durée que le compte existe ou non (anti-énumération par timing).
    Sans SMTP : le code n'est affiché dans les journaux qu'en développement/tests, jamais en production.
    """
    if not settings.smtp_configure:
        if not settings.is_production:
            logger.warning("[DEV - %s] Compte %s (%s) — code : %s", libelle_dev, pseudo, destinataire, code)
        return False

    msg = EmailMessage()
    msg["Subject"] = sujet
    msg["From"] = settings.SMTP_FROM or settings.SMTP_USER
    msg["To"] = destinataire
    msg.set_content(corps)
    threading.Thread(target=_envoyer, args=(msg,), daemon=True).start()
    return True


def envoyer_email_reset_si_configure(destinataire: str, pseudo: str, code: str) -> bool:
    return _envoyer_code(
        destinataire,
        pseudo,
        code,
        sujet="TrackDeck — Votre code de réinitialisation",
        corps=(
            f"Bonjour {pseudo},\n\n"
            f"Voici votre code de réinitialisation TrackDeck (valable 15 minutes) :\n\n"
            f"    {code}\n\n"
            f"Si vous n'êtes pas à l'origine de cette demande, ignorez simplement cet email."
        ),
        libelle_dev="RÉINITIALISATION MOT DE PASSE",
    )


def envoyer_email_verification_si_configure(destinataire: str, pseudo: str, code: str, validite_minutes: int) -> bool:
    return _envoyer_code(
        destinataire,
        pseudo,
        code,
        sujet="TrackDeck — Confirmez votre adresse email",
        corps=(
            f"Bonjour {pseudo},\n\n"
            f"Bienvenue sur TrackDeck ! Pour activer votre compte, saisissez ce code de confirmation "
            f"(valable {validite_minutes} minutes) :\n\n"
            f"    {code}\n\n"
            f"Si vous n'avez pas créé de compte TrackDeck, ignorez simplement cet email : "
            f"le compte non confirmé sera supprimé automatiquement."
        ),
        libelle_dev="CONFIRMATION EMAIL",
    )


def envoyer_email_changement_si_configure(destinataire: str, pseudo: str, code: str, validite_minutes: int) -> bool:
    """Code envoyé à la NOUVELLE adresse : seul son propriétaire peut valider le changement."""
    return _envoyer_code(
        destinataire,
        pseudo,
        code,
        sujet="TrackDeck — Confirmez votre nouvelle adresse email",
        corps=(
            f"Bonjour {pseudo},\n\n"
            f"Une demande de changement d'adresse email vers celle-ci a été faite sur votre compte TrackDeck. "
            f"Pour la confirmer, saisissez ce code (valable {validite_minutes} minutes) :\n\n"
            f"    {code}\n\n"
            f"Si vous n'êtes pas à l'origine de cette demande, ignorez cet email : "
            f"sans ce code, votre adresse ne peut pas être rattachée à ce compte."
        ),
        libelle_dev="CHANGEMENT D'EMAIL",
    )


def envoyer_avis_email_modifie(ancienne_adresse: str, pseudo: str, nouvelle_adresse: str) -> bool:
    """Avis de sécurité envoyé à l'ANCIENNE adresse une fois le changement appliqué."""
    if not settings.smtp_configure:
        if not settings.is_production:
            logger.warning("[DEV - AVIS CHANGEMENT EMAIL] %s : %s -> %s", pseudo, ancienne_adresse, nouvelle_adresse)
        return False
    local, _, domaine = nouvelle_adresse.partition("@")
    masquee = f"{local[:2]}***@{domaine}" if domaine else "***"
    msg = EmailMessage()
    msg["Subject"] = "TrackDeck — L'adresse email de votre compte a été modifiée"
    msg["From"] = settings.SMTP_FROM or settings.SMTP_USER
    msg["To"] = ancienne_adresse
    msg.set_content(
        f"Bonjour {pseudo},\n\n"
        f"L'adresse email de votre compte TrackDeck vient d'être remplacée par {masquee}. "
        f"Toutes les sessions ouvertes ont été déconnectées.\n\n"
        f"Si vous n'êtes pas à l'origine de ce changement, contactez immédiatement le support "
        f"en répondant à cet email."
    )
    threading.Thread(target=_envoyer, args=(msg,), daemon=True).start()
    return True
