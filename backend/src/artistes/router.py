import os
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.artistes.models import LivraisonArtisteLien, MembreCercleProche
from src.artistes.schemas import (
    AjouterCercleProcheRequest,
    LivrerDepuisCoffreArtisteRequest,
    StatutDedicacesRequest,
    VerrouillageArtisteRequest,
)
from src.artistes.service import _compter_recherches_actives_pour_piste, _executer_livraison_studio_artiste
from src.audit.service import enregistrer_log
from src.auth.dependencies import get_artiste_actuel, get_utilisateur_actuel, obtenir_utilisateur_optionnel
from src.bibliotheque.models import EntreeBibliotheque, FichierAudio
from src.bibliotheque.storage import (
    compter_references_et_purger_si_orphelin,
    enregistrer_dans_coffre_fort_sha256,
    lier_fichier_a_bibliotheque_dj,
    obtenir_ou_creer_extrait_20s,
    obtenir_pseudo_artiste_certifie,
    recevoir_fichier_temporaire_et_hasher,
)
from src.bibliotheque.utils import est_verrouille_pour_utilisateur
from src.communaute.models import Quete
from src.database import get_db
from src.notifications.service import creer_notification
from src.rate_limit import verifier_limite_requetes
from src.security import extraire_ip_client
from src.transferts.models import Transfert
from src.utilisateurs.models import Utilisateur
from src.utils import normaliser_utc

router = APIRouter()


@router.put("/api/artiste/dedicaces")
def modifier_disponibilite_dedicaces(
    donnees: StatutDedicacesRequest, artiste: Utilisateur = Depends(get_artiste_actuel), db: Session = Depends(get_db)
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
        "message_dedicaces": artiste.message_dedicaces or "",
    }


@router.get("/api/artiste/cercle-proche")
def lister_cercle_proche(artiste: Utilisateur = Depends(get_artiste_actuel), db: Session = Depends(get_db)):
    entrees = (
        db.query(MembreCercleProche)
        .filter(MembreCercleProche.artiste_id == artiste.id)
        .order_by(MembreCercleProche.date_ajout.asc())
        .all()
    )

    sortie = []
    for ent in entrees:
        membre = db.query(Utilisateur).filter(Utilisateur.id == ent.membre_id).first()
        if not membre or membre.est_invite:
            continue
        sortie.append(
            {"id": ent.id, "membre_id": membre.id, "pseudo": membre.pseudo, "est_artiste": bool(membre.est_artiste)}
        )
    return sortie


@router.post("/api/artiste/cercle-proche")
def ajouter_membre_cercle_proche(
    donnees: AjouterCercleProcheRequest,
    artiste: Utilisateur = Depends(get_artiste_actuel),
    db: Session = Depends(get_db),
):
    pseudo_cible = (donnees.pseudo or "").strip().lstrip("@").strip()
    if not pseudo_cible:
        raise HTTPException(status_code=400, detail="Veuillez saisir un pseudo.")

    membre = (
        db.query(Utilisateur)
        .filter(func.lower(Utilisateur.pseudo) == pseudo_cible.lower(), Utilisateur.est_invite == False)
        .first()
    )
    if not membre:
        raise HTTPException(status_code=404, detail=f"Aucun compte trouvé pour @{pseudo_cible}.")
    if membre.id == artiste.id:
        raise HTTPException(status_code=400, detail="Vous ne pouvez pas vous ajouter vous-même.")

    deja = (
        db.query(MembreCercleProche)
        .filter(MembreCercleProche.artiste_id == artiste.id, MembreCercleProche.membre_id == membre.id)
        .first()
    )
    if deja:
        raise HTTPException(status_code=409, detail=f"@{membre.pseudo} fait déjà partie de votre Cercle Proche.")

    nouvelle_entree = MembreCercleProche(artiste_id=artiste.id, membre_id=membre.id)
    db.add(nouvelle_entree)
    db.commit()
    db.refresh(nouvelle_entree)
    return {
        "statut": "succès",
        "id": nouvelle_entree.id,
        "membre_id": membre.id,
        "pseudo": membre.pseudo,
        "est_artiste": bool(membre.est_artiste),
    }


