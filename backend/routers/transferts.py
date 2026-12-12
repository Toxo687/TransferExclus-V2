import os
import re
import random
import string
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

import jwt
from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

import audio_matcher
import core
import migrations
import models
import schemas
import storage
from core import (
    ALGORITHM,
    DOSSIER_FINGERPRINTS,
    DOSSIER_PREVIEWS,
    DOSSIER_UPLOADS,
    MAX_PISTES_SALLE_PREMIUM,
    MOTIFS_SIGNALEMENT_AUTORISES,
    REGEX_LIENS_INTERDITS,
    SECRET_KEY,
    calculer_jours_premium_restants,
    compter_echanges_reussis_utilisateur,
    contient_lien_ou_contact_externe,
    creer_notification,
    formater_date_expiration,
    get_admin_actuel,
    get_artiste_actuel,
    get_premium_actuel,
    get_utilisateur_actuel,
    normaliser_utc,
    obtenir_utilisateur_optionnel,
    synchroniser_statut_premium,
    verifier_et_recompenser_parrainage_utilisateur,
    verifier_expiration_transfert,
)
from database import get_db
from migrations import purger_tchats_expires_sans_signalement
from routers.amis import decrire_statut_relation
from storage import (
    compter_references_et_purger_si_orphelin,
    enregistrer_dans_coffre_fort_sha256,
    lier_fichier_a_bibliotheque_dj,
    obtenir_ou_creer_extrait_20s,
    obtenir_pseudo_artiste_certifie,
    recevoir_fichier_temporaire_et_hasher,
    resoudre_possession_dj,
    supprimer_fichiers_physiques_coffre,
)

router = APIRouter()

