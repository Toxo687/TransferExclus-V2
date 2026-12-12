import os
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from src.admin.constants import MOTIFS_SIGNALEMENT_AUTORISES
from src.admin.models import Signalement
from src.admin.schemas import (
    ChaineYoutubeCreateRequest,
    ChaineYoutubeToggleRequest,
    ConfigPremiumRequest,
    DecisionSignalementAdmin,
    LancerScanYoutubeRequest,
    SignalementCreate,
)
from src.amis.models import Amitie, BlocageUtilisateur, MessageAmi
from src.artistes.models import LivraisonArtisteLien, MembreCercleProche
from src.audit.service import enregistrer_log
from src.auth.dependencies import get_admin_actuel, get_utilisateur_actuel, verifier_appelant_media
from src.bibliotheque.models import EntreeBibliotheque, FichierAudio
from src.bibliotheque.storage import (
    compter_references_et_purger_si_orphelin,
    obtenir_pseudo_artiste_certifie,
    supprimer_fichiers_physiques_coffre,
)
from src.communaute.models import PropositionQuete, Quete
from src.database import get_db
from src.dossiers.models import DossierBibliotheque, DossierPiste
from src.echanges.models import Echange, MessageEchange, PisteEchange
from src.echanges.service import purger_tchats_expires_sans_signalement
from src.notifications.models import Notification
from src.notifications.service import creer_notification
from src.plateforme.service import definir_premium_actif_plateforme, est_premium_actif_plateforme
from src.transferts.models import Transfert
from src.transferts.utils import verifier_expiration_transfert
from src.utilisateurs.models import Utilisateur
from src.utilisateurs.service import calculer_jours_premium_restants, synchroniser_statut_premium
from src.validators import valider_url_externe_sure
from src.youtube import scanner as youtube_scanner
from src.youtube.models import ChaineYoutubeSurveillee, VideoYoutubeScannee

router = APIRouter()


