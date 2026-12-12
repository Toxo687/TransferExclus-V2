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
from sqlalchemy import func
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

def _compter_recherches_actives_pour_piste(
    quetes_actives_publiques: list,
    nom_original: str,
    pseudo_artiste: str
) -> int:
    """
    Mesure la « Température des Recherches » : nombre de recherches actives (hors Admin)
    correspondant au titre du morceau certifié.
    """
    base = os.path.splitext(nom_original or "")[0].strip().lower()
    base = re.sub(r"[_\-]+", " ", base)
    base = re.sub(r"\s+", " ", base).strip()
    if not base or len(base) < 3:
        return 0

    pseudo_low = (pseudo_artiste or "").strip().lower()
    sans_pseudo = base
    if pseudo_low and sans_pseudo.startswith(pseudo_low):
        sans_pseudo = sans_pseudo[len(pseudo_low):].strip()

    mots_cles = [
        m for m in re.findall(r"[a-z0-9àâäéèêëîïôöùûüç]{3,}", sans_pseudo or base)
        if m not in {"mp3", "wav", "flac", "vip", "edit", "remix", "exclu", "dedicace", "feat"}
    ]

    total = 0
    for q in quetes_actives_publiques:
        txt = f"{q.titre_recherche or ''} {q.description or ''}".lower()
        txt_norm = re.sub(r"[_\-]+", " ", txt)
        if base in txt_norm:
            total += 1
        elif sans_pseudo and len(sans_pseudo) >= 4 and sans_pseudo in txt_norm:
            total += 1
        elif len(mots_cles) >= 2 and all(m in txt_norm for m in mots_cles):
            total += 1
    return total


