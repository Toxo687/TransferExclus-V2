import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from sqlalchemy import func
from sqlalchemy.orm import Session

import core
import migrations
import models
import schemas
import storage
from database import get_db

router = APIRouter()


def verifier_non_invite(utilisateur: models.Utilisateur):
    if utilisateur.est_invite:
        raise HTTPException(
            status_code=403,
            detail="Créez un compte gratuit pour ajouter des amis et utiliser la messagerie privée.",
        )


def obtenir_blocage_entre(
    db: Session, uid_a: int, uid_b: int
) -> Optional[models.BlocageUtilisateur]:
    return (
        db.query(models.BlocageUtilisateur)
        .filter(
            (
                (models.BlocageUtilisateur.bloqueur_id == uid_a)
                & (models.BlocageUtilisateur.bloque_id == uid_b)
            )
            | (
                (models.BlocageUtilisateur.bloqueur_id == uid_b)
                & (models.BlocageUtilisateur.bloque_id == uid_a)
            )
        )
        .first()
    )


def obtenir_amitie_entre(
    db: Session, uid_a: int, uid_b: int
) -> Optional[models.Amitie]:
    return (
        db.query(models.Amitie)
        .filter(
            (
                (models.Amitie.demandeur_id == uid_a)
                & (models.Amitie.destinataire_id == uid_b)
            )
            | (
                (models.Amitie.demandeur_id == uid_b)
                & (models.Amitie.destinataire_id == uid_a)
            )
        )
        .first()
    )


def decrire_statut_relation(
    db: Session, moi_id: int, autre_id: Optional[int]
) -> Tuple[str, Optional[int]]:
    """
    Retourne `(statut_relation, amitie_id)` entre `moi_id` et `autre_id` :
    - 'aucune' | 'ami' | 'demande_envoyee' | 'demande_recue' | 'bloque' | 'indisponible'
    """
    if not autre_id or autre_id == moi_id:
        return "indisponible", None
    autre = db.query(models.Utilisateur).filter(models.Utilisateur.id == autre_id).first()
    if not autre or autre.est_invite or autre.en_quarantaine:
        return "indisponible", None

    if obtenir_blocage_entre(db, moi_id, autre_id):
        return "bloque", None

    amitie = obtenir_amitie_entre(db, moi_id, autre_id)
    if not amitie:
        return "aucune", None
    if amitie.statut == "acceptee":
        return "ami", amitie.id
    if amitie.demandeur_id == moi_id:
        return "demande_envoyee", amitie.id
    return "demande_recue", amitie.id


def extraire_carte_et_verifier_liens(
    db: Session, texte_brut: str
) -> Tuple[str, Optional[str], Optional[str]]:
    """
    1. Détecte si l'utilisateur a collé un lien interne TrackDeck (`/e/CODE` ou `/t/CODE`)
       et le retire de la vérification d'URL externes pour qu'il devienne une carte propre.
    2. Bloque strictement tout lien externe, email ou domaine tiers (même entre amis acceptés).
    3. Détecte également si l'utilisateur a simplement tapé/collé un code brut de Salle (6 car.)
       ou de Transfert (8 car.) existant en base pour le transformer automatiquement en carte cliquable !
    """
    texte = re.sub(r"\s+", " ", (texte_brut or "")).strip()
    if len(texte) > 450:
        raise HTTPException(
            status_code=400, detail="Message trop long (450 caractères maximum)."
        )

    carte_type: Optional[str] = None
    carte_code: Optional[str] = None

    # 1. Recherche d'une URL interne TrackDeck (/e/XXXXXX ou /t/XXXXXXXX)
    match_url = core.REGEX_URL_INTERNE_TE.search(texte)
    texte_sans_url_interne = core.REGEX_URL_INTERNE_TE.sub("", texte).strip()

    if core.contient_lien_ou_contact_externe(texte_sans_url_interne):
        raise HTTPException(
            status_code=400,
            detail="Les liens externes et adresses email ne sont pas autorisés dans la messagerie. Utilisez le bouton + ou un code TrackDeck.",
        )

    if match_url:
        prefixe = match_url.group(1).lower()
        code_extrait = match_url.group(2).upper()
        if prefixe == "e":
            ech = (
                db.query(models.Echange)
                .filter(models.Echange.code == code_extrait)
                .first()
            )
            if ech:
                carte_type = "echange"
                carte_code = ech.code
                texte = texte_sans_url_interne
        elif prefixe == "t":
            tr = (
                db.query(models.Transfert)
                .filter(models.Transfert.code == code_extrait)
                .first()
            )
            if tr:
                carte_type = "transfert"
                carte_code = tr.code
                texte = texte_sans_url_interne

    # 2. Si pas d'URL `/e/` ou `/t/`, vérifier les jetons alphanumériques de 6 à 10 caractères dans le texte
    if not carte_type and texte:
        jetons = re.findall(r"\b[A-Za-z0-9]{6,10}\b", texte)
        for jeton in jetons:
            candidat = jeton.upper()
            if len(candidat) in (8, 10):
                tr = (
                    db.query(models.Transfert)
                    .filter(models.Transfert.code == candidat)
                    .first()
                )
                if tr:
                    carte_type = "transfert"
                    carte_code = tr.code
                    if texte.strip().upper() == candidat:
                        texte = ""
                    break
            if len(candidat) in (6, 8):
                ech = (
                    db.query(models.Echange)
                    .filter(models.Echange.code == candidat)
                    .first()
                )
                if ech:
                    carte_type = "echange"
                    carte_code = ech.code
                    if texte.strip().upper() == candidat:
                        texte = ""
                    break

    return texte, carte_type, carte_code