@router.post("/api/signalements/creer")
def creer_signalement_echange(
    request: Request,
    donnees: SignalementCreate,
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    """
    Ouvre un dossier de signalement UNIQUEMENT sur un échange sécurisé :
    - `echange_direct` (Salle d'échange en direct)
    - `recherche_auto` (Échange conclu sur les Recherches musicales)
    Aucun signalement n'est possible sur un Transfert Simple.
    """
    if utilisateur_actuel.est_invite:
        raise HTTPException(status_code=403, detail="Action indisponible en mode invité.")

    if donnees.type_source not in ("echange_direct", "recherche_auto"):
        raise HTTPException(
            status_code=400,
            detail="Les signalements sont strictement réservés aux échanges sécurisés (jamais aux transferts directs).",
        )

    if donnees.motif not in MOTIFS_SIGNALEMENT_AUTORISES:
        raise HTTPException(status_code=400, detail="Veuillez sélectionner un motif de signalement valide.")

    details_propres = (donnees.details or "").strip()[:1200] or None

    echange_id = None
    proposition_id = None
    accuse_id = None
    fichier_recu_id = None
    fichier_vole_id = None

    if donnees.type_source == "echange_direct":
        ech = db.query(Echange).filter(Echange.id == donnees.source_id).first()
        if not ech:
            raise HTTPException(status_code=404, detail="Échange introuvable.")
        if utilisateur_actuel.id not in (ech.createur_id, ech.invite_id):
            raise HTTPException(status_code=403, detail="Vous n'avez pas participé à cet échange.")
        if ech.statut not in ("termine", "annule"):
            raise HTTPException(
                status_code=400, detail="Vous ne pouvez signaler un échange qu'une fois terminé ou clôturé."
            )

        deja = (
            db.query(Signalement)
            .filter(Signalement.plaignant_id == utilisateur_actuel.id, Signalement.echange_id == ech.id)
            .first()
        )
        if deja:
            raise HTTPException(status_code=409, detail="Vous avez déjà ouvert un signalement pour cet échange.")

        echange_id = ech.id
        if utilisateur_actuel.id == ech.createur_id:
            accuse_id = ech.invite_id
            fichier_recu_id = ech.piste_invite_id
            fichier_vole_id = ech.piste_createur_id
        else:
            accuse_id = ech.createur_id
            fichier_recu_id = ech.piste_createur_id
            fichier_vole_id = ech.piste_invite_id

        if not accuse_id:
            raise HTTPException(status_code=400, detail="Aucun participant adverse n'avait rejoint cette salle.")

    else:
        prop = (
            db.query(PropositionQuete)
            .filter(PropositionQuete.id == donnees.source_id, PropositionQuete.statut == "acceptee")
            .first()
        )
        if not prop:
            raise HTTPException(status_code=404, detail="Échange de recherche introuvable.")
        annonce = db.query(Quete).filter(Quete.id == prop.quete_id).first()
        if not annonce or utilisateur_actuel.id not in (annonce.createur_id, prop.repondant_id):
            raise HTTPException(status_code=403, detail="Vous n'avez pas participé à cet échange.")

        deja = (
            db.query(Signalement)
            .filter(Signalement.plaignant_id == utilisateur_actuel.id, Signalement.proposition_quete_id == prop.id)
            .first()
        )
        if deja:
            raise HTTPException(status_code=409, detail="Vous avez déjà ouvert un signalement pour cet échange.")

        proposition_id = prop.id
        if utilisateur_actuel.id == annonce.createur_id:
            accuse_id = prop.repondant_id
            fichier_recu_id = prop.fichier_propose_id
            fichier_vole_id = prop.piste_recompense_id
        else:
            accuse_id = annonce.createur_id
            fichier_recu_id = prop.piste_recompense_id
            fichier_vole_id = prop.fichier_propose_id

    accuse = db.query(Utilisateur).filter(Utilisateur.id == accuse_id).first()
    if not accuse:
        raise HTTPException(status_code=404, detail="Compte mis en cause introuvable.")

    nouveau_sig = Signalement(
        type_source=donnees.type_source,
        echange_id=echange_id,
        proposition_quete_id=proposition_id,
        plaignant_id=utilisateur_actuel.id,
        accuse_id=accuse_id,
        fichier_recu_par_plaignant_id=fichier_recu_id,
        fichier_obtenu_par_accuse_id=fichier_vole_id,
        motif=donnees.motif,
        details=details_propres,
        statut="ouvert",
    )
    db.add(nouveau_sig)
    db.flush()

    libelle_motif = MOTIFS_SIGNALEMENT_AUTORISES[donnees.motif]
    admins = db.query(Utilisateur).filter(Utilisateur.est_admin == True).all()
    for adm in admins:
        if adm.id != utilisateur_actuel.id:
            creer_notification(
                db,
                adm.id,
                "Nouveau signalement d'échange",
                f"{utilisateur_actuel.pseudo} signale {accuse.pseudo} : {libelle_motif}.",
                "/admin",
            )

    enregistrer_log(
        db=db,
        categorie="moderation",
        action="signalement_cree",
        request=request,
        utilisateur=utilisateur_actuel,
        cible=accuse,
        ressource_type="signalement",
        ressource_id=str(nouveau_sig.id),
        contenu=details_propres or libelle_motif,
        metadonnees={"motif": donnees.motif, "type_source": donnees.type_source},
    )
    db.commit()
    return {
        "statut": "succès",
        "id": nouveau_sig.id,
        "message": "Votre signalement a été transmis à l'administration avec les preuves de l'échange.",
    }


# ==========================================
# PANNEAU D'ADMINISTRATION (COFFRE-FORT + ENQUÊTE INVISIBLE & SANCTION 1 CLIC)
# ==========================================


@router.get("/api/admin/dashboard")
def obtenir_donnees_admin(admin: Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)):
    purger_tchats_expires_sans_signalement(db)

    utilisateurs = db.query(Utilisateur).order_by(Utilisateur.date_creation.desc()).all()
    fichiers_uniques = db.query(FichierAudio).order_by(FichierAudio.date_creation.desc()).all()
    possessions = db.query(EntreeBibliotheque).all()
    dossiers_tous = db.query(DossierBibliotheque).all()
    echanges = db.query(Echange).order_by(Echange.date_creation.desc()).all()
    propositions_acceptees = (
        db.query(PropositionQuete, Quete.createur_id)
        .join(Quete, Quete.id == PropositionQuete.quete_id)
        .filter(PropositionQuete.statut == "acceptee")
        .all()
    )
    transferts = db.query(Transfert).order_by(Transfert.date_creation.desc()).all()
    quetes = db.query(Quete).order_by(Quete.date_creation.desc()).all()
    signalements = db.query(Signalement).order_by(Signalement.date_creation.desc()).all()

    users_dict = {u.id: u.pseudo for u in utilisateurs}
    admins_ids = {u.id for u in utilisateurs if u.est_admin}
    fichiers_dict = {f.id: f.nom_original for f in fichiers_uniques}
    echanges_dict = {e.id: e.code for e in echanges}

    possesseurs_par_fichier = {}
    nb_musiques_par_user = {}
    for pos in possessions:
        possesseurs_par_fichier.setdefault(pos.fichier_id, []).append(users_dict.get(pos.utilisateur_id, "Inconnu"))
        nb_musiques_par_user[pos.utilisateur_id] = nb_musiques_par_user.get(pos.utilisateur_id, 0) + 1

    nb_dossiers_par_user = {}
    for d in dossiers_tous:
        nb_dossiers_par_user[d.utilisateur_id] = nb_dossiers_par_user.get(d.utilisateur_id, 0) + 1

    nb_echanges_par_user = {}
    for e in echanges:
        if e.statut != "termine":
            continue
        est_avec_admin = (e.createur_id in admins_ids) or (e.invite_id in admins_ids)
        for uid in (e.createur_id, e.invite_id):
            if not uid:
                continue
            if uid in admins_ids or not est_avec_admin:
                nb_echanges_par_user[uid] = nb_echanges_par_user.get(uid, 0) + 1

    for prop, quete_createur_id in propositions_acceptees:
        for uid in (quete_createur_id, prop.repondant_id):
            if uid:
                nb_echanges_par_user[uid] = nb_echanges_par_user.get(uid, 0) + 1

    nb_filleuls_par_user = {}
    for u in utilisateurs:
        if not u.est_invite and not u.en_quarantaine and u.parrain_id and u.parrainage_valide:
            nb_filleuls_par_user[u.parrain_id] = nb_filleuls_par_user.get(u.parrain_id, 0) + 1

    # On exclut volontairement les sessions Invité temporaires de la gestion des membres Admin
    membres_inscrits = [u for u in utilisateurs if not u.est_invite]
    nb_djs_inscrits = len(membres_inscrits)
    nb_premium_actifs = sum(1 for u in membres_inscrits if synchroniser_statut_premium(db, u, commit=False))
    nb_artistes_verifies = sum(1 for u in membres_inscrits if u.est_artiste)
    nb_quetes_actives = sum(1 for q in quetes if q.statut == "active")
    nb_demandes_artistes = sum(
        1 for u in membres_inscrits if u.statut_demande_artiste == "en_attente" and not u.est_artiste
    )
    nb_signalements_ouverts = sum(1 for s in signalements if s.statut == "ouvert")
    espace_total_mo = round(sum((f.taille_octets or 0) for f in fichiers_uniques) / (1024 * 1024), 1)
    nb_chaines_yt = db.query(ChaineYoutubeSurveillee).filter(ChaineYoutubeSurveillee.active == True).count()
    nb_exclus_yt = sum(1 for f in fichiers_uniques if f.youtube_detecte)

    artistes_verifies_dict = {u.id: u.pseudo for u in membres_inscrits if u.est_artiste}

    return {
        "premium_actif_plateforme": est_premium_actif_plateforme(db),
        "stats": {
            "total_utilisateurs": nb_djs_inscrits,
            "total_premium": nb_premium_actifs,
            "total_artistes": nb_artistes_verifies,
            "total_pistes": len(fichiers_uniques),
            "espace_total_mo": espace_total_mo,
            "total_echanges": len(echanges),
            "total_transferts": len(transferts),
            "total_quetes_actives": nb_quetes_actives,
            "demandes_artistes_attente": nb_demandes_artistes,
            "signalements_ouverts": nb_signalements_ouverts,
            "chaines_youtube_actives": nb_chaines_yt,
            "exclus_youtube_detectees": nb_exclus_yt,
        },
        "signalements": [
            {
                "id": s.id,
                "type_source": s.type_source,
                "reference": (
                    f"Salle #{echanges_dict.get(s.echange_id, '?')}"
                    if s.type_source == "echange_direct"
                    else f"Recherche #{s.proposition_quete_id}"
                ),
                "plaignant": users_dict.get(s.plaignant_id, "Inconnu"),
                "accuse": users_dict.get(s.accuse_id, "Inconnu"),
                "motif": s.motif,
                "motif_libelle": MOTIFS_SIGNALEMENT_AUTORISES.get(s.motif, s.motif),
                "statut": s.statut,
                "date": str(s.date_creation).split()[0] if s.date_creation else "",
            }
            for s in signalements
        ],
        "utilisateurs": [
            {
                "id": u.id,
                "pseudo": u.pseudo,
                "email": u.email,
                "est_admin": bool(u.est_admin),
                "est_invite": False,
                "est_premium": bool(synchroniser_statut_premium(db, u, commit=False)),
                "premium_permanent": bool(u.premium_permanent or u.est_admin or u.est_artiste),
                "jours_premium_restants": calculer_jours_premium_restants(u),
                "est_artiste": bool(u.est_artiste),
                "statut_demande_artiste": u.statut_demande_artiste or "aucune",
                "lien_reseau_artiste": u.lien_reseau_artiste or "",
                "en_quarantaine": bool(u.en_quarantaine),
                "nb_musiques": int(nb_musiques_par_user.get(u.id, 0)),
                "nb_dossiers": int(nb_dossiers_par_user.get(u.id, 0)),
                "nb_echanges_reussis": int(nb_echanges_par_user.get(u.id, 0)),
                "nb_filleuls_valides": int(nb_filleuls_par_user.get(u.id, 0)),
                "date_creation_iso": u.date_creation.isoformat() if u.date_creation else "",
                "date": str(u.date_creation).split()[0] if u.date_creation else "",
            }
            for u in membres_inscrits
        ],
        "pistes": [
            {
                "id": f.id,
                "nom_fichier": f.nom_original,
                "artiste_certifie_pseudo": artistes_verifies_dict.get(f.artiste_certifie_id)
                if f.artiste_certifie_id
                else None,
                "hash_court": f.hash_sha256[:12],
                "taille_mo": round((f.taille_octets or 0) / (1024 * 1024), 2),
                "proprietaire": users_dict.get(f.premier_uploadeur_id, "Inconnu"),
                "nb_possesseurs": len(possesseurs_par_fichier.get(f.id, [])),
                "possesseurs": ", ".join(possesseurs_par_fichier.get(f.id, [])) or "Aucun",
                "youtube_detecte": bool(f.youtube_detecte),
                "youtube_url": f.youtube_url,
                "youtube_titre": f.youtube_titre,
                "youtube_chaine_nom": f.youtube_chaine_nom,
                "date": str(f.date_creation).split()[0] if f.date_creation else "",
            }
            for f in fichiers_uniques
        ],
        "echanges": [
            {
                "id": e.id,
                "code": e.code,
                "nom": e.nom,
                "createur": users_dict.get(e.createur_id, "Inconnu"),
                "invite": users_dict.get(e.invite_id, "En attente...") if e.invite_id else "En attente...",
                "statut": e.statut,
                "date": str(e.date_creation).split()[0] if e.date_creation else "",
            }
            for e in echanges
        ],
        "transferts": [
            {
                "id": t.id,
                "code": t.code,
                "createur": users_dict.get(t.createur_id, "Inconnu"),
                "nom_fichier": fichiers_dict.get(t.piste_id, "Fichier supprimé"),
                "telechargements": t.telechargements,
                "max_telechargements": t.max_telechargements,
                "est_expire": verifier_expiration_transfert(t) is not None,
                "date": str(t.date_creation).split()[0] if t.date_creation else "",
            }
            for t in transferts
        ],
        "quetes": [
            {
                "id": q.id,
                "titre_recherche": q.titre_recherche,
                "createur": users_dict.get(q.createur_id, "Inconnu"),
                "verification_auto": bool(q.verification_auto),
                "statut": q.statut,
                "date": str(q.date_creation).split()[0] if q.date_creation else "",
            }
            for q in quetes
        ],
    }


