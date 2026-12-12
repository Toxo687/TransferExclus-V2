from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from src.admin.models import Signalement
from src.echanges.models import Echange, MessageEchange, PisteEchange
from src.plateforme.service import est_premium_actif_plateforme
from src.utilisateurs.models import Utilisateur
from src.utilisateurs.service import synchroniser_statut_premium
from src.utils import normaliser_utc


def purger_tchats_expires_sans_signalement(db: Session, delai_jours: int = 30) -> int:
    seuil = datetime.now(timezone.utc) - timedelta(days=delai_jours)
    echanges_signales_ids = {
        row[0] for row in db.query(Signalement.echange_id).filter(Signalement.echange_id.isnot(None)).all()
    }

    anciens_messages = db.query(MessageEchange).all()
    nb_supprimes = 0
    for msg in anciens_messages:
        if msg.echange_id in echanges_signales_ids:
            continue
        dt_msg = normaliser_utc(msg.date_creation)
        if dt_msg and dt_msg < seuil:
            db.delete(msg)
            nb_supprimes += 1

    if nb_supprimes > 0:
        db.commit()
    return nb_supprimes


def ajouter_message_systeme_echange(db: Session, echange_id: int, contenu: str):
    db.add(
        MessageEchange(
            echange_id=echange_id,
            auteur_id=None,
            auteur_pseudo="Suivi Salle",
            type_message="systeme",
            contenu=contenu[:600],
        )
    )


def assurer_pistes_echange_synchronisees(
    db: Session, echange: Echange
) -> Tuple[List[PisteEchange], List[PisteEchange]]:
    """
    Garantit la rétrocompatibilité entre les colonnes historiques (`piste_createur_id` / `piste_invite_id`)
    et la table multi-pistes `echanges_pistes` (jusqu'à 5 morceaux par côté).
    """
    items = (
        db.query(PisteEchange)
        .filter(PisteEchange.echange_id == echange.id)
        .order_by(PisteEchange.ordre.asc(), PisteEchange.id.asc())
        .all()
    )

    pistes_c = [it for it in items if it.role == "createur"]
    pistes_i = [it for it in items if it.role == "invite"]
    modifie = False

    if not pistes_c and echange.piste_createur_id:
        it_c = PisteEchange(
            echange_id=echange.id,
            role="createur",
            utilisateur_id=echange.createur_id,
            fichier_id=echange.piste_createur_id,
            ordre=1,
        )
        db.add(it_c)
        db.flush()
        pistes_c = [it_c]
        modifie = True

    if not pistes_i and echange.piste_invite_id and echange.invite_id:
        it_i = PisteEchange(
            echange_id=echange.id,
            role="invite",
            utilisateur_id=echange.invite_id,
            fichier_id=echange.piste_invite_id,
            ordre=1,
        )
        db.add(it_i)
        db.flush()
        pistes_i = [it_i]
        modifie = True

    premier_c = pistes_c[0].fichier_id if pistes_c else None
    premier_i = pistes_i[0].fichier_id if pistes_i else None
    if echange.piste_createur_id != premier_c:
        echange.piste_createur_id = premier_c
        modifie = True
    if echange.piste_invite_id != premier_i:
        echange.piste_invite_id = premier_i
        modifie = True

    if modifie:
        db.flush()

    return pistes_c, pistes_i


def salle_autorise_multi_pistes(db: Session, createur: Optional[Utilisateur], invite: Optional[Utilisateur]) -> bool:
    """
    Règle produit : si au moins l'un des deux participants présents dans la salle est Premium,
    le mode multi-pistes (jusqu'à 5 sons de chaque côté) est débloqué pour toute la salle.
    Lorsque le mode Premium est masqué par l'Admin, seul l'Admin garde le multi-pistes.
    """
    if not est_premium_actif_plateforme(db):
        return bool((createur and createur.est_admin) or (invite and invite.est_admin))
    prem_c = synchroniser_statut_premium(db, createur, commit=False) if createur else False
    prem_i = synchroniser_statut_premium(db, invite, commit=False) if invite else False
    return bool(prem_c or prem_i)