def _executer_livraison_studio_artiste(
    db: Session,
    artiste: models.Utilisateur,
    fichier_audio: models.FichierAudio,
    pseudos_bruts: List[str],
    creer_lien_externe: bool,
    nom_destinataire_lien: Optional[str],
    lien_usage_unique: bool,
    autoriser_depot_seul: bool = False,
    verrouiller_ecoute_seule: bool = False,
    request: Optional[Request] = None,
) -> dict:
    # 1. Certification officielle sur l'empreinte SHA-256
    if fichier_audio.artiste_certifie_id is None:
        fichier_audio.artiste_certifie_id = artiste.id

    if verrouiller_ecoute_seule and fichier_audio.artiste_certifie_id == artiste.id:
        fichier_audio.verrouille_par_artiste = True

    # 2. Conservation dans le coffre de l'artiste en mode Privé (`cachee`) par défaut
    lier_fichier_a_bibliotheque_dj(db, artiste.id, fichier_audio, visibilite="cachee")

    # 3. Résolution et vérification stricte des destinataires `@pseudo`
    pseudos_uniques = []
    vus = set()
    for p in (pseudos_bruts or []):
        net = (p or "").strip().lstrip("@").strip()
        if net and net.lower() not in vus:
            vus.add(net.lower())
            pseudos_uniques.append(net)

    destinataires_resolus = []
    for p in pseudos_uniques:
        if p.lower() == artiste.pseudo.lower():
            continue
        cible = db.query(models.Utilisateur).filter(
            func.lower(models.Utilisateur.pseudo) == p.lower(),
            models.Utilisateur.est_invite == False
        ).first()
        if not cible:
            raise HTTPException(
                status_code=404,
                detail=f"Utilisateur introuvable : @{p}. Vérifiez l'orthographe ou générez un lien sans compte."
            )
        destinataires_resolus.append(cible)

    if not destinataires_resolus and not creer_lien_externe and not autoriser_depot_seul:
        raise HTTPException(
            status_code=400,
            detail="Sélectionnez au moins un destinataire (@pseudo ou Cercle Proche) ou activez le lien de livraison."
        )

    pseudos_livres = []
    for dest in destinataires_resolus:
        # Livraison directe en mode Privé (`cachee`) par défaut !
        _, deja_possede = lier_fichier_a_bibliotheque_dj(
            db=db,
            utilisateur_id=dest.id,
            fichier_audio=fichier_audio,
            visibilite="cachee"
        )
        if not deja_possede and not dest.est_admin:
            fichier_audio.nb_livraisons_initiales = (fichier_audio.nb_livraisons_initiales or 0) + 1

        suffixe_verrou = (
            " Mode Écoute seule actif (lecture dans le lecteur uniquement, échanges et téléchargement verrouillés par l'artiste)."
            if fichier_audio.verrouille_par_artiste
            else " Le morceau est rangé en mode Privé dans votre bibliothèque."
        )
        creer_notification(
            db=db,
            utilisateur_id=dest.id,
            titre=f"Livraison officielle de {artiste.pseudo}",
            message=(
                f"{artiste.pseudo} vous a envoyé « {fichier_audio.nom_original} » (Original Certifié)."
                f"{suffixe_verrou}"
            ),
            lien="/bibliotheque"
        )
        pseudos_livres.append(dest.pseudo)

    infos_lien = None
    if creer_lien_externe:
        code_livraison = ""
        for _ in range(15):
            cand = core.generer_code_securise(10)
            if not db.query(models.LivraisonArtisteLien).filter(models.LivraisonArtisteLien.code == cand).first():
                code_livraison = cand
                break
        if not code_livraison:
            code_livraison = uuid.uuid4().hex[:10].upper()

        nom_dest_propre = (
            nom_destinataire_lien.strip()[:100]
            if (nom_destinataire_lien and nom_destinataire_lien.strip())
            else None
        )
        nouvelle_livraison = models.LivraisonArtisteLien(
            code=code_livraison,
            artiste_id=artiste.id,
            fichier_id=fichier_audio.id,
            nom_destinataire=nom_dest_propre,
            usage_unique=bool(lien_usage_unique),
            telechargements=0,
            est_consomme=False
        )
        db.add(nouvelle_livraison)
        if not artiste.est_admin:
            fichier_audio.nb_livraisons_initiales = (fichier_audio.nb_livraisons_initiales or 0) + 1
        db.flush()

        infos_lien = {
            "id": nouvelle_livraison.id,
            "code": nouvelle_livraison.code,
            "nom_destinataire": nouvelle_livraison.nom_destinataire or "",
            "usage_unique": bool(nouvelle_livraison.usage_unique)
        }

    core.enregistrer_log(
        db=db,
        categorie="artiste",
        action="livraison_studio",
        request=request,
        utilisateur=artiste,
        ressource_type="fichier",
        ressource_id=str(fichier_audio.id),
        contenu=fichier_audio.nom_original,
        metadonnees={
            "destinataires": pseudos_livres,
            "lien_externe": bool(infos_lien),
            "verrouille_ecoute_seule": bool(fichier_audio.verrouille_par_artiste),
        },
    )
    db.commit()
    return {
        "statut": "succès",
        "fichier_id": fichier_audio.id,
        "nom_fichier": fichier_audio.nom_original,
        "artiste_certifie_pseudo": artiste.pseudo,
        "verrouille_par_artiste": bool(fichier_audio.verrouille_par_artiste),
        "destinataires_livres": pseudos_livres,
        "lien_livraison": infos_lien
    }


@router.put("/api/artiste/dedicaces")
def modifier_disponibilite_dedicaces(
    donnees: schemas.StatutDedicacesRequest,
    artiste: models.Utilisateur = Depends(get_artiste_actuel),
    db: Session = Depends(get_db)
):
    artiste.dedicaces_ouvertes = bool(donnees.dedicaces_ouvertes)
    artiste.message_dedicaces = (
        donnees.message_dedicaces.strip()[:180]
        if (donnees.message_dedicaces and donnees.message_dedicaces.strip())
        else None
    )
    db.commit()
    return {
        "statut": "succès",
        "dedicaces_ouvertes": bool(artiste.dedicaces_ouvertes),
        "message_dedicaces": artiste.message_dedicaces or ""
    }