@router.get("/api/admin/pistes/{fichier_id}/telecharger")
def telecharger_piste_admin(
    fichier_id: int, admin: Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)
):
    fich = db.query(FichierAudio).filter(FichierAudio.id == fichier_id).first()
    if not fich or not os.path.exists(fich.chemin_disque):
        raise HTTPException(status_code=404, detail="Fichier audio introuvable sur le serveur.")
    return FileResponse(path=fich.chemin_disque, filename=fich.nom_original, media_type="application/octet-stream")


@router.get("/api/admin/pistes/{fichier_id}/ecouter-complet")
def ecouter_piste_complete_admin_invisible(
    fichier_id: int, request: Request, mt: Optional[str] = None, db: Session = Depends(get_db)
):
    """
    Écoute intégrale (du début à la fin, sans découpe 20s) réservée à l'Admin en mode 100 % fantôme :
    authentifiée via en-tête Bearer ou jeton média éphémère `?mt=` scopé à ce fichier uniquement.
    """
    appelant = verifier_appelant_media(request, db, "admin_piste", str(fichier_id), mt)
    if not appelant or appelant.en_quarantaine or appelant.est_invite or not appelant.est_admin:
        raise HTTPException(status_code=403, detail="Accès réservé aux administrateurs.")

    fich = db.query(FichierAudio).filter(FichierAudio.id == fichier_id).first()
    if not fich or not os.path.exists(fich.chemin_disque):
        raise HTTPException(status_code=404, detail="Fichier audio introuvable sur le serveur.")

    ext = os.path.splitext(fich.chemin_disque)[1].lower()
    mime = "audio/wav" if ext == ".wav" else ("audio/flac" if ext == ".flac" else "audio/mpeg")
    return FileResponse(path=fich.chemin_disque, media_type=mime, headers={"Cache-Control": "no-store"})