@router.post("/api/transferts/creer", response_model=schemas.TransfertResponse)
def creer_transfert(
    request: Request,
    donnees: schemas.TransfertCreate,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    resolu = resoudre_possession_dj(db, utilisateur_actuel.id, donnees.piste_id)
    if not resolu:
        raise HTTPException(status_code=404, detail="Piste introuvable dans votre bibliothèque.")
    _, fichier_audio = resolu

    if core.est_verrouille_pour_utilisateur(fichier_audio, utilisateur_actuel):
        raise HTTPException(
            status_code=403,
            detail="Ce morceau est verrouillé en mode Écoute seule par l'artiste : impossible de créer un lien de transfert.",
        )

    date_exp = None
    if donnees.duree_heures is not None and donnees.duree_heures > 0:
        date_exp = datetime.now(timezone.utc) + timedelta(hours=donnees.duree_heures)

    max_dl = None
    if donnees.max_telechargements is not None and donnees.max_telechargements > 0:
        max_dl = donnees.max_telechargements

    code_unique = ""
    for _ in range(15):
        cand = core.generer_code_securise(10)
        if not db.query(models.Transfert).filter(models.Transfert.code == cand).first():
            code_unique = cand
            break
    if not code_unique:
        code_unique = uuid.uuid4().hex[:10].upper()

    nouveau_transfert = models.Transfert(
        code=code_unique,
        createur_id=utilisateur_actuel.id,
        piste_id=fichier_audio.id,
        date_expiration=date_exp,
        max_telechargements=max_dl
    )
    db.add(nouveau_transfert)

    if utilisateur_actuel.est_artiste and not utilisateur_actuel.est_admin:
        # Ne jamais certifier automatiquement hors du Studio Artiste :
        # on incrémente le suivi uniquement si la piste était déjà certifiée par cet artiste.
        if fichier_audio.artiste_certifie_id == utilisateur_actuel.id:
            fichier_audio.nb_livraisons_initiales = (fichier_audio.nb_livraisons_initiales or 0) + 1

    core.enregistrer_log(
        db=db,
        categorie="transfert",
        action="transfert_cree",
        request=request,
        utilisateur=utilisateur_actuel,
        ressource_type="transfert",
        ressource_id=code_unique,
        contenu=fichier_audio.nom_original,
        metadonnees={"max_telechargements": max_dl, "duree_heures": donnees.duree_heures},
    )
    db.commit()
    db.refresh(nouveau_transfert)
    return nouveau_transfert


@router.get("/api/transferts/historique/mes-transferts")
def recuperer_mes_transferts(utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    transferts = db.query(models.Transfert).filter(
        models.Transfert.createur_id == utilisateur_actuel.id
    ).order_by(models.Transfert.date_creation.desc()).all()

    cache_artistes = {}
    resultat = []
    for t in transferts:
        fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == t.piste_id).first()
        motif_exp = verifier_expiration_transfert(t)
        resultat.append({
            "id": t.id,
            "code": t.code,
            "nom_fichier": fich.nom_original if fich else "Fichier supprimé",
            "artiste_certifie_pseudo": obtenir_pseudo_artiste_certifie(db, fich, cache_artistes),
            "telechargements": t.telechargements,
            "max_telechargements": t.max_telechargements,
            "date_expiration": formater_date_expiration(t.date_expiration),
            "est_expire": motif_exp is not None,
            "date": str(t.date_creation).split()[0] if t.date_creation else "Récente"
        })
    return resultat


@router.delete("/api/transferts/{transfert_id}")
def supprimer_mon_transfert(transfert_id: int, utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    transfert = db.query(models.Transfert).filter(
        models.Transfert.id == transfert_id,
        models.Transfert.createur_id == utilisateur_actuel.id
    ).first()
    if not transfert:
        raise HTTPException(status_code=404, detail="Lien de transfert introuvable.")

    fichier_id = transfert.piste_id
    db.delete(transfert)
    db.flush()
    compter_references_et_purger_si_orphelin(db, fichier_id)
    db.commit()
    return {"statut": "succès"}


@router.get("/api/transferts/{code}")
def obtenir_transfert(code: str, request: Request, db: Session = Depends(get_db)):
    ip_client = core.extraire_ip_client(request)
    transfert = db.query(models.Transfert).filter(models.Transfert.code == code).first()
    if not transfert:
        core.verifier_limite_requetes(
            f"transfert_404:{ip_client}",
            max_essais=20,
            fenetre_secondes=300,
            message_erreur="Trop de codes de transfert invalides testés. Patientez quelques minutes.",
        )
        raise HTTPException(status_code=404, detail="Ce transfert n'existe pas ou a été supprimé.")

    motif_exp = verifier_expiration_transfert(transfert)
    if motif_exp:
        raise HTTPException(status_code=410, detail=motif_exp)

    createur = db.query(models.Utilisateur).filter(models.Utilisateur.id == transfert.createur_id).first()
    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == transfert.piste_id).first()

    if not fich or not os.path.exists(fich.chemin_disque):
        raise HTTPException(status_code=404, detail="Le fichier audio n'est plus disponible sur le serveur.")

    return {
        "id": transfert.id,
        "code": transfert.code,
        "createur_pseudo": createur.pseudo if createur else "DJ Anonyme",
        "createur_est_artiste": bool(createur and createur.est_artiste),
        "createur_dedicaces_ouvertes": bool(createur and createur.dedicaces_ouvertes),
        "createur_message_dedicaces": (createur.message_dedicaces or "") if createur else "",
        "nom_fichier": fich.nom_original,
        "taille_mo": round((fich.taille_octets or 0) / (1024 * 1024), 2),
        "artiste_certifie_pseudo": obtenir_pseudo_artiste_certifie(db, fich),
        "verrouille_par_artiste": bool(fich.verrouille_par_artiste),
        "telechargements": transfert.telechargements,
        "max_telechargements": transfert.max_telechargements,
        "date_expiration": formater_date_expiration(transfert.date_expiration),
        "date_creation": str(transfert.date_creation).split()[0] if transfert.date_creation else "Récente"
    }


@router.post("/api/transferts/{code}/reclamer")
def reclamer_transfert_dans_bibliotheque(
    code: str,
    request: Request,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    if utilisateur_actuel.est_invite:
        raise HTTPException(
            status_code=403,
            detail="Créez un compte gratuit ou connectez-vous pour enregistrer ce morceau dans votre bibliothèque.",
        )

    transfert = (
        db.query(models.Transfert)
        .filter(models.Transfert.code == code)
        .with_for_update()
        .first()
    )
    if not transfert:
        raise HTTPException(status_code=404, detail="Ce transfert n'existe pas ou a été supprimé.")

    motif_exp = verifier_expiration_transfert(transfert)
    if motif_exp:
        raise HTTPException(status_code=410, detail=motif_exp)

    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == transfert.piste_id).first()
    if not fich or not os.path.exists(fich.chemin_disque):
        raise HTTPException(status_code=404, detail="Le fichier audio n'est plus disponible sur le serveur.")

    deja_possede = (
        db.query(models.EntreeBibliotheque)
        .filter(
            models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id,
            models.EntreeBibliotheque.fichier_id == fich.id,
        )
        .first()
        is not None
    )

    entree, _ = lier_fichier_a_bibliotheque_dj(
        db=db,
        utilisateur_id=utilisateur_actuel.id,
        fichier_audio=fich,
        visibilite="cachee",
    )

    if (
        not deja_possede
        and transfert.createur_id != utilisateur_actuel.id
        and not (utilisateur_actuel.est_admin and not utilisateur_actuel.en_quarantaine)
    ):
        if transfert.max_telechargements is not None and transfert.telechargements >= transfert.max_telechargements:
            raise HTTPException(
                status_code=410,
                detail="Ce lien de transfert a atteint sa limite maximale de récupérations.",
            )
        transfert.telechargements = (transfert.telechargements or 0) + 1

    core.enregistrer_log(
        db=db,
        categorie="transfert",
        action="transfert_ajoute_bibliotheque",
        request=request,
        utilisateur=utilisateur_actuel,
        ressource_type="transfert",
        ressource_id=transfert.code,
        contenu=fich.nom_original,
    )
    db.commit()

    return {
        "statut": "succès",
        "id_piste": entree.id,
        "nom_fichier": fich.nom_original,
        "deja_possede": deja_possede,
        "visibilite": entree.visibilite,
        "message": (
            f"« {fich.nom_original} » est déjà dans votre bibliothèque."
            if deja_possede
            else f"« {fich.nom_original} » a été ajouté à votre bibliothèque."
        ),
    }


@router.get("/api/transferts/{code}/ecouter")
def ecouter_transfert(code: str, db: Session = Depends(get_db)):
    transfert = db.query(models.Transfert).filter(models.Transfert.code == code).first()
    if not transfert:
        raise HTTPException(status_code=404, detail="Transfert introuvable.")

    motif_exp = verifier_expiration_transfert(transfert)
    if motif_exp:
        raise HTTPException(status_code=410, detail=motif_exp)

    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == transfert.piste_id).first()
    chemin_extrait = obtenir_ou_creer_extrait_20s(fich, db)
    return FileResponse(
        path=chemin_extrait,
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store"}
    )