@router.get("/api/artiste/cercle-proche")
def lister_cercle_proche(
    artiste: models.Utilisateur = Depends(get_artiste_actuel),
    db: Session = Depends(get_db)
):
    entrees = db.query(models.MembreCercleProche).filter(
        models.MembreCercleProche.artiste_id == artiste.id
    ).order_by(models.MembreCercleProche.date_ajout.asc()).all()

    sortie = []
    for ent in entrees:
        membre = db.query(models.Utilisateur).filter(models.Utilisateur.id == ent.membre_id).first()
        if not membre or membre.est_invite:
            continue
        sortie.append({
            "id": ent.id,
            "membre_id": membre.id,
            "pseudo": membre.pseudo,
            "est_artiste": bool(membre.est_artiste)
        })
    return sortie


@router.post("/api/artiste/cercle-proche")
def ajouter_membre_cercle_proche(
    donnees: schemas.AjouterCercleProcheRequest,
    artiste: models.Utilisateur = Depends(get_artiste_actuel),
    db: Session = Depends(get_db)
):
    pseudo_cible = (donnees.pseudo or "").strip().lstrip("@").strip()
    if not pseudo_cible:
        raise HTTPException(status_code=400, detail="Veuillez saisir un pseudo.")

    membre = db.query(models.Utilisateur).filter(
        func.lower(models.Utilisateur.pseudo) == pseudo_cible.lower(),
        models.Utilisateur.est_invite == False
    ).first()
    if not membre:
        raise HTTPException(status_code=404, detail=f"Aucun compte trouvé pour @{pseudo_cible}.")
    if membre.id == artiste.id:
        raise HTTPException(status_code=400, detail="Vous ne pouvez pas vous ajouter vous-même.")

    deja = db.query(models.MembreCercleProche).filter(
        models.MembreCercleProche.artiste_id == artiste.id,
        models.MembreCercleProche.membre_id == membre.id
    ).first()
    if deja:
        raise HTTPException(status_code=409, detail=f"@{membre.pseudo} fait déjà partie de votre Cercle Proche.")

    nouvelle_entree = models.MembreCercleProche(artiste_id=artiste.id, membre_id=membre.id)
    db.add(nouvelle_entree)
    db.commit()
    db.refresh(nouvelle_entree)
    return {
        "statut": "succès",
        "id": nouvelle_entree.id,
        "membre_id": membre.id,
        "pseudo": membre.pseudo,
        "est_artiste": bool(membre.est_artiste)
    }


@router.delete("/api/artiste/cercle-proche/{entree_id}")
def retirer_membre_cercle_proche(
    entree_id: int,
    artiste: models.Utilisateur = Depends(get_artiste_actuel),
    db: Session = Depends(get_db)
):
    entree = db.query(models.MembreCercleProche).filter(
        models.MembreCercleProche.id == entree_id,
        models.MembreCercleProche.artiste_id == artiste.id
    ).first()
    if not entree:
        raise HTTPException(status_code=404, detail="Membre introuvable dans votre Cercle Proche.")
    db.delete(entree)
    db.commit()
    return {"statut": "succès"}


@router.post("/api/artiste/livrer-upload")
def livrer_nouvelle_piste_artiste(
    request: Request,
    fichier: UploadFile = File(...),
    pseudos_destinataires: str = Form(""),
    creer_lien_externe: bool = Form(False),
    nom_destinataire_lien: str = Form(""),
    lien_usage_unique: bool = Form(True),
    autoriser_depot_seul: bool = Form(False),
    verrouiller_ecoute_seule: bool = Form(False),
    artiste: models.Utilisateur = Depends(get_artiste_actuel),
    db: Session = Depends(get_db)
):
    nom_premier_upload, chemin_temp, sha256_hex, taille_octets = recevoir_fichier_temporaire_et_hasher(
        request, fichier
    )
    fichier_audio, _ = enregistrer_dans_coffre_fort_sha256(
        db=db,
        nom_premier_upload=nom_premier_upload,
        chemin_temp=chemin_temp,
        sha256_hex=sha256_hex,
        taille_octets=taille_octets,
        uploadeur_id=artiste.id
    )

    liste_pseudos = [
        morceau.strip()
        for morceau in re.split(r"[,;\n]+", pseudos_destinataires or "")
        if morceau.strip()
    ]

    return _executer_livraison_studio_artiste(
        db=db,
        artiste=artiste,
        fichier_audio=fichier_audio,
        pseudos_bruts=liste_pseudos,
        creer_lien_externe=bool(creer_lien_externe),
        nom_destinataire_lien=nom_destinataire_lien,
        lien_usage_unique=bool(lien_usage_unique),
        autoriser_depot_seul=bool(autoriser_depot_seul),
        verrouiller_ecoute_seule=bool(verrouiller_ecoute_seule),
        request=request,
    )