@router.get("/api/admin/signalements/{sig_id}")
def consulter_dossier_signalement_admin(
    sig_id: int, admin: Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)
):
    """
    Ouvre le dossier complet d'enquête Admin :
    - Motif, détails, plaignant et accusé
    - Archive intégrale du tchat de la salle (déverrouillée uniquement dans le cadre d'un signalement)
    - Métadonnées des deux pistes pour écoute complète 100 % invisible
    """
    sig = db.query(Signalement).filter(Signalement.id == sig_id).first()
    if not sig:
        raise HTTPException(status_code=404, detail="Dossier de signalement introuvable.")

    plaignant = db.query(Utilisateur).filter(Utilisateur.id == sig.plaignant_id).first()
    accuse = db.query(Utilisateur).filter(Utilisateur.id == sig.accuse_id).first()

    def decrire_fichier(fid: Optional[int], verifier_possession_accuse: bool = False):
        if not fid:
            return None
        f = db.query(FichierAudio).filter(FichierAudio.id == fid).first()
        if not f:
            return None
        encore_possede = False
        if verifier_possession_accuse and accuse:
            encore_possede = (
                db.query(EntreeBibliotheque)
                .filter(EntreeBibliotheque.utilisateur_id == accuse.id, EntreeBibliotheque.fichier_id == f.id)
                .first()
                is not None
            )
        return {
            "id": f.id,
            "nom_fichier": f.nom_original,
            "taille_mo": round((f.taille_octets or 0) / (1024 * 1024), 2),
            "artiste_certifie_pseudo": obtenir_pseudo_artiste_certifie(db, f),
            "disponible": bool(f.chemin_disque and os.path.exists(f.chemin_disque)),
            "encore_dans_biblio_accuse": encore_possede,
        }

    contexte = {}
    messages_archives = []

    if sig.type_source == "echange_direct" and sig.echange_id:
        ech = db.query(Echange).filter(Echange.id == sig.echange_id).first()
        if ech:
            contexte = {"code": ech.code, "nom": ech.nom or "", "statut_echange": ech.statut}
        msgs = (
            db.query(MessageEchange)
            .filter(MessageEchange.echange_id == sig.echange_id)
            .order_by(MessageEchange.id.asc())
            .all()
        )
        messages_archives = [
            {
                "id": m.id,
                "auteur_id": m.auteur_id,
                "auteur_pseudo": m.auteur_pseudo,
                "est_accuse": bool(accuse and m.auteur_id == accuse.id),
                "type_message": m.type_message,
                "contenu": m.contenu,
                "horodatage": m.date_creation.strftime("%d/%m/%Y %H:%M:%S") if m.date_creation else "",
            }
            for m in msgs
        ]
    elif sig.type_source == "recherche_auto" and sig.proposition_quete_id:
        prop = db.query(PropositionQuete).filter(PropositionQuete.id == sig.proposition_quete_id).first()
        annonce = db.query(Quete).filter(Quete.id == prop.quete_id).first() if prop else None
        contexte = {
            "quete_titre": annonce.titre_recherche if annonce else "Recherche supprimée",
            "lien_tiktok": annonce.lien_tiktok if annonce else None,
            "verification_auto": bool(annonce and annonce.verification_auto),
            "score_confiance": round(float(prop.score_confiance or 0.0), 1) if prop else 0.0,
        }

    return {
        "id": sig.id,
        "type_source": sig.type_source,
        "motif": sig.motif,
        "motif_libelle": MOTIFS_SIGNALEMENT_AUTORISES.get(sig.motif, sig.motif),
        "details": sig.details or "",
        "statut": sig.statut,
        "note_admin": sig.note_admin or "",
        "date": sig.date_creation.strftime("%d/%m/%Y %H:%M") if sig.date_creation else "",
        "date_traitement": sig.date_traitement.strftime("%d/%m/%Y %H:%M") if sig.date_traitement else None,
        "plaignant": {
            "id": plaignant.id if plaignant else sig.plaignant_id,
            "pseudo": plaignant.pseudo if plaignant else "Inconnu",
            "email": plaignant.email if plaignant else "",
        },
        "accuse": {
            "id": accuse.id if accuse else sig.accuse_id,
            "pseudo": accuse.pseudo if accuse else "Inconnu",
            "email": accuse.email if accuse else "",
            "en_quarantaine": bool(accuse and accuse.en_quarantaine),
        },
        "contexte": contexte,
        "piste_suspecte_recue": decrire_fichier(sig.fichier_recu_par_plaignant_id, False),
        "piste_victime_obtenue": decrire_fichier(sig.fichier_obtenu_par_accuse_id, True),
        "messages_archives": messages_archives,
    }


@router.post("/api/admin/signalements/{sig_id}/sanctionner")
def sanctionner_arnaqueur_en_un_clic(
    sig_id: int,
    request: Request,
    donnees: Optional[DecisionSignalementAdmin] = Body(default=None),
    admin: Utilisateur = Depends(get_admin_actuel),
    db: Session = Depends(get_db),
):
    """
    Sanction directe en 1 clic :
    1. Retire immédiatement la musique obtenue frauduleusement de la bibliothèque de l'arnaqueur
       (ainsi que tout lien de transfert ou salle en cours qu'il aurait ouverts avec).
    2. Place le compte de l'arnaqueur en quarantaine / bannissement immédiat (et clôture ses recherches actives).
    3. Marque le dossier comme `sanctionne` et notifie la victime.
    """
    sig = db.query(Signalement).filter(Signalement.id == sig_id).first()
    if not sig:
        raise HTTPException(status_code=404, detail="Dossier de signalement introuvable.")

    accuse = db.query(Utilisateur).filter(Utilisateur.id == sig.accuse_id).first()
    if accuse and accuse.est_admin:
        raise HTTPException(
            status_code=400, detail="Impossible d'appliquer une sanction automatique sur un administrateur."
        )

    piste_retiree = False
    fids_voles = set()
    if sig.fichier_obtenu_par_accuse_id:
        fids_voles.add(sig.fichier_obtenu_par_accuse_id)
    if sig.type_source == "echange_direct" and sig.echange_id:
        for it in (
            db.query(PisteEchange)
            .filter(PisteEchange.echange_id == sig.echange_id, PisteEchange.utilisateur_id == sig.plaignant_id)
            .all()
        ):
            fids_voles.add(it.fichier_id)

    if accuse and fids_voles:
        for fid_vole in fids_voles:
            entrees_accuse_ids = [
                e.id
                for e in db.query(EntreeBibliotheque)
                .filter(
                    EntreeBibliotheque.utilisateur_id == accuse.id,
                    EntreeBibliotheque.fichier_id == fid_vole,
                )
                .all()
            ]
            if entrees_accuse_ids:
                db.query(DossierPiste).filter(DossierPiste.entree_bibliotheque_id.in_(entrees_accuse_ids)).delete(
                    synchronize_session=False
                )

            nb_del = (
                db.query(EntreeBibliotheque)
                .filter(EntreeBibliotheque.utilisateur_id == accuse.id, EntreeBibliotheque.fichier_id == fid_vole)
                .delete(synchronize_session=False)
            )
            if nb_del > 0:
                piste_retiree = True

            db.query(Transfert).filter(Transfert.createur_id == accuse.id, Transfert.piste_id == fid_vole).delete()
            db.query(LivraisonArtisteLien).filter(
                LivraisonArtisteLien.artiste_id == accuse.id, LivraisonArtisteLien.fichier_id == fid_vole
            ).delete()
            db.query(PisteEchange).filter(
                PisteEchange.utilisateur_id == accuse.id, PisteEchange.fichier_id == fid_vole
            ).delete()

            db.query(Echange).filter(
                Echange.statut == "en_attente", Echange.createur_id == accuse.id, Echange.piste_createur_id == fid_vole
            ).update({"piste_createur_id": None, "validation_createur": False, "validation_invite": False})
            db.query(Echange).filter(
                Echange.statut == "en_attente", Echange.invite_id == accuse.id, Echange.piste_invite_id == fid_vole
            ).update({"piste_invite_id": None, "validation_createur": False, "validation_invite": False})
            db.flush()
            compter_references_et_purger_si_orphelin(db, fid_vole)

    if accuse:
        accuse.en_quarantaine = True
        db.query(MessageAmi).filter(
            (MessageAmi.expediteur_id == accuse.id) | (MessageAmi.destinataire_id == accuse.id)
        ).delete()
        db.query(Amitie).filter((Amitie.demandeur_id == accuse.id) | (Amitie.destinataire_id == accuse.id)).delete()
        db.query(Quete).filter(Quete.createur_id == accuse.id, Quete.statut == "active").update({"statut": "annulee"})

    sig.statut = "sanctionne"
    sig.date_traitement = datetime.now(timezone.utc)
    if donnees and donnees.note_admin:
        sig.note_admin = donnees.note_admin.strip()[:400]

    creer_notification(
        db,
        sig.plaignant_id,
        "Signalement traité et sanction appliquée",
        "Après vérification par l'administration, la piste issue de l'échange a été retirée de la bibliothèque du compte mis en cause et ce dernier a été banni.",
        "/mes-echanges",
    )
    enregistrer_log(
        db=db,
        categorie="admin",
        action="signalement_sanctionne",
        request=request,
        utilisateur=admin,
        cible=accuse,
        ressource_type="signalement",
        ressource_id=str(sig.id),
        contenu=sig.note_admin,
    )

    db.commit()
    return {
        "statut": "succès",
        "piste_retiree": piste_retiree,
        "compte_banni": bool(accuse and accuse.en_quarantaine),
        "message": "Piste retirée de la bibliothèque du fraudeur et compte banni avec succès.",
    }