def resoudre_carte_interactive_live(
    db: Session, carte_type: Optional[str], carte_code: Optional[str]
) -> Optional[dict]:
    """
    Résout l'état EN DIRECT d'une carte interactive dans la conversation :
    - Transfert Simple : 'actif' | 'recupere' | 'expire', nom du morceau, mention usage unique
    - Salle d'Échange : 'pret' | 'termine' | 'annule', nom de la salle
    """
    if not carte_type or not carte_code:
        return None

    if carte_type == "transfert":
        tr = (
            db.query(models.Transfert)
            .filter(models.Transfert.code == carte_code)
            .first()
        )
        if not tr:
            return {
                "type": "transfert",
                "code": carte_code,
                "titre": "Musique partagée",
                "usage_unique": False,
                "statut": "expire",
                "cliquable": False,
            }

        fich = (
            db.query(models.FichierAudio)
            .filter(models.FichierAudio.id == tr.piste_id)
            .first()
        )
        nom_musique = fich.nom_original if fich else "Musique partagée"
        artiste_certif = storage.obtenir_pseudo_artiste_certifie(db, fich) if fich else None
        est_usage_unique = tr.max_telechargements == 1

        # Vérification expiration temporelle vs téléchargement effectué
        expire_date = False
        if tr.date_expiration is not None:
            exp_utc = core.normaliser_utc(tr.date_expiration)
            if exp_utc and datetime.now(timezone.utc) >= exp_utc:
                expire_date = True

        if not fich or not fich.chemin_disque or expire_date:
            statut_carte = "expire"
            cliquable = False
        elif tr.max_telechargements is not None and tr.telechargements >= tr.max_telechargements:
            statut_carte = "recupere"
            cliquable = False
        elif (tr.telechargements or 0) >= 1:
            statut_carte = "recupere"
            cliquable = True
        else:
            statut_carte = "actif"
            cliquable = True

        return {
            "type": "transfert",
            "code": tr.code,
            "titre": nom_musique,
            "artiste_certifie": artiste_certif,
            "usage_unique": est_usage_unique,
            "statut": statut_carte,
            "cliquable": cliquable,
        }

    if carte_type == "echange":
        ech = (
            db.query(models.Echange)
            .filter(models.Echange.code == carte_code)
            .first()
        )
        if not ech:
            return {
                "type": "echange",
                "code": carte_code,
                "nom_salle": "Salle d'échange",
                "statut": "termine",
                "cliquable": False,
            }

        if ech.statut == "en_attente":
            statut_salle = "pret"
            cliquable = True
        elif ech.statut == "annule":
            statut_salle = "annule"
            cliquable = False
        else:
            statut_salle = "termine"
            cliquable = True

        return {
            "type": "echange",
            "code": ech.code,
            "nom_salle": ech.nom or "Salle d'échange sécurisée",
            "statut": statut_salle,
            "cliquable": cliquable,
        }

    if carte_type == "interet_piste":
        fich = None
        if str(carte_code).isdigit():
            fich = (
                db.query(models.FichierAudio)
                .filter(models.FichierAudio.id == int(carte_code))
                .first()
            )
        return {
            "type": "interet_piste",
            "code": str(carte_code),
            "titre": fich.nom_original if fich else "Morceau de votre bibliothèque",
            "artiste_certifie": storage.obtenir_pseudo_artiste_certifie(db, fich) if fich else None,
            "statut": "actif",
            "cliquable": False,
        }

    if carte_type == "catalogue":
        proprio = None
        if str(carte_code).isdigit():
            proprio = (
                db.query(models.Utilisateur)
                .filter(
                    models.Utilisateur.id == int(carte_code),
                    models.Utilisateur.en_quarantaine == False,
                )
                .first()
            )
        nb_pistes = 0
        if proprio:
            nb_pistes = (
                db.query(models.EntreeBibliotheque)
                .filter(models.EntreeBibliotheque.utilisateur_id == proprio.id)
                .count()
            )
        return {
            "type": "catalogue",
            "code": str(proprio.id) if proprio else str(carte_code),
            "proprietaire_id": proprio.id if proprio else None,
            "proprietaire_pseudo": proprio.pseudo if proprio else "Membre",
            "nb_pistes": nb_pistes,
            "statut": "actif" if (proprio and nb_pistes > 0) else "expire",
            "cliquable": bool(proprio and nb_pistes > 0),
        }

    return None


def formater_message_ami(
    db: Session, m: models.MessageAmi, moi_id: int
) -> dict:
    return {
        "id": m.id,
        "expediteur_id": m.expediteur_id,
        "est_moi": m.expediteur_id == moi_id,
        "contenu": m.contenu or "",
        "est_message_accroche": bool(m.est_message_accroche),
        "carte": resoudre_carte_interactive_live(db, m.carte_type, m.carte_code),
        "est_lu": m.lu_par_destinataire_le is not None,
        "heure": m.date_creation.strftime("%H:%M") if m.date_creation else "",
        "date_courte": m.date_creation.strftime("%d/%m %H:%M") if m.date_creation else "",
    }


# ==========================================
# RECHERCHE DE MEMBRES, LISTE D'AMIS & DEMANDES
# ==========================================