@router.delete("/api/artiste/cercle-proche/{entree_id}")
def retirer_membre_cercle_proche(
    entree_id: int, artiste: Utilisateur = Depends(get_artiste_actuel), db: Session = Depends(get_db)
):
    entree = (
        db.query(MembreCercleProche)
        .filter(MembreCercleProche.id == entree_id, MembreCercleProche.artiste_id == artiste.id)
        .first()
    )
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
    artiste: Utilisateur = Depends(get_artiste_actuel),
    db: Session = Depends(get_db),
):
    nom_premier_upload, chemin_temp, sha256_hex, taille_octets = recevoir_fichier_temporaire_et_hasher(request, fichier)
    fichier_audio, _ = enregistrer_dans_coffre_fort_sha256(
        db=db,
        nom_premier_upload=nom_premier_upload,
        chemin_temp=chemin_temp,
        sha256_hex=sha256_hex,
        taille_octets=taille_octets,
        uploadeur_id=artiste.id,
    )

    liste_pseudos = [
        morceau.strip() for morceau in re.split(r"[,;\n]+", pseudos_destinataires or "") if morceau.strip()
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
    donnees: LivrerDepuisCoffreArtisteRequest,
    artiste: Utilisateur = Depends(get_artiste_actuel),
    db: Session = Depends(get_db),
):
    fichier_audio = db.query(FichierAudio).filter(FichierAudio.id == donnees.fichier_id).first()
    if not fichier_audio or not os.path.exists(fichier_audio.chemin_disque):
        raise HTTPException(status_code=404, detail="Morceau introuvable dans le coffre-fort.")

    possede = (
        db.query(EntreeBibliotheque)
        .filter(EntreeBibliotheque.utilisateur_id == artiste.id, EntreeBibliotheque.fichier_id == fichier_audio.id)
        .first()
    )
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
    donnees: VerrouillageArtisteRequest,
    artiste: Utilisateur = Depends(get_artiste_actuel),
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
        db.query(FichierAudio)
        .filter(
            FichierAudio.id == fichier_id,
            FichierAudio.artiste_certifie_id == artiste.id,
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
        db.query(EntreeBibliotheque).filter(
            EntreeBibliotheque.fichier_id == fich.id,
            EntreeBibliotheque.utilisateur_id != artiste.id,
        ).update(
            {"echange_autorise": False, "visibilite": "cachee", "est_public": False},
            synchronize_session=False,
        )
        db.query(Transfert).filter(
            Transfert.piste_id == fich.id,
            Transfert.createur_id != artiste.id,
        ).delete(synchronize_session=False)
    elif ancien_statut and not nouveau_statut:
        # Notifie les destinataires que le morceau est désormais déverrouillé !
        detenteurs = (
            db.query(EntreeBibliotheque)
            .filter(
                EntreeBibliotheque.fichier_id == fich.id,
                EntreeBibliotheque.utilisateur_id != artiste.id,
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

    enregistrer_log(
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
    artiste: Utilisateur = Depends(get_artiste_actuel), db: Session = Depends(get_db)
):
    """
    Statistiques 100 % privées de propagation des morceaux certifiés par l'artiste.
    Invisibilité Fantôme Admin totale : les comptes `est_admin == True` ainsi que la copie
    personnelle de l'artiste sont strictement exclus de tous les compteurs.
    """
    mes_fichiers = (
        db.query(FichierAudio)
        .filter(FichierAudio.artiste_certifie_id == artiste.id)
        .order_by(FichierAudio.date_creation.desc())
        .all()
    )

    quetes_actives_publiques = (
        db.query(Quete)
        .join(Utilisateur, Utilisateur.id == Quete.createur_id)
        .filter(Quete.statut == "active", Utilisateur.est_admin == False, Utilisateur.est_invite == False)
        .all()
    )

    pseudo_low = artiste.pseudo.lower()
    recherches_globales_artiste = sum(
        1 for q in quetes_actives_publiques if pseudo_low in f"{q.titre_recherche or ''} {q.description or ''}".lower()
    )

    maintenant = datetime.now(timezone.utc)
    cartes_pistes = []

    for fich in mes_fichiers:
        # 1. Téléchargements directs des liens initiaux (Transferts + Livraisons Artiste)
        dl_transferts = (
            db.query(func.coalesce(func.sum(Transfert.telechargements), 0))
            .filter(Transfert.piste_id == fich.id, Transfert.createur_id == artiste.id)
            .scalar()
            or 0
        )

        dl_livraisons = (
            db.query(func.coalesce(func.sum(LivraisonArtisteLien.telechargements), 0))
            .filter(LivraisonArtisteLien.fichier_id == fich.id, LivraisonArtisteLien.artiste_id == artiste.id)
            .scalar()
            or 0
        )

        nb_telechargements_directs = int(dl_transferts) + int(dl_livraisons)

        # 2. Présence réelle sur la plateforme (hors Admin, hors invités éphémères, hors coffre de l'artiste)
        nb_bibliotheques = (
            db.query(EntreeBibliotheque)
            .join(Utilisateur, Utilisateur.id == EntreeBibliotheque.utilisateur_id)
            .filter(
                EntreeBibliotheque.fichier_id == fich.id,
                Utilisateur.est_admin == False,
                Utilisateur.est_invite == False,
                Utilisateur.id != artiste.id,
            )
            .count()
        )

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
                f"Parti de {nb_liv_init} {mot_liv} — présent dans {nb_bibliotheques} {mot_bib} en {nb_jours} {mot_jour}"
            )

        cartes_pistes.append(
            {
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
                "phrase_propagation": phrase_prop,
            }
        )

    mes_liens = (
        db.query(LivraisonArtisteLien)
        .filter(LivraisonArtisteLien.artiste_id == artiste.id)
        .order_by(LivraisonArtisteLien.date_creation.desc())
        .limit(40)
        .all()
    )

    fichiers_map = {f.id: f.nom_original for f in mes_fichiers}
    liens_formates = []
    for l in mes_liens:
        nom_f = fichiers_map.get(l.fichier_id)
        if not nom_f:
            f_obj = db.query(FichierAudio).filter(FichierAudio.id == l.fichier_id).first()
            nom_f = f_obj.nom_original if f_obj else "Morceau"
        liens_formates.append(
            {
                "id": l.id,
                "code": l.code,
                "nom_fichier": nom_f,
                "nom_destinataire": l.nom_destinataire or "",
                "usage_unique": bool(l.usage_unique),
                "telechargements": l.telechargements,
                "est_consomme": bool(l.est_consomme),
                "date": str(l.date_creation).split()[0] if l.date_creation else "Récente",
            }
        )

    # Pistes présentes dans la bibliothèque personnelle de l'artiste pas encore certifiées
    entrees_biblio_artiste = (
        db.query(EntreeBibliotheque)
        .filter(EntreeBibliotheque.utilisateur_id == artiste.id)
        .order_by(EntreeBibliotheque.date_ajout.desc())
        .all()
    )
    pistes_non_certifiees = []
    for ent in entrees_biblio_artiste:
        f_nc = (
            db.query(FichierAudio)
            .filter(
                FichierAudio.id == ent.fichier_id,
                FichierAudio.artiste_certifie_id.is_(None),
            )
            .first()
        )
        if f_nc and os.path.exists(f_nc.chemin_disque):
            pistes_non_certifiees.append(
                {
                    "fichier_id": f_nc.id,
                    "nom_fichier": f_nc.nom_original,
                    "taille_mo": round((f_nc.taille_octets or 0) / (1024 * 1024), 2),
                }
            )

    return {
        "artiste": {
            "pseudo": artiste.pseudo,
        },
        "recherches_globales_artiste": recherches_globales_artiste,
        "pistes": cartes_pistes,
        "pistes_non_certifiees": pistes_non_certifiees,
        "liens_livraison": liens_formates,
    }


@router.delete("/api/artiste/livraisons/{livraison_id}")
def supprimer_lien_livraison_artiste(
    livraison_id: int, artiste: Utilisateur = Depends(get_artiste_actuel), db: Session = Depends(get_db)
):
    lien = (
        db.query(LivraisonArtisteLien)
        .filter(LivraisonArtisteLien.id == livraison_id, LivraisonArtisteLien.artiste_id == artiste.id)
        .first()
    )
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
    ip_client = extraire_ip_client(request)
    livraison = db.query(LivraisonArtisteLien).filter(LivraisonArtisteLien.code == code).first()
    if not livraison:
        verifier_limite_requetes(
            f"livraison_404:{ip_client}",
            max_essais=20,
            fenetre_secondes=300,
            message_erreur="Trop de codes de livraison invalides testés. Patientez quelques minutes.",
        )
        raise HTTPException(status_code=404, detail="Ce lien de livraison n'existe pas ou a été révoqué.")

    if livraison.est_consomme:
        raise HTTPException(status_code=410, detail="Ce lien à usage unique a déjà été utilisé.")

    artiste = db.query(Utilisateur).filter(Utilisateur.id == livraison.artiste_id).first()
    fich = db.query(FichierAudio).filter(FichierAudio.id == livraison.fichier_id).first()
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
        "date_creation": str(livraison.date_creation).split()[0] if livraison.date_creation else "Récente",
    }


@router.get("/api/livraisons/{code}/ecouter")
def ecouter_extrait_livraison_artiste(code: str, request: Request, db: Session = Depends(get_db)):
    livraison = db.query(LivraisonArtisteLien).filter(LivraisonArtisteLien.code == code).first()
    if not livraison:
        verifier_limite_requetes(
            f"livraison_404:{extraire_ip_client(request)}",
            max_essais=20,
            fenetre_secondes=300,
            message_erreur="Trop de codes de livraison invalides testés. Patientez quelques minutes.",
        )
        raise HTTPException(status_code=404, detail="Livraison introuvable.")
    if livraison.est_consomme:
        raise HTTPException(status_code=410, detail="Ce lien à usage unique a déjà été utilisé.")

    fich = db.query(FichierAudio).filter(FichierAudio.id == livraison.fichier_id).first()
    if not fich or not os.path.exists(fich.chemin_disque):
        raise HTTPException(status_code=404, detail="Fichier audio introuvable.")
    chemin_extrait = obtenir_ou_creer_extrait_20s(fich, db)
    return FileResponse(path=chemin_extrait, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@router.get("/api/livraisons/{code}/telecharger")
def telecharger_livraison_artiste(code: str, request: Request, db: Session = Depends(get_db)):
    ip_client = extraire_ip_client(request)
    livraison = db.query(LivraisonArtisteLien).filter(LivraisonArtisteLien.code == code).first()
    if not livraison:
        verifier_limite_requetes(
            f"livraison_404:{ip_client}",
            max_essais=20,
            fenetre_secondes=300,
            message_erreur="Trop de codes de livraison invalides testés. Patientez quelques minutes.",
        )
        raise HTTPException(status_code=404, detail="Livraison introuvable.")
    if livraison.est_consomme:
        raise HTTPException(status_code=410, detail="Ce lien à usage unique a déjà été utilisé.")

    fich = db.query(FichierAudio).filter(FichierAudio.id == livraison.fichier_id).first()
    if not fich or not os.path.exists(fich.chemin_disque):
        raise HTTPException(status_code=404, detail="Fichier audio introuvable.")

    # Invisibilité Fantôme Admin : ne consomme jamais le lien et n'incrémente pas les stats
    visiteur = obtenir_utilisateur_optionnel(request, db)
    if est_verrouille_pour_utilisateur(fich, visiteur):
        raise HTTPException(
            status_code=403,
            detail="Ce morceau est en mode Écoute seule (verrouillé par l'artiste). Ajoutez-le à votre bibliothèque pour l'écouter dans le lecteur.",
        )
    if not (visiteur and visiteur.est_admin and not visiteur.en_quarantaine):
        # Mise à jour atomique anti-Race Condition sur les livraisons à usage unique
        maj_vals = {LivraisonArtisteLien.telechargements: LivraisonArtisteLien.telechargements + 1}
        if livraison.usage_unique:
            maj_vals[LivraisonArtisteLien.est_consomme] = True
        nb_maj = (
            db.query(LivraisonArtisteLien)
            .filter(
                LivraisonArtisteLien.id == livraison.id,
                LivraisonArtisteLien.est_consomme == False,
            )
            .update(maj_vals, synchronize_session=False)
        )
        db.commit()
        if nb_maj == 0:
            raise HTTPException(status_code=410, detail="Ce lien à usage unique a déjà été utilisé.")

    return FileResponse(path=fich.chemin_disque, filename=fich.nom_original, media_type="application/octet-stream")


@router.post("/api/livraisons/{code}/reclamer")
def reclamer_livraison_dans_bibliotheque(
    code: str, utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)
):
    if utilisateur_actuel.est_invite:
        raise HTTPException(
            status_code=403,
            detail="Créez un compte gratuit ou connectez-vous pour ranger cette livraison dans votre bibliothèque privée.",
        )

    livraison = db.query(LivraisonArtisteLien).filter(LivraisonArtisteLien.code == code).with_for_update().first()
    if not livraison:
        raise HTTPException(status_code=404, detail="Ce lien de livraison n'existe pas.")
    if livraison.est_consomme:
        raise HTTPException(status_code=410, detail="Ce lien à usage unique a déjà été utilisé.")

    fich = db.query(FichierAudio).filter(FichierAudio.id == livraison.fichier_id).first()
    if not fich or not os.path.exists(fich.chemin_disque):
        raise HTTPException(status_code=404, detail="Le fichier audio n'est plus disponible.")

    # Se range en mode Privé (`cachee`) par défaut avec son Tampon Certifié intact
    entree, _ = lier_fichier_a_bibliotheque_dj(
        db=db, utilisateur_id=utilisateur_actuel.id, fichier_audio=fich, visibilite="cachee"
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
        "message": f"« {fich.nom_original} » a été rangé en mode Privé dans votre bibliothèque.",
    }