@router.get("/api/transferts/{code}/telecharger")
def telecharger_transfert(
    code: str,
    request: Request,
    db: Session = Depends(get_db)
):
    ip_client = core.extraire_ip_client(request)
    transfert = db.query(models.Transfert).filter(models.Transfert.code == code).first()
    if not transfert:
        core.verifier_limite_requetes(
            f"transfert_404:{ip_client}",
            max_essais=20,
            fenetre_secondes=300,
            message_erreur="Trop de codes de transfert invalides testés. Patientez quelques minutes.",
        )
        raise HTTPException(status_code=404, detail="Transfert introuvable.")

    motif_exp = verifier_expiration_transfert(transfert)
    if motif_exp:
        raise HTTPException(status_code=410, detail=motif_exp)

    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == transfert.piste_id).first()
    if not fich or not os.path.exists(fich.chemin_disque):
        raise HTTPException(status_code=404, detail="Fichier introuvable.")

    # Règle d'or — Invisibilité Fantôme Admin : aucun incrément ni destruction de lien à usage unique
    visiteur = obtenir_utilisateur_optionnel(request, db)
    if core.est_verrouille_pour_utilisateur(fich, visiteur):
        raise HTTPException(
            status_code=403,
            detail="Ce morceau a été verrouillé en mode Écoute seule par l'artiste : le téléchargement est suspendu.",
        )
    if not (visiteur and visiteur.est_admin and not visiteur.en_quarantaine):
        # Incrément atomique anti-Race Condition sur les liens à téléchargements limités / usage unique
        q = db.query(models.Transfert).filter(models.Transfert.id == transfert.id)
        if transfert.max_telechargements is not None:
            q = q.filter(models.Transfert.telechargements < models.Transfert.max_telechargements)
        nb_maj = q.update(
            {models.Transfert.telechargements: models.Transfert.telechargements + 1},
            synchronize_session=False,
        )
        core.enregistrer_log(
            db=db,
            categorie="transfert",
            action="transfert_telecharge",
            request=request,
            utilisateur=visiteur,
            ressource_type="transfert",
            ressource_id=transfert.code,
            contenu=fich.nom_original,
        )
        db.commit()
        if nb_maj == 0:
            raise HTTPException(
                status_code=410,
                detail="Ce lien de transfert a atteint sa limite maximale de téléchargements.",
            )

    return FileResponse(path=fich.chemin_disque, filename=fich.nom_original, media_type="application/octet-stream")