@router.post("/api/admin/signalements/{sig_id}/classer")
def classer_signalement_sans_suite(
    sig_id: int,
    donnees: Optional[DecisionSignalementAdmin] = Body(default=None),
    admin: Utilisateur = Depends(get_admin_actuel),
    db: Session = Depends(get_db),
):
    sig = db.query(Signalement).filter(Signalement.id == sig_id).first()
    if not sig:
        raise HTTPException(status_code=404, detail="Dossier de signalement introuvable.")

    sig.statut = "classe"
    sig.date_traitement = datetime.now(timezone.utc)
    if donnees and donnees.note_admin:
        sig.note_admin = donnees.note_admin.strip()[:400]
    db.commit()
    return {"statut": "succès", "message": "Signalement classé sans suite."}


@router.put("/api/admin/utilisateurs/{user_id}/quarantaine")
def basculer_quarantaine(
    user_id: int,
    request: Request,
    admin: Utilisateur = Depends(get_admin_actuel),
    db: Session = Depends(get_db),
):
    if user_id == admin.id:
        raise HTTPException(status_code=400, detail="Vous ne pouvez pas vous mettre vous-même en quarantaine.")
    user = db.query(Utilisateur).filter(Utilisateur.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")
    user.en_quarantaine = not user.en_quarantaine
    enregistrer_log(
        db=db,
        categorie="admin",
        action="quarantaine_activee" if user.en_quarantaine else "quarantaine_levee",
        request=request,
        utilisateur=admin,
        cible=user,
        ressource_type="utilisateur",
        ressource_id=str(user.id),
    )
    db.commit()
    return {"statut": "succès", "en_quarantaine": user.en_quarantaine}


@router.put("/api/admin/utilisateurs/{user_id}/premium")
def basculer_premium_admin(user_id: int, admin: Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)):
    user = db.query(Utilisateur).filter(Utilisateur.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")
    if user.est_admin or user.est_artiste:
        raise HTTPException(
            status_code=400,
            detail="Les comptes Administrateur et Artiste Vérifié bénéficient automatiquement du Premium.",
        )

    actuel = synchroniser_statut_premium(db, user, commit=False)
    if actuel:
        user.est_premium = False
        user.premium_permanent = False
        user.premium_jusqu_au = None
    else:
        user.est_premium = True
        user.premium_permanent = True
        creer_notification(
            db,
            user.id,
            "Statut Premium activé",
            "Votre compte bénéficie désormais des avantages TrackDeck Premium (multi-pistes jusqu'à 5 sons, Annuaire et Recherches).",
            "/premium",
        )

    db.commit()
    return {
        "statut": "succès",
        "est_premium": bool(user.est_premium),
        "premium_permanent": bool(user.premium_permanent),
    }


@router.put("/api/admin/utilisateurs/{user_id}/artiste")
def gerer_statut_artiste_admin(
    user_id: int,
    action: str = Body(..., embed=True),
    admin: Utilisateur = Depends(get_admin_actuel),
    db: Session = Depends(get_db),
):
    """
    Validation manuelle des comptes Artistes par l'administrateur :
    - `valider` : active `est_artiste = True`, `statut_demande_artiste = 'verifie'` ET `est_premium = True` par défaut.
    - `refuser` : refuse une demande en attente (`est_artiste = False`, `statut_demande_artiste = 'refuse'`).
    - `retirer` : retire le statut Artiste Vérifié d'un compte.
    """
    user = db.query(Utilisateur).filter(Utilisateur.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")

    if action == "valider":
        user.est_artiste = True
        user.statut_demande_artiste = "verifie"
        user.premium_permanent = True
        user.est_premium = True
        creer_notification(
            db,
            user.id,
            "Statut Artiste Vérifié activé",
            "Votre compte Artiste Officiel et votre statut Premium sont actifs. Ouvrez votre Espace Artiste pour livrer vos morceaux certifiés.",
            "/espace-artiste",
        )
    elif action == "refuser":
        user.est_artiste = False
        user.statut_demande_artiste = "refuse"
        synchroniser_statut_premium(db, user, commit=False)
        creer_notification(
            db,
            user.id,
            "Demande Artiste non retenue",
            "Votre demande de statut Artiste Vérifié n'a pas pu être confirmée. Vous pouvez préciser votre profil réseau depuis vos paramètres.",
            "/parametres",
        )
    elif action == "retirer":
        user.est_artiste = False
        user.statut_demande_artiste = "aucune"
        if not user.est_admin:
            user.premium_permanent = False
        synchroniser_statut_premium(db, user, commit=False)
    else:
        raise HTTPException(status_code=400, detail="Action invalide (valider, refuser ou retirer).")

    db.commit()
    return {
        "statut": "succès",
        "est_artiste": bool(user.est_artiste),
        "est_premium": bool(user.est_premium),
        "statut_demande_artiste": user.statut_demande_artiste,
    }


@router.delete("/api/admin/pistes/{fichier_id}")
def supprimer_piste_admin(
    fichier_id: int, admin: Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)
):
    """Suppression Admin globale : retire le fichier physique du serveur pour TOUS les DJs."""
    fich = db.query(FichierAudio).filter(FichierAudio.id == fichier_id).first()
    if not fich:
        raise HTTPException(status_code=404, detail="Fichier introuvable.")

    entrees_ids = [e.id for e in db.query(EntreeBibliotheque).filter(EntreeBibliotheque.fichier_id == fichier_id).all()]
    if entrees_ids:
        db.query(DossierPiste).filter(DossierPiste.entree_bibliotheque_id.in_(entrees_ids)).delete(
            synchronize_session=False
        )

    db.query(EntreeBibliotheque).filter(EntreeBibliotheque.fichier_id == fichier_id).delete(synchronize_session=False)
    db.query(Transfert).filter(Transfert.piste_id == fichier_id).delete()
    db.query(LivraisonArtisteLien).filter(LivraisonArtisteLien.fichier_id == fichier_id).delete()
    db.query(PisteEchange).filter(PisteEchange.fichier_id == fichier_id).delete()
    db.query(PropositionQuete).filter(PropositionQuete.fichier_propose_id == fichier_id).delete()
    db.query(PropositionQuete).filter(PropositionQuete.piste_recompense_id == fichier_id).update(
        {"piste_recompense_id": None}
    )
    db.query(Echange).filter(Echange.piste_createur_id == fichier_id).update({"piste_createur_id": None})
    db.query(Echange).filter(Echange.piste_invite_id == fichier_id).update({"piste_invite_id": None})
    db.query(Signalement).filter(Signalement.fichier_recu_par_plaignant_id == fichier_id).update(
        {"fichier_recu_par_plaignant_id": None}
    )
    db.query(Signalement).filter(Signalement.fichier_obtenu_par_accuse_id == fichier_id).update(
        {"fichier_obtenu_par_accuse_id": None}
    )
    db.query(VideoYoutubeScannee).filter(VideoYoutubeScannee.fichier_correspondant_id == fichier_id).update(
        {"fichier_correspondant_id": None}
    )

    supprimer_fichiers_physiques_coffre(fich)
    db.delete(fich)
    db.commit()
    return {"statut": "succès"}


@router.delete("/api/admin/echanges/{echange_id}")
def supprimer_echange_admin(
    echange_id: int, admin: Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)
):
    echange = db.query(Echange).filter(Echange.id == echange_id).first()
    if not echange:
        raise HTTPException(status_code=404, detail="Salle introuvable.")
    fids = {r.fichier_id for r in db.query(PisteEchange).filter(PisteEchange.echange_id == echange_id).all()}
    if echange.piste_createur_id:
        fids.add(echange.piste_createur_id)
    if echange.piste_invite_id:
        fids.add(echange.piste_invite_id)

    db.query(PisteEchange).filter(PisteEchange.echange_id == echange_id).delete()
    db.query(MessageEchange).filter(MessageEchange.echange_id == echange_id).delete()
    db.query(Signalement).filter(Signalement.echange_id == echange_id).update({"echange_id": None})
    db.delete(echange)
    db.flush()
    for fid in fids:
        compter_references_et_purger_si_orphelin(db, fid)
    db.commit()
    return {"statut": "succès"}