@router.post("/api/artiste/livrer-existant")
def livrer_piste_certifiee_existante(
    request: Request,
    donnees: schemas.LivrerDepuisCoffreArtisteRequest,
    artiste: models.Utilisateur = Depends(get_artiste_actuel),
    db: Session = Depends(get_db)
):
    fichier_audio = db.query(models.FichierAudio).filter(
        models.FichierAudio.id == donnees.fichier_id
    ).first()
    if not fichier_audio or not os.path.exists(fichier_audio.chemin_disque):
        raise HTTPException(status_code=404, detail="Morceau introuvable dans le coffre-fort.")

    possede = db.query(models.EntreeBibliotheque).filter(
        models.EntreeBibliotheque.utilisateur_id == artiste.id,
        models.EntreeBibliotheque.fichier_id == fichier_audio.id
    ).first()
    if fichier_audio.artiste_certifie_id != artiste.id and not possede:
        raise HTTPException(status_code=403, detail="Vous ne pouvez livrer que vos propres morceaux.")

    if fichier_audio.artiste_certifie_id not in (None, artiste.id):
        raise HTTPException(status_code=403, detail="Ce morceau est déjà certifié par un autre artiste.")

    return _executer_livraison_studio_artiste(
        db=db,
        artiste=artiste,
        fichier_audio=fichier_audio,
        pseudos_bruts=donnees.pseudos_destinataires,
        creer_lien_externe=bool(donnees.creer_lien_externe),
        nom_destinataire_lien=donnees.nom_destinataire_lien,
        lien_usage_unique=bool(donnees.lien_usage_unique),
        autoriser_depot_seul=bool(donnees.autoriser_depot_seul),
        verrouiller_ecoute_seule=bool(donnees.verrouiller_ecoute_seule),
        request=request,
    )


@router.put("/api/artiste/pistes/{fichier_id}/verrouillage")
def basculer_verrouillage_piste_artiste(
    fichier_id: int,
    request: Request,
    donnees: schemas.VerrouillageArtisteRequest,
    artiste: models.Utilisateur = Depends(get_artiste_actuel),
    db: Session = Depends(get_db),
):
    """
    Permet à un Artiste Vérifié de verrouiller ou déverrouiller la circulation d'un de ses morceaux :
    - Verrouillé (`verrouille: true`) : tous les destinataires peuvent l'écouter dans le lecteur
      mais ne peuvent ni le télécharger, ni le transférer, ni l'échanger. Les liens de transfert
      actifs ouverts par d'autres DJs sur ce titre sont immédiatement révoqués.
    - Déverrouillé (`verrouille: false`) : le morceau peut de nouveau circuler et être téléchargé,
      et les destinataires reçoivent une notification.
    """
    fich = (
        db.query(models.FichierAudio)
        .filter(
            models.FichierAudio.id == fichier_id,
            models.FichierAudio.artiste_certifie_id == artiste.id,
        )
        .first()
    )
    if not fich:
        raise HTTPException(
            status_code=404,
            detail="Morceau introuvable parmi vos titres certifiés.",
        )

    nouveau_statut = bool(donnees.verrouille)
    ancien_statut = bool(fich.verrouille_par_artiste)
    fich.verrouille_par_artiste = nouveau_statut

    if nouveau_statut:
        # Passe toutes les copies des autres DJs en mode non-échangeable & révoque leurs liens directs
        db.query(models.EntreeBibliotheque).filter(
            models.EntreeBibliotheque.fichier_id == fich.id,
            models.EntreeBibliotheque.utilisateur_id != artiste.id,
        ).update(
            {"echange_autorise": False, "visibilite": "cachee", "est_public": False},
            synchronize_session=False,
        )
        db.query(models.Transfert).filter(
            models.Transfert.piste_id == fich.id,
            models.Transfert.createur_id != artiste.id,
        ).delete(synchronize_session=False)
    elif ancien_statut and not nouveau_statut:
        # Notifie les destinataires que le morceau est désormais déverrouillé !
        detenteurs = (
            db.query(models.EntreeBibliotheque)
            .filter(
                models.EntreeBibliotheque.fichier_id == fich.id,
                models.EntreeBibliotheque.utilisateur_id != artiste.id,
            )
            .all()
        )
        for ent in detenteurs:
            creer_notification(
                db=db,
                utilisateur_id=ent.utilisateur_id,
                titre="Morceau déverrouillé par l'artiste",
                message=(
                    f"{artiste.pseudo} a déverrouillé « {fich.nom_original} » : "
                    f"vous pouvez désormais le télécharger ou l'échanger depuis votre bibliothèque."
                ),
                lien="/bibliotheque",
            )

    core.enregistrer_log(
        db=db,
        categorie="artiste",
        action="verrouillage_ecoute_seule_active" if nouveau_statut else "verrouillage_ecoute_seule_leve",
        request=request,
        utilisateur=artiste,
        ressource_type="fichier",
        ressource_id=str(fich.id),
        contenu=fich.nom_original,
    )
    db.commit()
    return {
        "statut": "succès",
        "fichier_id": fich.id,
        "verrouille_par_artiste": nouveau_statut,
        "message": (
            "Mode Écoute seule activé : échanges et téléchargements bloqués pour les destinataires."
            if nouveau_statut
            else "Morceau déverrouillé : les destinataires peuvent désormais le télécharger et l'échanger."
        ),
    }


