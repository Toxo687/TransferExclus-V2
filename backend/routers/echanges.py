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
from routers.amis import decrire_statut_relation, obtenir_blocage_entre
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

def ajouter_message_systeme_echange(db: Session, echange_id: int, contenu: str):
    db.add(models.MessageEchange(
        echange_id=echange_id,
        auteur_id=None,
        auteur_pseudo="Suivi Salle",
        type_message="systeme",
        contenu=contenu[:600]
    ))


@router.post("/api/echanges/creer", response_model=schemas.EchangeResponse)
def creer_echange(
    request: Request,
    donnees: Optional[schemas.EchangeCreate] = Body(default=None),
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    core.verifier_limite_requetes(
        f"creer_salle:{utilisateur_actuel.id}",
        max_essais=20,
        fenetre_secondes=900,
        message_erreur="Trop de salles ouvertes récemment. Patientez quelques minutes.",
    )
    code_unique = ""
    for _ in range(15):
        cand = core.generer_code_securise(8)
        if not db.query(models.Echange).filter(models.Echange.code == cand).first():
            code_unique = cand
            break
    if not code_unique:
        code_unique = uuid.uuid4().hex[:8].upper()
    nom_propre = donnees.nom.strip()[:120] if (donnees and donnees.nom and donnees.nom.strip()) else None

    nouvel_echange = models.Echange(
        code=code_unique,
        nom=nom_propre,
        createur_id=utilisateur_actuel.id
    )
    db.add(nouvel_echange)
    db.flush()
    ajouter_message_systeme_echange(
        db,
        nouvel_echange.id,
        f"Salle ouverte par {utilisateur_actuel.pseudo}. Le tchat disparaîtra automatiquement dès la fin de l'échange."
    )
    core.enregistrer_log(
        db=db,
        categorie="echange",
        action="salle_creee",
        request=request,
        utilisateur=utilisateur_actuel,
        ressource_type="echange",
        ressource_id=code_unique,
        contenu=nom_propre or "Salle sans titre",
    )
    db.commit()
    db.refresh(nouvel_echange)
    return nouvel_echange


MAX_PISTES_SALLE_PREMIUM = 5


def assurer_pistes_echange_synchronisees(db: Session, echange: models.Echange) -> Tuple[List[models.PisteEchange], List[models.PisteEchange]]:
    """
    Garantit la rétrocompatibilité entre les colonnes historiques (`piste_createur_id` / `piste_invite_id`)
    et la table multi-pistes `echanges_pistes` (jusqu'à 5 morceaux par côté).
    """
    items = db.query(models.PisteEchange).filter(
        models.PisteEchange.echange_id == echange.id
    ).order_by(models.PisteEchange.ordre.asc(), models.PisteEchange.id.asc()).all()

    pistes_c = [it for it in items if it.role == "createur"]
    pistes_i = [it for it in items if it.role == "invite"]
    modifie = False

    if not pistes_c and echange.piste_createur_id:
        it_c = models.PisteEchange(
            echange_id=echange.id,
            role="createur",
            utilisateur_id=echange.createur_id,
            fichier_id=echange.piste_createur_id,
            ordre=1
        )
        db.add(it_c)
        db.flush()
        pistes_c = [it_c]
        modifie = True

    if not pistes_i and echange.piste_invite_id and echange.invite_id:
        it_i = models.PisteEchange(
            echange_id=echange.id,
            role="invite",
            utilisateur_id=echange.invite_id,
            fichier_id=echange.piste_invite_id,
            ordre=1
        )
        db.add(it_i)
        db.flush()
        pistes_i = [it_i]
        modifie = True

    premier_c = pistes_c[0].fichier_id if pistes_c else None
    premier_i = pistes_i[0].fichier_id if pistes_i else None
    if echange.piste_createur_id != premier_c:
        echange.piste_createur_id = premier_c
        modifie = True
    if echange.piste_invite_id != premier_i:
        echange.piste_invite_id = premier_i
        modifie = True

    if modifie:
        db.flush()

    return pistes_c, pistes_i


def salle_autorise_multi_pistes(db: Session, createur: Optional[models.Utilisateur], invite: Optional[models.Utilisateur]) -> bool:
    """
    Règle produit : si au moins l'un des deux participants présents dans la salle est Premium,
    le mode multi-pistes (jusqu'à 5 sons de chaque côté) est débloqué pour toute la salle.
    Lorsque le mode Premium est masqué par l'Admin, seul l'Admin garde le multi-pistes.
    """
    if not core.est_premium_actif_plateforme(db):
        return bool((createur and createur.est_admin) or (invite and invite.est_admin))
    prem_c = synchroniser_statut_premium(db, createur, commit=False) if createur else False
    prem_i = synchroniser_statut_premium(db, invite, commit=False) if invite else False
    return bool(prem_c or prem_i)


@router.get("/api/echanges/historique/mes-salles")
def recuperer_historique(utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    echanges = db.query(models.Echange).filter(
        (models.Echange.createur_id == utilisateur_actuel.id) |
        (models.Echange.invite_id == utilisateur_actuel.id)
    ).order_by(models.Echange.date_creation.desc()).all()

    mes_signalements = {
        s.echange_id: s.statut
        for s in db.query(models.Signalement).filter(
            models.Signalement.plaignant_id == utilisateur_actuel.id,
            models.Signalement.echange_id.isnot(None)
        ).all()
    }

    cache_artistes = {}
    resultat = []
    for e in echanges:
        mon_role = "Créateur" if e.createur_id == utilisateur_actuel.id else "Invité"
        autre_id = e.invite_id if mon_role == "Créateur" else e.createur_id
        autre_dj = "En attente..."
        if autre_id:
            autre_user = db.query(models.Utilisateur).filter(models.Utilisateur.id == autre_id).first()
            if autre_user:
                autre_dj = autre_user.pseudo

        pistes_c, pistes_i = assurer_pistes_echange_synchronisees(db, e)
        items_recus = pistes_i if mon_role == "Créateur" else pistes_c
        items_envoyes = pistes_c if mon_role == "Créateur" else pistes_i

        noms_recus = []
        premier_fich_recu = None
        if e.statut == "termine":
            for it in items_recus:
                f = db.query(models.FichierAudio).filter(models.FichierAudio.id == it.fichier_id).first()
                if f:
                    if premier_fich_recu is None:
                        premier_fich_recu = f
                    noms_recus.append(f.nom_original)

        peut_signaler = (
            not utilisateur_actuel.est_invite
            and autre_id is not None
            and e.statut in ("termine", "annule")
        )

        resume_recu = None
        if noms_recus:
            resume_recu = noms_recus[0] if len(noms_recus) == 1 else f"{noms_recus[0]} (+{len(noms_recus) - 1} autre(s))"

        resultat.append({
            "id": e.id,
            "code": e.code,
            "nom": e.nom,
            "statut": e.statut,
            "date": str(e.date_creation).split()[0] if e.date_creation else "Récente",
            "mon_role": mon_role,
            "autre_dj": autre_dj,
            "autre_dj_id": autre_id,
            "statut_amitie": decrire_statut_relation(db, utilisateur_actuel.id, autre_id)[0] if (not utilisateur_actuel.est_invite and autre_id) else "indisponible",
            "nb_pistes_envoyees": len(items_envoyes),
            "nb_pistes_recues": len(items_recus),
            "pistes_recues_noms": noms_recus,
            "piste_recue_nom": resume_recu,
            "piste_recue_artiste_certifie": obtenir_pseudo_artiste_certifie(db, premier_fich_recu, cache_artistes) if premier_fich_recu else None,
            "peut_signaler": peut_signaler,
            "deja_signale": e.id in mes_signalements,
            "statut_signalement": mes_signalements.get(e.id)
        })
    db.commit()
    return resultat


@router.get("/api/echanges/{code}")
def obtenir_echange(
    code: str,
    request: Request,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    ip_client = core.extraire_ip_client(request)
    # Limite anti-énumération de codes (autorise le polling légitime de la salle active)
    code_propre = (code or "").strip().upper()
    echange = (
        db.query(models.Echange)
        .filter(models.Echange.code == code_propre)
        .with_for_update()
        .first()
    )
    if not echange:
        core.verifier_limite_requetes(
            f"salle_404:{ip_client}",
            max_essais=20,
            fenetre_secondes=300,
            message_erreur="Trop de codes de salle invalides testés. Patientez quelques minutes.",
        )
        raise HTTPException(status_code=404, detail="Cette salle n'existe pas.")

    if echange.createur_id != utilisateur_actuel.id:
        if echange.invite_id is None:
            if echange.statut != "en_attente":
                raise HTTPException(status_code=403, detail="Cette salle d'échange est fermée.")
            if obtenir_blocage_entre(db, echange.createur_id, utilisateur_actuel.id):
                raise HTTPException(status_code=403, detail="Vous ne pouvez pas rejoindre cette salle.")
            echange.invite_id = utilisateur_actuel.id
            ajouter_message_systeme_echange(db, echange.id, f"{utilisateur_actuel.pseudo} a rejoint la salle.")
            core.enregistrer_log(
                db=db,
                categorie="echange",
                action="salle_rejointe",
                request=request,
                utilisateur=utilisateur_actuel,
                cible_utilisateur_id=echange.createur_id,
                ressource_type="echange",
                ressource_id=echange.code,
            )
            db.commit()
        elif echange.invite_id != utilisateur_actuel.id:
            raise HTTPException(status_code=403, detail="Cette salle est déjà pleine.")

    createur = db.query(models.Utilisateur).filter(models.Utilisateur.id == echange.createur_id).first()
    invite = db.query(models.Utilisateur).filter(models.Utilisateur.id == echange.invite_id).first() if echange.invite_id else None

    pistes_c_rows, pistes_i_rows = assurer_pistes_echange_synchronisees(db, echange)
    db.commit()

    mon_role = "createur" if echange.createur_id == utilisateur_actuel.id else "invite"
    prem_plateforme = core.est_premium_actif_plateforme(db)
    multi_debloque = salle_autorise_multi_pistes(db, createur, invite)
    est_prem_appelant = bool(
        synchroniser_statut_premium(db, utilisateur_actuel, commit=False)
        and (prem_plateforme or utilisateur_actuel.est_admin)
    )

    mes_possessions_ids = set()
    if echange.statut != "termine":
        mes_possessions_ids = {
            r.fichier_id for r in db.query(models.EntreeBibliotheque).filter(
                models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id
            ).all()
        }

    cache_artistes = {}

    def formater_liste_pistes(rows: List[models.PisteEchange], est_cote_adverse: bool):
        sortie = []
        for idx, it in enumerate(rows, start=1):
            f = db.query(models.FichierAudio).filter(models.FichierAudio.id == it.fichier_id).first()
            if not f:
                continue
            # Pastille « Dispo sur YouTube » strictement réservée aux membres Premium
            yt_visible = bool(est_prem_appelant and f.youtube_detecte)
            sortie.append({
                "item_id": it.id,
                "ordre": idx,
                "fichier_id": f.id,
                "nom_fichier": f.nom_original,
                "taille_mo": round((f.taille_octets or 0) / (1024 * 1024), 2),
                "artiste_certifie_pseudo": obtenir_pseudo_artiste_certifie(db, f, cache_artistes),
                "deja_possedee": bool(est_cote_adverse and echange.statut != "termine" and (f.id in mes_possessions_ids)),
                "youtube_detecte": yt_visible,
                "youtube_url": f.youtube_url if yt_visible else None,
                "youtube_titre": f.youtube_titre if yt_visible else None,
                "youtube_chaine_nom": f.youtube_chaine_nom if yt_visible else None,
            })
        return sortie

    liste_createur = formater_liste_pistes(pistes_c_rows, mon_role == "invite")
    liste_invite = formater_liste_pistes(pistes_i_rows, mon_role == "createur")
    liste_adverse = liste_invite if mon_role == "createur" else liste_createur
    nb_doublons_adverses = sum(1 for p in liste_adverse if p["deja_possedee"])

    fich_c = db.query(models.FichierAudio).filter(models.FichierAudio.id == echange.piste_createur_id).first() if echange.piste_createur_id else None
    fich_i = db.query(models.FichierAudio).filter(models.FichierAudio.id == echange.piste_invite_id).first() if echange.piste_invite_id else None

    return {
        "id": echange.id,
        "code": echange.code,
        "nom": echange.nom,
        "statut": echange.statut,
        "createur_pseudo": createur.pseudo if createur else "Inconnu",
        "createur_est_artiste": bool(createur and createur.est_artiste),
        "createur_est_premium": bool(createur and createur.est_premium and (prem_plateforme or utilisateur_actuel.est_admin)),
        "createur_est_invite_ephemere": bool(createur and createur.est_invite),
        "createur_echanges_reussis": compter_echanges_reussis_utilisateur(db, createur.id) if createur else 0,
        "invite_pseudo": invite.pseudo if invite else None,
        "invite_est_artiste": bool(invite and invite.est_artiste),
        "invite_est_premium": bool(invite and invite.est_premium and (prem_plateforme or utilisateur_actuel.est_admin)),
        "invite_est_invite_ephemere": bool(invite and invite.est_invite) if invite else False,
        "invite_echanges_reussis": compter_echanges_reussis_utilisateur(db, invite.id) if invite else 0,
        "mon_role": mon_role,
        "autre_dj_id": (echange.invite_id if mon_role == "createur" else echange.createur_id),
        "statut_amitie_autre": decrire_statut_relation(db, utilisateur_actuel.id, (echange.invite_id if mon_role == "createur" else echange.createur_id))[0] if not utilisateur_actuel.est_invite else "indisponible",
        "multi_pistes_debloque": multi_debloque,
        "max_pistes_par_cote": MAX_PISTES_SALLE_PREMIUM if multi_debloque else 1,
        "pistes_createur": liste_createur,
        "pistes_invite": liste_invite,
        "nb_doublons_adverses": nb_doublons_adverses,
        "piste_createur_id": echange.piste_createur_id,
        "piste_invite_id": echange.piste_invite_id,
        "piste_createur_nom": fich_c.nom_original if fich_c else None,
        "piste_invite_nom": fich_i.nom_original if fich_i else None,
        "piste_createur_artiste_certifie": obtenir_pseudo_artiste_certifie(db, fich_c, cache_artistes),
        "piste_invite_artiste_certifie": obtenir_pseudo_artiste_certifie(db, fich_i, cache_artistes),
        "piste_adverse_deja_possedee": nb_doublons_adverses > 0,
        "validation_createur": echange.validation_createur,
        "validation_invite": echange.validation_invite
    }


@router.post("/api/echanges/{code}/pistes")
def ajouter_piste_echange(
    code: str,
    choix: schemas.ChoixPiste,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    """
    Ajoute un morceau au lot du participant (jusqu'à 5 par côté si au moins 1 DJ de la salle est Premium,
    sinon limité au 1 contre 1 gratuit). Toute modification réinitialise immédiatement les deux validations.
    """
    echange = db.query(models.Echange).filter(models.Echange.code == code).with_for_update().first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")
    if echange.statut != "en_attente":
        raise HTTPException(status_code=400, detail="Cet échange n'est plus actif.")

    if echange.createur_id == utilisateur_actuel.id:
        mon_role = "createur"
    elif echange.invite_id == utilisateur_actuel.id:
        mon_role = "invite"
    else:
        raise HTTPException(status_code=403, detail="Vous n'êtes pas participant de cette salle.")

    resolu = resoudre_possession_dj(db, utilisateur_actuel.id, choix.piste_id)
    if not resolu:
        raise HTTPException(status_code=404, detail="Piste introuvable dans votre bibliothèque.")
    _, fichier_audio = resolu

    if core.est_verrouille_pour_utilisateur(fichier_audio, utilisateur_actuel):
        raise HTTPException(
            status_code=403,
            detail="Ce morceau est en mode Écoute seule (verrouillé par l'artiste) : vous ne pouvez pas le déposer dans une salle d'échange.",
        )

    createur = db.query(models.Utilisateur).filter(models.Utilisateur.id == echange.createur_id).first()
    invite = db.query(models.Utilisateur).filter(models.Utilisateur.id == echange.invite_id).first() if echange.invite_id else None
    multi_debloque = salle_autorise_multi_pistes(db, createur, invite)

    pistes_c, pistes_i = assurer_pistes_echange_synchronisees(db, echange)
    mes_items = pistes_c if mon_role == "createur" else pistes_i

    if any(it.fichier_id == fichier_audio.id for it in mes_items):
        raise HTTPException(status_code=400, detail="Ce morceau est déjà déposé de votre côté.")

    if len(mes_items) >= MAX_PISTES_SALLE_PREMIUM:
        raise HTTPException(
            status_code=400,
            detail=f"Vous avez atteint la limite maximale de {MAX_PISTES_SALLE_PREMIUM} morceaux par côté."
        )

    if len(mes_items) >= 1 and not multi_debloque:
        raise HTTPException(
            status_code=403,
            detail="MULTI_PISTES_PREMIUM_REQUIS: Les échanges multi-pistes (jusqu'à 5 morceaux par côté) font partie des avantages TrackDeck Premium."
        )

    nouvel_ordre = (max((it.ordre for it in mes_items), default=0) + 1)
    nouvel_item = models.PisteEchange(
        echange_id=echange.id,
        role=mon_role,
        utilisateur_id=utilisateur_actuel.id,
        fichier_id=fichier_audio.id,
        ordre=nouvel_ordre
    )
    db.add(nouvel_item)
    db.flush()

    assurer_pistes_echange_synchronisees(db, echange)
    avait_validations = bool(echange.validation_createur or echange.validation_invite)
    echange.validation_createur = False
    echange.validation_invite = False

    nb_total_cote = len(mes_items) + 1
    suffixe_reset = " (validations réinitialisées)" if avait_validations else ""
    ajouter_message_systeme_echange(
        db,
        echange.id,
        f"{utilisateur_actuel.pseudo} a déposé « {fichier_audio.nom_original} » ({nb_total_cote} piste(s) de son côté){suffixe_reset}."
    )

    db.commit()
    return {
        "statut": "succès",
        "item_id": nouvel_item.id,
        "nb_pistes_cote": nb_total_cote,
        "validations_reinitialisees": avait_validations
    }


@router.delete("/api/echanges/{code}/pistes/{item_id}")
def retirer_piste_echange(
    code: str,
    item_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    echange = db.query(models.Echange).filter(models.Echange.code == code).with_for_update().first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")
    if echange.statut != "en_attente":
        raise HTTPException(status_code=400, detail="Impossible de modifier un échange clôturé.")

    mon_role = "createur" if echange.createur_id == utilisateur_actuel.id else ("invite" if echange.invite_id == utilisateur_actuel.id else None)
    if not mon_role:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    assurer_pistes_echange_synchronisees(db, echange)
    item = db.query(models.PisteEchange).filter(
        models.PisteEchange.id == item_id,
        models.PisteEchange.echange_id == echange.id,
        models.PisteEchange.role == mon_role
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Piste introuvable dans votre sélection.")

    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == item.fichier_id).first()
    nom_retire = fich.nom_original if fich else "une piste"
    fid_retire = item.fichier_id

    db.delete(item)
    db.flush()

    restants = db.query(models.PisteEchange).filter(
        models.PisteEchange.echange_id == echange.id,
        models.PisteEchange.role == mon_role
    ).order_by(models.PisteEchange.ordre.asc(), models.PisteEchange.id.asc()).all()
    for idx, r in enumerate(restants, start=1):
        r.ordre = idx

    echange.piste_createur_id = restants[0].fichier_id if (mon_role == "createur" and restants) else (None if mon_role == "createur" else echange.piste_createur_id)
    echange.piste_invite_id = restants[0].fichier_id if (mon_role == "invite" and restants) else (None if mon_role == "invite" else echange.piste_invite_id)
    echange.validation_createur = False
    echange.validation_invite = False

    ajouter_message_systeme_echange(
        db,
        echange.id,
        f"{utilisateur_actuel.pseudo} a retiré « {nom_retire} » de la salle (validations réinitialisées)."
    )
    db.flush()
    compter_references_et_purger_si_orphelin(db, fid_retire)
    db.commit()
    return {"statut": "succès", "validations_reinitialisees": True}


@router.put("/api/echanges/{code}/choisir-piste")
def choisir_piste_echange(
    code: str,
    choix: schemas.ChoixPiste,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    """Route rétrocompatible de remplacement direct (1 contre 1) ou premier dépôt."""
    echange = db.query(models.Echange).filter(models.Echange.code == code).with_for_update().first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")

    if echange.statut != "en_attente":
        raise HTTPException(status_code=400, detail="Cet échange n'est plus actif.")

    resolu = resoudre_possession_dj(db, utilisateur_actuel.id, choix.piste_id)
    if not resolu:
        raise HTTPException(status_code=404, detail="Piste introuvable dans votre bibliothèque.")
    _, fichier_audio = resolu

    if core.est_verrouille_pour_utilisateur(fichier_audio, utilisateur_actuel):
        raise HTTPException(
            status_code=403,
            detail="Ce morceau est en mode Écoute seule (verrouillé par l'artiste) : vous ne pouvez pas le déposer dans une salle d'échange.",
        )

    if echange.createur_id == utilisateur_actuel.id:
        mon_role = "createur"
    elif echange.invite_id == utilisateur_actuel.id:
        mon_role = "invite"
    else:
        raise HTTPException(status_code=403, detail="Vous n'êtes pas participant de cette salle.")

    pistes_c, pistes_i = assurer_pistes_echange_synchronisees(db, echange)
    mes_items = pistes_c if mon_role == "createur" else pistes_i
    etait_remplacement = len(mes_items) > 0

    anciens_fids = [it.fichier_id for it in mes_items]
    for it in mes_items:
        db.delete(it)
    db.flush()

    nouvel_item = models.PisteEchange(
        echange_id=echange.id,
        role=mon_role,
        utilisateur_id=utilisateur_actuel.id,
        fichier_id=fichier_audio.id,
        ordre=1
    )
    db.add(nouvel_item)
    if mon_role == "createur":
        echange.piste_createur_id = fichier_audio.id
    else:
        echange.piste_invite_id = fichier_audio.id

    echange.validation_createur = False
    echange.validation_invite = False
    db.flush()

    for afid in anciens_fids:
        if afid != fichier_audio.id:
            compter_references_et_purger_si_orphelin(db, afid)

    if etait_remplacement:
        ajouter_message_systeme_echange(
            db,
            echange.id,
            f"{utilisateur_actuel.pseudo} a remplacé sa piste par « {fichier_audio.nom_original} » (validations réinitialisées)."
        )
    else:
        ajouter_message_systeme_echange(
            db,
            echange.id,
            f"{utilisateur_actuel.pseudo} a déposé la piste « {fichier_audio.nom_original} »."
        )

    db.commit()
    return {"statut": "succès", "validations_reinitialisees": True}


@router.put("/api/echanges/{code}/valider")
def valider_echange(
    code: str,
    request: Request,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    echange = db.query(models.Echange).filter(models.Echange.code == code).with_for_update().first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")

    if echange.statut == "termine":
        return {"statut": "succès"}
    if echange.statut == "annule":
        raise HTTPException(status_code=400, detail="Cet échange a été annulé.")

    pistes_c, pistes_i = assurer_pistes_echange_synchronisees(db, echange)
    if not pistes_c or not pistes_i:
        raise HTTPException(
            status_code=400,
            detail="Chaque participant doit déposer au moins une piste avant de pouvoir verrouiller l'échange."
        )

    deja_valide = False
    if echange.createur_id == utilisateur_actuel.id:
        deja_valide = bool(echange.validation_createur)
        echange.validation_createur = True
    elif echange.invite_id == utilisateur_actuel.id:
        deja_valide = bool(echange.validation_invite)
        echange.validation_invite = True
    else:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    if not deja_valide:
        ajouter_message_systeme_echange(db, echange.id, f"{utilisateur_actuel.pseudo} a verrouillé son accord.")

    if echange.validation_createur and echange.validation_invite and echange.statut != "termine":
        echange.statut = "termine"
        ajouter_message_systeme_echange(db, echange.id, "Double validation confirmée — l'ensemble des pistes est déverrouillé et le tchat est clôturé.")

        createur = db.query(models.Utilisateur).filter(models.Utilisateur.id == echange.createur_id).first()
        invite = db.query(models.Utilisateur).filter(models.Utilisateur.id == echange.invite_id).first()

        fichiers_c = [
            db.query(models.FichierAudio).filter(models.FichierAudio.id == it.fichier_id).first()
            for it in pistes_c
        ]
        fichiers_c = [f for f in fichiers_c if f is not None]

        fichiers_i = [
            db.query(models.FichierAudio).filter(models.FichierAudio.id == it.fichier_id).first()
            for it in pistes_i
        ]
        fichiers_i = [f for f in fichiers_i if f is not None]

        est_echange_fantome_admin = bool((createur and createur.est_admin) or (invite and invite.est_admin))
        if not est_echange_fantome_admin:
            deja_incrementes = set()
            for f in (fichiers_c + fichiers_i):
                if f.id not in deja_incrementes:
                    f.nb_echanges_generes = (f.nb_echanges_generes or 0) + 1
                    deja_incrementes.add(f.id)

        if createur and not createur.est_invite and fichiers_i:
            for fi in fichiers_i:
                lier_fichier_a_bibliotheque_dj(db, createur.id, fi, "publique_echangeable")
            resume_i = f"« {fichiers_i[0].nom_original} »" if len(fichiers_i) == 1 else f"{len(fichiers_i)} pistes (dont « {fichiers_i[0].nom_original} »)"
            creer_notification(
                db,
                createur.id,
                "Échange terminé",
                f"Vous avez reçu {resume_i} dans votre bibliothèque suite à l'échange en salle {echange.code}.",
                "/bibliotheque"
            )

        if invite and not invite.est_invite and fichiers_c:
            for fc in fichiers_c:
                lier_fichier_a_bibliotheque_dj(db, invite.id, fc, "publique_echangeable")
            resume_c = f"« {fichiers_c[0].nom_original} »" if len(fichiers_c) == 1 else f"{len(fichiers_c)} pistes (dont « {fichiers_c[0].nom_original} »)"
            creer_notification(
                db,
                invite.id,
                "Échange terminé",
                f"Vous avez reçu {resume_c} dans votre bibliothèque suite à l'échange en salle {echange.code}.",
                "/bibliotheque"
            )

        if not est_echange_fantome_admin:
            verifier_et_recompenser_parrainage_utilisateur(db, createur)
            verifier_et_recompenser_parrainage_utilisateur(db, invite)

        core.enregistrer_log(
            db=db,
            categorie="echange",
            action="echange_termine",
            request=request,
            utilisateur=utilisateur_actuel,
            cible=(invite if utilisateur_actuel.id == echange.createur_id else createur),
            ressource_type="echange",
            ressource_id=echange.code,
            metadonnees={
                "pistes_createur": [f.nom_original for f in fichiers_c],
                "pistes_invite": [f.nom_original for f in fichiers_i],
            },
        )

    db.commit()
    return {"statut": "succès"}


@router.get("/api/echanges/{code}/telecharger")
def telecharger_piste_echange(code: str, utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel), db: Session = Depends(get_db)):
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange or echange.statut != "termine":
        raise HTTPException(status_code=403, detail="Échange non terminé.")

    pistes_c, pistes_i = assurer_pistes_echange_synchronisees(db, echange)
    if echange.createur_id == utilisateur_actuel.id:
        fichier_id = pistes_i[0].fichier_id if pistes_i else echange.piste_invite_id
    elif echange.invite_id == utilisateur_actuel.id:
        fichier_id = pistes_c[0].fichier_id if pistes_c else echange.piste_createur_id
    else:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    fichier_audio = db.query(models.FichierAudio).filter(models.FichierAudio.id == fichier_id).first()
    if not fichier_audio or not os.path.exists(fichier_audio.chemin_disque):
        raise HTTPException(status_code=404, detail="La musique n'existe plus sur le serveur.")

    return FileResponse(
        path=fichier_audio.chemin_disque,
        filename=fichier_audio.nom_original,
        media_type="application/octet-stream"
    )


@router.get("/api/echanges/{code}/telecharger-piste/{item_id}")
def telecharger_piste_multi_echange(
    code: str,
    item_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    """Télécharge un morceau précis déverrouillé à l'issue d'un échange (1 contre 1 ou multi-pistes)."""
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange or echange.statut != "termine":
        raise HTTPException(status_code=403, detail="Échange non terminé.")

    if echange.createur_id == utilisateur_actuel.id:
        role_autorise = "invite"
    elif echange.invite_id == utilisateur_actuel.id:
        role_autorise = "createur"
    else:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    assurer_pistes_echange_synchronisees(db, echange)
    item = db.query(models.PisteEchange).filter(
        models.PisteEchange.id == item_id,
        models.PisteEchange.echange_id == echange.id,
        models.PisteEchange.role == role_autorise
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Piste introuvable dans cet échange.")

    fichier_audio = db.query(models.FichierAudio).filter(models.FichierAudio.id == item.fichier_id).first()
    if not fichier_audio or not os.path.exists(fichier_audio.chemin_disque):
        raise HTTPException(status_code=404, detail="La musique n'existe plus sur le serveur.")

    return FileResponse(
        path=fichier_audio.chemin_disque,
        filename=fichier_audio.nom_original,
        media_type="application/octet-stream"
    )


@router.get("/api/echanges/{code}/ecouter-piste/{item_id}")
def ecouter_piste_multi_echange(
    code: str,
    item_id: int,
    request: Request,
    mt: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Renvoie strictement l'extrait tronqué de 20 secondes côté serveur pour chaque piste déposée."""
    appelant = core.verifier_appelant_media(request, db, "echange", f"{code}:{item_id}", mt)
    if not appelant or appelant.en_quarantaine:
        raise HTTPException(status_code=401, detail="Authentification invalide ou compte suspendu.")

    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")
    if appelant.id not in [echange.createur_id, echange.invite_id]:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    assurer_pistes_echange_synchronisees(db, echange)
    item = db.query(models.PisteEchange).filter(
        models.PisteEchange.id == item_id,
        models.PisteEchange.echange_id == echange.id
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Piste introuvable.")

    fichier_audio = db.query(models.FichierAudio).filter(models.FichierAudio.id == item.fichier_id).first()
    chemin_extrait = obtenir_ou_creer_extrait_20s(fichier_audio, db)
    return FileResponse(
        path=chemin_extrait,
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store"}
    )


@router.get("/api/echanges/{code}/ecouter/{role}")
def ecouter_piste_echange(
    code: str,
    role: str,
    request: Request,
    mt: Optional[str] = None,
    db: Session = Depends(get_db),
):
    appelant = core.verifier_appelant_media(request, db, "echange", f"{code}:{role}", mt)
    if not appelant or appelant.en_quarantaine:
        raise HTTPException(status_code=401, detail="Authentification invalide ou compte suspendu.")

    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")

    if appelant.id not in [echange.createur_id, echange.invite_id]:
        raise HTTPException(status_code=403, detail="Non autorisé.")

    fichier_id = echange.piste_createur_id if role == "createur" else echange.piste_invite_id
    if not fichier_id:
        raise HTTPException(status_code=404, detail="Piste non choisie.")

    fichier_audio = db.query(models.FichierAudio).filter(models.FichierAudio.id == fichier_id).first()
    chemin_extrait = obtenir_ou_creer_extrait_20s(fichier_audio, db)
    return FileResponse(
        path=chemin_extrait,
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store"}
    )


@router.put("/api/echanges/{code}/annuler")
def annuler_echange(
    code: str,
    request: Request,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")
    if utilisateur_actuel.id not in (echange.createur_id, echange.invite_id):
        raise HTTPException(status_code=403, detail="Non autorisé.")
    if echange.statut == "termine":
        raise HTTPException(status_code=400, detail="Impossible d'annuler un échange déjà terminé.")
    if echange.statut == "annule":
        return {"statut": "annule"}

    pistes_c, pistes_i = assurer_pistes_echange_synchronisees(db, echange)
    fids = {it.fichier_id for it in (pistes_c + pistes_i)}
    if echange.piste_createur_id:
        fids.add(echange.piste_createur_id)
    if echange.piste_invite_id:
        fids.add(echange.piste_invite_id)

    echange.statut = "annule"
    echange.validation_createur = False
    echange.validation_invite = False
    ajouter_message_systeme_echange(db, echange.id, f"Échange annulé par {utilisateur_actuel.pseudo}.")
    db.flush()

    for fid in fids:
        compter_references_et_purger_si_orphelin(db, fid)

    core.enregistrer_log(
        db=db,
        categorie="echange",
        action="echange_annule",
        request=request,
        utilisateur=utilisateur_actuel,
        ressource_type="echange",
        ressource_id=echange.code,
    )
    db.commit()
    return {"statut": "annule", "message": "L'échange a été annulé et le tchat a été fermé."}


@router.get("/api/echanges/{code}/messages")
def lister_messages_echange_ephemere(
    code: str,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    """
    Règle d'éphémérité stricte :
    Dès que l'échange est `termine` ou `annule`, cette route ne renvoie plus AUCUN message
    aux participants (même en appelant l'API manuellement).
    """
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")
    if utilisateur_actuel.id not in (echange.createur_id, echange.invite_id):
        raise HTTPException(status_code=403, detail="Non autorisé.")

    if echange.statut != "en_attente":
        return {"actif": False, "messages": []}

    messages = db.query(models.MessageEchange).filter(
        models.MessageEchange.echange_id == echange.id
    ).order_by(models.MessageEchange.id.asc()).limit(200).all()

    return {
        "actif": True,
        "messages": [
            {
                "id": m.id,
                "auteur_id": m.auteur_id,
                "auteur_pseudo": m.auteur_pseudo,
                "est_moi": m.auteur_id == utilisateur_actuel.id,
                "type_message": m.type_message,
                "contenu": m.contenu,
                "heure": m.date_creation.strftime("%H:%M") if m.date_creation else ""
            }
            for m in messages
        ]
    }


@router.post("/api/echanges/{code}/messages")
def envoyer_message_echange_ephemere(
    code: str,
    request: Request,
    donnees: schemas.MessageEchangeCreate,
    utilisateur_actuel: models.Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db)
):
    echange = db.query(models.Echange).filter(models.Echange.code == code).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")
    if utilisateur_actuel.id not in (echange.createur_id, echange.invite_id):
        raise HTTPException(status_code=403, detail="Non autorisé.")
    if echange.statut != "en_attente":
        raise HTTPException(status_code=403, detail="Le tchat est fermé car l'échange n'est plus en cours.")

    texte = re.sub(r"\s+", " ", (donnees.contenu or "")).strip()
    if not texte:
        raise HTTPException(status_code=400, detail="Le message ne peut pas être vide.")
    if len(texte) > 450:
        raise HTTPException(status_code=400, detail="Message trop long (450 caractères maximum).")

    if contient_lien_ou_contact_externe(texte):
        raise HTTPException(
            status_code=400,
            detail="Les liens externes, adresses email et contacts hors plateforme sont interdits dans le tchat sécurisé."
        )

    nouveau_msg = models.MessageEchange(
        echange_id=echange.id,
        auteur_id=utilisateur_actuel.id,
        auteur_pseudo=utilisateur_actuel.pseudo,
        type_message="texte",
        contenu=texte
    )
    db.add(nouveau_msg)
    autre_uid = echange.invite_id if utilisateur_actuel.id == echange.createur_id else echange.createur_id
    autre_obj = db.query(models.Utilisateur).filter(models.Utilisateur.id == autre_uid).first() if autre_uid else None
    core.enregistrer_log(
        db=db,
        categorie="messagerie_salle",
        action="message_salle_envoye",
        request=request,
        utilisateur=utilisateur_actuel,
        cible=autre_obj,
        ressource_type="echange",
        ressource_id=echange.code,
        contenu=texte,
    )
    db.commit()
    db.refresh(nouveau_msg)

    return {
        "id": nouveau_msg.id,
        "auteur_id": nouveau_msg.auteur_id,
        "auteur_pseudo": nouveau_msg.auteur_pseudo,
        "est_moi": True,
        "type_message": nouveau_msg.type_message,
        "contenu": nouveau_msg.contenu,
        "heure": nouveau_msg.date_creation.strftime("%H:%M") if nouveau_msg.date_creation else ""
    }


# ==========================================
# TRANSFERTS DIRECTS (RÉFÉRENCE VERS COFFRE-FORT UNIQUE)
# ==========================================

