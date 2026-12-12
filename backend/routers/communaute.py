import os
import re
import secrets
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

@router.get("/api/annuaire")
def consulter_annuaire_djs(
    q: Optional[str] = None,
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    terme = q.strip().lower() if (q and q.strip()) else ""

    # Par défaut (sans recherche) : uniquement les comptes ayant mis leur bibliothèque en public.
    # Avec une recherche par pseudo : on peut retrouver aussi les comptes privés,
    # sans JAMAIS exposer leur bibliothèque ni leurs morceaux.
    query_users = db.query(models.Utilisateur).filter(
        models.Utilisateur.est_invite == False,
        models.Utilisateur.en_quarantaine == False,
    )
    if not terme:
        query_users = query_users.filter(models.Utilisateur.bibliotheque_publique == True)

    djs_candidats = query_users.order_by(
        models.Utilisateur.bibliotheque_publique.desc(),
        models.Utilisateur.est_artiste.desc(),
        models.Utilisateur.pseudo.asc(),
    ).all()

    mes_fichiers_ids = {
        r.fichier_id for r in db.query(models.EntreeBibliotheque).filter(
            models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id
        ).all()
    }

    cache_artistes = {}
    catalogue = []

    for dj in djs_candidats:
        est_biblio_pub = bool(dj.bibliotheque_publique)
        entrees_visibles = []
        titres_formates = []

        if est_biblio_pub:
            entrees_visibles = db.query(models.EntreeBibliotheque).filter(
                models.EntreeBibliotheque.utilisateur_id == dj.id,
                models.EntreeBibliotheque.est_public == True
            ).order_by(models.EntreeBibliotheque.date_ajout.desc()).all()

            for ent in entrees_visibles:
                fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == ent.fichier_id).first()
                if not fich:
                    continue
                titres_formates.append({
                    "id": ent.id,
                    "fichier_id": fich.id,
                    "nom_fichier": fich.nom_original,
                    "artiste_certifie_pseudo": obtenir_pseudo_artiste_certifie(db, fich, cache_artistes),
                    "echangeable": bool(ent.echange_autorise),
                    "deja_possede": (fich.id in mes_fichiers_ids) and (dj.id != utilisateur_actuel.id)
                })

        if terme:
            match_pseudo = terme in dj.pseudo.lower()
            if est_biblio_pub:
                titres_filtres = [
                    t for t in titres_formates
                    if terme in t["nom_fichier"].lower() or (
                        t["artiste_certifie_pseudo"] and terme in t["artiste_certifie_pseudo"].lower()
                    )
                ]
                if not match_pseudo and not titres_filtres:
                    continue
                titres_affiches = titres_formates if match_pseudo else titres_filtres
            else:
                # Bibliothèque privée : retrouvable UNIQUEMENT par son pseudo, 0 piste exposée
                if not match_pseudo:
                    continue
                titres_affiches = []
        else:
            if not est_biblio_pub:
                continue
            titres_affiches = titres_formates

        nb_recherches_actives = db.query(models.Quete).filter(
            models.Quete.createur_id == dj.id,
            models.Quete.statut == "active"
        ).count()

        statut_amitie, amitie_id = decrire_statut_relation(db, utilisateur_actuel.id, dj.id)

        catalogue.append({
            "dj_id": dj.id,
            "pseudo": dj.pseudo,
            "est_moi": dj.id == utilisateur_actuel.id,
            "est_artiste": bool(dj.est_artiste),
            "bibliotheque_publique": est_biblio_pub,
            "statut_amitie": statut_amitie,
            "amitie_id": amitie_id,
            "total_visibles": len(titres_formates) if est_biblio_pub else 0,
            "total_echangeables": sum(1 for t in titres_formates if t["echangeable"]) if est_biblio_pub else 0,
            "quetes_actives": nb_recherches_actives,
            "pistes": titres_affiches if est_biblio_pub else []
        })

    return catalogue


# ==========================================
# RECHERCHES MUSICALES & ÉCHANGE AUTOMATIQUE (0 OCTET COPIÉ)
# ==========================================