@router.get("/api/artiste/mes-statistiques")
def obtenir_statistiques_privees_artiste(
    artiste: models.Utilisateur = Depends(get_artiste_actuel),
    db: Session = Depends(get_db)
):
    """
    Statistiques 100 % privées de propagation des morceaux certifiés par l'artiste.
    Invisibilité Fantôme Admin totale : les comptes `est_admin == True` ainsi que la copie
    personnelle de l'artiste sont strictement exclus de tous les compteurs.
    """
    mes_fichiers = db.query(models.FichierAudio).filter(
        models.FichierAudio.artiste_certifie_id == artiste.id
    ).order_by(models.FichierAudio.date_creation.desc()).all()

    quetes_actives_publiques = db.query(models.Quete).join(
        models.Utilisateur,
        models.Utilisateur.id == models.Quete.createur_id
    ).filter(
        models.Quete.statut == "active",
        models.Utilisateur.est_admin == False,
        models.Utilisateur.est_invite == False
    ).all()

    pseudo_low = artiste.pseudo.lower()
    recherches_globales_artiste = sum(
        1 for q in quetes_actives_publiques
        if pseudo_low in f"{q.titre_recherche or ''} {q.description or ''}".lower()
    )

    maintenant = datetime.now(timezone.utc)
    cartes_pistes = []

    for fich in mes_fichiers:
        # 1. Téléchargements directs des liens initiaux (Transferts + Livraisons Artiste)
        dl_transferts = db.query(func.coalesce(func.sum(models.Transfert.telechargements), 0)).filter(
            models.Transfert.piste_id == fich.id,
            models.Transfert.createur_id == artiste.id
        ).scalar() or 0

        dl_livraisons = db.query(func.coalesce(func.sum(models.LivraisonArtisteLien.telechargements), 0)).filter(
            models.LivraisonArtisteLien.fichier_id == fich.id,
            models.LivraisonArtisteLien.artiste_id == artiste.id
        ).scalar() or 0

        nb_telechargements_directs = int(dl_transferts) + int(dl_livraisons)

        # 2. Présence réelle sur la plateforme (hors Admin, hors invités éphémères, hors coffre de l'artiste)
        nb_bibliotheques = db.query(models.EntreeBibliotheque).join(
            models.Utilisateur,
            models.Utilisateur.id == models.EntreeBibliotheque.utilisateur_id
        ).filter(
            models.EntreeBibliotheque.fichier_id == fich.id,
            models.Utilisateur.est_admin == False,
            models.Utilisateur.est_invite == False,
            models.Utilisateur.id != artiste.id
        ).count()

        # 3. Échanges générés (Salles d'échange + Recherches automatisées, hors Admin)
        nb_echanges = int(fich.nb_echanges_generes or 0)

        # 4. Vitesse de propagation
        dt_crea = normaliser_utc(fich.date_creation)
        nb_jours = max(1, (maintenant - dt_crea).days + 1) if dt_crea else 1
        nb_liv_init = int(fich.nb_livraisons_initiales or 0)
        if nb_liv_init == 0 and (nb_bibliotheques > 0 or nb_telechargements_directs > 0):
            nb_liv_init = 1

        # 5. Température des Recherches actives sur ce titre
        demande_recherches = _compter_recherches_actives_pour_piste(
            quetes_actives_publiques, fich.nom_original, artiste.pseudo
        )

        mot_liv = "livraison" if nb_liv_init <= 1 else "livraisons"
        mot_bib = "bibliothèque" if nb_bibliotheques <= 1 else "bibliothèques"
        mot_jour = "jour" if nb_jours <= 1 else "jours"

        if nb_liv_init == 0 and nb_bibliotheques == 0:
            phrase_prop = "Certifié dans votre coffre privé — prêt à être livré"
        else:
            phrase_prop = (
                f"Parti de {nb_liv_init} {mot_liv} — présent dans "
                f"{nb_bibliotheques} {mot_bib} en {nb_jours} {mot_jour}"
            )

        cartes_pistes.append({
            "fichier_id": fich.id,
            "nom_fichier": fich.nom_original,
            "taille_mo": round((fich.taille_octets or 0) / (1024 * 1024), 2),
            "date": str(fich.date_creation).split()[0] if fich.date_creation else "Récente",
            "verrouille_par_artiste": bool(fich.verrouille_par_artiste),
            "nb_telechargements_directs": nb_telechargements_directs,
            "nb_bibliotheques": nb_bibliotheques,
            "nb_echanges_generes": nb_echanges,
            "nb_livraisons_initiales": nb_liv_init,
            "nb_jours": nb_jours,
            "demande_recherches": demande_recherches,
            "phrase_propagation": phrase_prop
        })

    mes_liens = db.query(models.LivraisonArtisteLien).filter(
        models.LivraisonArtisteLien.artiste_id == artiste.id
    ).order_by(models.LivraisonArtisteLien.date_creation.desc()).limit(40).all()

    fichiers_map = {f.id: f.nom_original for f in mes_fichiers}
    liens_formates = []
    for l in mes_liens:
        nom_f = fichiers_map.get(l.fichier_id)
        if not nom_f:
            f_obj = db.query(models.FichierAudio).filter(models.FichierAudio.id == l.fichier_id).first()
            nom_f = f_obj.nom_original if f_obj else "Morceau"
        liens_formates.append({
            "id": l.id,
            "code": l.code,
            "nom_fichier": nom_f,
            "nom_destinataire": l.nom_destinataire or "",
            "usage_unique": bool(l.usage_unique),
            "telechargements": l.telechargements,
            "est_consomme": bool(l.est_consomme),
            "date": str(l.date_creation).split()[0] if l.date_creation else "Récente"
        })

    # Pistes présentes dans la bibliothèque personnelle de l'artiste pas encore certifiées
    entrees_biblio_artiste = (
        db.query(models.EntreeBibliotheque)
        .filter(models.EntreeBibliotheque.utilisateur_id == artiste.id)
        .order_by(models.EntreeBibliotheque.date_ajout.desc())
        .all()
    )
    pistes_non_certifiees = []
    for ent in entrees_biblio_artiste:
        f_nc = (
            db.query(models.FichierAudio)
            .filter(
                models.FichierAudio.id == ent.fichier_id,
                models.FichierAudio.artiste_certifie_id.is_(None),
            )
            .first()
        )
        if f_nc and os.path.exists(f_nc.chemin_disque):
            pistes_non_certifiees.append({
                "fichier_id": f_nc.id,
                "nom_fichier": f_nc.nom_original,
                "taille_mo": round((f_nc.taille_octets or 0) / (1024 * 1024), 2),
            })

    return {
        "artiste": {
            "pseudo": artiste.pseudo,
        },
        "recherches_globales_artiste": recherches_globales_artiste,
        "pistes": cartes_pistes,
        "pistes_non_certifiees": pistes_non_certifiees,
        "liens_livraison": liens_formates
    }