@router.delete("/api/admin/transferts/{transfert_id}")
def supprimer_transfert_admin(
    transfert_id: int, admin: Utilisateur = Depends(get_admin_actuel), db: Session = Depends(get_db)
):
    transfert = db.query(Transfert).filter(Transfert.id == transfert_id).first()
    if not transfert:
        raise HTTPException(status_code=404, detail="Transfert introuvable.")
    fid = transfert.piste_id
    db.delete(transfert)
    db.flush()
    if fid:
        compter_references_et_purger_si_orphelin(db, fid)
    db.commit()
    return {"statut": "succès"}


# ==========================================
# BOT SCANNER YOUTUBE (VEILLE CHAÎNES RELAIS — EXCLUSIF PREMIUM)
# ==========================================


@router.get("/api/admin/youtube-scanner")
def obtenir_etat_scanner_youtube(
    admin: Utilisateur = Depends(get_admin_actuel),
    db: Session = Depends(get_db),
):
    chaines = db.query(ChaineYoutubeSurveillee).order_by(ChaineYoutubeSurveillee.date_ajout.desc()).all()
    chaines_dict = {c.id: c.nom for c in chaines}

    videos = db.query(VideoYoutubeScannee).order_by(VideoYoutubeScannee.date_scan.desc()).limit(40).all()
    fichiers_ids = {v.fichier_correspondant_id for v in videos if v.fichier_correspondant_id}
    fichiers_map = {}
    if fichiers_ids:
        fichiers_map = {
            f.id: f.nom_original for f in db.query(FichierAudio).filter(FichierAudio.id.in_(fichiers_ids)).all()
        }

    fichiers_detectes = (
        db.query(FichierAudio)
        .filter(FichierAudio.youtube_detecte == True)
        .order_by(FichierAudio.youtube_date_detection.desc())
        .all()
    )

    return {
        "etat_scanner": youtube_scanner.ETAT_SCANNER,
        "chaines": [
            {
                "id": c.id,
                "nom": c.nom,
                "url_chaine": c.url_chaine,
                "active": bool(c.active),
                "derniere_verification": (
                    c.derniere_verification.strftime("%d/%m/%Y %H:%M") if c.derniere_verification else None
                ),
                "nb_videos_scannees": int(c.nb_videos_scannees or 0),
                "nb_exclus_detectees": int(c.nb_exclus_detectees or 0),
                "derniere_erreur": c.derniere_erreur,
            }
            for c in chaines
        ],
        "exclus_detectees": [
            {
                "fichier_id": f.id,
                "nom_fichier": f.nom_original,
                "youtube_titre": f.youtube_titre or f.nom_original,
                "youtube_url": f.youtube_url,
                "youtube_chaine_nom": f.youtube_chaine_nom or "YouTube",
                "date_detection": (
                    f.youtube_date_detection.strftime("%d/%m/%Y %H:%M") if f.youtube_date_detection else ""
                ),
            }
            for f in fichiers_detectes
        ],
        "historique_videos": [
            {
                "id": v.id,
                "video_id": v.video_id,
                "chaine_nom": chaines_dict.get(v.chaine_id, "Analyse directe") if v.chaine_id else "Analyse directe",
                "titre_youtube": v.titre_youtube,
                "url_youtube": v.url_youtube,
                "correspondance": v.fichier_correspondant_id is not None,
                "nom_fichier_coffre": fichiers_map.get(v.fichier_correspondant_id)
                if v.fichier_correspondant_id
                else None,
                "score_confiance": round(float(v.score_confiance or 0.0) * 100, 1),
                "date_scan": v.date_scan.strftime("%d/%m/%Y %H:%M") if v.date_scan else "",
            }
            for v in videos
        ],
    }


