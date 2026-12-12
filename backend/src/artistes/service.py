import os
import re
import uuid
from typing import List, Optional

from fastapi import HTTPException, Request
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.artistes.models import LivraisonArtisteLien
from src.audit.service import enregistrer_log
from src.bibliotheque.models import FichierAudio
from src.bibliotheque.storage import lier_fichier_a_bibliotheque_dj
from src.notifications.service import creer_notification
from src.security import generer_code_securise
from src.utilisateurs.models import Utilisateur


def _compter_recherches_actives_pour_piste(
    quetes_actives_publiques: list, nom_original: str, pseudo_artiste: str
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
        sans_pseudo = sans_pseudo[len(pseudo_low) :].strip()

    mots_cles = [
        m
        for m in re.findall(r"[a-z0-9àâäéèêëîïôöùûüç]{3,}", sans_pseudo or base)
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
    artiste: Utilisateur,
    fichier_audio: FichierAudio,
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
    for p in pseudos_bruts or []:
        net = (p or "").strip().lstrip("@").strip()
        if net and net.lower() not in vus:
            vus.add(net.lower())
            pseudos_uniques.append(net)

    destinataires_resolus = []
    for p in pseudos_uniques:
        if p.lower() == artiste.pseudo.lower():
            continue
        cible = (
            db.query(Utilisateur)
            .filter(func.lower(Utilisateur.pseudo) == p.lower(), Utilisateur.est_invite == False)
            .first()
        )
        if not cible:
            raise HTTPException(
                status_code=404,
                detail=f"Utilisateur introuvable : @{p}. Vérifiez l'orthographe ou générez un lien sans compte.",
            )
        destinataires_resolus.append(cible)

    if not destinataires_resolus and not creer_lien_externe and not autoriser_depot_seul:
        raise HTTPException(
            status_code=400,
            detail="Sélectionnez au moins un destinataire (@pseudo ou Cercle Proche) ou activez le lien de livraison.",
        )

    pseudos_livres = []
    for dest in destinataires_resolus:
        # Livraison directe en mode Privé (`cachee`) par défaut !
        _, deja_possede = lier_fichier_a_bibliotheque_dj(
            db=db, utilisateur_id=dest.id, fichier_audio=fichier_audio, visibilite="cachee"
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
                f"{artiste.pseudo} vous a envoyé « {fichier_audio.nom_original} » (Original Certifié).{suffixe_verrou}"
            ),
            lien="/bibliotheque",
        )
        pseudos_livres.append(dest.pseudo)

    infos_lien = None
    if creer_lien_externe:
        code_livraison = ""
        for _ in range(15):
            cand = generer_code_securise(10)
            if not db.query(LivraisonArtisteLien).filter(LivraisonArtisteLien.code == cand).first():
                code_livraison = cand
                break
        if not code_livraison:
            code_livraison = uuid.uuid4().hex[:10].upper()

        nom_dest_propre = (
            nom_destinataire_lien.strip()[:100] if (nom_destinataire_lien and nom_destinataire_lien.strip()) else None
        )
        nouvelle_livraison = LivraisonArtisteLien(
            code=code_livraison,
            artiste_id=artiste.id,
            fichier_id=fichier_audio.id,
            nom_destinataire=nom_dest_propre,
            usage_unique=bool(lien_usage_unique),
            telechargements=0,
            est_consomme=False,
        )
        db.add(nouvelle_livraison)
        if not artiste.est_admin:
            fichier_audio.nb_livraisons_initiales = (fichier_audio.nb_livraisons_initiales or 0) + 1
        db.flush()

        infos_lien = {
            "id": nouvelle_livraison.id,
            "code": nouvelle_livraison.code,
            "nom_destinataire": nouvelle_livraison.nom_destinataire or "",
            "usage_unique": bool(nouvelle_livraison.usage_unique),
        }

    enregistrer_log(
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
        "lien_livraison": infos_lien,
    }