@router.delete("/api/artiste/livraisons/{livraison_id}")
def supprimer_lien_livraison_artiste(
    livraison_id: int,
    artiste: models.Utilisateur = Depends(get_artiste_actuel),
    db: Session = Depends(get_db)
):
    lien = db.query(models.LivraisonArtisteLien).filter(
        models.LivraisonArtisteLien.id == livraison_id,
        models.LivraisonArtisteLien.artiste_id == artiste.id
    ).first()
    if not lien:
        raise HTTPException(status_code=404, detail="Lien de livraison introuvable.")
    fid = lien.fichier_id
    db.delete(lien)
    db.flush()
    compter_references_et_purger_si_orphelin(db, fid)
    db.commit()
    return {"statut": "succès"}


# Routes publiques & de réclamation pour `/livraison/:code` (client sans compte)

@router.get("/api/livraisons/{code}")
def consulter_lien_livraison_artiste(code: str, request: Request, db: Session = Depends(get_db)):
    ip_client = core.extraire_ip_client(request)
    livraison = db.query(models.LivraisonArtisteLien).filter(models.LivraisonArtisteLien.code == code).first()
    if not livraison:
        core.verifier_limite_requetes(
            f"livraison_404:{ip_client}",
            max_essais=20,
            fenetre_secondes=300,
            message_erreur="Trop de codes de livraison invalides testés. Patientez quelques minutes.",
        )
        raise HTTPException(status_code=404, detail="Ce lien de livraison n'existe pas ou a été révoqué.")

    if livraison.est_consomme:
        raise HTTPException(status_code=410, detail="Ce lien à usage unique a déjà été utilisé.")

    artiste = db.query(models.Utilisateur).filter(models.Utilisateur.id == livraison.artiste_id).first()
    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == livraison.fichier_id).first()
    if not fich or not os.path.exists(fich.chemin_disque):
        raise HTTPException(status_code=404, detail="Le fichier audio n'est plus disponible.")

    return {
        "code": livraison.code,
        "nom_fichier": fich.nom_original,
        "taille_mo": round((fich.taille_octets or 0) / (1024 * 1024), 2),
        "artiste_pseudo": artiste.pseudo if artiste else "Artiste",
        "artiste_certifie_pseudo": obtenir_pseudo_artiste_certifie(db, fich) or (artiste.pseudo if artiste else None),
        "verrouille_par_artiste": bool(fich.verrouille_par_artiste),
        "dedicaces_ouvertes": bool(artiste and artiste.dedicaces_ouvertes),
        "message_dedicaces": (artiste.message_dedicaces or "") if artiste else "",
        "nom_destinataire": livraison.nom_destinataire or "",
        "usage_unique": bool(livraison.usage_unique),
        "telechargements": livraison.telechargements,
        "date_creation": str(livraison.date_creation).split()[0] if livraison.date_creation else "Récente"
    }