@router.get("/api/quetes")
def lister_recherches_actives(
    q: Optional[str] = None,
    createur_id: Optional[int] = None,
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    query = db.query(models.Quete).filter(models.Quete.statut == "active")
    if createur_id is not None:
        query = query.filter(models.Quete.createur_id == createur_id)

    annonces = query.order_by(models.Quete.date_creation.desc()).all()
    terme = q.strip().lower() if (q and q.strip()) else ""

    resultat = []
    for annonce in annonces:
        createur = db.query(models.Utilisateur).filter(models.Utilisateur.id == annonce.createur_id).first()
        if not createur or createur.en_quarantaine:
            continue

        nb_recompenses = db.query(models.EntreeBibliotheque).filter(
            models.EntreeBibliotheque.utilisateur_id == createur.id,
            models.EntreeBibliotheque.est_public == True,
            models.EntreeBibliotheque.echange_autorise == True
        ).count() if createur.bibliotheque_publique else 0

        if terme:
            texte_concat = f"{annonce.titre_recherche} {annonce.description or ''} {createur.pseudo}".lower()
            if terme not in texte_concat:
                continue

        nb_propositions_attente = 0
        if annonce.createur_id == utilisateur_actuel.id:
            nb_propositions_attente = db.query(models.PropositionQuete).filter(
                models.PropositionQuete.quete_id == annonce.id,
                models.PropositionQuete.statut == "en_attente_createur"
            ).count()

        resultat.append({
            "id": annonce.id,
            "createur_id": annonce.createur_id,
            "createur_pseudo": createur.pseudo,
            "est_ma_quete": annonce.createur_id == utilisateur_actuel.id,
            "titre_recherche": annonce.titre_recherche,
            "lien_tiktok": annonce.lien_tiktok,
            "tiktok_video_id": annonce.tiktok_video_id,
            "description": annonce.description,
            "verification_auto": bool(annonce.verification_auto),
            "nb_recompenses_dispo": nb_recompenses,
            "nb_propositions_attente": nb_propositions_attente,
            "date": annonce.date_creation.strftime("%d/%m/%Y %H:%M") if annonce.date_creation else "Récente"
        })

    return resultat


@router.get("/api/quetes/mes-propositions-a-valider")
def lister_propositions_a_valider(
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    mes_annonces = db.query(models.Quete).filter(
        models.Quete.createur_id == utilisateur_actuel.id,
        models.Quete.statut == "active"
    ).all()
    annonces_map = {a.id: a for a in mes_annonces}
    if not annonces_map:
        return []

    mes_fichiers_ids = {
        r.fichier_id for r in db.query(models.EntreeBibliotheque).filter(
            models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id
        ).all()
    }

    propositions = db.query(models.PropositionQuete).filter(
        models.PropositionQuete.quete_id.in_(list(annonces_map.keys())),
        models.PropositionQuete.statut == "en_attente_createur"
    ).order_by(models.PropositionQuete.date_creation.desc()).all()

    cache_artistes = {}
    sortie = []
    for prop in propositions:
        repondant = db.query(models.Utilisateur).filter(models.Utilisateur.id == prop.repondant_id).first()
        fich_recompense = db.query(models.FichierAudio).filter(models.FichierAudio.id == prop.piste_recompense_id).first() if prop.piste_recompense_id else None
        fich_propose = db.query(models.FichierAudio).filter(models.FichierAudio.id == prop.fichier_propose_id).first() if prop.fichier_propose_id else None
        a_obj = annonces_map[prop.quete_id]
        sortie.append({
            "id": prop.id,
            "quete_id": prop.quete_id,
            "quete_titre": a_obj.titre_recherche,
            "repondant_pseudo": repondant.pseudo if repondant else "DJ",
            "nom_fichier_propose": fich_propose.nom_original if fich_propose else prop.nom_fichier_propose,
            "artiste_certifie_pseudo": obtenir_pseudo_artiste_certifie(db, fich_propose, cache_artistes),
            "deja_possede": bool(prop.fichier_propose_id and prop.fichier_propose_id in mes_fichiers_ids),
            "recompense_demandee": fich_recompense.nom_original if fich_recompense else "Piste indisponible",
            "date": prop.date_creation.strftime("%d/%m %H:%M") if prop.date_creation else ""
        })

    return sortie


@router.post("/api/quetes/publier")
def publier_recherche(
    donnees: schemas.QueteCreate,
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    core.verifier_limite_requetes(
        f"publier_quete:{utilisateur_actuel.id}",
        max_essais=10,
        fenetre_secondes=900,
        message_erreur="Trop de recherches publiées récemment. Patientez 15 minutes.",
    )
    titre = donnees.titre_recherche.strip()[:255]
    if not titre:
        raise HTTPException(status_code=400, detail="Le titre recherché est obligatoire.")

    if not utilisateur_actuel.bibliotheque_publique:
        raise HTTPException(
            status_code=400,
            detail="Votre bibliothèque est en Mode Privé. Activez le Mode Public pour permettre l'échange."
        )

    nb_echangeables = db.query(models.EntreeBibliotheque).filter(
        models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id,
        models.EntreeBibliotheque.est_public == True,
        models.EntreeBibliotheque.echange_autorise == True
    ).count()
    if nb_echangeables == 0:
        raise HTTPException(
            status_code=400,
            detail="Vous devez avoir au moins 1 piste « Publique et échangeable » dans votre bibliothèque."
        )

    lien_propre = donnees.lien_tiktok.strip() if (donnees.lien_tiktok and donnees.lien_tiktok.strip()) else None
    description_propre = donnees.description.strip() if (donnees.description and donnees.description.strip()) else None

    if lien_propre and not audio_matcher.est_url_tiktok_valide(lien_propre):
        raise HTTPException(status_code=400, detail="Veuillez entrer une adresse TikTok valide.")

    nouvelle_annonce = models.Quete(
        createur_id=utilisateur_actuel.id,
        titre_recherche=titre,
        lien_tiktok=lien_propre,
        description=description_propre,
        verification_auto=False,
        statut="active"
    )
    db.add(nouvelle_annonce)
    db.commit()
    db.refresh(nouvelle_annonce)

    avertissement = None
    if lien_propre:
        chemin_sig = os.path.join(core.DOSSIER_FINGERPRINTS, f"quest_{nouvelle_annonce.id}.json")
        try:
            video_id, sig_ok, msg_sig = audio_matcher.extraire_et_sauvegarder_signature_tiktok(lien_propre, chemin_sig)
            nouvelle_annonce.tiktok_video_id = video_id
            if sig_ok:
                nouvelle_annonce.chemin_signature = chemin_sig
                nouvelle_annonce.verification_auto = True
            else:
                avertissement = msg_sig
            db.commit()
        except ValueError as err:
            db.delete(nouvelle_annonce)
            db.commit()
            raise HTTPException(status_code=400, detail=str(err))

    return {
        "statut": "succès",
        "id": nouvelle_annonce.id,
        "verification_auto": bool(nouvelle_annonce.verification_auto),
        "tiktok_video_id": nouvelle_annonce.tiktok_video_id,
        "avertissement": avertissement,
        "message": (
            "Recherche publiée avec vérification sonore automatique active."
            if nouvelle_annonce.verification_auto
            else "Recherche publiée (validation par extrait de 20s)."
        )
    }


@router.delete("/api/quetes/{quete_id}")
def supprimer_ma_recherche(
    quete_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    annonce = db.query(models.Quete).filter(models.Quete.id == quete_id).first()
    if not annonce:
        raise HTTPException(status_code=404, detail="Recherche introuvable.")
    if annonce.createur_id != utilisateur_actuel.id and not utilisateur_actuel.est_admin:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    propositions = db.query(models.PropositionQuete).filter(models.PropositionQuete.quete_id == annonce.id).all()
    fichiers_a_verifier = set()
    for p in propositions:
        if p.fichier_propose_id:
            fichiers_a_verifier.add(p.fichier_propose_id)
        db.delete(p)
    db.flush()

    for fid in fichiers_a_verifier:
        compter_references_et_purger_si_orphelin(db, fid)

    if annonce.chemin_signature and os.path.exists(annonce.chemin_signature):
        try:
            os.remove(annonce.chemin_signature)
        except Exception:
            pass

    db.delete(annonce)
    db.commit()
    return {"statut": "succès"}


@router.get("/api/quetes/{quete_id}/recompenses")
def obtenir_recompenses_recherche(
    quete_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    """
    Cas B.4 — Bonus anti-doublon à l'échange :
    Signale via `deja_possede: True` tout morceau dont DJ B possède déjà le `fichier_id`
    (même s'il l'avait obtenu sous un autre contexte) !
    """
    annonce = db.query(models.Quete).filter(models.Quete.id == quete_id, models.Quete.statut == "active").first()
    if not annonce:
        raise HTTPException(status_code=404, detail="Cette recherche n'est plus active.")

    createur = db.query(models.Utilisateur).filter(models.Utilisateur.id == annonce.createur_id).first()
    if not createur or not createur.bibliotheque_publique:
        return []

    mes_fichiers_ids = {
        r.fichier_id for r in db.query(models.EntreeBibliotheque).filter(
            models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id
        ).all()
    }

    entrees = db.query(models.EntreeBibliotheque).filter(
        models.EntreeBibliotheque.utilisateur_id == createur.id,
        models.EntreeBibliotheque.est_public == True,
        models.EntreeBibliotheque.echange_autorise == True
    ).all()

    cache_artistes = {}
    recompenses = []
    for ent in entrees:
        fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == ent.fichier_id).first()
        if not fich or core.est_verrouille_pour_utilisateur(fich, createur):
            continue
        recompenses.append({
            "id": fich.id,  # fichier_id unique dans le coffre-fort
            "fichier_id": fich.id,
            "nom_fichier": fich.nom_original,
            "artiste_certifie_pseudo": obtenir_pseudo_artiste_certifie(db, fich, cache_artistes),
            "deja_possede": fich.id in mes_fichiers_ids
        })

    recompenses.sort(key=lambda x: (x["deja_possede"], x["nom_fichier"].lower()))
    return recompenses


@router.post("/api/quetes/{quete_id}/verifier-audio")
def verifier_audio_pour_recherche_automatique(
    quete_id: int,
    request: Request,
    fichier: Optional[UploadFile] = File(None),
    piste_id: Optional[int] = Form(None),
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    core.verifier_limite_requetes(
        f"verif_audio_quete:{utilisateur_actuel.id}",
        max_essais=15,
        fenetre_secondes=900,
        message_erreur="Trop de vérifications sonores récentes. Patientez 15 minutes.",
    )
    annonce = db.query(models.Quete).filter(models.Quete.id == quete_id, models.Quete.statut == "active").first()
    if not annonce:
        raise HTTPException(status_code=404, detail="Cette recherche vient d'être complétée ou n'existe plus.")

    if annonce.createur_id == utilisateur_actuel.id:
        raise HTTPException(status_code=400, detail="Vous ne pouvez pas répondre à votre propre recherche.")

    if not annonce.verification_auto or not annonce.chemin_signature or not os.path.exists(annonce.chemin_signature):
        raise HTTPException(status_code=400, detail="Cette recherche utilise la validation manuelle par extrait.")

    if piste_id is not None:
        resolu = resoudre_possession_dj(db, utilisateur_actuel.id, piste_id)
        if not resolu:
            raise HTTPException(status_code=404, detail="Piste introuvable dans votre bibliothèque.")
        _, fichier_audio = resolu
        if core.est_verrouille_pour_utilisateur(fichier_audio, utilisateur_actuel):
            raise HTTPException(
                status_code=403,
                detail="Ce morceau est verrouillé en mode Écoute seule par l'artiste : impossible de le proposer à l'échange.",
            )
        try:
            verdict = audio_matcher.comparer_piste_avec_signature(
                fichier_audio.chemin_disque, annonce.chemin_signature
            )
        except ValueError as err:
            raise HTTPException(status_code=400, detail=f"Fichier audio invalide : {err}")
        except Exception:
            raise HTTPException(status_code=400, detail="Impossible d'analyser ce fichier audio.")

        if not verdict["correspondance"]:
            raise HTTPException(
                status_code=400,
                detail=f"Vérification sonore refusée : ce morceau ne correspond pas à la musique du TikTok. {verdict['detail']}"
            )
    elif fichier is not None:
        nom_premier_upload, chemin_temp, sha256_hex, taille_octets = recevoir_fichier_temporaire_et_hasher(
            request, fichier
        )

        try:
            verdict = audio_matcher.comparer_piste_avec_signature(chemin_temp, annonce.chemin_signature)
        except ValueError as err:
            if os.path.exists(chemin_temp):
                os.remove(chemin_temp)
            raise HTTPException(status_code=400, detail=f"Fichier audio invalide : {err}")
        except Exception:
            if os.path.exists(chemin_temp):
                os.remove(chemin_temp)
            raise HTTPException(status_code=400, detail="Impossible d'analyser ce fichier audio.")

        if not verdict["correspondance"]:
            if os.path.exists(chemin_temp):
                os.remove(chemin_temp)
            raise HTTPException(
                status_code=400,
                detail=f"Vérification sonore refusée : votre fichier ne correspond pas à la musique du TikTok. {verdict['detail']}"
            )

        fichier_audio, _ = enregistrer_dans_coffre_fort_sha256(
            db=db,
            nom_premier_upload=nom_premier_upload,
            chemin_temp=chemin_temp,
            sha256_hex=sha256_hex,
            taille_octets=taille_octets,
            uploadeur_id=utilisateur_actuel.id
        )
    else:
        raise HTTPException(
            status_code=400,
            detail="Choisissez un morceau dans votre bibliothèque ou importez un fichier audio.",
        )

    jeton = os.urandom(20).hex()
    prop = models.PropositionQuete(
        quete_id=annonce.id,
        repondant_id=utilisateur_actuel.id,
        fichier_propose_id=fichier_audio.id,
        nom_fichier_propose=fichier_audio.nom_original,
        score_confiance=verdict["confiance"],
        jeton_validation=jeton,
        statut="verifiee_choix_recompense"
    )
    db.add(prop)
    db.commit()
    db.refresh(prop)

    recompenses = obtenir_recompenses_recherche(quete_id, utilisateur_actuel, db)
    return {
        "statut": "confirmé",
        "proposition_id": prop.id,
        "jeton_validation": jeton,
        "confiance": verdict["confiance"],
        "message": verdict["detail"],
        "recompenses": recompenses
    }


def executer_echange_sans_copie_disque(
    db: Session,
    annonce: models.Quete,
    prop: models.PropositionQuete,
    fichier_propose: models.FichierAudio,
    fichier_recompense: models.FichierAudio,
    demandeur: models.Utilisateur,
    repondant: models.Utilisateur
) -> models.EntreeBibliotheque:
    """
    Cas B — Échange 100 % dédupliqué (0 octet copié sur le disque dur) :
    Ajoute uniquement les deux références dans la table `bibliotheque` en une milliseconde !
    """
    annonce.statut = "terminee"
    prop.statut = "acceptee"
    prop.piste_recompense_id = fichier_recompense.id

    # 1. Référence vers le fichier livré pour le demandeur (DJ A)
    lier_fichier_a_bibliotheque_dj(
        db=db,
        utilisateur_id=demandeur.id,
        fichier_audio=fichier_propose,
        visibilite="publique_echangeable"
    )

    # 2. Référence vers la récompense pour le répondant (DJ B)
    entree_repondant, _ = lier_fichier_a_bibliotheque_dj(
        db=db,
        utilisateur_id=repondant.id,
        fichier_audio=fichier_recompense,
        visibilite="publique_echangeable"
    )

    # Compteur de propagation Artiste + Validation de Parrainage (invisibles si un Admin participe à l'échange)
    if not demandeur.est_admin and not repondant.est_admin:
        fichier_propose.nb_echanges_generes = (fichier_propose.nb_echanges_generes or 0) + 1
        if fichier_recompense.id != fichier_propose.id:
            fichier_recompense.nb_echanges_generes = (fichier_recompense.nb_echanges_generes or 0) + 1
        verifier_et_recompenser_parrainage_utilisateur(db, demandeur)
        verifier_et_recompenser_parrainage_utilisateur(db, repondant)

    if annonce.chemin_signature and os.path.exists(annonce.chemin_signature):
        try:
            os.remove(annonce.chemin_signature)
        except Exception:
            pass

    # Décliner les autres propositions éventuelles et libérer leurs fichiers s'ils sont orphelins
    autres_props = db.query(models.PropositionQuete).filter(
        models.PropositionQuete.quete_id == annonce.id,
        models.PropositionQuete.id != prop.id
    ).all()
    orphelins_potentiels = set()
    for ap in autres_props:
        ap.statut = "refusee"
        if ap.fichier_propose_id:
            orphelins_potentiels.add(ap.fichier_propose_id)
    db.flush()

    for fid in orphelins_potentiels:
        compter_references_et_purger_si_orphelin(db, fid)

    creer_notification(
        db=db,
        utilisateur_id=demandeur.id,
        titre="Nouvel échange terminé",
        message=(
            f"Vous avez reçu « {fichier_propose.nom_original} » directement dans votre bibliothèque "
            f"(recherche complétée par {repondant.pseudo} contre « {fichier_recompense.nom_original} »)."
        ),
        lien="/bibliotheque"
    )

    return entree_repondant


@router.post("/api/quetes/{quete_id}/finaliser-echange")
def finaliser_echange_recherche_automatique(
    quete_id: int,
    donnees: schemas.FinaliserQueteAutoRequest,
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    annonce = (
        db.query(models.Quete)
        .filter(models.Quete.id == quete_id, models.Quete.statut == "active")
        .with_for_update()
        .first()
    )
    if not annonce:
        raise HTTPException(status_code=404, detail="Cette recherche vient déjà d'être complétée.")

    prop = (
        db.query(models.PropositionQuete)
        .filter(
            models.PropositionQuete.id == donnees.proposition_id,
            models.PropositionQuete.quete_id == annonce.id,
            models.PropositionQuete.repondant_id == utilisateur_actuel.id,
            models.PropositionQuete.statut == "verifiee_choix_recompense",
        )
        .with_for_update()
        .first()
    )
    if (
        not prop
        or not prop.jeton_validation
        or not secrets.compare_digest(prop.jeton_validation, donnees.jeton_validation or "")
    ):
        raise HTTPException(status_code=403, detail="Validation sonore introuvable ou expirée.")

    dt_prop = normaliser_utc(prop.date_creation)
    if dt_prop and datetime.now(timezone.utc) > dt_prop + timedelta(minutes=30):
        raise HTTPException(status_code=403, detail="Le jeton de validation sonore a expiré (30 min). Veuillez renvoyer votre piste.")

    fichier_propose = db.query(models.FichierAudio).filter(models.FichierAudio.id == prop.fichier_propose_id).first()
    if not fichier_propose or not os.path.exists(fichier_propose.chemin_disque):
        raise HTTPException(status_code=404, detail="Le fichier vérifié n'est plus disponible, veuillez réessayer.")

    demandeur = db.query(models.Utilisateur).filter(models.Utilisateur.id == annonce.createur_id).first()
    if not demandeur or demandeur.en_quarantaine or not demandeur.bibliotheque_publique:
        raise HTTPException(
            status_code=403,
            detail="La bibliothèque du demandeur n'est plus ouverte aux échanges.",
        )

    # Vérifier que la récompense est bien publique et échangeable chez le demandeur
    entree_recompense_createur = db.query(models.EntreeBibliotheque).filter(
        models.EntreeBibliotheque.utilisateur_id == annonce.createur_id,
        models.EntreeBibliotheque.fichier_id == donnees.piste_recompense_id,
        models.EntreeBibliotheque.est_public == True,
        models.EntreeBibliotheque.echange_autorise == True
    ).first()
    fichier_recompense = db.query(models.FichierAudio).filter(models.FichierAudio.id == donnees.piste_recompense_id).first()

    if (
        not entree_recompense_createur
        or not fichier_recompense
        or core.est_verrouille_pour_utilisateur(fichier_recompense, demandeur)
        or not os.path.exists(fichier_recompense.chemin_disque)
    ):
        raise HTTPException(status_code=404, detail="Le titre choisi en échange n'est plus disponible.")

    entree_gagnee = executer_echange_sans_copie_disque(
        db=db,
        annonce=annonce,
        prop=prop,
        fichier_propose=fichier_propose,
        fichier_recompense=fichier_recompense,
        demandeur=demandeur,
        repondant=utilisateur_actuel
    )
    db.commit()

    return {
        "statut": "succès",
        "piste_recue_id": entree_gagnee.id,
        "piste_recue_nom": fichier_recompense.nom_original,
        "message": f"Échange terminé ! « {fichier_recompense.nom_original} » a été ajoutée à votre bibliothèque."
    }


@router.post("/api/quetes/{quete_id}/proposer-manuel")
def proposer_piste_recherche_sans_tiktok(
    quete_id: int,
    request: Request,
    piste_recompense_id: int = Form(...),
    fichier: Optional[UploadFile] = File(None),
    piste_id: Optional[int] = Form(None),
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    core.verifier_limite_requetes(
        f"proposer_quete_manuel:{utilisateur_actuel.id}",
        max_essais=15,
        fenetre_secondes=900,
        message_erreur="Trop de propositions envoyées récemment. Patientez 15 minutes.",
    )
    annonce = db.query(models.Quete).filter(models.Quete.id == quete_id, models.Quete.statut == "active").first()
    if not annonce:
        raise HTTPException(status_code=404, detail="Cette recherche n'est plus active.")

    if annonce.createur_id == utilisateur_actuel.id:
        raise HTTPException(status_code=400, detail="Vous ne pouvez pas répondre à votre propre recherche.")

    demandeur = db.query(models.Utilisateur).filter(models.Utilisateur.id == annonce.createur_id).first()
    if not demandeur or demandeur.en_quarantaine or not demandeur.bibliotheque_publique:
        raise HTTPException(
            status_code=403,
            detail="La bibliothèque du demandeur n'est plus ouverte aux échanges.",
        )

    entree_recompense = db.query(models.EntreeBibliotheque).filter(
        models.EntreeBibliotheque.utilisateur_id == annonce.createur_id,
        models.EntreeBibliotheque.fichier_id == piste_recompense_id,
        models.EntreeBibliotheque.est_public == True,
        models.EntreeBibliotheque.echange_autorise == True
    ).first()
    if not entree_recompense:
        raise HTTPException(status_code=404, detail="Titre demandé en échange invalide ou non échangeable.")
    fich_rec_check = db.query(models.FichierAudio).filter(models.FichierAudio.id == piste_recompense_id).first()
    if not fich_rec_check or core.est_verrouille_pour_utilisateur(fich_rec_check, demandeur):
        raise HTTPException(status_code=403, detail="Ce morceau est verrouillé en mode Écoute seule par son artiste.")

    if piste_id is not None:
        resolu = resoudre_possession_dj(db, utilisateur_actuel.id, piste_id)
        if not resolu:
            raise HTTPException(status_code=404, detail="Piste introuvable dans votre bibliothèque.")
        _, fichier_audio = resolu
        if core.est_verrouille_pour_utilisateur(fichier_audio, utilisateur_actuel):
            raise HTTPException(
                status_code=403,
                detail="Ce morceau est verrouillé en mode Écoute seule par l'artiste : impossible de le proposer à l'échange.",
            )
    elif fichier is not None:
        nom_premier_upload, chemin_temp, sha256_hex, taille_octets = recevoir_fichier_temporaire_et_hasher(
            request, fichier
        )

        try:
            emp = audio_matcher.calculer_empreinte_fichier(chemin_temp)
            if emp["duree_sec"] < 15.0:
                raise ValueError("La piste doit durer au moins 15 secondes.")
        except ValueError as err:
            if os.path.exists(chemin_temp):
                os.remove(chemin_temp)
            raise HTTPException(status_code=400, detail=f"Fichier refusé : {err}")
        except Exception:
            if os.path.exists(chemin_temp):
                os.remove(chemin_temp)
            raise HTTPException(status_code=400, detail="Impossible d'analyser ce fichier audio.")

        fichier_audio, _ = enregistrer_dans_coffre_fort_sha256(
            db=db,
            nom_premier_upload=nom_premier_upload,
            chemin_temp=chemin_temp,
            sha256_hex=sha256_hex,
            taille_octets=taille_octets,
            uploadeur_id=utilisateur_actuel.id
        )
    else:
        raise HTTPException(
            status_code=400,
            detail="Choisissez un morceau dans votre bibliothèque ou importez un fichier audio.",
        )

    prop = models.PropositionQuete(
        quete_id=annonce.id,
        repondant_id=utilisateur_actuel.id,
        fichier_propose_id=fichier_audio.id,
        nom_fichier_propose=fichier_audio.nom_original,
        piste_recompense_id=piste_recompense_id,
        statut="en_attente_createur"
    )
    db.add(prop)
    db.flush()

    creer_notification(
        db=db,
        utilisateur_id=annonce.createur_id,
        titre="Proposition reçue sur votre recherche",
        message=(
            f"{utilisateur_actuel.pseudo} propose « {fichier_audio.nom_original} » pour votre recherche "
            f"« {annonce.titre_recherche} ». Écoutez l'extrait de 20s pour valider l'échange."
        ),
        lien="/recherches"
    )
    db.commit()

    return {
        "statut": "en_attente",
        "message": "Proposition transmise ! Le demandeur écoutera l'extrait de 20s pour valider l'échange."
    }


@router.get("/api/quetes/propositions/{prop_id}/ecouter")
def ecouter_extrait_proposition_recherche(
    prop_id: int,
    request: Request,
    mt: Optional[str] = None,
    db: Session = Depends(get_db),
):
    appelant = core.verifier_appelant_media(request, db, "proposition", str(prop_id), mt)
    if not appelant or appelant.en_quarantaine:
        raise HTTPException(status_code=401, detail="Authentification invalide ou compte suspendu.")

    prop = db.query(models.PropositionQuete).filter(models.PropositionQuete.id == prop_id).first()
    if not prop or not prop.fichier_propose_id:
        raise HTTPException(status_code=404, detail="Proposition introuvable.")

    annonce = db.query(models.Quete).filter(models.Quete.id == prop.quete_id).first()
    if not annonce or annonce.createur_id != appelant.id:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    fichier_audio = db.query(models.FichierAudio).filter(models.FichierAudio.id == prop.fichier_propose_id).first()
    chemin_extrait = obtenir_ou_creer_extrait_20s(fichier_audio, db)
    return FileResponse(path=chemin_extrait, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@router.post("/api/quetes/propositions/{prop_id}/accepter")
def accepter_proposition_manuelle(
    prop_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    prop = (
        db.query(models.PropositionQuete)
        .filter(
            models.PropositionQuete.id == prop_id,
            models.PropositionQuete.statut == "en_attente_createur",
        )
        .with_for_update()
        .first()
    )
    if not prop:
        raise HTTPException(status_code=404, detail="Proposition introuvable ou déjà traitée.")

    annonce = (
        db.query(models.Quete)
        .filter(models.Quete.id == prop.quete_id, models.Quete.statut == "active")
        .with_for_update()
        .first()
    )
    if not annonce or annonce.createur_id != utilisateur_actuel.id:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    repondant = db.query(models.Utilisateur).filter(models.Utilisateur.id == prop.repondant_id).first()
    fichier_propose = db.query(models.FichierAudio).filter(models.FichierAudio.id == prop.fichier_propose_id).first()
    fichier_recompense = db.query(models.FichierAudio).filter(models.FichierAudio.id == prop.piste_recompense_id).first()

    if not repondant or not fichier_propose or not fichier_recompense:
        raise HTTPException(status_code=404, detail="L'un des fichiers n'est plus disponible.")

    executer_echange_sans_copie_disque(
        db=db,
        annonce=annonce,
        prop=prop,
        fichier_propose=fichier_propose,
        fichier_recompense=fichier_recompense,
        demandeur=utilisateur_actuel,
        repondant=repondant
    )

    creer_notification(
        db=db,
        utilisateur_id=repondant.id,
        titre="Proposition validée",
        message=(
            f"{utilisateur_actuel.pseudo} a validé votre morceau ! Vous avez reçu "
            f"« {fichier_recompense.nom_original} » directement dans votre bibliothèque."
        ),
        lien="/bibliotheque"
    )
    db.commit()
    return {"statut": "succès", "message": "Échange validé ! Le morceau a été ajouté dans votre bibliothèque."}


@router.post("/api/quetes/propositions/{prop_id}/refuser")
def refuser_proposition_manuelle(
    prop_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(get_premium_actuel),
    db: Session = Depends(get_db)
):
    prop = db.query(models.PropositionQuete).filter(
        models.PropositionQuete.id == prop_id,
        models.PropositionQuete.statut == "en_attente_createur"
    ).first()
    if not prop:
        raise HTTPException(status_code=404, detail="Proposition introuvable.")

    annonce = db.query(models.Quete).filter(models.Quete.id == prop.quete_id).first()
    if not annonce or annonce.createur_id != utilisateur_actuel.id:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    prop.statut = "refusee"
    db.flush()

    if prop.fichier_propose_id:
        compter_references_et_purger_si_orphelin(db, prop.fichier_propose_id)

    creer_notification(
        db=db,
        utilisateur_id=prop.repondant_id,
        titre="Proposition non retenue",
        message=f"{utilisateur_actuel.pseudo} a décliné votre proposition sur la recherche « {annonce.titre_recherche} ».",
        lien="/recherches"
    )
    db.commit()
    return {"statut": "succès"}


@router.get("/api/quetes/historique/mes-echanges-auto")
def recuperer_historique_echanges_recherches(
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    """
    Liste les échanges terminés issus des Recherches musicales (automatiques ou validées par 20s)
    auxquels l'utilisateur a participé, afin de les afficher dans `/mes-echanges` et de permettre
    d'ouvrir un signalement en cas de fichier piégé / mauvais morceau.
    """
    if utilisateur_actuel.est_invite:
        return []

    props_acceptees = db.query(models.PropositionQuete).join(
        models.Quete,
        models.Quete.id == models.PropositionQuete.quete_id
    ).filter(
        models.PropositionQuete.statut == "acceptee",
        (models.Quete.createur_id == utilisateur_actuel.id) |
        (models.PropositionQuete.repondant_id == utilisateur_actuel.id)
    ).order_by(models.PropositionQuete.date_creation.desc()).all()

    mes_signalements = {
        s.proposition_quete_id: s.statut
        for s in db.query(models.Signalement).filter(
            models.Signalement.plaignant_id == utilisateur_actuel.id,
            models.Signalement.proposition_quete_id.isnot(None)
        ).all()
    }

    cache_artistes = {}
    sortie = []
    for prop in props_acceptees:
        annonce = db.query(models.Quete).filter(models.Quete.id == prop.quete_id).first()
        if not annonce:
            continue
        est_demandeur = (annonce.createur_id == utilisateur_actuel.id)
        autre_id = prop.repondant_id if est_demandeur else annonce.createur_id
        autre_user = db.query(models.Utilisateur).filter(models.Utilisateur.id == autre_id).first()

        fich_propose = db.query(models.FichierAudio).filter(models.FichierAudio.id == prop.fichier_propose_id).first() if prop.fichier_propose_id else None
        fich_recompense = db.query(models.FichierAudio).filter(models.FichierAudio.id == prop.piste_recompense_id).first() if prop.piste_recompense_id else None

        fich_recu = fich_propose if est_demandeur else fich_recompense
        fich_envoye = fich_recompense if est_demandeur else fich_propose

        sortie.append({
            "proposition_id": prop.id,
            "quete_id": annonce.id,
            "quete_titre": annonce.titre_recherche,
            "verification_auto": bool(annonce.verification_auto),
            "mon_role": "Demandeur" if est_demandeur else "Répondant",
            "autre_dj": autre_user.pseudo if autre_user else "DJ",
            "autre_dj_id": autre_id,
            "statut_amitie": decrire_statut_relation(db, utilisateur_actuel.id, autre_id)[0],
            "piste_recue_nom": fich_recu.nom_original if fich_recu else prop.nom_fichier_propose,
            "piste_recue_artiste_certifie": obtenir_pseudo_artiste_certifie(db, fich_recu, cache_artistes),
            "piste_envoyee_nom": fich_envoye.nom_original if fich_envoye else "Piste échangée",
            "date": str(prop.date_creation).split()[0] if prop.date_creation else "Récente",
            "peut_signaler": True,
            "deja_signale": prop.id in mes_signalements,
            "statut_signalement": mes_signalements.get(prop.id)
        })

    return sortie


