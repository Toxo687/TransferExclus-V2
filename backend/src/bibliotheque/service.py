import os

from sqlalchemy.orm import Session

from src.artistes.models import LivraisonArtisteLien
from src.bibliotheque.models import EntreeBibliotheque
from src.dossiers.models import DossierPiste
from src.echanges.models import Echange, PisteEchange
from src.transferts.models import Transfert


def determiner_mime_audio(chemin: str) -> str:
    ext = os.path.splitext(chemin or "")[1].lower()
    if ext == ".wav":
        return "audio/wav"
    if ext == ".flac":
        return "audio/flac"
    if ext == ".m4a":
        return "audio/mp4"
    if ext == ".aac":
        return "audio/aac"
    return "audio/mpeg"


def retirer_entree_bibliotheque_proprement(
    db: Session,
    utilisateur_id: int,
    entree: EntreeBibliotheque,
) -> int:
    """
    Retire une entrée de la bibliothèque de l'utilisateur ET de tous ses dossiers manuels,
    puis nettoie ses liens de transfert ou dépôts en salles d'échange non terminées.
    Retourne `fichier_id` afin de vérifier ensuite si le fichier physique est devenu orphelin.
    """
    fichier_id = entree.fichier_id

    db.query(DossierPiste).filter(DossierPiste.entree_bibliotheque_id == entree.id).delete(synchronize_session=False)

    db.query(Transfert).filter(
        Transfert.createur_id == utilisateur_id,
        Transfert.piste_id == fichier_id,
    ).delete(synchronize_session=False)

    db.query(LivraisonArtisteLien).filter(
        LivraisonArtisteLien.artiste_id == utilisateur_id,
        LivraisonArtisteLien.fichier_id == fichier_id,
    ).delete(synchronize_session=False)

    salles_touchees_ids = {
        r.echange_id
        for r in db.query(PisteEchange)
        .join(Echange, Echange.id == PisteEchange.echange_id)
        .filter(
            Echange.statut != "termine",
            PisteEchange.utilisateur_id == utilisateur_id,
            PisteEchange.fichier_id == fichier_id,
        )
        .all()
    }
    if salles_touchees_ids:
        db.query(PisteEchange).filter(
            PisteEchange.echange_id.in_(salles_touchees_ids),
            PisteEchange.utilisateur_id == utilisateur_id,
            PisteEchange.fichier_id == fichier_id,
        ).delete(synchronize_session=False)
        db.query(Echange).filter(Echange.id.in_(salles_touchees_ids)).update(
            {"validation_createur": False, "validation_invite": False},
            synchronize_session=False,
        )

    db.query(Echange).filter(
        Echange.statut != "termine",
        Echange.createur_id == utilisateur_id,
        Echange.piste_createur_id == fichier_id,
    ).update(
        {"piste_createur_id": None, "validation_createur": False, "validation_invite": False},
        synchronize_session=False,
    )

    db.query(Echange).filter(
        Echange.statut != "termine",
        Echange.invite_id == utilisateur_id,
        Echange.piste_invite_id == fichier_id,
    ).update(
        {"piste_invite_id": None, "validation_createur": False, "validation_invite": False},
        synchronize_session=False,
    )

    db.delete(entree)
    db.flush()
    return fichier_id