@router.get("/api/livraisons/{code}/ecouter")
def ecouter_extrait_livraison_artiste(code: str, db: Session = Depends(get_db)):
    livraison = db.query(models.LivraisonArtisteLien).filter(models.LivraisonArtisteLien.code == code).first()
    if not livraison:
        raise HTTPException(status_code=404, detail="Livraison introuvable.")
    if livraison.est_consomme:
        raise HTTPException(status_code=410, detail="Ce lien à usage unique a déjà été utilisé.")

    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == livraison.fichier_id).first()
    chemin_extrait = obtenir_ou_creer_extrait_20s(fich, db)
    return FileResponse(
        path=chemin_extrait,
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store"}
    )


@router.get("/api/livraisons/{code}/telecharger")
def telecharger_livraison_artiste(
    code: str,
    request: Request,
    db: Session = Depends(get_db)
):
    ip_client = core.extraire_ip_client(request)
    livraison = db.query(models.LivraisonArtisteLien).filter(models.LivraisonArtisteLien.code == code).first()
    if not livraison:
        core.verifier_limite_requetes(
            f"livraison_404:{ip_client}",
            max_essais=20,
            fenetre_secondes=300,
            message_erreur="Trop de codes de livraison invalides testés. Patientez quelques minutes.",
        )
        raise HTTPException(status_code=404, detail="Livraison introuvable.")
    if livraison.est_consomme:
        raise HTTPException(status_code=410, detail="Ce lien à usage unique a déjà été utilisé.")

    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == livraison.fichier_id).first()
    if not fich or not os.path.exists(fich.chemin_disque):
        raise HTTPException(status_code=404, detail="Fichier audio introuvable.")

    # Invisibilité Fantôme Admin : ne consomme jamais le lien et n'incrémente pas les stats
    visiteur = obtenir_utilisateur_optionnel(request, db)
    if core.est_verrouille_pour_utilisateur(fich, visiteur):
        raise HTTPException(
            status_code=403,
            detail="Ce morceau est en mode Écoute seule (verrouillé par l'artiste). Ajoutez-le à votre bibliothèque pour l'écouter dans le lecteur.",
        )
    if not (visiteur and visiteur.est_admin and not visiteur.en_quarantaine):
        # Mise à jour atomique anti-Race Condition sur les livraisons à usage unique
        maj_vals = {
            models.LivraisonArtisteLien.telechargements: models.LivraisonArtisteLien.telechargements + 1
        }
        if livraison.usage_unique:
            maj_vals[models.LivraisonArtisteLien.est_consomme] = True
        nb_maj = (
            db.query(models.LivraisonArtisteLien)
            .filter(
                models.LivraisonArtisteLien.id == livraison.id,
                models.LivraisonArtisteLien.est_consomme == False,
            )
            .update(maj_vals, synchronize_session=False)
        )
        db.commit()
        if nb_maj == 0:
            raise HTTPException(status_code=410, detail="Ce lien à usage unique a déjà été utilisé.")

    return FileResponse(path=fich.chemin_disque, filename=fich.nom_original, media_type="application/octet-stream")


