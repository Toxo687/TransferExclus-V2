from typing import Dict, List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

import core
import models
import schemas
import storage
from database import get_db

router = APIRouter()


def verifier_compte_membre(utilisateur: models.Utilisateur):
    if utilisateur.est_invite:
        raise HTTPException(
            status_code=403,
            detail="Créez un compte gratuit pour organiser votre bibliothèque en dossiers.",
        )


def charger_map_dossiers_par_entree(db: Session, utilisateur_id: int) -> Dict[int, List[int]]:
    lignes = (
        db.query(models.DossierPiste.entree_bibliotheque_id, models.DossierPiste.dossier_id)
        .join(
            models.DossierBibliotheque,
            models.DossierBibliotheque.id == models.DossierPiste.dossier_id,
        )
        .filter(models.DossierBibliotheque.utilisateur_id == utilisateur_id)
        .all()
    )
    resultat: Dict[int, List[int]] = {}
    for entree_id, dossier_id in lignes:
        resultat.setdefault(entree_id, []).append(dossier_id)
    return resultat


@router.get("/api/dossiers")
def lister_mes_dossiers(
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    if utilisateur_actuel.est_invite:
        return []

    dossiers = (
        db.query(models.DossierBibliotheque)
        .filter(models.DossierBibliotheque.utilisateur_id == utilisateur_actuel.id)
        .order_by(models.DossierBibliotheque.date_creation.asc(), models.DossierBibliotheque.id.asc())
        .all()
    )
    if not dossiers:
        return []

    compteurs = dict(
        db.query(models.DossierPiste.dossier_id, func.count(models.EntreeBibliotheque.id))
        .join(
            models.EntreeBibliotheque,
            models.EntreeBibliotheque.id == models.DossierPiste.entree_bibliotheque_id,
        )
        .join(
            models.FichierAudio,
            models.FichierAudio.id == models.EntreeBibliotheque.fichier_id,
        )
        .filter(models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id)
        .group_by(models.DossierPiste.dossier_id)
        .all()
    )

    return [
        {
            "id": d.id,
            "nom": d.nom,
            "nb_pistes": int(compteurs.get(d.id, 0)),
            "date_creation": d.date_creation,
        }
        for d in dossiers
    ]


@router.post("/api/dossiers")
def creer_dossier(
    donnees: schemas.DossierCreateUpdate,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    verifier_compte_membre(utilisateur_actuel)
    nom_propre = (donnees.nom or "").strip()
    if not nom_propre:
        raise HTTPException(status_code=400, detail="Veuillez donner un nom au dossier.")
    if len(nom_propre) > 60:
        raise HTTPException(
            status_code=400, detail="Le nom du dossier ne doit pas dépasser 60 caractères."
        )

    doublon = (
        db.query(models.DossierBibliotheque)
        .filter(
            models.DossierBibliotheque.utilisateur_id == utilisateur_actuel.id,
            func.lower(models.DossierBibliotheque.nom) == nom_propre.lower(),
        )
        .first()
    )
    if doublon:
        raise HTTPException(
            status_code=409, detail="Vous avez déjà un dossier portant ce nom."
        )

    nouveau = models.DossierBibliotheque(
        utilisateur_id=utilisateur_actuel.id,
        nom=nom_propre,
    )
    db.add(nouveau)
    db.commit()
    db.refresh(nouveau)
    return {
        "id": nouveau.id,
        "nom": nouveau.nom,
        "nb_pistes": 0,
        "date_creation": nouveau.date_creation,
    }


@router.put("/api/dossiers/{dossier_id}")
def renommer_dossier(
    dossier_id: int,
    donnees: schemas.DossierCreateUpdate,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    verifier_compte_membre(utilisateur_actuel)
    dossier = (
        db.query(models.DossierBibliotheque)
        .filter(
            models.DossierBibliotheque.id == dossier_id,
            models.DossierBibliotheque.utilisateur_id == utilisateur_actuel.id,
        )
        .first()
    )
    if not dossier:
        raise HTTPException(status_code=404, detail="Dossier introuvable.")

    nom_propre = (donnees.nom or "").strip()
    if not nom_propre:
        raise HTTPException(status_code=400, detail="Veuillez saisir un nom valide.")
    if len(nom_propre) > 60:
        raise HTTPException(
            status_code=400, detail="Le nom du dossier ne doit pas dépasser 60 caractères."
        )

    doublon = (
        db.query(models.DossierBibliotheque)
        .filter(
            models.DossierBibliotheque.utilisateur_id == utilisateur_actuel.id,
            models.DossierBibliotheque.id != dossier.id,
            func.lower(models.DossierBibliotheque.nom) == nom_propre.lower(),
        )
        .first()
    )
    if doublon:
        raise HTTPException(
            status_code=409, detail="Un autre de vos dossiers porte déjà ce nom."
        )

    dossier.nom = nom_propre
    db.commit()
    return {"statut": "succès", "id": dossier.id, "nom": dossier.nom}


@router.delete("/api/dossiers/{dossier_id}")
def supprimer_dossier(
    dossier_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    """
    Supprime uniquement le dossier et ses associations internes.
    Ne supprime JAMAIS aucun fichier audio ni aucune entrée de la bibliothèque globale.
    """
    verifier_compte_membre(utilisateur_actuel)
    dossier = (
        db.query(models.DossierBibliotheque)
        .filter(
            models.DossierBibliotheque.id == dossier_id,
            models.DossierBibliotheque.utilisateur_id == utilisateur_actuel.id,
        )
        .first()
    )
    if not dossier:
        raise HTTPException(status_code=404, detail="Dossier introuvable.")

    db.query(models.DossierPiste).filter(
        models.DossierPiste.dossier_id == dossier.id
    ).delete(synchronize_session=False)
    db.delete(dossier)
    db.commit()
    return {
        "statut": "succès",
        "message": "Dossier supprimé. Vos musiques restent intactes dans votre bibliothèque.",
    }


@router.get("/api/dossiers/{dossier_id}/pistes", response_model=List[schemas.PisteResponse])
def lister_pistes_du_dossier(
    dossier_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    verifier_compte_membre(utilisateur_actuel)
    dossier = (
        db.query(models.DossierBibliotheque)
        .filter(
            models.DossierBibliotheque.id == dossier_id,
            models.DossierBibliotheque.utilisateur_id == utilisateur_actuel.id,
        )
        .first()
    )
    if not dossier:
        raise HTTPException(status_code=404, detail="Dossier introuvable.")

    est_prem = core.synchroniser_statut_premium(db, utilisateur_actuel, commit=False)
    map_dossiers = charger_map_dossiers_par_entree(db, utilisateur_actuel.id)

    lignes = (
        db.query(models.EntreeBibliotheque, models.FichierAudio)
        .join(
            models.DossierPiste,
            models.DossierPiste.entree_bibliotheque_id == models.EntreeBibliotheque.id,
        )
        .join(
            models.FichierAudio,
            models.FichierAudio.id == models.EntreeBibliotheque.fichier_id,
        )
        .filter(
            models.DossierPiste.dossier_id == dossier.id,
            models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id,
        )
        .order_by(models.DossierPiste.date_ajout.desc(), models.DossierPiste.id.desc())
        .all()
    )

    cache_artistes = {}
    sortie = []
    for entree, fich in lignes:
        yt_visible = bool(est_prem and fich.youtube_detecte)
        sortie.append(
            {
                "id": entree.id,
                "fichier_id": fich.id,
                "nom_fichier": entree.nom_affiche or fich.nom_original,
                "taille_mo": round((fich.taille_octets or 0) / (1024 * 1024), 2),
                "visibilite": entree.visibilite,
                "est_public": bool(entree.est_public),
                "echange_autorise": bool(entree.echange_autorise),
                "artiste_certifie_pseudo": storage.obtenir_pseudo_artiste_certifie(
                    db, fich, cache_artistes
                ),
                "verrouille_par_artiste": core.est_verrouille_pour_utilisateur(fich, utilisateur_actuel),
                "est_proprietaire_artiste": bool(
                    fich.artiste_certifie_id and fich.artiste_certifie_id == utilisateur_actuel.id
                ),
                "dossiers_ids": map_dossiers.get(entree.id, []),
                "youtube_detecte": yt_visible,
                "youtube_url": fich.youtube_url if yt_visible else None,
                "youtube_titre": fich.youtube_titre if yt_visible else None,
                "youtube_chaine_nom": fich.youtube_chaine_nom if yt_visible else None,
                "date_ajout": entree.date_ajout,
            }
        )
    return sortie


@router.post("/api/dossiers/{dossier_id}/pistes")
def ajouter_pistes_au_dossier(
    dossier_id: int,
    donnees: schemas.DossierPistesAssignRequest,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    verifier_compte_membre(utilisateur_actuel)
    dossier = (
        db.query(models.DossierBibliotheque)
        .filter(
            models.DossierBibliotheque.id == dossier_id,
            models.DossierBibliotheque.utilisateur_id == utilisateur_actuel.id,
        )
        .first()
    )
    if not dossier:
        raise HTTPException(status_code=404, detail="Dossier introuvable.")

    ids_demandes = list({int(eid) for eid in (donnees.entrees_ids or []) if eid})
    if not ids_demandes:
        return {"statut": "succès", "ajoutees": 0}

    possessions_valides = {
        r.id
        for r in db.query(models.EntreeBibliotheque)
        .filter(
            models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id,
            models.EntreeBibliotheque.id.in_(ids_demandes),
        )
        .all()
    }
    deja_dans_dossier = {
        r.entree_bibliotheque_id
        for r in db.query(models.DossierPiste)
        .filter(models.DossierPiste.dossier_id == dossier.id)
        .all()
    }

    nb_ajoutees = 0
    for eid in ids_demandes:
        if eid in possessions_valides and eid not in deja_dans_dossier:
            db.add(models.DossierPiste(dossier_id=dossier.id, entree_bibliotheque_id=eid))
            nb_ajoutees += 1

    db.commit()
    return {"statut": "succès", "ajoutees": nb_ajoutees}


@router.delete("/api/dossiers/{dossier_id}/pistes/{entree_id}")
def retirer_piste_du_dossier(
    dossier_id: int,
    entree_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    """
    Retire le morceau de ce dossier uniquement.
    Le morceau reste présent dans la bibliothèque globale et dans ses éventuels autres dossiers.
    """
    verifier_compte_membre(utilisateur_actuel)
    dossier = (
        db.query(models.DossierBibliotheque)
        .filter(
            models.DossierBibliotheque.id == dossier_id,
            models.DossierBibliotheque.utilisateur_id == utilisateur_actuel.id,
        )
        .first()
    )
    if not dossier:
        raise HTTPException(status_code=404, detail="Dossier introuvable.")

    db.query(models.DossierPiste).filter(
        models.DossierPiste.dossier_id == dossier.id,
        models.DossierPiste.entree_bibliotheque_id == entree_id,
    ).delete(synchronize_session=False)
    db.commit()
    return {"statut": "succès", "message": "Piste retirée du dossier."}


@router.put("/api/bibliotheque/pistes/{entree_id}/dossiers")
def synchroniser_dossiers_d_une_piste(
    entree_id: int,
    donnees: schemas.SynchroniserDossiersPisteRequest,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    """
    Synchronise en une seule opération la liste des dossiers auxquels appartient une musique
    (multi-dossiers : cocher/décocher plusieurs dossiers simultanément sans dupliquer le fichier).
    """
    verifier_compte_membre(utilisateur_actuel)
    entree = (
        db.query(models.EntreeBibliotheque)
        .filter(
            models.EntreeBibliotheque.id == entree_id,
            models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id,
        )
        .first()
    )
    if not entree:
        raise HTTPException(
            status_code=404, detail="Piste introuvable dans votre bibliothèque."
        )

    mes_dossiers_ids = {
        d.id
        for d in db.query(models.DossierBibliotheque)
        .filter(models.DossierBibliotheque.utilisateur_id == utilisateur_actuel.id)
        .all()
    }
    cibles = {int(did) for did in (donnees.dossiers_ids or []) if int(did) in mes_dossiers_ids}

    actuels = (
        db.query(models.DossierPiste)
        .filter(models.DossierPiste.entree_bibliotheque_id == entree.id)
        .all()
    )
    actuels_ids = {lp.dossier_id for lp in actuels}

    for lp in actuels:
        if lp.dossier_id not in cibles:
            db.delete(lp)

    for did in cibles:
        if did not in actuels_ids:
            db.add(models.DossierPiste(dossier_id=did, entree_bibliotheque_id=entree.id))

    db.commit()
    return {"statut": "succès", "dossiers_ids": sorted(cibles)}
