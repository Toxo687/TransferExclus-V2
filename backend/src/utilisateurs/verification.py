"""
Preuve de possession des adresses email.

Règle : une adresse n'est jamais rattachée à un compte sans que son propriétaire ait saisi
un code envoyé sur CETTE adresse (inscription, changement d'email). Un compte non confirmé
ne bloque pas le vrai propriétaire de l'adresse : il est remplacé dès que celui-ci la prouve.
"""

import logging
import secrets
import string
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from src.amis.models import Amitie, BlocageUtilisateur
from src.auth.utils import pwd_context
from src.notifications.models import Notification
from src.notifications.service import creer_notification
from src.plateforme.service import est_premium_actif_plateforme
from src.utilisateurs.models import Utilisateur
from src.utils import normaliser_utc

logger = logging.getLogger(__name__)

VALIDITE_CODE_MINUTES = 30
VALIDITE_CODE_CHANGEMENT_MINUTES = 15
MAX_TENTATIVES_CODE = 5
# Un compte jamais confirmé est supprimé après ce délai (libère le pseudo et l'email squattés)
DELAI_PURGE_NON_CONFIRMES_HEURES = 48
PREFIXE_ERREUR = "EMAIL_NON_VERIFIE"


def confirmation_en_attente(user: Utilisateur) -> bool:
    return bool(user.verification_email_requise and not user.email_verifie)


# (champ du hash, champ d'expiration, champ du compteur d'erreurs)
_CHAMPS_INSCRIPTION = ("code_verification_hash", "expiration_verification", "verification_tentatives")
_CHAMPS_CHANGEMENT = ("code_changement_email_hash", "expiration_changement_email", "changement_email_tentatives")


def _generer_code(user: Utilisateur, champs: tuple[str, str, str], minutes: int) -> str:
    champ_hash, champ_exp, champ_tent = champs
    code = "".join(secrets.choice(string.digits) for _ in range(6))
    setattr(user, champ_hash, pwd_context.hash(code))
    setattr(user, champ_exp, datetime.now(timezone.utc) + timedelta(minutes=minutes))
    setattr(user, champ_tent, 0)
    return code


def _effacer_code(user: Utilisateur, champs: tuple[str, str, str]) -> None:
    champ_hash, champ_exp, champ_tent = champs
    setattr(user, champ_hash, None)
    setattr(user, champ_exp, None)
    setattr(user, champ_tent, 0)


def _verifier_code(user: Utilisateur, champs: tuple[str, str, str], code: str) -> str:
    """
    Retourne "ok", "expire", "invalide" ou "bloque" (code détruit après trop d'erreurs).
    Modifie l'état du compte : l'appelant doit valider la transaction dans tous les cas.
    """
    champ_hash, champ_exp, champ_tent = champs
    code_hache = getattr(user, champ_hash)
    exp = normaliser_utc(getattr(user, champ_exp))
    if not code_hache or not exp:
        return "expire"
    if datetime.now(timezone.utc) > exp:
        _effacer_code(user, champs)
        return "expire"
    if pwd_context.verify((code or "").strip(), code_hache):
        return "ok"
    erreurs = int(getattr(user, champ_tent) or 0) + 1
    setattr(user, champ_tent, erreurs)
    if erreurs >= MAX_TENTATIVES_CODE:
        _effacer_code(user, champs)
        return "bloque"
    return "invalide"


MESSAGES_CODE = {
    "expire": "Ce code a expiré. Demandez-en un nouveau.",
    "bloque": "Code invalidé après trop d'erreurs. Demandez un nouveau code.",
    "invalide": "Code de confirmation incorrect.",
}


def preparer_code_verification(user: Utilisateur) -> str:
    """Code d'inscription (stocké haché) ; l'appelant valide la transaction puis l'envoie."""
    return _generer_code(user, _CHAMPS_INSCRIPTION, VALIDITE_CODE_MINUTES)


def code_verification_valide(user: Utilisateur, code: str) -> str:
    return _verifier_code(user, _CHAMPS_INSCRIPTION, code)


def preparer_changement_email(user: Utilisateur, nouvel_email: str) -> str:
    """Mémorise l'adresse demandée (non appliquée) et génère le code à envoyer sur celle-ci."""
    user.email_en_attente = nouvel_email
    return _generer_code(user, _CHAMPS_CHANGEMENT, VALIDITE_CODE_CHANGEMENT_MINUTES)


def code_changement_email_valide(user: Utilisateur, code: str) -> str:
    resultat = _verifier_code(user, _CHAMPS_CHANGEMENT, code)
    if resultat in ("expire", "bloque"):
        user.email_en_attente = None
    return resultat


def annuler_changement_email(user: Utilisateur) -> None:
    user.email_en_attente = None
    _effacer_code(user, _CHAMPS_CHANGEMENT)