@router.post("/api/livraisons/{code}/reclamer")
def reclamer_livraison_dans_bibliotheque(
    code: str,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    if utilisateur_actuel.est_invite:
        raise HTTPException(
            status_code=403,
            detail="Créez un compte gratuit ou connectez-vous pour ranger cette livraison dans votre bibliothèque privée."
        )

    livraison = (
        db.query(models.LivraisonArtisteLien)
        .filter(models.LivraisonArtisteLien.code == code)
        .with_for_update()
        .first()
    )
    if not livraison:
        raise HTTPException(status_code=404, detail="Ce lien de livraison n'existe pas.")
    if livraison.est_consomme:
        raise HTTPException(status_code=410, detail="Ce lien à usage unique a déjà été utilisé.")

    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == livraison.fichier_id).first()
    if not fich or not os.path.exists(fich.chemin_disque):
        raise HTTPException(status_code=404, detail="Le fichier audio n'est plus disponible.")

    # Se range en mode Privé (`cachee`) par défaut avec son Tampon Certifié intact
    entree, _ = lier_fichier_a_bibliotheque_dj(
        db=db,
        utilisateur_id=utilisateur_actuel.id,
        fichier_audio=fich,
        visibilite="cachee"
    )

    if not utilisateur_actuel.est_admin:
        livraison.reclame_par_utilisateur_id = utilisateur_actuel.id
        if livraison.usage_unique:
            livraison.est_consomme = True

    db.commit()
    return {
        "statut": "succès",
        "id_piste": entree.id,
        "nom_fichier": fich.nom_original,
        "visibilite": entree.visibilite,
        "message": f"« {fich.nom_original} » a été rangé en mode Privé dans votre bibliothèque."
    }


# ==========================================
# SIGNALEMENTS (STRICTEMENT LIMITÉS AUX ÉCHANGES)