@router.post("/api/admin/youtube-scanner/chaines")
def ajouter_chaine_youtube_surveillee(
    donnees: ChaineYoutubeCreateRequest,
    admin: Utilisateur = Depends(get_admin_actuel),
    db: Session = Depends(get_db),
):
    nom_propre = (donnees.nom or "").strip()
    if not nom_propre:
        raise HTTPException(
            status_code=400,
            detail="Veuillez indiquer le nom de la chaîne relais (ex. Mooz Vibes, Polynesian Vibes).",
        )
    if len(nom_propre) > 140:
        raise HTTPException(status_code=400, detail="Nom de chaîne trop long.")

    try:
        url_norm = youtube_scanner.normaliser_url_chaine_youtube(donnees.url_chaine)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))

    deja = db.query(ChaineYoutubeSurveillee).filter(ChaineYoutubeSurveillee.url_chaine == url_norm).first()
    if deja:
        raise HTTPException(
            status_code=409,
            detail=f"Cette chaîne YouTube est déjà surveillée sous le nom « {deja.nom} ».",
        )

    nouvelle = ChaineYoutubeSurveillee(
        nom=nom_propre,
        url_chaine=url_norm,
        active=True,
    )
    db.add(nouvelle)
    db.commit()
    db.refresh(nouvelle)
    return {
        "statut": "succès",
        "id": nouvelle.id,
        "nom": nouvelle.nom,
        "url_chaine": nouvelle.url_chaine,
        "message": f"Chaîne « {nouvelle.nom} » ajoutée à la veille automatique.",
    }


@router.put("/api/admin/youtube-scanner/chaines/{chaine_id}")
def basculer_chaine_youtube_surveillee(
    chaine_id: int,
    donnees: ChaineYoutubeToggleRequest,
    admin: Utilisateur = Depends(get_admin_actuel),
    db: Session = Depends(get_db),
):
    chaine = db.query(ChaineYoutubeSurveillee).filter(ChaineYoutubeSurveillee.id == chaine_id).first()
    if not chaine:
        raise HTTPException(status_code=404, detail="Chaîne YouTube introuvable.")

    chaine.active = bool(donnees.active)
    db.commit()
    return {"statut": "succès", "active": bool(chaine.active)}


@router.delete("/api/admin/youtube-scanner/chaines/{chaine_id}")
def supprimer_chaine_youtube_surveillee(
    chaine_id: int,
    admin: Utilisateur = Depends(get_admin_actuel),
    db: Session = Depends(get_db),
):
    chaine = db.query(ChaineYoutubeSurveillee).filter(ChaineYoutubeSurveillee.id == chaine_id).first()
    if not chaine:
        raise HTTPException(status_code=404, detail="Chaîne YouTube introuvable.")

    db.query(VideoYoutubeScannee).filter(VideoYoutubeScannee.chaine_id == chaine.id).update(
        {"chaine_id": None}, synchronize_session=False
    )
    db.delete(chaine)
    db.commit()
    return {"statut": "succès", "message": "Chaîne retirée de la surveillance."}


@router.post("/api/admin/youtube-scanner/lancer")
def lancer_analyse_youtube_admin(
    donnees: Optional[LancerScanYoutubeRequest] = Body(default=None),
    admin: Utilisateur = Depends(get_admin_actuel),
    db: Session = Depends(get_db),
):
    try:
        bilan = youtube_scanner.executer_scan_youtube(
            db=db,
            url_video_test=(donnees.url_video_test if donnees else None),
            nom_chaine_test=(donnees.nom_chaine_test if donnees else None),
            limite_par_chaine=(donnees.limite_par_chaine if donnees else 25),
            forcer_comparaison_cache=(donnees.forcer_comparaison_cache if donnees else True),
        )
        return bilan
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Erreur interne lors de l'analyse YouTube. Consultez les journaux du serveur.",
        )


@router.put("/api/admin/pistes/{fichier_id}/youtube-statut")
def modifier_statut_youtube_piste_admin(
    fichier_id: int,
    detecte: bool = Body(..., embed=True),
    youtube_url: Optional[str] = Body(default=None, embed=True),
    youtube_titre: Optional[str] = Body(default=None, embed=True),
    youtube_chaine_nom: Optional[str] = Body(default=None, embed=True),
    admin: Utilisateur = Depends(get_admin_actuel),
    db: Session = Depends(get_db),
):
    fich = db.query(FichierAudio).filter(FichierAudio.id == fichier_id).first()
    if not fich:
        raise HTTPException(status_code=404, detail="Fichier audio introuvable.")

    if detecte:
        url_yt_sure = (
            valider_url_externe_sure(youtube_url, max_len=400)
            if youtube_url
            else (fich.youtube_url or "https://www.youtube.com")
        )
        nb_notifies = youtube_scanner.marquer_fichier_sorti_sur_youtube_et_notifier_premium(
            db=db,
            fichier_audio=fich,
            url_youtube=url_yt_sure or "https://www.youtube.com",
            titre_youtube=youtube_titre or fich.youtube_titre or fich.nom_original,
            nom_chaine=youtube_chaine_nom or fich.youtube_chaine_nom or "YouTube",
        )
        db.commit()
        return {
            "statut": "succès",
            "youtube_detecte": True,
            "notifications_premium": nb_notifies,
        }
    else:
        fich.youtube_detecte = False
        fich.youtube_url = None
        fich.youtube_titre = None
        fich.youtube_chaine_nom = None
        fich.youtube_date_detection = None
        db.commit()
        return {"statut": "succès", "youtube_detecte": False}


@router.put("/api/admin/config/premium")
def basculer_mode_premium_plateforme(
    request: Request,
    donnees: ConfigPremiumRequest,
    admin: Utilisateur = Depends(get_admin_actuel),
    db: Session = Depends(get_db),
):
    nouvel_etat = definir_premium_actif_plateforme(db, bool(donnees.actif))
    enregistrer_log(
        db=db,
        categorie="admin",
        action="toggle_premium_plateforme",
        request=request,
        utilisateur=admin,
        ressource_type="config",
        ressource_id="premium_actif",
        metadonnees={"premium_actif": nouvel_etat},
    )
    db.commit()
    return {
        "statut": "succès",
        "premium_actif_plateforme": nouvel_etat,
        "message": (
            "Les fonctionnalités Premium sont maintenant actives sur TrackDeck."
            if nouvel_etat
            else "Mode 100 % gratuit activé : toutes les fonctionnalités Premium sont masquées (seul l'Admin garde accès à Explorer)."
        ),
    }


