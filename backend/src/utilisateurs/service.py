import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from src.admin.models import Signalement
from src.auth.utils import creer_jeton_session
from src.bibliotheque import storage
from src.bibliotheque.models import EntreeBibliotheque, FichierAudio
from src.communaute.models import PropositionQuete, Quete
from src.echanges.models import Echange
from src.notifications.models import Notification
from src.notifications.service import creer_notification
from src.plateforme.service import est_premium_actif_plateforme
from src.transferts.models import Transfert
from src.utilisateurs.constants import JOURS_OFFERTS_PAR_PALIER, PALIER_AMIS_PARRAINAGE
from src.utilisateurs.models import Utilisateur
from src.utils import normaliser_utc


def generer_code_parrainage_unique(db: Session, pseudo: str = "") -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    racine = re.sub(r"[^A-Z0-9]", "", (pseudo or "").upper())[:4]
    for _ in range(25):
        suffixe = "".join(secrets.choice(alphabet) for _ in range(8 - len(racine)))
        candidat = f"{racine}{suffixe}"
        if len(candidat) < 6:
            candidat += "".join(secrets.choice(alphabet) for _ in range(6 - len(candidat)))
        existe = db.query(Utilisateur).filter(Utilisateur.code_parrainage == candidat).first()
        if not existe:
            return candidat
    return uuid.uuid4().hex[:8].upper()


def synchroniser_statut_premium(db: Session, user: Optional[Utilisateur], commit: bool = False) -> bool:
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

    actif = bool(user.est_admin or user.est_artiste or user.premium_permanent or premium_temporaire_actif)
    if bool(user.est_premium) != actif:
        user.est_premium = actif
        modifie = True

    if modifie and commit:
        db.commit()
    return actif


def calculer_jours_premium_restants(user: Optional[Utilisateur]) -> Optional[int]:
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
    user = db.query(Utilisateur).filter(Utilisateur.id == user_id).first()
    if not user:
        return 0

    admins_ids = {r.id for r in db.query(Utilisateur).filter(Utilisateur.est_admin == True).all()}

    salles_terminees = (
        db.query(Echange)
        .filter(
            Echange.statut == "termine",
            (Echange.createur_id == user_id) | (Echange.invite_id == user_id),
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
        db.query(PropositionQuete)
        .join(Quete, Quete.id == PropositionQuete.quete_id)
        .filter(
            PropositionQuete.statut == "acceptee",
            (Quete.createur_id == user_id) | (PropositionQuete.repondant_id == user_id),
        )
        .count()
    )

    return nb_salles + nb_recherches


def verifier_et_recompenser_parrainage_utilisateur(db: Session, utilisateur: Optional[Utilisateur]):
    if not est_premium_actif_plateforme(db):
        return
    if not utilisateur or utilisateur.est_invite or utilisateur.en_quarantaine:
        return
    if not utilisateur.parrain_id or utilisateur.parrainage_valide:
        return
    if utilisateur.parrain_id == utilisateur.id:
        return

    parrain = db.query(Utilisateur).filter(Utilisateur.id == utilisateur.parrain_id).first()
    if not parrain or parrain.est_invite or parrain.en_quarantaine:
        return

    utilisateur.parrainage_valide = True
    db.flush()

    nb_valides = (
        db.query(Utilisateur)
        .filter(
            Utilisateur.parrain_id == parrain.id,
            Utilisateur.parrainage_valide == True,
            Utilisateur.est_invite == False,
            Utilisateur.en_quarantaine == False,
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
        point_depart = exp_actuelle if (exp_actuelle and exp_actuelle > maintenant) else maintenant
        parrain.premium_jusqu_au = point_depart + timedelta(days=jours_gagnes)
        parrain.est_premium = True

        creer_notification(
            db=db,
            utilisateur_id=parrain.id,
            titre=f"{jours_gagnes} jours de Premium offerts",
            message=(
                f"{utilisateur.pseudo} vient de terminer son premier échange ! "
                f"Vos {PALIER_AMIS_PARRAINAGE} amis invités sont validés : vous bénéficiez de {jours_gagnes} jours de TrackDeck Premium offerts."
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


def purger_invites_ephemeres_inactifs(db: Session, delai_heures: int = 24) -> int:
    """
    Nettoie les sessions Invité temporaires expirées (> 24h) qui n'ont aucun échange ni signalement
    et purge leurs fichiers audio orphelins du disque (anti-saturation disque et pool Invité).
    """
    seuil = datetime.now(timezone.utc) - timedelta(hours=delai_heures)
    invites = (
        db.query(Utilisateur)
        .filter(
            Utilisateur.est_invite == True,
            Utilisateur.est_admin == False,
        )
        .all()
    )
    nb_purges = 0
    for inv in invites:
        dt_crea = normaliser_utc(inv.date_creation)
        if not dt_crea or dt_crea > seuil:
            continue
        if (inv.pseudo or "").startswith("CompteSupprimé_"):
            continue
        a_refs = (
            db.query(Echange).filter((Echange.createur_id == inv.id) | (Echange.invite_id == inv.id)).count() > 0
            or db.query(Signalement)
            .filter((Signalement.plaignant_id == inv.id) | (Signalement.accuse_id == inv.id))
            .count()
            > 0
        )
        if a_refs:
            continue

        fids = set()
        for ent in db.query(EntreeBibliotheque).filter(EntreeBibliotheque.utilisateur_id == inv.id).all():
            fids.add(ent.fichier_id)
            db.delete(ent)
        for tr in db.query(Transfert).filter(Transfert.createur_id == inv.id).all():
            fids.add(tr.piste_id)
            db.delete(tr)
        db.query(Notification).filter(Notification.utilisateur_id == inv.id).delete()
        db.query(FichierAudio).filter(FichierAudio.premier_uploadeur_id == inv.id).update(
            {"premier_uploadeur_id": None}
        )
        db.flush()
        for fid in fids:
            storage.compter_references_et_purger_si_orphelin(db, fid)
        db.delete(inv)
        nb_purges += 1

    if nb_purges > 0:
        db.commit()
    return nb_purges


def construire_reponse_session_jwt(db: Session, db_user: Utilisateur, nouveau_compte: bool = False):
    synchroniser_statut_premium(db, db_user, commit=True)
    token = creer_jeton_session(db_user, duree_minutes=1440)
    return {
        "besoin_finalisation": False,
        "nouveau_compte": nouveau_compte,
        "access_token": token,
        "token_type": "bearer",
        "pseudo": db_user.pseudo,
        "est_admin": bool(db_user.est_admin),
        "est_premium": bool(db_user.est_premium),
        "est_artiste": bool(db_user.est_artiste),
        "code_parrainage": db_user.code_parrainage or "",
        "statut_demande_artiste": db_user.statut_demande_artiste or "aucune",
    }


def generer_pseudo_suggere_libre(db: Session, base_brute: str) -> str:
    import re as _re

    propre = _re.sub(r"[^a-zA-Z0-9_\- ]", "", (base_brute or "")).strip()[:24]
    if len(propre) < 2:
        propre = "DJ"
    candidat = propre
    for i in range(1, 50):
        existe = db.query(Utilisateur).filter(func.lower(Utilisateur.pseudo) == candidat.lower()).first()
        if not existe:
            return candidat
        candidat = f"{propre[:20]}_{secrets.randbelow(900) + 100}"
    return f"DJ_{uuid.uuid4().hex[:6]}"
