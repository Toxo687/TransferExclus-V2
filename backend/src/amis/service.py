import re
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.amis.models import Amitie, BlocageUtilisateur, MessageAmi
from src.bibliotheque import storage
from src.bibliotheque.models import EntreeBibliotheque, FichierAudio
from src.echanges.models import Echange
from src.transferts.models import Transfert
from src.utilisateurs.models import Utilisateur
from src.utils import normaliser_utc
from src.validators import REGEX_URL_INTERNE_TE, contient_lien_ou_contact_externe


def purger_messages_amis_lus_48h(db: Session, delai_heures: int = 48) -> int:
    """
    Messagerie éphémère intelligente (48h après lecture) :
    - Ne touche JAMAIS aux messages non lus (`lu_par_destinataire_le IS NULL`).
    - Supprime automatiquement et définitivement les messages lus depuis >= 48 heures.
    """
    seuil = datetime.now(timezone.utc) - timedelta(hours=delai_heures)
    messages_lus = db.query(MessageAmi).filter(MessageAmi.lu_par_destinataire_le.isnot(None)).all()
    nb_supprimes = 0
    for msg in messages_lus:
        dt_lu = normaliser_utc(msg.lu_par_destinataire_le)
        if dt_lu and dt_lu <= seuil:
            db.delete(msg)
            nb_supprimes += 1

    if nb_supprimes > 0:
        db.commit()
    return nb_supprimes


def verifier_non_invite(utilisateur: Utilisateur):
    if utilisateur.est_invite:
        raise HTTPException(
            status_code=403,
            detail="Créez un compte gratuit pour ajouter des amis et utiliser la messagerie privée.",
        )


def obtenir_blocage_entre(db: Session, uid_a: int, uid_b: int) -> Optional[BlocageUtilisateur]:
    return (
        db.query(BlocageUtilisateur)
        .filter(
            ((BlocageUtilisateur.bloqueur_id == uid_a) & (BlocageUtilisateur.bloque_id == uid_b))
            | ((BlocageUtilisateur.bloqueur_id == uid_b) & (BlocageUtilisateur.bloque_id == uid_a))
        )
        .first()
    )


def obtenir_amitie_entre(db: Session, uid_a: int, uid_b: int) -> Optional[Amitie]:
    return (
        db.query(Amitie)
        .filter(
            ((Amitie.demandeur_id == uid_a) & (Amitie.destinataire_id == uid_b))
            | ((Amitie.demandeur_id == uid_b) & (Amitie.destinataire_id == uid_a))
        )
        .first()
    )


def decrire_statut_relation(db: Session, moi_id: int, autre_id: Optional[int]) -> Tuple[str, Optional[int]]:
    """
    Retourne `(statut_relation, amitie_id)` entre `moi_id` et `autre_id` :
    - 'aucune' | 'ami' | 'demande_envoyee' | 'demande_recue' | 'bloque' | 'indisponible'
    """
    if not autre_id or autre_id == moi_id:
        return "indisponible", None
    autre = db.query(Utilisateur).filter(Utilisateur.id == autre_id).first()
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


def extraire_carte_et_verifier_liens(db: Session, texte_brut: str) -> Tuple[str, Optional[str], Optional[str]]:
    """
    1. Détecte si l'utilisateur a collé un lien interne TrackDeck (`/e/CODE` ou `/t/CODE`)
       et le retire de la vérification d'URL externes pour qu'il devienne une carte propre.
    2. Bloque strictement tout lien externe, email ou domaine tiers (même entre amis acceptés).
    3. Détecte également si l'utilisateur a simplement tapé/collé un code brut de Salle (6 car.)
       ou de Transfert (8 car.) existant en base pour le transformer automatiquement en carte cliquable !
    """
    texte = re.sub(r"\s+", " ", (texte_brut or "")).strip()
    if len(texte) > 450:
        raise HTTPException(status_code=400, detail="Message trop long (450 caractères maximum).")

    carte_type: Optional[str] = None
    carte_code: Optional[str] = None

    # 1. Recherche d'une URL interne TrackDeck (/e/XXXXXX ou /t/XXXXXXXX)
    match_url = REGEX_URL_INTERNE_TE.search(texte)
    texte_sans_url_interne = REGEX_URL_INTERNE_TE.sub("", texte).strip()

    if contient_lien_ou_contact_externe(texte_sans_url_interne):
        raise HTTPException(
            status_code=400,
            detail="Les liens externes et adresses email ne sont pas autorisés dans la messagerie. Utilisez le bouton + ou un code TrackDeck.",
        )

    if match_url:
        prefixe = match_url.group(1).lower()
        code_extrait = match_url.group(2).upper()
        if prefixe == "e":
            ech = db.query(Echange).filter(Echange.code == code_extrait).first()
            if ech:
                carte_type = "echange"
                carte_code = ech.code
                texte = texte_sans_url_interne
        elif prefixe == "t":
            tr = db.query(Transfert).filter(Transfert.code == code_extrait).first()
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
                tr = db.query(Transfert).filter(Transfert.code == candidat).first()
                if tr:
                    carte_type = "transfert"
                    carte_code = tr.code
                    if texte.strip().upper() == candidat:
                        texte = ""
                    break
            if len(candidat) in (6, 8):
                ech = db.query(Echange).filter(Echange.code == candidat).first()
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
        tr = db.query(Transfert).filter(Transfert.code == carte_code).first()
        if not tr:
            return {
                "type": "transfert",
                "code": carte_code,
                "titre": "Musique partagée",
                "usage_unique": False,
                "statut": "expire",
                "cliquable": False,
            }

        fich = db.query(FichierAudio).filter(FichierAudio.id == tr.piste_id).first()
        nom_musique = fich.nom_original if fich else "Musique partagée"
        artiste_certif = storage.obtenir_pseudo_artiste_certifie(db, fich) if fich else None
        est_usage_unique = tr.max_telechargements == 1

        # Vérification expiration temporelle vs téléchargement effectué
        expire_date = False
        if tr.date_expiration is not None:
            exp_utc = normaliser_utc(tr.date_expiration)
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
        ech = db.query(Echange).filter(Echange.code == carte_code).first()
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
            fich = db.query(FichierAudio).filter(FichierAudio.id == int(carte_code)).first()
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
                db.query(Utilisateur)
                .filter(
                    Utilisateur.id == int(carte_code),
                    Utilisateur.en_quarantaine == False,
                )
                .first()
            )
        nb_pistes = 0
        if proprio:
            nb_pistes = db.query(EntreeBibliotheque).filter(EntreeBibliotheque.utilisateur_id == proprio.id).count()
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


def formater_message_ami(db: Session, m: MessageAmi, moi_id: int) -> dict:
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