@router.delete("/api/admin/utilisateurs/{user_id}")
def supprimer_compte_utilisateur_admin(
    user_id: int,
    request: Request,
    admin: Utilisateur = Depends(get_admin_actuel),
    db: Session = Depends(get_db),
):
    """
    Supprime définitivement un compte utilisateur du site ainsi que toutes ses données
    (bibliothèque, dossiers, amis, messages, recherches, transferts, livraisons)
    et purge physiquement du disque tous ses fichiers audio devenus orphelins.
    """
    cible = db.query(Utilisateur).filter(Utilisateur.id == user_id).first()
    if not cible:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")
    if cible.est_admin or cible.id == admin.id:
        raise HTTPException(status_code=403, detail="Impossible de supprimer un compte administrateur.")

    uid = cible.id
    pseudo_cible = cible.pseudo
    email_cible = cible.email
    fichiers_lies = set()

    # 1. Dossiers & bibliothèque
    dossiers_ids = [d.id for d in db.query(DossierBibliotheque).filter(DossierBibliotheque.utilisateur_id == uid).all()]
    if dossiers_ids:
        db.query(DossierPiste).filter(DossierPiste.dossier_id.in_(dossiers_ids)).delete(synchronize_session=False)
        db.query(DossierBibliotheque).filter(DossierBibliotheque.utilisateur_id == uid).delete(
            synchronize_session=False
        )

    for ent in db.query(EntreeBibliotheque).filter(EntreeBibliotheque.utilisateur_id == uid).all():
        db.query(DossierPiste).filter(DossierPiste.entree_bibliotheque_id == ent.id).delete(synchronize_session=False)
        fichiers_lies.add(ent.fichier_id)
        db.delete(ent)

    # 2. Transferts & Livraisons artiste
    for tr in db.query(Transfert).filter(Transfert.createur_id == uid).all():
        fichiers_lies.add(tr.piste_id)
        db.delete(tr)

    for liv in db.query(LivraisonArtisteLien).filter(LivraisonArtisteLien.artiste_id == uid).all():
        fichiers_lies.add(liv.fichier_id)
        db.delete(liv)

    db.query(LivraisonArtisteLien).filter(LivraisonArtisteLien.reclame_par_utilisateur_id == uid).update(
        {"reclame_par_utilisateur_id": None}
    )

    # 3. Cercle proche, amis, messages, blocages, notifications
    db.query(MembreCercleProche).filter(
        (MembreCercleProche.artiste_id == uid) | (MembreCercleProche.membre_id == uid)
    ).delete(synchronize_session=False)
    db.query(MessageAmi).filter((MessageAmi.expediteur_id == uid) | (MessageAmi.destinataire_id == uid)).delete(
        synchronize_session=False
    )
    db.query(Amitie).filter((Amitie.demandeur_id == uid) | (Amitie.destinataire_id == uid)).delete(
        synchronize_session=False
    )
    db.query(BlocageUtilisateur).filter(
        (BlocageUtilisateur.bloqueur_id == uid) | (BlocageUtilisateur.bloque_id == uid)
    ).delete(synchronize_session=False)
    db.query(Notification).filter(Notification.utilisateur_id == uid).delete(synchronize_session=False)

    # 4. Signalements, Recherches & Propositions
    db.query(Signalement).filter((Signalement.plaignant_id == uid) | (Signalement.accuse_id == uid)).delete(
        synchronize_session=False
    )

    mes_quetes = db.query(Quete).filter(Quete.createur_id == uid).all()
    mes_quetes_ids = [q.id for q in mes_quetes]

    props_a_supprimer = (
        db.query(PropositionQuete)
        .filter(
            (PropositionQuete.repondant_id == uid)
            | (PropositionQuete.quete_id.in_(mes_quetes_ids) if mes_quetes_ids else False)
        )
        .all()
    )
    props_ids = [p.id for p in props_a_supprimer]
    if props_ids:
        db.query(Signalement).filter(Signalement.proposition_quete_id.in_(props_ids)).delete(synchronize_session=False)
    for prop in props_a_supprimer:
        if prop.fichier_propose_id:
            fichiers_lies.add(prop.fichier_propose_id)
        db.delete(prop)

    for q in mes_quetes:
        if q.chemin_signature and os.path.exists(q.chemin_signature):
            try:
                os.remove(q.chemin_signature)
            except Exception:
                pass
        db.delete(q)

    # 5. Salles d'échange & pistes d'échange
    db.query(MessageEchange).filter(MessageEchange.auteur_id == uid).update({"auteur_id": None})

    for pe in db.query(PisteEchange).filter(PisteEchange.utilisateur_id == uid).all():
        fichiers_lies.add(pe.fichier_id)
        db.delete(pe)

    salles_creees = db.query(Echange).filter(Echange.createur_id == uid).all()
    for ech in salles_creees:
        db.query(Signalement).filter(Signalement.echange_id == ech.id).delete(synchronize_session=False)
        db.query(MessageEchange).filter(MessageEchange.echange_id == ech.id).delete(synchronize_session=False)
        for pe_e in db.query(PisteEchange).filter(PisteEchange.echange_id == ech.id).all():
            fichiers_lies.add(pe_e.fichier_id)
            db.delete(pe_e)
        if ech.piste_createur_id:
            fichiers_lies.add(ech.piste_createur_id)
        if ech.piste_invite_id:
            fichiers_lies.add(ech.piste_invite_id)
        db.delete(ech)

    for ech_inv in db.query(Echange).filter(Echange.invite_id == uid).all():
        if ech_inv.piste_invite_id:
            fichiers_lies.add(ech_inv.piste_invite_id)
        ech_inv.invite_id = None
        ech_inv.piste_invite_id = None
        if ech_inv.statut == "en_attente":
            ech_inv.statut = "annule"

    # 6. Références sur FichierAudio & parrainage
    for f_up in (
        db.query(FichierAudio)
        .filter((FichierAudio.premier_uploadeur_id == uid) | (FichierAudio.artiste_certifie_id == uid))
        .all()
    ):
        fichiers_lies.add(f_up.id)
        if f_up.premier_uploadeur_id == uid:
            f_up.premier_uploadeur_id = None
        if f_up.artiste_certifie_id == uid:
            f_up.artiste_certifie_id = None

    db.query(Utilisateur).filter(Utilisateur.parrain_id == uid).update({"parrain_id": None})

    db.flush()

    # 7. Purge physique sur disque de tous les fichiers audio qui n'ont plus aucun autre détenteur
    nb_fichiers_purges = 0
    for fid in fichiers_lies:
        if compter_references_et_purger_si_orphelin(db, fid):
            nb_fichiers_purges += 1

    # 8. Suppression définitive du compte utilisateur
    db.delete(cible)

    enregistrer_log(
        db=db,
        categorie="admin",
        action="compte_supprime_par_admin",
        request=request,
        utilisateur=admin,
        cible_utilisateur_id=uid,
        cible_pseudo=pseudo_cible,
        ressource_type="utilisateur",
        ressource_id=str(uid),
        contenu=email_cible,
        metadonnees={"fichiers_purges": nb_fichiers_purges},
    )
    db.commit()

    return {
        "statut": "succès",
        "fichiers_purges": nb_fichiers_purges,
        "message": (
            f"Le compte « {pseudo_cible} » a été définitivement supprimé"
            + (
                f" ({nb_fichiers_purges} fichier{'s' if nb_fichiers_purges > 1 else ''} audio supprimé{'s' if nb_fichiers_purges > 1 else ''} du serveur)."
                if nb_fichiers_purges > 0
                else "."
            )
        ),
    }