@router.get("/api/amis/rechercher")
def rechercher_membres_pour_ajout(
    q: str = "",
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    verifier_non_invite(utilisateur_actuel)
    terme = (q or "").strip()[:50]
    if len(terme) < 2:
        return []
    # Échappe les wildcards SQL LIKE (`%`, `_`, `\`)
    terme_like = terme.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    candidats = (
        db.query(models.Utilisateur)
        .filter(
            models.Utilisateur.est_invite == False,
            models.Utilisateur.en_quarantaine == False,
            models.Utilisateur.id != utilisateur_actuel.id,
            models.Utilisateur.pseudo.ilike(f"%{terme_like}%", escape="\\"),
        )
        .order_by(models.Utilisateur.est_artiste.desc(), models.Utilisateur.pseudo.asc())
        .limit(15)
        .all()
    )

    sortie = []
    for u in candidats:
        blocage = obtenir_blocage_entre(db, utilisateur_actuel.id, u.id)
        if blocage:
            continue
        statut_rel, amitie_id = decrire_statut_relation(db, utilisateur_actuel.id, u.id)
        sortie.append(
            {
                "id": u.id,
                "pseudo": u.pseudo,
                "est_artiste": bool(u.est_artiste),
                "echanges_reussis": core.compter_echanges_reussis_utilisateur(db, u.id),
                "statut_relation": statut_rel,
                "amitie_id": amitie_id,
            }
        )
    return sortie


@router.get("/api/amis/profil-code/{code}")
def consulter_profil_invitation_ami(
    code: str,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    """Quand un membre déjà connecté ouvre le lien d'ami `/ami/:code` de son pote."""
    verifier_non_invite(utilisateur_actuel)
    code_propre = (code or "").strip().upper()
    cible = (
        db.query(models.Utilisateur)
        .filter(
            models.Utilisateur.code_parrainage == code_propre,
            models.Utilisateur.est_invite == False,
            models.Utilisateur.en_quarantaine == False,
        )
        .first()
    )
    if not cible:
        raise HTTPException(status_code=404, detail="Lien d'invitation introuvable.")

    statut_rel, amitie_id = decrire_statut_relation(
        db, utilisateur_actuel.id, cible.id
    )
    return {
        "id": cible.id,
        "pseudo": cible.pseudo,
        "est_artiste": bool(cible.est_artiste),
        "echanges_reussis": core.compter_echanges_reussis_utilisateur(db, cible.id),
        "est_moi": cible.id == utilisateur_actuel.id,
        "statut_relation": statut_rel,
        "amitie_id": amitie_id,
        "code": cible.code_parrainage,
    }


@router.get("/api/amis")
def lister_mes_amis_et_demandes(
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    verifier_non_invite(utilisateur_actuel)
    migrations.purger_messages_amis_lus_48h(db)
    core.synchroniser_statut_premium(db, utilisateur_actuel, commit=True)

    relations = (
        db.query(models.Amitie)
        .filter(
            (models.Amitie.demandeur_id == utilisateur_actuel.id)
            | (models.Amitie.destinataire_id == utilisateur_actuel.id)
        )
        .order_by(models.Amitie.date_creation.desc())
        .all()
    )

    amis_acceptes = []
    demandes_recues = []
    demandes_envoyees = []

    for rel in relations:
        autre_id = (
            rel.destinataire_id
            if rel.demandeur_id == utilisateur_actuel.id
            else rel.demandeur_id
        )
        autre = (
            db.query(models.Utilisateur)
            .filter(models.Utilisateur.id == autre_id)
            .first()
        )
        if not autre or autre.en_quarantaine or autre.est_invite:
            continue

        dernier_msg = (
            db.query(models.MessageAmi)
            .filter(models.MessageAmi.amitie_id == rel.id)
            .order_by(models.MessageAmi.id.desc())
            .first()
        )
        nb_non_lus = (
            db.query(models.MessageAmi)
            .filter(
                models.MessageAmi.amitie_id == rel.id,
                models.MessageAmi.destinataire_id == utilisateur_actuel.id,
                models.MessageAmi.lu_par_destinataire_le.is_(None),
            )
            .count()
        )

        apercu_texte = ""
        timestamp_tri = rel.date_acceptation or rel.date_creation
        if dernier_msg:
            timestamp_tri = dernier_msg.date_creation or timestamp_tri
            if dernier_msg.carte_type == "transfert":
                apercu_texte = dernier_msg.contenu or "Musique partagée par carte"
            elif dernier_msg.carte_type == "echange":
                apercu_texte = dernier_msg.contenu or "Salle d'échange prête"
            elif dernier_msg.carte_type == "interet_piste":
                carte_info = resoudre_carte_interactive_live(db, "interet_piste", dernier_msg.carte_code)
                titre_int = carte_info.get("titre") if carte_info else "un morceau"
                apercu_texte = dernier_msg.contenu or f"Intéressé par : {titre_int}"
            elif dernier_msg.carte_type == "catalogue":
                apercu_texte = dernier_msg.contenu or "Catalogue partagé"
            else:
                apercu_texte = dernier_msg.contenu or ""

        fiche = {
            "amitie_id": rel.id,
            "statut": rel.statut,
            "ami_id": autre.id,
            "pseudo": autre.pseudo,
            "est_artiste": bool(autre.est_artiste),
            "echanges_reussis": core.compter_echanges_reussis_utilisateur(db, autre.id),
            "nb_non_lus": nb_non_lus,
            "dernier_apercu": apercu_texte,
            "derniere_heure": dernier_msg.date_creation.strftime("%H:%M")
            if (dernier_msg and dernier_msg.date_creation)
            else "",
            "_tri": core.normaliser_utc(timestamp_tri)
            or datetime(2020, 1, 1, tzinfo=timezone.utc),
        }

        if rel.statut == "acceptee":
            amis_acceptes.append(fiche)
        elif rel.destinataire_id == utilisateur_actuel.id:
            demandes_recues.append(fiche)
        else:
            demandes_envoyees.append(fiche)

    amis_acceptes.sort(key=lambda x: (x["nb_non_lus"] > 0, x["_tri"]), reverse=True)
    for lst in (amis_acceptes, demandes_recues, demandes_envoyees):
        for it in lst:
            it.pop("_tri", None)

    bloques_rows = (
        db.query(models.BlocageUtilisateur)
        .filter(models.BlocageUtilisateur.bloqueur_id == utilisateur_actuel.id)
        .order_by(models.BlocageUtilisateur.date_creation.desc())
        .all()
    )
    comptes_bloques = []
    for b in bloques_rows:
        u_b = (
            db.query(models.Utilisateur)
            .filter(models.Utilisateur.id == b.bloque_id)
            .first()
        )
        if u_b:
            comptes_bloques.append(
                {"utilisateur_id": u_b.id, "pseudo": u_b.pseudo}
            )

    return {
        "mon_code_ami": utilisateur_actuel.code_parrainage or "",
        "amis": amis_acceptes,
        "demandes_recues": demandes_recues,
        "demandes_envoyees": demandes_envoyees,
        "bloques": comptes_bloques,
    }


@router.post("/api/amis/demander")
def envoyer_demande_ami(
    request: Request,
    donnees: schemas.DemandeAmiRequest,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    """
    Envoie une demande d'ami (par ID, par pseudo ou par code d'invitation personnel)
    avec un message d'accroche unique facultatif (anti-spam intelligent).
    Si la personne en face nous avait déjà envoyé une demande, l'accepte automatiquement !
    """
    verifier_non_invite(utilisateur_actuel)
    core.verifier_limite_requetes(
        f"ami_demande:{utilisateur_actuel.id}",
        max_essais=20,
        fenetre_secondes=900,
        message_erreur="Trop de demandes d'ami envoyées récemment. Patientez quelques minutes.",
    )

    cible = None
    if donnees.cible_utilisateur_id:
        cible = (
            db.query(models.Utilisateur)
            .filter(models.Utilisateur.id == donnees.cible_utilisateur_id)
            .first()
        )
    elif donnees.code_invitation and donnees.code_invitation.strip():
        code_p = donnees.code_invitation.strip().upper()
        cible = (
            db.query(models.Utilisateur)
            .filter(models.Utilisateur.code_parrainage == code_p)
            .first()
        )
    elif donnees.cible_pseudo and donnees.cible_pseudo.strip():
        pseudo_p = donnees.cible_pseudo.strip()
        cible = (
            db.query(models.Utilisateur)
            .filter(func.lower(models.Utilisateur.pseudo) == pseudo_p.lower())
            .first()
        )

    if not cible or cible.est_invite or cible.en_quarantaine:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")
    if cible.id == utilisateur_actuel.id:
        raise HTTPException(
            status_code=400, detail="Vous ne pouvez pas vous ajouter vous-même en ami."
        )

    if obtenir_blocage_entre(db, utilisateur_actuel.id, cible.id):
        raise HTTPException(
            status_code=403, detail="Impossible d'envoyer une demande d'ami à ce compte."
        )

    texte_accroche = ""
    carte_t = None
    carte_c = None
    if donnees.message_accroche and donnees.message_accroche.strip():
        texte_accroche, carte_t, carte_c = extraire_carte_et_verifier_liens(
            db, donnees.message_accroche
        )

    existante = obtenir_amitie_entre(db, utilisateur_actuel.id, cible.id)
    maintenant = datetime.now(timezone.utc)

    # Si l'autre utilisateur nous avait déjà envoyé une demande en attente -> acceptation mutuelle immédiate !
    if existante:
        if existante.statut == "acceptee":
            return {
                "statut": "deja_ami",
                "amitie_id": existante.id,
                "message": f"Vous êtes déjà ami avec {cible.pseudo}.",
            }
        if existante.destinataire_id == utilisateur_actuel.id:
            existante.statut = "acceptee"
            existante.date_acceptation = maintenant
            if texte_accroche or carte_t:
                db.add(
                    models.MessageAmi(
                        amitie_id=existante.id,
                        expediteur_id=utilisateur_actuel.id,
                        destinataire_id=cible.id,
                        contenu=texte_accroche or None,
                        est_message_accroche=False,
                        carte_type=carte_t,
                        carte_code=carte_c,
                    )
                )
            core.creer_notification(
                db,
                cible.id,
                "Nouvel ami connecté",
                f"{utilisateur_actuel.pseudo} a accepté votre demande d'ami.",
                "/amis",
            )
            db.commit()
            return {
                "statut": "acceptee",
                "amitie_id": existante.id,
                "message": f"Vous êtes désormais ami avec {cible.pseudo} !",
            }
        raise HTTPException(
            status_code=409,
            detail=f"Une demande d'ami est déjà en attente pour {cible.pseudo}.",
        )

    # Si le lien vient d'une invitation directe (`code_invitation` personnel partagé par la cible),
    # on crée la demande ou l'acceptation ? Le PDF dit :
    # « Si son pote a déjà un compte TrackDeck, le lien ouvre directement le profil pour confirmer l'ajout en ami. »
    # On crée la demande proprement (avec message d'accroche éventuel) et notification cloche immédiate.
    nouvelle_amitie = models.Amitie(
        demandeur_id=utilisateur_actuel.id,
        destinataire_id=cible.id,
        statut="en_attente",
    )
    db.add(nouvelle_amitie)
    db.flush()

    if texte_accroche or carte_t:
        db.add(
            models.MessageAmi(
                amitie_id=nouvelle_amitie.id,
                expediteur_id=utilisateur_actuel.id,
                destinataire_id=cible.id,
                contenu=texte_accroche or None,
                est_message_accroche=True,
                carte_type=carte_t,
                carte_code=carte_c,
            )
        )

    extrait_notif = f" : « {texte_accroche[:90]} »" if texte_accroche else "."
    core.creer_notification(
        db,
        cible.id,
        "Nouvelle demande d'ami",
        f"{utilisateur_actuel.pseudo} souhaite vous ajouter en ami{extrait_notif}",
        "/amis",
    )
    core.enregistrer_log(
        db=db,
        categorie="messagerie_amis",
        action="demande_ami_envoyee",
        request=request,
        utilisateur=utilisateur_actuel,
        cible=cible,
        ressource_type="amitie",
        ressource_id=str(nouvelle_amitie.id),
        contenu=texte_accroche or None,
        metadonnees={"carte_type": carte_t, "carte_code": carte_c} if carte_t else None,
    )

    db.commit()
    return {
        "statut": "en_attente",
        "amitie_id": nouvelle_amitie.id,
        "message": f"Demande d'ami envoyée à {cible.pseudo}.",
    }


@router.post("/api/amis/{amitie_id}/accepter")
def accepter_demande_ami(
    amitie_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    verifier_non_invite(utilisateur_actuel)
    amitie = (
        db.query(models.Amitie)
        .filter(
            models.Amitie.id == amitie_id,
            models.Amitie.destinataire_id == utilisateur_actuel.id,
        )
        .first()
    )
    if not amitie:
        raise HTTPException(status_code=404, detail="Demande d'ami introuvable.")

    maintenant = datetime.now(timezone.utc)
    amitie.statut = "acceptee"
    amitie.date_acceptation = maintenant

    core.creer_notification(
        db,
        amitie.demandeur_id,
        "Demande d'ami acceptée",
        f"{utilisateur_actuel.pseudo} a accepté votre demande ! Vous pouvez discuter et échanger en un tap.",
        "/amis",
    )
    db.commit()
    return {"statut": "acceptee", "amitie_id": amitie.id}


@router.post("/api/amis/{amitie_id}/refuser")
def refuser_demande_ami(
    amitie_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    verifier_non_invite(utilisateur_actuel)
    amitie = (
        db.query(models.Amitie)
        .filter(
            models.Amitie.id == amitie_id,
            (models.Amitie.destinataire_id == utilisateur_actuel.id)
            | (models.Amitie.demandeur_id == utilisateur_actuel.id),
        )
        .first()
    )
    if not amitie:
        raise HTTPException(status_code=404, detail="Demande introuvable.")

    db.query(models.MessageAmi).filter(
        models.MessageAmi.amitie_id == amitie.id
    ).delete()
    db.delete(amitie)
    db.commit()
    return {"statut": "supprimee"}


@router.delete("/api/amis/{amitie_id}")
def retirer_ami(
    amitie_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    verifier_non_invite(utilisateur_actuel)
    amitie = (
        db.query(models.Amitie)
        .filter(
            models.Amitie.id == amitie_id,
            (models.Amitie.demandeur_id == utilisateur_actuel.id)
            | (models.Amitie.destinataire_id == utilisateur_actuel.id),
        )
        .first()
    )
    if not amitie:
        raise HTTPException(status_code=404, detail="Relation d'amitié introuvable.")

    db.query(models.MessageAmi).filter(
        models.MessageAmi.amitie_id == amitie.id
    ).delete()
    db.delete(amitie)
    db.commit()
    return {"statut": "retire"}


@router.post("/api/amis/bloquer/{cible_id}")
def bloquer_utilisateur(
    cible_id: int,
    request: Request,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    verifier_non_invite(utilisateur_actuel)
    if cible_id == utilisateur_actuel.id:
        raise HTTPException(
            status_code=400, detail="Action impossible sur votre propre compte."
        )

    amitie = obtenir_amitie_entre(db, utilisateur_actuel.id, cible_id)
    if amitie:
        db.query(models.MessageAmi).filter(
            models.MessageAmi.amitie_id == amitie.id
        ).delete()
        db.delete(amitie)

    deja = (
        db.query(models.BlocageUtilisateur)
        .filter(
            models.BlocageUtilisateur.bloqueur_id == utilisateur_actuel.id,
            models.BlocageUtilisateur.bloque_id == cible_id,
        )
        .first()
    )
    if not deja:
        db.add(
            models.BlocageUtilisateur(
                bloqueur_id=utilisateur_actuel.id, bloque_id=cible_id
            )
        )
    cible_u = db.query(models.Utilisateur).filter(models.Utilisateur.id == cible_id).first()
    core.enregistrer_log(
        db=db,
        categorie="moderation",
        action="utilisateur_bloque",
        request=request,
        utilisateur=utilisateur_actuel,
        cible=cible_u,
        ressource_type="utilisateur",
        ressource_id=str(cible_id),
    )
    db.commit()
    return {"statut": "bloque"}


@router.delete("/api/amis/bloquer/{cible_id}")
def debloquer_utilisateur(
    cible_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    verifier_non_invite(utilisateur_actuel)
    db.query(models.BlocageUtilisateur).filter(
        models.BlocageUtilisateur.bloqueur_id == utilisateur_actuel.id,
        models.BlocageUtilisateur.bloque_id == cible_id,
    ).delete()
    db.commit()
    return {"statut": "debloque"}


# ==========================================
# MESSAGERIE ÉPHÉMÈRE 48H APRÈS LECTURE + CARTES & BOUTON '+'
# ==========================================

@router.get("/api/amis/{amitie_id}/messages")
def obtenir_conversation_ami(
    amitie_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    verifier_non_invite(utilisateur_actuel)
    migrations.purger_messages_amis_lus_48h(db)

    amitie = (
        db.query(models.Amitie)
        .filter(
            models.Amitie.id == amitie_id,
            (models.Amitie.demandeur_id == utilisateur_actuel.id)
            | (models.Amitie.destinataire_id == utilisateur_actuel.id),
        )
        .first()
    )
    if not amitie:
        raise HTTPException(status_code=404, detail="Conversation introuvable.")

    autre_id = (
        amitie.destinataire_id
        if amitie.demandeur_id == utilisateur_actuel.id
        else amitie.demandeur_id
    )
    autre = (
        db.query(models.Utilisateur)
        .filter(models.Utilisateur.id == autre_id)
        .first()
    )

    # Le chrono de 48h démarre uniquement une fois que les deux sont amis ET que le destinataire ouvre la discussion !
    if amitie.statut == "acceptee":
        maintenant = datetime.now(timezone.utc)
        non_lus = (
            db.query(models.MessageAmi)
            .filter(
                models.MessageAmi.amitie_id == amitie.id,
                models.MessageAmi.destinataire_id == utilisateur_actuel.id,
                models.MessageAmi.lu_par_destinataire_le.is_(None),
            )
            .all()
        )
        if non_lus:
            for msg in non_lus:
                msg.lu_par_destinataire_le = maintenant
            db.commit()

    messages_rows = (
        db.query(models.MessageAmi)
        .filter(models.MessageAmi.amitie_id == amitie.id)
        .order_by(models.MessageAmi.id.asc())
        .limit(200)
        .all()
    )

    # Calcul de la règle du « premier message unique » si la demande est encore en attente.
    # Une carte `interet_piste` sans texte ne consomme pas le message d'introduction unique.
    nb_envoyes_par_moi = sum(
        1
        for m in messages_rows
        if m.expediteur_id == utilisateur_actuel.id
        and (m.carte_type != "interet_piste" or bool((m.contenu or "").strip()))
    )
    if amitie.statut == "acceptee":
        peut_ecrire = True
        raison_verrouillage = None
    elif amitie.demandeur_id == utilisateur_actuel.id:
        if nb_envoyes_par_moi >= 1:
            peut_ecrire = False
            raison_verrouillage = "accroche_deja_envoyee"
        else:
            peut_ecrire = True
            raison_verrouillage = "premier_message_unique"
    else:
        peut_ecrire = False
        raison_verrouillage = "accepter_avant_repondre"

    return {
        "amitie_id": amitie.id,
        "statut": amitie.statut,
        "est_demandeur": amitie.demandeur_id == utilisateur_actuel.id,
        "peut_ecrire": peut_ecrire,
        "bouton_plus_actif": amitie.statut == "acceptee",
        "raison_verrouillage": raison_verrouillage,
        "ami": {
            "id": autre.id if autre else autre_id,
            "pseudo": autre.pseudo if autre else "Membre",
            "est_artiste": bool(autre and autre.est_artiste),
            "echanges_reussis": core.compter_echanges_reussis_utilisateur(
                db, autre.id if autre else None
            ),
        },
        "messages": [
            formater_message_ami(db, m, utilisateur_actuel.id) for m in messages_rows
        ],
    }


@router.post("/api/amis/{amitie_id}/messages")
def envoyer_message_ami(
    amitie_id: int,
    request: Request,
    donnees: schemas.MessageAmiCreate,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    verifier_non_invite(utilisateur_actuel)
    core.verifier_limite_requetes(
        f"ami_msg:{utilisateur_actuel.id}",
        max_essais=60,
        fenetre_secondes=60,
        message_erreur="Vous envoyez des messages trop rapidement. Patientez quelques secondes.",
    )
    amitie = (
        db.query(models.Amitie)
        .filter(
            models.Amitie.id == amitie_id,
            (models.Amitie.demandeur_id == utilisateur_actuel.id)
            | (models.Amitie.destinataire_id == utilisateur_actuel.id),
        )
        .first()
    )
    if not amitie:
        raise HTTPException(status_code=404, detail="Conversation introuvable.")

    autre_id = (
        amitie.destinataire_id
        if amitie.demandeur_id == utilisateur_actuel.id
        else amitie.demandeur_id
    )
    if obtenir_blocage_entre(db, utilisateur_actuel.id, autre_id):
        raise HTTPException(status_code=403, detail="Ce contact n'est plus disponible.")

    est_accroche = False
    if amitie.statut != "acceptee":
        if amitie.destinataire_id == utilisateur_actuel.id:
            raise HTTPException(
                status_code=403,
                detail="Acceptez d'abord la demande d'ami pour ouvrir la discussion.",
            )
        deja_envoye = (
            db.query(models.MessageAmi)
            .filter(
                models.MessageAmi.amitie_id == amitie.id,
                models.MessageAmi.expediteur_id == utilisateur_actuel.id,
                (models.MessageAmi.carte_type != "interet_piste")
                | (models.MessageAmi.carte_type.is_(None))
                | (models.MessageAmi.contenu.isnot(None)),
            )
            .count()
        )
        if deja_envoye >= 1:
            raise HTTPException(
                status_code=403,
                detail="Vous avez déjà envoyé votre message d'introduction unique. Attendez que votre contact accepte la demande d'ami.",
            )
        est_accroche = True

    texte_propre, carte_t, carte_c = extraire_carte_et_verifier_liens(
        db, donnees.contenu
    )
    if not texte_propre and not carte_t:
        raise HTTPException(status_code=400, detail="Le message ne peut pas être vide.")

    nouveau_msg = models.MessageAmi(
        amitie_id=amitie.id,
        expediteur_id=utilisateur_actuel.id,
        destinataire_id=autre_id,
        contenu=texte_propre or None,
        est_message_accroche=est_accroche,
        carte_type=carte_t,
        carte_code=carte_c,
    )
    db.add(nouveau_msg)
    autre_user = db.query(models.Utilisateur).filter(models.Utilisateur.id == autre_id).first()
    core.enregistrer_log(
        db=db,
        categorie="messagerie_amis",
        action="message_ami_envoye",
        request=request,
        utilisateur=utilisateur_actuel,
        cible=autre_user,
        ressource_type="amitie",
        ressource_id=str(amitie.id),
        contenu=texte_propre or f"[Carte {carte_t}: {carte_c}]",
        metadonnees={
            "est_accroche": est_accroche,
            "carte_type": carte_t,
            "carte_code": carte_c,
        },
    )
    db.commit()
    db.refresh(nouveau_msg)
    return formater_message_ami(db, nouveau_msg, utilisateur_actuel.id)


@router.post("/api/amis/interet-piste")
def exprimer_interet_piste_annuaire(
    request: Request,
    donnees: schemas.InteretPisteAmiRequest,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    """
    Depuis l'Explorer/Annuaire (« Cette musique m'intéresse ») :
    - Ouvre ou crée une demande de contact/message avec le propriétaire du morceau.
    - Insère dans la conversation une carte dédiée indiquant quel morceau est souhaité,
      tout en laissant à l'utilisateur la possibilité d'envoyer son unique message d'introduction
      s'ils ne sont pas encore amis.
    """
    verifier_non_invite(utilisateur_actuel)
    core.verifier_limite_requetes(
        f"ami_interet:{utilisateur_actuel.id}",
        max_essais=25,
        fenetre_secondes=600,
        message_erreur="Trop de demandes envoyées récemment. Patientez quelques minutes.",
    )

    if donnees.cible_utilisateur_id == utilisateur_actuel.id:
        raise HTTPException(status_code=400, detail="Ce morceau appartient déjà à votre bibliothèque.")

    cible = (
        db.query(models.Utilisateur)
        .filter(
            models.Utilisateur.id == donnees.cible_utilisateur_id,
            models.Utilisateur.est_invite == False,
            models.Utilisateur.en_quarantaine == False,
        )
        .first()
    )
    if not cible or not cible.bibliotheque_publique:
        raise HTTPException(status_code=404, detail="Ce catalogue n'est plus accessible.")

    if obtenir_blocage_entre(db, utilisateur_actuel.id, cible.id):
        raise HTTPException(status_code=403, detail="Impossible de contacter ce membre.")

    entree_cible = (
        db.query(models.EntreeBibliotheque)
        .filter(
            models.EntreeBibliotheque.utilisateur_id == cible.id,
            models.EntreeBibliotheque.fichier_id == donnees.fichier_id,
            models.EntreeBibliotheque.est_public == True,
        )
        .first()
    )
    fich = (
        db.query(models.FichierAudio)
        .filter(models.FichierAudio.id == donnees.fichier_id)
        .first()
    )
    if not entree_cible or not fich:
        raise HTTPException(status_code=404, detail="Ce morceau n'est plus visible dans ce catalogue.")

    amitie = obtenir_amitie_entre(db, utilisateur_actuel.id, cible.id)
    nouvelle_demande = False
    if not amitie:
        amitie = models.Amitie(
            demandeur_id=utilisateur_actuel.id,
            destinataire_id=cible.id,
            statut="en_attente",
        )
        db.add(amitie)
        db.flush()
        nouvelle_demande = True

    # Évite de poster 2 fois de suite exactement la même boîte pour le même morceau
    dernier_msg = (
        db.query(models.MessageAmi)
        .filter(models.MessageAmi.amitie_id == amitie.id)
        .order_by(models.MessageAmi.id.desc())
        .first()
    )
    deja_meme_interet = bool(
        dernier_msg
        and dernier_msg.expediteur_id == utilisateur_actuel.id
        and dernier_msg.carte_type == "interet_piste"
        and dernier_msg.carte_code == str(fich.id)
    )

    if not deja_meme_interet:
        # Si l'autre nous avait envoyé une demande en attente, on l'accepte automatiquement pour pouvoir lui répondre
        if amitie.statut == "en_attente" and amitie.destinataire_id == utilisateur_actuel.id:
            amitie.statut = "acceptee"
            amitie.date_acceptation = datetime.now(timezone.utc)

        msg_interet = models.MessageAmi(
            amitie_id=amitie.id,
            expediteur_id=utilisateur_actuel.id,
            destinataire_id=cible.id,
            contenu=None,
            est_message_accroche=False,
            carte_type="interet_piste",
            carte_code=str(fich.id),
        )
        db.add(msg_interet)

        core.creer_notification(
            db=db,
            utilisateur_id=cible.id,
            titre=f"{utilisateur_actuel.pseudo} s'intéresse à un de vos sons",
            message=f"{utilisateur_actuel.pseudo} est intéressé par « {fich.nom_original} » dans votre bibliothèque publique.",
            lien=f"/amis?conv={amitie.id}",
        )
        core.enregistrer_log(
            db=db,
            categorie="messagerie_amis",
            action="interet_piste_envoye",
            request=request,
            utilisateur=utilisateur_actuel,
            cible=cible,
            ressource_type="amitie",
            ressource_id=str(amitie.id),
            contenu=fich.nom_original,
            metadonnees={"fichier_id": fich.id, "nouvelle_demande": nouvelle_demande},
        )

    db.commit()
    return {
        "statut": "succès",
        "amitie_id": amitie.id,
        "statut_amitie": amitie.statut,
        "nom_fichier": fich.nom_original,
        "message": (
            f"Demande envoyée à {cible.pseudo} pour « {fich.nom_original} »."
            if amitie.statut != "acceptee"
            else f"Demande d'intérêt envoyée dans votre conversation avec {cible.pseudo}."
        ),
    }


@router.post("/api/amis/{amitie_id}/action-salle")
def creer_et_envoyer_salle_dans_tchat(
    amitie_id: int,
    request: Request,
    donnees: Optional[schemas.ActionSalleAmiRequest] = Body(default=None),
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    """
    Bouton '+' -> Action 1 : Démarrer un échange sécurisé.
    Crée automatiquement une salle d'échange et poste immédiatement la carte cliquable dans la conversation.
    """
    verifier_non_invite(utilisateur_actuel)
    amitie = (
        db.query(models.Amitie)
        .filter(
            models.Amitie.id == amitie_id,
            models.Amitie.statut == "acceptee",
            (models.Amitie.demandeur_id == utilisateur_actuel.id)
            | (models.Amitie.destinataire_id == utilisateur_actuel.id),
        )
        .first()
    )
    if not amitie:
        raise HTTPException(
            status_code=403,
            detail="Cette action est disponible uniquement avec un ami accepté.",
        )

    autre_id = (
        amitie.destinataire_id
        if amitie.demandeur_id == utilisateur_actuel.id
        else amitie.demandeur_id
    )
    autre = (
        db.query(models.Utilisateur)
        .filter(models.Utilisateur.id == autre_id)
        .first()
    )

    texte_optionnel = ""
    if donnees and donnees.texte and donnees.texte.strip():
        texte_optionnel, _, _ = extraire_carte_et_verifier_liens(db, donnees.texte)

    nom_salle = (
        donnees.nom.strip()[:120]
        if (donnees and donnees.nom and donnees.nom.strip())
        else f"Échange {utilisateur_actuel.pseudo} & {autre.pseudo if autre else 'Ami'}"
    )

    code_unique = ""
    for _ in range(15):
        cand = core.generer_code_securise(8)
        if not db.query(models.Echange).filter(models.Echange.code == cand).first():
            code_unique = cand
            break
    if not code_unique:
        code_unique = uuid.uuid4().hex[:8].upper()

    nouvel_echange = models.Echange(
        code=code_unique,
        nom=nom_salle,
        createur_id=utilisateur_actuel.id,
    )
    db.add(nouvel_echange)
    db.flush()

    db.add(
        models.MessageEchange(
            echange_id=nouvel_echange.id,
            auteur_id=None,
            auteur_pseudo="Suivi Salle",
            type_message="systeme",
            contenu=f"Salle ouverte par {utilisateur_actuel.pseudo} depuis la messagerie Amis.",
        )
    )

    msg_carte = models.MessageAmi(
        amitie_id=amitie.id,
        expediteur_id=utilisateur_actuel.id,
        destinataire_id=autre_id,
        contenu=texte_optionnel or None,
        est_message_accroche=False,
        carte_type="echange",
        carte_code=code_unique,
    )
    db.add(msg_carte)
    core.enregistrer_log(
        db=db,
        categorie="messagerie_amis",
        action="salle_partagee_dans_tchat",
        request=request,
        utilisateur=utilisateur_actuel,
        cible=autre,
        ressource_type="echange",
        ressource_id=code_unique,
        contenu=texte_optionnel or nom_salle,
    )
    db.commit()
    db.refresh(msg_carte)

    return {
        "code": code_unique,
        "message": formater_message_ami(db, msg_carte, utilisateur_actuel.id),
    }


@router.post("/api/amis/{amitie_id}/action-transfert")
def creer_et_envoyer_transfert_dans_tchat(
    amitie_id: int,
    request: Request,
    donnees: schemas.ActionTransfertAmiRequest,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    """
    Bouton '+' -> Action 2 : Envoyer une musique par code (Transfert Simple).
    Génère le lien de transfert (avec option usage unique) depuis la bibliothèque et poste la carte cliquable.
    """
    verifier_non_invite(utilisateur_actuel)
    amitie = (
        db.query(models.Amitie)
        .filter(
            models.Amitie.id == amitie_id,
            models.Amitie.statut == "acceptee",
            (models.Amitie.demandeur_id == utilisateur_actuel.id)
            | (models.Amitie.destinataire_id == utilisateur_actuel.id),
        )
        .first()
    )
    if not amitie:
        raise HTTPException(
            status_code=403,
            detail="Cette action est disponible uniquement avec un ami accepté.",
        )

    autre_id = (
        amitie.destinataire_id
        if amitie.demandeur_id == utilisateur_actuel.id
        else amitie.demandeur_id
    )

    resolu = storage.resoudre_possession_dj(db, utilisateur_actuel.id, donnees.piste_id)
    if not resolu:
        raise HTTPException(
            status_code=404, detail="Piste introuvable dans votre bibliothèque."
        )
    _, fichier_audio = resolu

    if core.est_verrouille_pour_utilisateur(fichier_audio, utilisateur_actuel):
        raise HTTPException(
            status_code=403,
            detail="Ce morceau est en mode Écoute seule (verrouillé par l'artiste) : vous ne pouvez pas l'envoyer par transfert.",
        )

    texte_optionnel = ""
    if donnees.texte and donnees.texte.strip():
        texte_optionnel, _, _ = extraire_carte_et_verifier_liens(db, donnees.texte)

    code_unique = ""
    for _ in range(15):
        cand = core.generer_code_securise(10)
        if not db.query(models.Transfert).filter(models.Transfert.code == cand).first():
            code_unique = cand
            break
    if not code_unique:
        code_unique = uuid.uuid4().hex[:10].upper()
    date_exp = datetime.now(timezone.utc) + timedelta(hours=168)
    max_dl = 1 if donnees.usage_unique else None

    nouveau_transfert = models.Transfert(
        code=code_unique,
        createur_id=utilisateur_actuel.id,
        piste_id=fichier_audio.id,
        date_expiration=date_exp,
        max_telechargements=max_dl,
    )
    db.add(nouveau_transfert)

    if utilisateur_actuel.est_artiste and not utilisateur_actuel.est_admin:
        if fichier_audio.artiste_certifie_id == utilisateur_actuel.id:
            fichier_audio.nb_livraisons_initiales = (
                fichier_audio.nb_livraisons_initiales or 0
            ) + 1

    msg_carte = models.MessageAmi(
        amitie_id=amitie.id,
        expediteur_id=utilisateur_actuel.id,
        destinataire_id=autre_id,
        contenu=texte_optionnel or None,
        est_message_accroche=False,
        carte_type="transfert",
        carte_code=code_unique,
    )
    db.add(msg_carte)
    autre_user = db.query(models.Utilisateur).filter(models.Utilisateur.id == autre_id).first()
    core.enregistrer_log(
        db=db,
        categorie="messagerie_amis",
        action="transfert_partage_dans_tchat",
        request=request,
        utilisateur=utilisateur_actuel,
        cible=autre_user,
        ressource_type="transfert",
        ressource_id=code_unique,
        contenu=texte_optionnel or fichier_audio.nom_original,
        metadonnees={"usage_unique": bool(donnees.usage_unique)},
    )
    db.commit()
    db.refresh(msg_carte)

    return {
        "code": code_unique,
        "message": formater_message_ami(db, msg_carte, utilisateur_actuel.id),
    }


@router.post("/api/amis/{amitie_id}/action-catalogue")
def partager_catalogue_dans_tchat(
    amitie_id: int,
    request: Request,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    """
    Bouton '+' -> Action 3 : Partager son catalogue directement dans la conversation,
    même si la bibliothèque est en mode Privé.
    """
    verifier_non_invite(utilisateur_actuel)
    amitie = (
        db.query(models.Amitie)
        .filter(
            models.Amitie.id == amitie_id,
            models.Amitie.statut == "acceptee",
            (models.Amitie.demandeur_id == utilisateur_actuel.id)
            | (models.Amitie.destinataire_id == utilisateur_actuel.id),
        )
        .first()
    )
    if not amitie:
        raise HTTPException(
            status_code=403,
            detail="Cette action est disponible uniquement avec un ami accepté.",
        )

    autre_id = (
        amitie.destinataire_id
        if amitie.demandeur_id == utilisateur_actuel.id
        else amitie.demandeur_id
    )
    if obtenir_blocage_entre(db, utilisateur_actuel.id, autre_id):
        raise HTTPException(status_code=403, detail="Ce contact n'est plus disponible.")

    nb_pistes = (
        db.query(models.EntreeBibliotheque)
        .filter(models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id)
        .count()
    )
    if nb_pistes == 0:
        raise HTTPException(
            status_code=400,
            detail="Votre bibliothèque est vide : importez d'abord au moins un morceau.",
        )

    msg_carte = models.MessageAmi(
        amitie_id=amitie.id,
        expediteur_id=utilisateur_actuel.id,
        destinataire_id=autre_id,
        contenu=None,
        est_message_accroche=False,
        carte_type="catalogue",
        carte_code=str(utilisateur_actuel.id),
    )
    db.add(msg_carte)
    autre_user = db.query(models.Utilisateur).filter(models.Utilisateur.id == autre_id).first()
    core.enregistrer_log(
        db=db,
        categorie="messagerie_amis",
        action="catalogue_partage_dans_tchat",
        request=request,
        utilisateur=utilisateur_actuel,
        cible=autre_user,
        ressource_type="amitie",
        ressource_id=str(amitie.id),
        contenu=f"Catalogue ({nb_pistes} pistes)",
    )
    db.commit()
    db.refresh(msg_carte)

    return {
        "statut": "succès",
        "nb_pistes": nb_pistes,
        "message": formater_message_ami(db, msg_carte, utilisateur_actuel.id),
    }


@router.get("/api/amis/{amitie_id}/catalogue/{proprietaire_id}")
def consulter_catalogue_partage_en_conversation(
    amitie_id: int,
    proprietaire_id: int,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    """
    Permet à un ami de consulter la bibliothèque partagée explicitement dans cette conversation
    (même si le catalogue est en mode Privé), triée de la musique la plus récente à la plus ancienne.
    """
    verifier_non_invite(utilisateur_actuel)
    amitie = (
        db.query(models.Amitie)
        .filter(
            models.Amitie.id == amitie_id,
            models.Amitie.statut == "acceptee",
            (models.Amitie.demandeur_id == utilisateur_actuel.id)
            | (models.Amitie.destinataire_id == utilisateur_actuel.id),
        )
        .first()
    )
    if not amitie:
        raise HTTPException(status_code=403, detail="Conversation introuvable ou non autorisée.")

    if proprietaire_id not in (amitie.demandeur_id, amitie.destinataire_id):
        raise HTTPException(status_code=403, detail="Accès refusé.")

    autre_id = (
        amitie.destinataire_id
        if amitie.demandeur_id == utilisateur_actuel.id
        else amitie.demandeur_id
    )
    if obtenir_blocage_entre(db, utilisateur_actuel.id, autre_id):
        raise HTTPException(status_code=403, detail="Ce contact n'est plus disponible.")

    if proprietaire_id != utilisateur_actuel.id:
        partage_valide = (
            db.query(models.MessageAmi)
            .filter(
                models.MessageAmi.amitie_id == amitie.id,
                models.MessageAmi.expediteur_id == proprietaire_id,
                models.MessageAmi.carte_type == "catalogue",
            )
            .first()
        )
        if not partage_valide:
            raise HTTPException(
                status_code=403,
                detail="Ce catalogue n'est plus partagé dans cette conversation.",
            )

    proprio = (
        db.query(models.Utilisateur)
        .filter(models.Utilisateur.id == proprietaire_id, models.Utilisateur.en_quarantaine == False)
        .first()
    )
    if not proprio:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable.")

    mes_fichiers_ids = {
        r.fichier_id
        for r in db.query(models.EntreeBibliotheque)
        .filter(models.EntreeBibliotheque.utilisateur_id == utilisateur_actuel.id)
        .all()
    }

    entrees = (
        db.query(models.EntreeBibliotheque)
        .filter(models.EntreeBibliotheque.utilisateur_id == proprietaire_id)
        .order_by(models.EntreeBibliotheque.date_ajout.desc(), models.EntreeBibliotheque.id.desc())
        .all()
    )

    cache_artistes = {}
    pistes_formatees = []
    for ent in entrees:
        fich = (
            db.query(models.FichierAudio)
            .filter(models.FichierAudio.id == ent.fichier_id)
            .first()
        )
        if not fich:
            continue
        pistes_formatees.append(
            {
                "id": ent.id,
                "fichier_id": fich.id,
                "nom_fichier": ent.nom_affiche or fich.nom_original,
                "artiste_certifie_pseudo": storage.obtenir_pseudo_artiste_certifie(
                    db, fich, cache_artistes
                ),
                "verrouille_par_artiste": core.est_verrouille_pour_utilisateur(fich, proprio),
                "deja_possede": (fich.id in mes_fichiers_ids) and (proprietaire_id != utilisateur_actuel.id),
                "date_ajout": ent.date_ajout.strftime("%d/%m/%Y") if ent.date_ajout else "",
            }
        )

    return {
        "proprietaire_id": proprio.id,
        "proprietaire_pseudo": proprio.pseudo,
        "est_artiste": bool(proprio.est_artiste),
        "est_moi": proprietaire_id == utilisateur_actuel.id,
        "total": len(pistes_formatees),
        "pistes": pistes_formatees,
    }


@router.post("/api/amis/{amitie_id}/interet-catalogue")
def exprimer_interet_depuis_catalogue_conversation(
    amitie_id: int,
    request: Request,
    donnees: schemas.ChoixPiste,
    utilisateur_actuel: models.Utilisateur = Depends(core.get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    """
    Permet à l'ami qui consulte un catalogue partagé en conversation de cliquer
    « Cette musique m'intéresse » pour poster immédiatement l'encart du morceau dans le tchat.
    """
    verifier_non_invite(utilisateur_actuel)
    amitie = (
        db.query(models.Amitie)
        .filter(
            models.Amitie.id == amitie_id,
            models.Amitie.statut == "acceptee",
            (models.Amitie.demandeur_id == utilisateur_actuel.id)
            | (models.Amitie.destinataire_id == utilisateur_actuel.id),
        )
        .first()
    )
    if not amitie:
        raise HTTPException(status_code=403, detail="Conversation introuvable ou non autorisée.")

    autre_id = (
        amitie.destinataire_id
        if amitie.demandeur_id == utilisateur_actuel.id
        else amitie.demandeur_id
    )
    if obtenir_blocage_entre(db, utilisateur_actuel.id, autre_id):
        raise HTTPException(status_code=403, detail="Ce contact n'est plus disponible.")

    partage_valide = (
        db.query(models.MessageAmi)
        .filter(
            models.MessageAmi.amitie_id == amitie.id,
            models.MessageAmi.expediteur_id == autre_id,
            models.MessageAmi.carte_type == "catalogue",
        )
        .first()
    )
    if not partage_valide:
        raise HTTPException(status_code=403, detail="Aucun catalogue partagé actif dans cette conversation.")

    entree_ami = (
        db.query(models.EntreeBibliotheque)
        .filter(
            models.EntreeBibliotheque.utilisateur_id == autre_id,
            models.EntreeBibliotheque.fichier_id == donnees.piste_id,
        )
        .first()
    )
    fich = db.query(models.FichierAudio).filter(models.FichierAudio.id == donnees.piste_id).first()
    if not entree_ami or not fich:
        raise HTTPException(status_code=404, detail="Ce morceau n'est plus disponible.")

    msg_interet = models.MessageAmi(
        amitie_id=amitie.id,
        expediteur_id=utilisateur_actuel.id,
        destinataire_id=autre_id,
        contenu=None,
        est_message_accroche=False,
        carte_type="interet_piste",
        carte_code=str(fich.id),
    )
    db.add(msg_interet)
    autre_user = db.query(models.Utilisateur).filter(models.Utilisateur.id == autre_id).first()
    core.enregistrer_log(
        db=db,
        categorie="messagerie_amis",
        action="interet_piste_depuis_catalogue_tchat",
        request=request,
        utilisateur=utilisateur_actuel,
        cible=autre_user,
        ressource_type="amitie",
        ressource_id=str(amitie.id),
        contenu=fich.nom_original,
    )
    db.commit()
    db.refresh(msg_interet)
    return {
        "statut": "succès",
        "message": formater_message_ami(db, msg_interet, utilisateur_actuel.id),
    }
