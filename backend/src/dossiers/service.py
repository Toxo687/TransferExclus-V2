from typing import Dict, List

from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.dossiers.models import DossierBibliotheque, DossierPiste
from src.utilisateurs.models import Utilisateur


def verifier_compte_membre(utilisateur: Utilisateur):
    if utilisateur.est_invite:
        raise HTTPException(
            status_code=403,
            detail="Créez un compte gratuit pour organiser votre bibliothèque en dossiers.",
        )


def charger_map_dossiers_par_entree(db: Session, utilisateur_id: int) -> Dict[int, List[int]]:
    lignes = (
        db.query(DossierPiste.entree_bibliotheque_id, DossierPiste.dossier_id)
        .join(
            DossierBibliotheque,
            DossierBibliotheque.id == DossierPiste.dossier_id,
        )
        .filter(DossierBibliotheque.utilisateur_id == utilisateur_id)
        .all()
    )
    resultat: Dict[int, List[int]] = {}
    for entree_id, dossier_id in lignes:
        resultat.setdefault(entree_id, []).append(dossier_id)
    return resultat
