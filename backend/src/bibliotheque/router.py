from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from src.audit.service import enregistrer_log
from src.auth.dependencies import get_premium_actuel, get_utilisateur_actuel, verifier_appelant_media
from src.bibliotheque import storage
from src.bibliotheque.constants import VISIBILITES_AUTORISEES
from src.bibliotheque.models import EntreeBibliotheque, FichierAudio
from src.bibliotheque.schemas import PisteResponse, ReglagesBibliothequeRequest, VisibilitePisteRequest
from src.bibliotheque.service import determiner_mime_audio, retirer_entree_bibliotheque_proprement
from src.bibliotheque.utils import est_verrouille_pour_utilisateur
from src.database import get_db
from src.dossiers.service import charger_map_dossiers_par_entree
from src.plateforme.service import est_premium_actif_plateforme
from src.rate_limit import verifier_limite_requetes
from src.security import extraire_ip_client
from src.utilisateurs.models import Utilisateur
from src.utilisateurs.service import synchroniser_statut_premium
from src.youtube import scanner as youtube_scanner

router = APIRouter()


@router.post("/api/bibliotheque/upload")
def uploader_piste(
    request: Request,
    background_tasks: BackgroundTasks,
    fichier: UploadFile = File(...),
    est_publique: bool = Form(True),
    autoriser_reutilisation: bool = Form(False),
    mode_lot: bool = Form(False),
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    # Anti-DoS : rate limit + quotas de bibliothèque (stricte pour les Invités temporaires)
    ip_client = extraire_ip_client(request)
    if utilisateur_actuel.est_invite:
        verifier_limite_requetes(
            f"upload_invite:{ip_client}",
            max_essais=6,
            fenetre_secondes=900,
            message_erreur="Trop d'envois en mode invité. Créez un compte gratuit ou patientez 15 minutes.",
        )
        nb_pistes_invite = (
            db.query(EntreeBibliotheque).filter(EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id).count()
        )
        if nb_pistes_invite >= 3:
            raise HTTPException(
                status_code=403,
                detail="Limite de 3 pistes atteinte en mode invité. Créez un compte gratuit pour en stocker davantage.",
            )
    else:
        verifier_limite_requetes(
            f"upload_membre:{utilisateur_actuel.id}",
            max_essais=40,
            fenetre_secondes=600,
            message_erreur="Trop d'envois simultanés. Patientez quelques minutes avant d'ajouter d'autres pistes.",
        )
        quota_max = (
            2000
            if (utilisateur_actuel.est_admin or utilisateur_actuel.est_artiste or utilisateur_actuel.est_premium)
            else 500
        )
        nb_pistes_user = (
            db.query(EntreeBibliotheque).filter(EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id).count()
        )
        if nb_pistes_user >= quota_max:
            raise HTTPException(
                status_code=403,
                detail=f"Quota de bibliothèque atteint ({quota_max} pistes). Supprimez des anciens morceaux pour libérer de l'espace.",
            )

    nom_premier_upload, chemin_temp, sha256_hex, taille_octets = storage.recevoir_fichier_temporaire_et_hasher(
        request, fichier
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
    if est_verrouille_pour_utilisateur(fichier_audio, utilisateur_actuel):
        visibilite_initiale = "cachee"
    entree_biblio, deja_possede = storage.lier_fichier_a_bibliotheque_dj(
        db=db,
        utilisateur_id=utilisateur_actuel.id,
        fichier_audio=fichier_audio,
        visibilite=visibilite_initiale,
        nom_personnalise=nom_premier_upload,
    )

    nom_affiche_propre = entree_biblio.nom_affiche or nom_premier_upload

    if deja_possede and not autoriser_reutilisation and not mode_lot:
        db.commit()
        raise HTTPException(
            status_code=409,
            detail=f"Vous possédez déjà cette musique dans votre bibliothèque (« {nom_affiche_propre} »).",
        )

    enregistrer_log(
        db=db,
        categorie="bibliotheque",
        action="piste_uploadee",
        request=request,
        utilisateur=utilisateur_actuel,
        ressource_type="fichier",
        ressource_id=str(fichier_audio.id),
        contenu=nom_affiche_propre,
        metadonnees={
            "taille_octets": taille_octets,
            "deduplique": deja_sur_serveur,
            "visibilite": entree_biblio.visibilite,
        },
    )
    db.commit()
    db.refresh(entree_biblio)
    pseudo_certif = storage.obtenir_pseudo_artiste_certifie(db, fichier_audio)

    # Vérification immédiate en tâche de fond contre les empreintes YouTube déjà indexées
    if not fichier_audio.youtube_detecte:
        background_tasks.add_task(
            youtube_scanner.verifier_fichier_unique_contre_cache_youtube,
            fichier_audio.id,
        )

    return {
        "statut": "doublon" if (deja_possede and mode_lot) else "succès",
        "message": (
            f"Déjà présente dans votre bibliothèque (« {nom_affiche_propre} »)."
            if (deja_possede and mode_lot)
            else (
                f"Musique ajoutée instantanément à votre bibliothèque (« {nom_affiche_propre} »)."
                if deja_sur_serveur
                else "Piste sauvegardée dans le coffre-fort !"
            )
        ),
        "id_piste": entree_biblio.id,
        "fichier_id": fichier_audio.id,
        "nom_fichier": nom_affiche_propre,
        "artiste_certifie_pseudo": pseudo_certif,
        "deduplique": deja_sur_serveur,
        "deja_possede": deja_possede,
        "visibilite": entree_biblio.visibilite,
    }


@router.get("/api/bibliotheque/mes-pistes", response_model=List[PisteResponse])
def recuperer_mes_pistes(
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    prem_plateforme = est_premium_actif_plateforme(db)
    est_prem = synchroniser_statut_premium(db, utilisateur_actuel, commit=False)
    peut_voir_yt = bool(est_prem and (prem_plateforme or utilisateur_actuel.est_admin))
    map_dossiers = charger_map_dossiers_par_entree(db, utilisateur_actuel.id)

    possessions = (
        db.query(EntreeBibliotheque)
        .filter(EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id)
        .order_by(EntreeBibliotheque.date_ajout.desc())
        .all()
    )

    cache_artistes = {}
    sortie = []
    for entree in possessions:
        fich = db.query(FichierAudio).filter(FichierAudio.id == entree.fichier_id).first()
        if not fich:
            continue
        # Invisibilité totale du scanner YouTube pour les comptes Gratuits ou lorsque Premium est masqué
        yt_visible = bool(peut_voir_yt and fich.youtube_detecte)
        sortie.append(
            {
                "id": entree.id,
                "fichier_id": fich.id,
                "nom_fichier": entree.nom_affiche or fich.nom_original,
                "taille_mo": round((fich.taille_octets or 0) / (1024 * 1024), 2),
                "visibilite": entree.visibilite,
                "est_public": bool(entree.est_public),
                "echange_autorise": bool(entree.echange_autorise),
                "artiste_certifie_pseudo": storage.obtenir_pseudo_artiste_certifie(db, fich, cache_artistes),
                "verrouille_par_artiste": est_verrouille_pour_utilisateur(fich, utilisateur_actuel),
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


@router.put("/api/bibliotheque/reglages-visibilite")
def modifier_statut_global_bibliotheque(
    donnees: ReglagesBibliothequeRequest,
    utilisateur_actuel: Utilisateur = Depends(get_premium_actuel),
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
    donnees: VisibilitePisteRequest,
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    if donnees.visibilite not in VISIBILITES_AUTORISEES:
        raise HTTPException(status_code=400, detail="État de visibilité invalide.")

    entree = (
        db.query(EntreeBibliotheque)
        .filter(
            EntreeBibliotheque.id == piste_id,
            EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id,
        )
        .first()
    )
    if not entree:
        raise HTTPException(status_code=404, detail="Piste introuvable dans votre bibliothèque.")

    fich = db.query(FichierAudio).filter(FichierAudio.id == entree.fichier_id).first()
    if est_verrouille_pour_utilisateur(fich, utilisateur_actuel) and donnees.visibilite == "publique_echangeable":
        raise HTTPException(
            status_code=403,
            detail="Ce morceau est verrouillé en mode Écoute seule par l'artiste : les échanges sont bloqués jusqu'au déverrouillage.",
        )

    est_pub, ech_aut = storage.flags_depuis_visibilite(donnees.visibilite)
    entree.visibilite = donnees.visibilite
    entree.est_public = est_pub
    entree.echange_autorise = ech_aut
    db.commit()
    return {"statut": "succès", "visibilite": entree.visibilite}


@router.get("/api/bibliotheque/ecouter/{piste_id}")
def ecouter_ma_piste_complete(
    piste_id: int,
    request: Request,
    mt: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """
    Flux audio intégral (compatible requêtes HTTP Range / 206 Partial Content) pour le Lecteur
    dédié, le mini-lecteur en arrière-plan, l'écran verrouillé et le Bluetooth voiture/écouteurs.
    Authentifié via en-tête Bearer ou jeton média éphémère `?mt=` scopé à cette piste.
    """
    appelant = verifier_appelant_media(request, db, "biblio", str(piste_id), mt)
    if not appelant or appelant.en_quarantaine:
        raise HTTPException(status_code=401, detail="Authentification requise pour l'écoute.")

    resolu = storage.resoudre_possession_dj(db, appelant.id, piste_id)
    if not resolu:
        raise HTTPException(status_code=404, detail="Piste introuvable dans votre bibliothèque.")
    _, fichier_audio = resolu
    return FileResponse(
        path=fichier_audio.chemin_disque,
        media_type=determiner_mime_audio(fichier_audio.chemin_disque),
    )


@router.get("/api/bibliotheque/telecharger/{piste_id}")
def telecharger_piste(
    piste_id: int,
    request: Request,
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    resolu = storage.resoudre_possession_dj(db, utilisateur_actuel.id, piste_id)
    if not resolu:
        raise HTTPException(status_code=404, detail="Piste introuvable.")
    entree, fichier_audio = resolu
    if est_verrouille_pour_utilisateur(fichier_audio, utilisateur_actuel):
        raise HTTPException(
            status_code=403,
            detail="Ce morceau est en mode Écoute seule (verrouillé par l'artiste). Vous pouvez l'écouter dans le lecteur mais le téléchargement est désactivé jusqu'au déverrouillage.",
        )
    enregistrer_log(
        db=db,
        categorie="bibliotheque",
        action="piste_telechargee",
        request=request,
        utilisateur=utilisateur_actuel,
        ressource_type="fichier",
        ressource_id=str(fichier_audio.id),
        contenu=entree.nom_affiche or fichier_audio.nom_original,
        commit=True,
    )
    return FileResponse(
        path=fichier_audio.chemin_disque,
        filename=entree.nom_affiche or fichier_audio.nom_original,
        media_type="application/octet-stream",
    )


@router.delete("/api/bibliotheque/nettoyer-ex-exclus-youtube")
def nettoyer_toutes_mes_ex_exclus_youtube(
    utilisateur_actuel: Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db),
):
    """
    Option de nettoyage global réservée aux membres Premium :
    supprime d'un seul coup tous les morceaux détectés sur YouTube de la bibliothèque
    ET de tous les dossiers dans lesquels ils étaient rangés, sans laisser d'entrée fantôme.
    """
    lignes = (
        db.query(EntreeBibliotheque)
        .join(
            FichierAudio,
            FichierAudio.id == EntreeBibliotheque.fichier_id,
        )
        .filter(
            EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id,
            FichierAudio.youtube_detecte == True,
        )
        .all()
    )
    if not lignes:
        return {
            "statut": "succès",
            "nb_supprimees": 0,
            "message": "Aucune ex-exclu YouTube à nettoyer dans votre bibliothèque.",
        }

    fichiers_ids = []
    for entree in lignes:
        fid = retirer_entree_bibliotheque_proprement(db, utilisateur_actuel.id, entree)
        fichiers_ids.append(fid)

    nb_purges_disque = 0
    for fid in set(fichiers_ids):
        if storage.compter_references_et_purger_si_orphelin(db, fid):
            nb_purges_disque += 1

    db.commit()
    nb_suppr = len(fichiers_ids)
    pluriel = "s" if nb_suppr > 1 else ""
    return {
        "statut": "succès",
        "nb_supprimees": nb_suppr,
        "fichiers_physiques_supprimes": nb_purges_disque,
        "message": f"{nb_suppr} ex-exclu{pluriel} retirée{pluriel} de votre bibliothèque et de tous vos dossiers.",
    }


@router.delete("/api/bibliotheque/pistes/{piste_id}")
def supprimer_ma_piste(
    piste_id: int,
    request: Request,
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    entree = (
        db.query(EntreeBibliotheque)
        .filter(
            EntreeBibliotheque.id == piste_id,
            EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id,
        )
        .first()
    )
    if not entree:
        raise HTTPException(status_code=404, detail="Piste introuvable dans votre bibliothèque.")

    nom_suppr = entree.nom_affiche
    fichier_id = retirer_entree_bibliotheque_proprement(db, utilisateur_actuel.id, entree)
    disque_libere = storage.compter_references_et_purger_si_orphelin(db, fichier_id)
    enregistrer_log(
        db=db,
        categorie="bibliotheque",
        action="piste_supprimee",
        request=request,
        utilisateur=utilisateur_actuel,
        ressource_type="fichier",
        ressource_id=str(fichier_id),
        contenu=nom_suppr,
    )
    db.commit()

    return {
        "statut": "succès",
        "fichier_physique_supprime": disque_libere,
        "message": "Piste retirée de votre bibliothèque et de vos dossiers.",
    }