def supprimer_compte_non_confirme(db: Session, user: Utilisateur) -> bool:
    """
    Supprime un compte dont l'email n'a jamais été prouvé (il n'a jamais pu se connecter).
    Retourne False (sans rien casser) s'il est référencé de façon inattendue.
    """
    if not confirmation_en_attente(user):
        return False
    try:
        with db.begin_nested():
            db.query(Notification).filter(Notification.utilisateur_id == user.id).delete(synchronize_session=False)
            db.query(Amitie).filter((Amitie.demandeur_id == user.id) | (Amitie.destinataire_id == user.id)).delete(
                synchronize_session=False
            )
            db.query(BlocageUtilisateur).filter(
                (BlocageUtilisateur.bloqueur_id == user.id) | (BlocageUtilisateur.bloque_id == user.id)
            ).delete(synchronize_session=False)
            db.delete(user)
        return True
    except Exception:
        logger.warning("Compte non confirmé %s conservé : références existantes", user.id)
        return False


def liberer_email_squatte(db: Session, email: str, sauf_id: int | None = None) -> None:
    """Le vrai propriétaire prouve l'adresse : un compte non confirmé qui la détenait est supprimé."""
    from sqlalchemy import func

    requete = db.query(Utilisateur).filter(func.lower(Utilisateur.email) == email.lower())
    if sauf_id is not None:
        requete = requete.filter(Utilisateur.id != sauf_id)
    for squatteur in requete.all():
        if supprimer_compte_non_confirme(db, squatteur):
            db.flush()


def finaliser_compte_confirme(db: Session, user: Utilisateur) -> None:
    """
    Email prouvé : active le compte puis déclenche ce qui était différé jusqu'à la confirmation
    (amitié + notification du parrain, notification des admins pour une demande Artiste).
    """
    etait_en_attente = confirmation_en_attente(user)
    user.email_verifie = True
    user.verification_email_requise = False
    _effacer_code(user, _CHAMPS_INSCRIPTION)
    if not etait_en_attente:
        return

    maintenant = datetime.now(timezone.utc)
    parrain = db.query(Utilisateur).filter(Utilisateur.id == user.parrain_id).first() if user.parrain_id else None
    if parrain and not parrain.en_quarantaine:
        blocage = (
            db.query(BlocageUtilisateur)
            .filter(
                ((BlocageUtilisateur.bloqueur_id == parrain.id) & (BlocageUtilisateur.bloque_id == user.id))
                | ((BlocageUtilisateur.bloqueur_id == user.id) & (BlocageUtilisateur.bloque_id == parrain.id))
            )
            .first()
        )
        deja_amis = (
            db.query(Amitie)
            .filter(
                ((Amitie.demandeur_id == parrain.id) & (Amitie.destinataire_id == user.id))
                | ((Amitie.demandeur_id == user.id) & (Amitie.destinataire_id == parrain.id))
            )
            .first()
        )
        if not blocage and not deja_amis:
            db.add(
                Amitie(
                    demandeur_id=parrain.id,
                    destinataire_id=user.id,
                    statut="acceptee",
                    date_acceptation=maintenant,
                )
            )
        message = (
            f"{user.pseudo} a rejoint TrackDeck grâce à votre lien ! Vous êtes désormais amis et son premier échange comptera pour vos 7 jours de Premium offerts."
            if est_premium_actif_plateforme(db)
            else f"{user.pseudo} a rejoint TrackDeck grâce à votre lien ! Vous êtes désormais amis."
        )
        creer_notification(db, parrain.id, "Nouvel ami inscrit via votre lien", message, "/amis")

    if user.statut_demande_artiste == "en_attente":
        for adm in db.query(Utilisateur).filter(Utilisateur.est_admin == True).all():  # noqa: E712
            if adm.id != user.id:
                creer_notification(
                    db,
                    adm.id,
                    "Nouvelle demande Artiste Vérifié",
                    f"{user.pseudo} a coché « Je suis artiste » à l'inscription et attend votre validation.",
                    "/admin",
                )


def purger_comptes_non_confirmes(db: Session, delai_heures: int = DELAI_PURGE_NON_CONFIRMES_HEURES) -> int:
    """Supprime les comptes jamais confirmés (ils n'ont jamais pu se connecter, donc aucune donnée liée)."""
    seuil = datetime.now(timezone.utc) - timedelta(hours=delai_heures)
    candidats = (
        db.query(Utilisateur)
        .filter(
            Utilisateur.verification_email_requise == True,  # noqa: E712
            Utilisateur.email_verifie == False,  # noqa: E712
        )
        .all()
    )
    nb = 0
    for user in candidats:
        cree = normaliser_utc(user.date_creation)
        if cree and cree <= seuil and supprimer_compte_non_confirme(db, user):
            nb += 1
    db.commit()
    return nb
