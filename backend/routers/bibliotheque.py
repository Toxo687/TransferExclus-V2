from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

import core
import models
import schemas
import storage
from database import get_db

router = APIRouter()


@router.post("/api/bibliotheque/upload")
def uploader_piste(
    request: Request,
    fichier: UploadFile = File(...),
    est_publique: bool = Form(True),
    autoriser_reutilisation: bool = Form(False),
    mode_lot: bool = Form(False),
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    nom_premier_upload, chemin_temp, sha256_hex, taille_octets = (
        storage.recevoir_fichier_temporaire_et_hasher(request, fichier)
    )

    fichier_audio, deja_sur_serveur = storage.enregistrer_dans_coffre_fort_sha256(
        db=db,
        nom_premier_upload=nom_premier_upload,
        chemin_temp=chemin_temp,
        sha256_hex=sha256_hex,
        taille_octets=taille_octets,
        uploadeur_id=utilisateur_actuel.id,
    )

    visibilite_initiale = "publique_echangeable" if est_publique else "cachee"
    entree_biblio, deja_possede = storage.lier_fichier_a_bibliotheque_dj(
        db=db,
        utilisateur_id=utilisateur_actuel.id,
        fichier_audio=fichier_audio,
        visibilite=visibilite_initiale,
    )

    if deja_possede and not autoriser_reutilisation and not mode_lot:
        db.commit()
        raise HTTPException(
            status_code=409,
            detail=f"Vous possédez déjà cette musique dans votre bibliothèque (« {fichier_audio.nom_original} »).",
        )

    db.commit()
    db.refresh(entree_biblio)
    pseudo_certif = storage.obtenir_pseudo_artiste_certifie(db, fichier_audio)

    return {
        "statut": "doublon" if (deja_possede and mode_lot) else "succès",
        "message": (
            f"Déjà présente dans votre bibliothèque (« {fichier_audio.nom_original} »)."
            if (deja_possede and mode_lot)
            else (
                f"Musique reconnue par empreinte SHA-256 et liée instantanément (« {fichier_audio.nom_original} »)."
                if deja_sur_serveur
                else "Piste sauvegardée dans le coffre-fort !"
            )
        ),
        "id_piste": entree_biblio.id,
        "fichier_id": fichier_audio.id,
        "nom_fichier": fichier_audio.nom_original,
        "artiste_certifie_pseudo": pseudo_certif,
        "deduplique": deja_sur_serveur,
        "deja_possede": deja_possede,
        "visibilite": entree_biblio.visibilite,
    }


@router.get("/api/bibliotheque/mes-pistes", response_model=List[schemas.PisteResponse])
def recuperer_mes_pistes(
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    possessions = (
        db.query(models.EntreeBibliotheque)
        .filter(models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id)
        .order_by(models.EntreeBibliotheque.date_ajout.desc())
        .all()
    )

    cache_artistes = {}
    sortie = []
    for entree in possessions:
        fich = (
            db.query(models.FichierAudio)
            .filter(models.FichierAudio.id == entree.fichier_id)
            .first()
        )
        if not fich:
            continue
        sortie.append(
            {
                "id": entree.id,
                "fichier_id": fich.id,
                "nom_fichier": fich.nom_original,
                "taille_mo": round((fich.taille_octets or 0) / (1024 * 1024), 2),
                "visibilite": entree.visibilite,
                "est_public": bool(entree.est_public),
                "echange_autorise": bool(entree.echange_autorise),
                "artiste_certifie_pseudo": storage.obtenir_pseudo_artiste_certifie(
                    db, fich, cache_artistes
                ),
                "date_ajout": entree.date_ajout,
            }
        )
    return sortie


@router.put("/api/bibliotheque/reglages-visibilite")
def modifier_statut_global_bibliotheque(
    donnees: schemas.ReglagesBibliothequeRequest,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_premium_actuel),
    db: Session = Depends(get_db),
):
    utilisateur_actuel.bibliotheque_publique = bool(donnees.bibliotheque_publique)
    db.commit()
    return {
        "statut": "succès",
        "bibliotheque_publique": bool(utilisateur_actuel.bibliotheque_publique),
    }


@router.put("/api/bibliotheque/pistes/{piste_id}/visibilite")
def modifier_visibilite_piste(
    piste_id: int,
    donnees: schemas.VisibilitePisteRequest,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    if donnees.visibilite not in core.VISIBILITES_AUTORISEES:
        raise HTTPException(status_code=400, detail="État de visibilité invalide.")

    entree = (
        db.query(models.EntreeBibliotheque)
        .filter(
            models.EntreeBibliotheque.id == piste_id,
            models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id,
        )
        .first()
    )
    if not entree:
        raise HTTPException(
            status_code=404, detail="Piste introuvable dans votre bibliothèque."
        )

    est_pub, ech_aut = storage.flags_depuis_visibilite(donnees.visibilite)
    entree.visibilite = donnees.visibilite
    entree.est_public = est_pub
    entree.echange_autorise = ech_aut
    db.commit()
    return {"statut": "succès", "visibilite": entree.visibilite}


@router.get("/api/bibliotheque/telecharger/{piste_id}")
def telecharger_piste(
    piste_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    resolu = storage.resoudre_possession_dj(db, utilisateur_actuel.id, piste_id)
    if not resolu:
        raise HTTPException(status_code=404, detail="Piste introuvable.")
    _, fichier_audio = resolu
    return FileResponse(
        path=fichier_audio.chemin_disque,
        filename=fichier_audio.nom_original,
        media_type="application/octet-stream",
    )


@router.delete("/api/bibliotheque/pistes/{piste_id}")
def supprimer_ma_piste(
    piste_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    entree = (
        db.query(models.EntreeBibliotheque)
        .filter(
            models.EntreeBibliotheque.id == piste_id,
            models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id,
        )
        .first()
    )
    if not entree:
        raise HTTPException(
            status_code=404, detail="Piste introuvable dans votre bibliothèque."
        )

    fichier_id = entree.fichier_id

    db.query(models.Transfert).filter(
        models.Transfert.createur_id == utilisateur_actuel.id,
        models.Transfert.piste_id == fichier_id,
    ).delete()
    db.query(models.LivraisonArtisteLien).filter(
        models.LivraisonArtisteLien.artiste_id == utilisateur_actuel.id,
        models.LivraisonArtisteLien.fichier_id == fichier_id,
    ).delete()

    salles_touchees_ids = {
        r.echange_id
        for r in db.query(models.PisteEchange)
        .join(models.Echange, models.Echange.id == models.PisteEchange.echange_id)
        .filter(
            models.Echange.statut != "termine",
            models.PisteEchange.utilisateur_id == utilisateur_actuel.id,
            models.PisteEchange.fichier_id == fichier_id,
        )
        .all()
    }
    if salles_touchees_ids:
        db.query(models.PisteEchange).filter(
            models.PisteEchange.echange_id.in_(salles_touchees_ids),
            models.PisteEchange.utilisateur_id == utilisateur_actuel.id,
            models.PisteEchange.fichier_id == fichier_id,
        ).delete(synchronize_session=False)
        db.query(models.Echange).filter(
            models.Echange.id.in_(salles_touchees_ids)
        ).update(
            {"validation_createur": False, "validation_invite": False},
            synchronize_session=False,
        )

    db.query(models.Echange).filter(
        models.Echange.statut != "termine",
        models.Echange.createur_id == utilisateur_actuel.id,
        models.Echange.piste_createur_id == fichier_id,
    ).update(
        {"piste_createur_id": None, "validation_createur": False, "validation_invite": False}
    )

    db.query(models.Echange).filter(
        models.Echange.statut != "termine",
        models.Echange.invite_id == utilisateur_actuel.id,
        models.Echange.piste_invite_id == fichier_id,
    ).update(
        {"piste_invite_id": None, "validation_createur": False, "validation_invite": False}
    )

    db.delete(entree)
    db.flush()

    disque_libere = storage.compter_references_et_purger_si_orphelin(db, fichier_id)
    db.commit()

    return {
        "statut": "succès",
        "fichier_physique_supprime": disque_libere,
        "message": "Piste retirée de votre bibliothèque.",
    }
