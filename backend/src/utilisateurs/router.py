import os
import secrets
import string
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.admin.models import Signalement
from src.amis.models import Amitie, BlocageUtilisateur, MessageAmi
from src.amis.service import purger_messages_amis_lus_48h
from src.artistes.models import LivraisonArtisteLien, MembreCercleProche
from src.audit.service import enregistrer_log
from src.auth.dependencies import get_utilisateur_actuel
from src.auth.google import verifier_id_token_google
from src.auth.utils import (
    creer_jeton_media,
    creer_jeton_session,
    pwd_context,
    valider_mot_de_passe_nouveau,
    verifier_mot_de_passe,
)
from src.bibliotheque import storage
from src.bibliotheque.models import EntreeBibliotheque, FichierAudio
from src.communaute.models import PropositionQuete, Quete
from src.config import GOOGLE_CLIENT_ID, settings
from src.database import get_db
from src.dossiers.models import DossierBibliotheque, DossierPiste
from src.echanges.models import Echange, MessageEchange, PisteEchange
from src.mailer import (
    envoyer_avis_email_modifie,
    envoyer_email_changement_si_configure,
    envoyer_email_reset_si_configure,
    envoyer_email_verification_si_configure,
)
from src.notifications.models import Notification
from src.notifications.service import creer_notification
from src.plateforme.service import est_premium_actif_plateforme
from src.rate_limit import verifier_limite_requetes
from src.security import extraire_ip_client
from src.transferts.models import Transfert
from src.utilisateurs.constants import JOURS_OFFERTS_PAR_PALIER, PALIER_AMIS_PARRAINAGE
from src.utilisateurs.models import Utilisateur
from src.utilisateurs.schemas import (
    ConfirmerChangementEmailRequest,
    ConfirmerResetCleSecours,
    ConfirmerResetCode,
    DemandeResetMotDePasse,
    DemandeStatutArtisteRequest,
    GoogleAuthRequest,
    MediaTokenRequest,
    ModifierEmailRequest,
    ModifierMotDePasseRequest,
    RenvoyerCodeVerificationRequest,
    SuppressionCompteRequest,
    UtilisateurCreate,
    UtilisateurLogin,
    VerifierEmailRequest,
)
from src.utilisateurs.service import (
    calculer_jours_premium_restants,
    compter_echanges_reussis_utilisateur,
    construire_reponse_session_jwt,
    generer_code_parrainage_unique,
    generer_pseudo_suggere_libre,
    synchroniser_statut_premium,
)
from src.utilisateurs.verification import (
    MESSAGES_CODE,
    PREFIXE_ERREUR,
    VALIDITE_CODE_CHANGEMENT_MINUTES,
    VALIDITE_CODE_MINUTES,
    annuler_changement_email,
    code_changement_email_valide,
    code_verification_valide,
    confirmation_en_attente,
    finaliser_compte_confirme,
    liberer_email_squatte,
    preparer_changement_email,
    preparer_code_verification,
)
from src.utils import formater_date_expiration, normaliser_utc
from src.validators import valider_email_securise, valider_pseudo_securise, valider_url_externe_sure

router = APIRouter()


@router.post("/api/utilisateurs/inscription")
def inscrire_utilisateur(
    request: Request,
    user: UtilisateurCreate,
    db: Session = Depends(get_db),
):
    ip_client = extraire_ip_client(request)
    verifier_limite_requetes(
        f"inscription:{ip_client}",
        max_essais=6,
        fenetre_secondes=900,
        message_erreur="Trop de créations de compte récentes depuis cet appareil. Réessayez dans 15 minutes.",
    )

    if not user.accepte_cgu:
        raise HTTPException(
            status_code=400,
            detail="Vous devez accepter les Conditions Générales d'Utilisation et la Politique de confidentialité.",
        )
    if settings.is_production and not settings.smtp_configure:
        # Sans SMTP, le code de confirmation ne pourrait jamais être reçu
        raise HTTPException(
            status_code=503,
            detail="L'inscription par email est temporairement indisponible. Utilisez « Continuer avec Google ».",
        )

    pseudo_propre = valider_pseudo_securise(user.pseudo)
    email_propre = valider_email_securise(user.email)
    mdp_valide = valider_mot_de_passe_nouveau(user.mot_de_passe)

    # Un compte jamais confirmé ne réserve pas son adresse : il est remplacé par cette inscription
    # (qui devra à son tour prouver l'adresse). Personne ne peut ainsi bloquer l'email d'autrui.
    liberer_email_squatte(db, email_propre)
    utilisateur_existant = (
        db.query(Utilisateur)
        .filter(
            (func.lower(Utilisateur.pseudo) == pseudo_propre.lower()) | (func.lower(Utilisateur.email) == email_propre)
        )
        .first()
    )
    if utilisateur_existant:
        db.rollback()
        raise HTTPException(status_code=400, detail="Ce pseudo ou cet email est déjà utilisé.")

    mot_de_passe_crypte = pwd_context.hash(mdp_valide)
    # Sécurité anti-élévation de privilèges : le statut Admin initial n'est accordé
    # que s'il n'existe ENCORE AUCUN administrateur en base.
    # Sécurité : aucun compte n'est promu Administrateur à l'inscription.
    # Promotion explicite uniquement via la CLI : python -m src.cli promouvoir-admin <email>
    est_admin_initial = False
    demande_art = bool(user.demande_artiste)
    lien_reseau_propre = valider_url_externe_sure(user.lien_reseau_artiste, max_len=300, autoriser_sans_schema=True)

    parrain = None
    if user.code_parrainage and user.code_parrainage.strip():
        code_ref = user.code_parrainage.strip().upper()
        candidat_parrain = (
            db.query(Utilisateur)
            .filter(
                Utilisateur.code_parrainage == code_ref,
                Utilisateur.est_invite == False,
                Utilisateur.en_quarantaine == False,
            )
            .first()
        )
        if candidat_parrain and candidat_parrain.email.lower() != email_propre:
            parrain = candidat_parrain

    mon_code_parrainage = generer_code_parrainage_unique(db, pseudo_propre)
    maintenant = datetime.now(timezone.utc)

    nouvel_utilisateur = Utilisateur(
        pseudo=pseudo_propre,
        email=email_propre,
        mot_de_passe=mot_de_passe_crypte,
        est_admin=est_admin_initial,
        est_invite=False,
        est_premium=est_admin_initial,
        premium_permanent=est_admin_initial,
        premium_jusqu_au=None,
        bibliotheque_publique=True,
        code_parrainage=mon_code_parrainage,
        parrain_id=parrain.id if parrain else None,
        parrainage_valide=False,
        paliers_parrainage_recompenses=0,
        est_artiste=False,
        statut_demande_artiste="en_attente" if demande_art else "aucune",
        lien_reseau_artiste=lien_reseau_propre,
        dedicaces_ouvertes=False,
        token_version=1,
        mot_de_passe_defini=True,
        email_verifie=False,
        verification_email_requise=True,
        date_acceptation_cgu=maintenant,
    )
    db.add(nouvel_utilisateur)
    db.flush()
    # Amitié du parrain et notification des admins : différées jusqu'à la confirmation de l'email
    # (voir finaliser_compte_confirme), pour qu'un compte non confirmé n'ait aucun effet visible.
    code_verification = preparer_code_verification(nouvel_utilisateur)

    enregistrer_log(
        db=db,
        categorie="auth",
        action="inscription",
        request=request,
        utilisateur=nouvel_utilisateur,
        metadonnees={"demande_artiste": demande_art, "parrain_id": parrain.id if parrain else None},
    )
    db.commit()
    envoyer_email_verification_si_configure(
        nouvel_utilisateur.email, nouvel_utilisateur.pseudo, code_verification, VALIDITE_CODE_MINUTES
    )
    return {
        "statut": "succès",
        "verification_requise": True,
        "email": nouvel_utilisateur.email,
        "message": "Compte créé. Saisissez le code de confirmation envoyé à votre adresse email.",
    }


@router.post("/api/utilisateurs/connexion")
def connecter_utilisateur(
    request: Request,
    user: UtilisateurLogin,
    db: Session = Depends(get_db),
):
    ip_client = extraire_ip_client(request)
    email_propre = (user.email or "").strip().lower()
    verifier_limite_requetes(
        f"connexion:{ip_client}:{email_propre}",
        max_essais=12,
        fenetre_secondes=300,
        message_erreur="Trop de tentatives de connexion. Patientez 5 minutes avant de réessayer.",
    )
    # Anti-bruteforce distribué : plafond par IP (tous comptes) et par compte (toutes IP)
    verifier_limite_requetes(
        f"connexion_ip:{ip_client}",
        max_essais=60,
        fenetre_secondes=300,
        message_erreur="Trop de tentatives de connexion. Patientez 5 minutes avant de réessayer.",
    )
    verifier_limite_requetes(
        f"connexion_email:{email_propre}",
        max_essais=30,
        fenetre_secondes=900,
        message_erreur="Trop de tentatives de connexion sur ce compte. Patientez 15 minutes.",
    )
    db_user = db.query(Utilisateur).filter(func.lower(Utilisateur.email) == email_propre).first()

    # `verifier_mot_de_passe` calcule un bcrypt même si le compte n'existe pas (anti-énumération par timing)
    mot_de_passe_ok = verifier_mot_de_passe(
        user.mot_de_passe, db_user.mot_de_passe if (db_user and db_user.mot_de_passe_defini) else None
    )
    if not db_user or not db_user.mot_de_passe_defini or not mot_de_passe_ok:
        enregistrer_log(
            db=db,
            categorie="auth",
            action="connexion_echouee",
            request=request,
            utilisateur=db_user,
            contenu=email_propre,
            commit=True,
        )
        raise HTTPException(status_code=401, detail="Email ou mot de passe incorrect.")

    if db_user.en_quarantaine:
        raise HTTPException(status_code=403, detail="Ce compte est actuellement en quarantaine.")

    if confirmation_en_attente(db_user):
        # Mot de passe correct mais email non confirmé : on renvoie un code (dans la limite autorisée)
        _renvoyer_code_si_autorise(db, db_user)
        raise HTTPException(
            status_code=403,
            detail=f"{PREFIXE_ERREUR}: Confirmez votre adresse email avec le code reçu pour activer votre compte.",
        )

    synchroniser_statut_premium(db, db_user, commit=False)
    enregistrer_log(
        db=db,
        categorie="auth",
        action="connexion_reussie",
        request=request,
        utilisateur=db_user,
        commit=True,
    )

    token = creer_jeton_session(db_user, duree_minutes=1440)
    return {
        "access_token": token,
        "token_type": "bearer",
        "pseudo": db_user.pseudo,
        "est_admin": bool(db_user.est_admin),
        "est_premium": bool(db_user.est_premium),
        "est_artiste": bool(db_user.est_artiste),
        "code_parrainage": db_user.code_parrainage or "",
        "statut_demande_artiste": db_user.statut_demande_artiste or "aucune",
    }


def _renvoyer_code_si_autorise(db: Session, user: Utilisateur) -> None:
    """Régénère et envoie un code de confirmation, au plus 3 fois par 15 min et par compte (silencieux sinon)."""
    try:
        verifier_limite_requetes(f"verif_envoi_email:{user.email.lower()}", max_essais=3, fenetre_secondes=900)
    except HTTPException:
        return
    code = preparer_code_verification(user)
    db.commit()
    envoyer_email_verification_si_configure(user.email, user.pseudo, code, VALIDITE_CODE_MINUTES)


@router.post("/api/utilisateurs/verifier-email")
def verifier_email_inscription(
    request: Request,
    donnees: VerifierEmailRequest,
    db: Session = Depends(get_db),
):
    """Confirme l'adresse email avec le code reçu, active le compte et ouvre directement la session."""
    ip_client = extraire_ip_client(request)
    email_propre = (donnees.email or "").strip().lower()
    verifier_limite_requetes(
        f"verif_code:{ip_client}",
        max_essais=30,
        fenetre_secondes=900,
        message_erreur="Trop de tentatives de confirmation. Patientez 15 minutes.",
    )
    verifier_limite_requetes(
        f"verif_code_email:{email_propre}",
        max_essais=10,
        fenetre_secondes=3600,
        message_erreur="Trop de tentatives sur ce compte. Réessayez dans une heure.",
    )
    user = (
        db.query(Utilisateur)
        .filter(func.lower(Utilisateur.email) == email_propre, Utilisateur.est_invite == False)  # noqa: E712
        .with_for_update()
        .first()
    )
    # Message identique si le compte n'existe pas ou n'attend aucune confirmation (anti-énumération)
    if not user or not confirmation_en_attente(user):
        raise HTTPException(status_code=400, detail="Code invalide ou aucune confirmation en attente.")
    if user.en_quarantaine:
        raise HTTPException(status_code=403, detail="Ce compte est actuellement en quarantaine.")

    resultat = code_verification_valide(user, donnees.code)
    if resultat != "ok":
        db.commit()
        raise HTTPException(status_code=400, detail=MESSAGES_CODE[resultat])

    finaliser_compte_confirme(db, user)
    enregistrer_log(db=db, categorie="auth", action="email_confirme", request=request, utilisateur=user)
    db.commit()
    return construire_reponse_session_jwt(db, user, nouveau_compte=True)


@router.post("/api/utilisateurs/verifier-email/renvoyer")
def renvoyer_code_verification(
    request: Request,
    donnees: RenvoyerCodeVerificationRequest,
    db: Session = Depends(get_db),
):
    ip_client = extraire_ip_client(request)
    verifier_limite_requetes(
        f"verif_renvoi:{ip_client}",
        max_essais=6,
        fenetre_secondes=900,
        message_erreur="Trop de demandes de code. Patientez 15 minutes.",
    )
    email_propre = (donnees.email or "").strip().lower()
    user = (
        db.query(Utilisateur)
        .filter(func.lower(Utilisateur.email) == email_propre, Utilisateur.est_invite == False)  # noqa: E712
        .first()
    )
    if user and confirmation_en_attente(user) and not user.en_quarantaine:
        _renvoyer_code_si_autorise(db, user)
    # Réponse identique dans tous les cas (anti-énumération)
    return {
        "statut": "succès",
        "message": "Si un compte attend une confirmation pour cette adresse, un nouveau code vient d'être envoyé.",
    }


@router.get("/api/utilisateurs/config-oauth")
def obtenir_config_oauth():
    client_id = GOOGLE_CLIENT_ID
    return {
        "google_active": bool(client_id),
        "google_client_id": client_id,
    }


@router.post("/api/utilisateurs/google")
def authentifier_avec_google(
    request: Request,
    donnees: GoogleAuthRequest,
    db: Session = Depends(get_db),
):
    """
    Connexion ou inscription en 1 clic avec « Continuer avec Google » :
    - Si un compte existe déjà (via `google_sub` ou email vérifié) : connexion immédiate.
    - Si c'est un nouveau compte sans pseudo/CGU : renvoie `besoin_finalisation: true`
      pour laisser le membre choisir son pseudo DJ et accepter les CGU avant création.
    """
    ip_client = extraire_ip_client(request)
    verifier_limite_requetes(
        f"google_auth:{ip_client}",
        max_essais=15,
        fenetre_secondes=300,
        message_erreur="Trop de tentatives de connexion Google. Patientez quelques minutes.",
    )

    infos_google = verifier_id_token_google(donnees.credential)
    g_sub = infos_google["sub"]
    g_email = infos_google["email"]
    g_nom = infos_google["nom"]

    # 1. Recherche d'un compte existant (par google_sub puis par email vérifié)
    db_user = db.query(Utilisateur).filter(Utilisateur.google_sub == g_sub, Utilisateur.est_invite == False).first()
    if not db_user:
        db_user = (
            db.query(Utilisateur)
            .filter(
                func.lower(Utilisateur.email) == g_email,
                Utilisateur.est_invite == False,
            )
            .first()
        )

    if db_user:
        if db_user.en_quarantaine:
            raise HTTPException(status_code=403, detail="Ce compte est actuellement en quarantaine.")
        if not db_user.google_sub:
            # Protection anti Pre-Account Takeover : si un compte existait avec cet email
            # sans vérification préalable, on invalide son mot de passe et ses sessions
            # afin que seul le véritable propriétaire du compte Google vérifié garde l'accès.
            if not db_user.email_verifie:
                db_user.mot_de_passe = pwd_context.hash(secrets.token_urlsafe(32))
                db_user.mot_de_passe_defini = False
                db_user.token_version = int(db_user.token_version or 1) + 1
            db_user.google_sub = g_sub
            finaliser_compte_confirme(db, db_user)
        enregistrer_log(
            db=db,
            categorie="auth",
            action="google_connexion",
            request=request,
            utilisateur=db_user,
        )
        db.commit()
        return construire_reponse_session_jwt(db, db_user, nouveau_compte=False)

    # 2. Nouveau membre : vérifier que le pseudo DJ est choisi et les CGU acceptées
    pseudo_brut = (donnees.pseudo_choisi or "").strip()
    if not donnees.accepte_cgu or not pseudo_brut:
        return {
            "besoin_finalisation": True,
            "email": g_email,
            "pseudo_suggere": generer_pseudo_suggere_libre(db, g_nom),
        }

    pseudo_propre = valider_pseudo_securise(pseudo_brut)
    pseudo_pris = db.query(Utilisateur).filter(func.lower(Utilisateur.pseudo) == pseudo_propre.lower()).first()
    if pseudo_pris:
        raise HTTPException(status_code=400, detail="Ce pseudo est déjà utilisé. Choisissez-en un autre.")

    # Sécurité : aucun compte n'est promu Administrateur à l'inscription.
    # Promotion explicite uniquement via la CLI : python -m src.cli promouvoir-admin <email>
    est_admin_initial = False
    demande_art = bool(donnees.demande_artiste)
    lien_reseau_propre = valider_url_externe_sure(donnees.lien_reseau_artiste, max_len=300, autoriser_sans_schema=True)

    parrain = None
    if donnees.code_parrainage and donnees.code_parrainage.strip():
        code_ref = donnees.code_parrainage.strip().upper()
        candidat = (
            db.query(Utilisateur)
            .filter(
                Utilisateur.code_parrainage == code_ref,
                Utilisateur.est_invite == False,
                Utilisateur.en_quarantaine == False,
            )
            .first()
        )
        if candidat and candidat.email.lower() != g_email:
            parrain = candidat

    maintenant = datetime.now(timezone.utc)
    nouvel_utilisateur = Utilisateur(
        pseudo=pseudo_propre,
        email=g_email,
        mot_de_passe=pwd_context.hash(secrets.token_urlsafe(32)),
        google_sub=g_sub,
        est_admin=est_admin_initial,
        est_invite=False,
        est_premium=est_admin_initial,
        premium_permanent=est_admin_initial,
        premium_jusqu_au=None,
        bibliotheque_publique=True,
        code_parrainage=generer_code_parrainage_unique(db, pseudo_propre),
        parrain_id=parrain.id if parrain else None,
        parrainage_valide=False,
        paliers_parrainage_recompenses=0,
        est_artiste=False,
        statut_demande_artiste="en_attente" if demande_art else "aucune",
        lien_reseau_artiste=lien_reseau_propre,
        dedicaces_ouvertes=False,
        token_version=1,
        mot_de_passe_defini=False,
        email_verifie=True,
        date_acceptation_cgu=maintenant,
    )
    db.add(nouvel_utilisateur)
    db.flush()

    if parrain:
        db.add(
            Amitie(
                demandeur_id=parrain.id,
                destinataire_id=nouvel_utilisateur.id,
                statut="acceptee",
                date_acceptation=maintenant,
            )
        )
        prem_plateforme = est_premium_actif_plateforme(db)
        msg_parrain = (
            f"{pseudo_propre} a rejoint TrackDeck grâce à votre lien ! Vous êtes désormais amis et son premier échange comptera pour vos 7 jours de Premium offerts."
            if prem_plateforme
            else f"{pseudo_propre} a rejoint TrackDeck grâce à votre lien ! Vous êtes désormais amis."
        )
        creer_notification(
            db,
            parrain.id,
            "Nouvel ami inscrit via votre lien",
            msg_parrain,
            "/amis",
        )

    if demande_art:
        admins = db.query(Utilisateur).filter(Utilisateur.est_admin == True).all()
        for adm in admins:
            if adm.id != nouvel_utilisateur.id:
                creer_notification(
                    db,
                    adm.id,
                    "Nouvelle demande Artiste Vérifié",
                    f"{pseudo_propre} a coché « Je suis artiste » via Google et attend votre validation.",
                    "/admin",
                )

    enregistrer_log(
        db=db,
        categorie="auth",
        action="google_inscription",
        request=request,
        utilisateur=nouvel_utilisateur,
        metadonnees={"demande_artiste": demande_art},
    )
    db.commit()
    db.refresh(nouvel_utilisateur)
    return construire_reponse_session_jwt(db, nouvel_utilisateur, nouveau_compte=True)


@router.get("/api/config-publique")
def obtenir_config_publique(db: Session = Depends(get_db)):
    return {
        "premium_actif": est_premium_actif_plateforme(db),
    }


@router.get("/api/utilisateurs/moi")
def obtenir_profil(
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    prem_plateforme = est_premium_actif_plateforme(db)
    est_prem = synchroniser_statut_premium(db, utilisateur_actuel, commit=True)
    est_prem_effectif = bool(est_prem and (prem_plateforme or utilisateur_actuel.est_admin))
    return {
        "id": utilisateur_actuel.id,
        "pseudo": utilisateur_actuel.pseudo,
        "email": utilisateur_actuel.email,
        "email_en_attente": utilisateur_actuel.email_en_attente,
        "est_admin": bool(utilisateur_actuel.est_admin),
        "est_invite": bool(utilisateur_actuel.est_invite),
        "premium_actif_plateforme": prem_plateforme,
        "est_premium": est_prem_effectif,
        "premium_permanent": bool(
            utilisateur_actuel.premium_permanent or utilisateur_actuel.est_admin or utilisateur_actuel.est_artiste
        ),
        "jours_premium_restants": calculer_jours_premium_restants(utilisateur_actuel),
        "premium_jusqu_au": formater_date_expiration(utilisateur_actuel.premium_jusqu_au),
        "code_parrainage": utilisateur_actuel.code_parrainage or "",
        "nb_echanges_reussis": compter_echanges_reussis_utilisateur(db, utilisateur_actuel.id),
        "est_artiste": bool(utilisateur_actuel.est_artiste),
        "statut_demande_artiste": utilisateur_actuel.statut_demande_artiste or "aucune",
        "lien_reseau_artiste": utilisateur_actuel.lien_reseau_artiste or "",
        "dedicaces_ouvertes": bool(utilisateur_actuel.dedicaces_ouvertes),
        "message_dedicaces": utilisateur_actuel.message_dedicaces or "",
        "bibliotheque_publique": bool(utilisateur_actuel.bibliotheque_publique),
        "a_cle_secours": bool(utilisateur_actuel.cle_secours_hash),
        "compte_google": bool(utilisateur_actuel.google_sub),
        "mot_de_passe_defini": bool(utilisateur_actuel.mot_de_passe_defini),
        "date_creation": str(utilisateur_actuel.date_creation).split()[0] if utilisateur_actuel.date_creation else "",
    }


@router.get("/api/parrainage/verifier/{code}")
def verifier_code_parrainage_public(code: str, db: Session = Depends(get_db)):
    code_propre = (code or "").strip().upper()
    if not code_propre:
        raise HTTPException(status_code=404, detail="Code d'invitation invalide.")
    parrain = (
        db.query(Utilisateur)
        .filter(
            Utilisateur.code_parrainage == code_propre,
            Utilisateur.est_invite == False,
            Utilisateur.en_quarantaine == False,
        )
        .first()
    )
    if not parrain:
        raise HTTPException(status_code=404, detail="Code d'invitation introuvable.")
    return {
        "valide": True,
        "code": parrain.code_parrainage,
        "parrain_id": parrain.id,
        "parrain_pseudo": parrain.pseudo,
        "parrain_est_artiste": bool(parrain.est_artiste),
        "parrain_echanges_reussis": compter_echanges_reussis_utilisateur(db, parrain.id),
    }


@router.get("/api/parrainage/mon-espace")
def obtenir_mon_espace_parrainage(
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    if not est_premium_actif_plateforme(db) and not utilisateur_actuel.est_admin:
        raise HTTPException(
            status_code=403,
            detail="PREMIUM_DESACTIVE: Cette fonctionnalité sera bientôt disponible sur TrackDeck.",
        )
    if utilisateur_actuel.est_invite:
        raise HTTPException(
            status_code=403,
            detail="Créez un compte gratuit pour obtenir votre lien d'invitation personnel.",
        )

    est_prem = synchroniser_statut_premium(db, utilisateur_actuel, commit=True)
    filleuls = (
        db.query(Utilisateur)
        .filter(
            Utilisateur.parrain_id == utilisateur_actuel.id,
            Utilisateur.est_invite == False,
        )
        .order_by(Utilisateur.date_creation.desc())
        .all()
    )

    nb_valides = sum(1 for f in filleuls if f.parrainage_valide and not f.en_quarantaine)
    progression = nb_valides % PALIER_AMIS_PARRAINAGE
    paliers_gagnes = utilisateur_actuel.paliers_parrainage_recompenses or 0

    return {
        "code_parrainage": utilisateur_actuel.code_parrainage,
        "est_premium": bool(est_prem),
        "premium_permanent": bool(
            utilisateur_actuel.premium_permanent or utilisateur_actuel.est_admin or utilisateur_actuel.est_artiste
        ),
        "est_artiste": bool(utilisateur_actuel.est_artiste),
        "est_admin": bool(utilisateur_actuel.est_admin),
        "jours_premium_restants": calculer_jours_premium_restants(utilisateur_actuel),
        "premium_jusqu_au": formater_date_expiration(utilisateur_actuel.premium_jusqu_au),
        "nb_invites_total": len(filleuls),
        "nb_invites_valides": nb_valides,
        "progression_palier": progression,
        "restant_pour_prochain_palier": PALIER_AMIS_PARRAINAGE - progression,
        "objectif_palier": PALIER_AMIS_PARRAINAGE,
        "jours_par_palier": JOURS_OFFERTS_PAR_PALIER,
        "jours_totaux_gagnes": paliers_gagnes * JOURS_OFFERTS_PAR_PALIER,
        "filleuls": [
            {
                "id": f.id,
                "pseudo": f.pseudo,
                "date": str(f.date_creation).split()[0] if f.date_creation else "Récente",
                "valide": bool(f.parrainage_valide and not f.en_quarantaine),
            }
            for f in filleuls
        ],
    }


@router.post("/api/utilisateurs/demander-statut-artiste")
def demander_statut_artiste(
    request: Request,
    donnees: DemandeStatutArtisteRequest,
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    if utilisateur_actuel.est_invite:
        raise HTTPException(status_code=403, detail="Action indisponible en mode invité.")
    verifier_limite_requetes(
        f"demande_artiste:{utilisateur_actuel.id}",
        max_essais=5,
        fenetre_secondes=3600,
        message_erreur="Trop de demandes envoyées récemment. Patientez avant de modifier votre demande.",
    )
    if utilisateur_actuel.est_artiste:
        return {
            "statut": "succès",
            "statut_demande_artiste": "verifie",
            "message": "Votre compte possède déjà le statut Artiste Vérifié.",
        }

    lien_propre = valider_url_externe_sure(donnees.lien_reseau_artiste, max_len=300, autoriser_sans_schema=True)
    utilisateur_actuel.statut_demande_artiste = "en_attente"
    if lien_propre is not None:
        utilisateur_actuel.lien_reseau_artiste = lien_propre

    admins = db.query(Utilisateur).filter(Utilisateur.est_admin == True).all()
    for adm in admins:
        if adm.id != utilisateur_actuel.id:
            creer_notification(
                db,
                adm.id,
                "Demande Artiste Vérifié",
                f"{utilisateur_actuel.pseudo} a soumis une demande de statut Artiste Vérifié.",
                "/admin",
            )

    db.commit()
    return {
        "statut": "succès",
        "statut_demande_artiste": "en_attente",
        "lien_reseau_artiste": utilisateur_actuel.lien_reseau_artiste or "",
        "message": "Votre demande de certification Artiste a été transmise à l'administration.",
    }


@router.post("/api/utilisateurs/supprimer-compte")
def supprimer_mon_compte(
    request: Request,
    donnees: SuppressionCompteRequest,
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    if utilisateur_actuel.est_invite:
        raise HTTPException(status_code=403, detail="Action indisponible en mode invité.")
    if utilisateur_actuel.est_admin:
        raise HTTPException(
            status_code=400,
            detail="Un compte administrateur est protégé contre la suppression directe depuis les paramètres.",
        )

    ip_client = extraire_ip_client(request)
    verifier_limite_requetes(
        f"suppr_compte:{ip_client}:{utilisateur_actuel.id}",
        max_essais=5,
        fenetre_secondes=900,
        message_erreur="Trop de tentatives de suppression. Patientez 15 minutes.",
    )

    est_compte_google = bool(utilisateur_actuel.google_sub)
    if est_compte_google or not utilisateur_actuel.mot_de_passe_defini:
        # Compte connecté via Google (sans mot de passe local) : confirmation explicite par SUPPRIMER
        if (donnees.confirmation_texte or "").strip().upper() != "SUPPRIMER":
            # Autorise aussi le mot de passe local si l'utilisateur en avait défini un
            if not (
                utilisateur_actuel.mot_de_passe_defini
                and donnees.mot_de_passe
                and pwd_context.verify(donnees.mot_de_passe, utilisateur_actuel.mot_de_passe)
            ):
                raise HTTPException(
                    status_code=400,
                    detail="Veuillez saisir exactement SUPPRIMER pour confirmer la suppression de votre compte.",
                )
    else:
        if not donnees.mot_de_passe or not pwd_context.verify(donnees.mot_de_passe, utilisateur_actuel.mot_de_passe):
            raise HTTPException(status_code=401, detail="Mot de passe incorrect.")

    signalement_en_cours = (
        db.query(Signalement)
        .filter(
            Signalement.accuse_id == utilisateur_actuel.id,
            Signalement.statut == "ouvert",
        )
        .first()
    )
    if signalement_en_cours:
        raise HTTPException(
            status_code=403,
            detail="Un signalement concernant un échange récent est en cours d'examen. La suppression est suspendue jusqu'à sa clôture.",
        )

    uid = utilisateur_actuel.id
    fichiers_lies = set()

    mes_dossiers_ids = [
        d.id for d in db.query(DossierBibliotheque).filter(DossierBibliotheque.utilisateur_id == uid).all()
    ]
    if mes_dossiers_ids:
        db.query(DossierPiste).filter(DossierPiste.dossier_id.in_(mes_dossiers_ids)).delete(synchronize_session=False)
        db.query(DossierBibliotheque).filter(DossierBibliotheque.utilisateur_id == uid).delete(
            synchronize_session=False
        )

    for ent in db.query(EntreeBibliotheque).filter(EntreeBibliotheque.utilisateur_id == uid).all():
        db.query(DossierPiste).filter(DossierPiste.entree_bibliotheque_id == ent.id).delete(synchronize_session=False)
        fichiers_lies.add(ent.fichier_id)
        db.delete(ent)

    for tr in db.query(Transfert).filter(Transfert.createur_id == uid).all():
        fichiers_lies.add(tr.piste_id)
        db.delete(tr)

    for liv in db.query(LivraisonArtisteLien).filter(LivraisonArtisteLien.artiste_id == uid).all():
        fichiers_lies.add(liv.fichier_id)
        db.delete(liv)

    db.query(LivraisonArtisteLien).filter(LivraisonArtisteLien.reclame_par_utilisateur_id == uid).update(
        {"reclame_par_utilisateur_id": None}
    )

    db.query(MembreCercleProche).filter(
        (MembreCercleProche.artiste_id == uid) | (MembreCercleProche.membre_id == uid)
    ).delete()
    db.query(MessageAmi).filter((MessageAmi.expediteur_id == uid) | (MessageAmi.destinataire_id == uid)).delete()
    db.query(Amitie).filter((Amitie.demandeur_id == uid) | (Amitie.destinataire_id == uid)).delete()
    db.query(BlocageUtilisateur).filter(
        (BlocageUtilisateur.bloqueur_id == uid) | (BlocageUtilisateur.bloque_id == uid)
    ).delete()
    db.query(Notification).filter(Notification.utilisateur_id == uid).delete()

    for q in db.query(Quete).filter(Quete.createur_id == uid, Quete.statut == "active").all():
        q.statut = "annulee"
        if q.chemin_signature and os.path.exists(q.chemin_signature):
            try:
                os.remove(q.chemin_signature)
            except Exception:
                pass

    for ech in (
        db.query(Echange)
        .filter(
            Echange.statut == "en_attente",
            (Echange.createur_id == uid) | (Echange.invite_id == uid),
        )
        .all()
    ):
        ech.statut = "annule"

    db.query(FichierAudio).filter(FichierAudio.premier_uploadeur_id == uid).update({"premier_uploadeur_id": None})
    db.query(FichierAudio).filter(FichierAudio.artiste_certifie_id == uid).update({"artiste_certifie_id": None})
    db.query(Utilisateur).filter(Utilisateur.parrain_id == uid).update({"parrain_id": None})
    db.query(PisteEchange).filter(PisteEchange.utilisateur_id == uid).delete()
    db.flush()

    for fid in fichiers_lies:
        storage.compter_references_et_purger_si_orphelin(db, fid)

    a_historique = (
        db.query(Echange).filter((Echange.createur_id == uid) | (Echange.invite_id == uid)).count() > 0
        or db.query(PropositionQuete).filter(PropositionQuete.repondant_id == uid).count() > 0
        or db.query(Quete).filter(Quete.createur_id == uid).count() > 0
        or db.query(Signalement).filter((Signalement.plaignant_id == uid) | (Signalement.accuse_id == uid)).count() > 0
    )

    if a_historique:
        jeton_anonyme = uuid.uuid4().hex[:8]
        utilisateur_actuel.pseudo = f"CompteSupprimé_{uid}"
        utilisateur_actuel.email = f"deleted_{uid}_{jeton_anonyme}@deleted.local"
        annuler_changement_email(utilisateur_actuel)  # efface aussi l'adresse en attente (donnée personnelle)
        utilisateur_actuel.mot_de_passe = pwd_context.hash(uuid.uuid4().hex)
        utilisateur_actuel.est_invite = True
        utilisateur_actuel.est_premium = False
        utilisateur_actuel.premium_permanent = False
        utilisateur_actuel.premium_jusqu_au = None
        utilisateur_actuel.code_parrainage = None
        utilisateur_actuel.est_artiste = False
        utilisateur_actuel.statut_demande_artiste = "aucune"
        utilisateur_actuel.lien_reseau_artiste = None
        utilisateur_actuel.dedicaces_ouvertes = False
        utilisateur_actuel.message_dedicaces = None
        utilisateur_actuel.bibliotheque_publique = False
        utilisateur_actuel.en_quarantaine = True
        utilisateur_actuel.google_sub = None
        utilisateur_actuel.cle_secours_hash = None
        utilisateur_actuel.code_reset_hash = None
        utilisateur_actuel.token_version = int(utilisateur_actuel.token_version or 1) + 1
    else:
        db.query(MessageEchange).filter(MessageEchange.auteur_id == uid).update({"auteur_id": None})
        db.delete(utilisateur_actuel)

    enregistrer_log(
        db=db,
        categorie="auth",
        action="compte_supprime",
        request=request,
        utilisateur_id=uid,
        utilisateur_pseudo=utilisateur_actuel.pseudo,
        metadonnees={"anonymise_avec_historique": a_historique},
    )
    db.commit()
    return {
        "statut": "succès",
        "message": "Votre compte et vos données personnelles ont été supprimés.",
    }


def _email_pris_par_un_autre(db: Session, email: str, user_id: int) -> bool:
    return (
        db.query(Utilisateur).filter(func.lower(Utilisateur.email) == email.lower(), Utilisateur.id != user_id).first()
        is not None
    )


@router.put("/api/utilisateurs/modifier-email")
def modifier_email(
    request: Request,
    donnees: ModifierEmailRequest,
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    """
    Étape 1 : mot de passe vérifié, un code est envoyé à la NOUVELLE adresse. L'email du compte
    ne change pas tant que ce code n'a pas été saisi (preuve que l'adresse appartient au demandeur).
    """
    if utilisateur_actuel.est_invite:
        raise HTTPException(status_code=403, detail="Action indisponible en mode invité.")
    if not utilisateur_actuel.mot_de_passe_defini:
        raise HTTPException(
            status_code=400,
            detail="Ce compte utilise Google Sign-In sans mot de passe local. Définissez d'abord un mot de passe via « Mot de passe oublié » ou conservez votre email Google.",
        )
    if settings.is_production and not settings.smtp_configure:
        raise HTTPException(status_code=503, detail="Le changement d'email est temporairement indisponible.")

    ip_client = extraire_ip_client(request)
    verifier_limite_requetes(
        f"modif_email:{ip_client}:{utilisateur_actuel.id}",
        max_essais=8,
        fenetre_secondes=900,
        message_erreur="Trop de tentatives de modification d'email. Patientez 15 minutes.",
    )

    if not pwd_context.verify(donnees.mot_de_passe_actuel, utilisateur_actuel.mot_de_passe):
        raise HTTPException(status_code=401, detail="Mot de passe actuel incorrect.")

    nouvel_email = valider_email_securise(donnees.nouvel_email)
    if nouvel_email == (utilisateur_actuel.email or "").lower():
        raise HTTPException(status_code=400, detail="C'est déjà l'adresse de votre compte.")

    autre = (
        db.query(Utilisateur)
        .filter(func.lower(Utilisateur.email) == nouvel_email, Utilisateur.id != utilisateur_actuel.id)
        .first()
    )
    if autre and not confirmation_en_attente(autre):
        raise HTTPException(status_code=400, detail="Cette adresse email est déjà utilisée par un autre compte.")

    # Anti-harcèlement : codes limités par compte ET par adresse destinataire
    verifier_limite_requetes(
        f"modif_email_envoi:{utilisateur_actuel.id}",
        max_essais=3,
        fenetre_secondes=900,
        message_erreur="Trop de codes demandés. Patientez 15 minutes.",
    )
    verifier_limite_requetes(
        f"modif_email_cible:{nouvel_email}",
        max_essais=3,
        fenetre_secondes=3600,
        message_erreur="Trop de codes envoyés à cette adresse. Réessayez dans une heure.",
    )

    code = preparer_changement_email(utilisateur_actuel, nouvel_email)
    enregistrer_log(
        db=db,
        categorie="auth",
        action="email_changement_demande",
        request=request,
        utilisateur=utilisateur_actuel,
    )
    db.commit()
    envoyer_email_changement_si_configure(
        nouvel_email, utilisateur_actuel.pseudo, code, VALIDITE_CODE_CHANGEMENT_MINUTES
    )
    return {
        "statut": "succès",
        "confirmation_requise": True,
        "email": utilisateur_actuel.email,
        "email_en_attente": nouvel_email,
        "message": f"Un code de confirmation a été envoyé à {nouvel_email}. Votre email actuel reste actif d'ici là.",
    }


@router.post("/api/utilisateurs/modifier-email/confirmer")
def confirmer_modification_email(
    request: Request,
    donnees: ConfirmerChangementEmailRequest,
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    """Étape 2 : code reçu sur la nouvelle adresse → l'email est remplacé et toutes les sessions révoquées."""
    if utilisateur_actuel.est_invite:
        raise HTTPException(status_code=403, detail="Action indisponible en mode invité.")
    ip_client = extraire_ip_client(request)
    verifier_limite_requetes(
        f"modif_email_code:{ip_client}",
        max_essais=30,
        fenetre_secondes=900,
        message_erreur="Trop de tentatives. Patientez 15 minutes.",
    )
    verifier_limite_requetes(
        f"modif_email_code_user:{utilisateur_actuel.id}",
        max_essais=10,
        fenetre_secondes=3600,
        message_erreur="Trop de tentatives. Réessayez dans une heure.",
    )

    user = db.query(Utilisateur).filter(Utilisateur.id == utilisateur_actuel.id).with_for_update().first()
    if not user or not user.email_en_attente:
        raise HTTPException(status_code=400, detail="Aucun changement d'email en attente.")

    resultat = code_changement_email_valide(user, donnees.code)
    if resultat != "ok":
        db.commit()
        raise HTTPException(status_code=400, detail=MESSAGES_CODE[resultat])

    nouvel_email = user.email_en_attente.lower()
    # L'adresse est prouvée : un compte jamais confirmé qui la détenait est supprimé
    liberer_email_squatte(db, nouvel_email, sauf_id=user.id)
    if _email_pris_par_un_autre(db, nouvel_email, user.id):
        annuler_changement_email(user)
        db.commit()
        raise HTTPException(status_code=400, detail="Cette adresse email est déjà utilisée par un autre compte.")

    ancien_email = user.email
    user.email = nouvel_email
    user.email_verifie = True
    user.verification_email_requise = False
    annuler_changement_email(user)
    user.token_version = int(user.token_version or 1) + 1  # révoque toutes les sessions existantes
    try:
        db.commit()
    except IntegrityError:
        # Course : l'adresse vient d'être prise par un autre compte (contrainte d'unicité)
        db.rollback()
        raise HTTPException(status_code=400, detail="Cette adresse email est déjà utilisée par un autre compte.")

    enregistrer_log(db=db, categorie="auth", action="email_modifie", request=request, utilisateur=user)
    db.commit()
    envoyer_avis_email_modifie(ancien_email, user.pseudo, nouvel_email)
    reponse = construire_reponse_session_jwt(db, user, nouveau_compte=False)
    reponse.update({"statut": "succès", "email": nouvel_email, "message": "Adresse email confirmée et mise à jour."})
    return reponse


@router.post("/api/utilisateurs/modifier-email/annuler")
def annuler_modification_email(
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    annuler_changement_email(utilisateur_actuel)
    db.commit()
    return {"statut": "succès", "message": "Changement d'email annulé."}


@router.put("/api/utilisateurs/modifier-mot-de-passe")
def modifier_mot_de_passe(
    request: Request,
    donnees: ModifierMotDePasseRequest,
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    if utilisateur_actuel.est_invite:
        raise HTTPException(status_code=403, detail="Action indisponible en mode invité.")
    if not utilisateur_actuel.mot_de_passe_defini:
        raise HTTPException(
            status_code=400,
            detail="Votre compte est géré via Google Sign-In sans mot de passe local.",
        )

    ip_client = extraire_ip_client(request)
    verifier_limite_requetes(
        f"modif_mdp:{ip_client}:{utilisateur_actuel.id}",
        max_essais=8,
        fenetre_secondes=900,
        message_erreur="Trop de tentatives de changement de mot de passe. Patientez 15 minutes.",
    )

    if not pwd_context.verify(donnees.mot_de_passe_actuel, utilisateur_actuel.mot_de_passe):
        raise HTTPException(status_code=401, detail="Mot de passe actuel incorrect.")

    nouveau_mdp_valide = valider_mot_de_passe_nouveau(donnees.nouveau_mot_de_passe)

    utilisateur_actuel.mot_de_passe = pwd_context.hash(nouveau_mdp_valide)
    utilisateur_actuel.mot_de_passe_defini = True
    # Révocation immédiate de tous les anciens JWT sur les autres appareils
    utilisateur_actuel.token_version = int(utilisateur_actuel.token_version or 1) + 1
    enregistrer_log(
        db=db,
        categorie="securite",
        action="mot_de_passe_modifie",
        request=request,
        utilisateur=utilisateur_actuel,
    )
    db.commit()

    nouveau_token = creer_jeton_session(utilisateur_actuel, duree_minutes=1440)
    return {
        "statut": "succès",
        "access_token": nouveau_token,
        "message": "Votre mot de passe a été modifié et les autres sessions ont été déconnectées.",
    }


@router.post("/api/utilisateurs/cle-secours/generer")
def generer_cle_secours(
    request: Request,
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    if utilisateur_actuel.est_invite:
        raise HTTPException(status_code=403, detail="Action indisponible en mode invité.")
    verifier_limite_requetes(
        f"cle_secours:{utilisateur_actuel.id}",
        max_essais=5,
        fenetre_secondes=900,
        message_erreur="Trop de générations de clé récentes. Patientez quelques minutes.",
    )

    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    bloc1 = "".join(secrets.choice(alphabet) for _ in range(4))
    bloc2 = "".join(secrets.choice(alphabet) for _ in range(4))
    cle_claire = f"DJ-{bloc1}-{bloc2}"

    utilisateur_actuel.cle_secours_hash = pwd_context.hash(cle_claire)
    db.commit()
    return {
        "statut": "succès",
        "cle_secours": cle_claire,
        "message": "Conservez précieusement cette clé : elle vous permet de récupérer votre compte à tout moment.",
    }


@router.post("/api/utilisateurs/mot-de-passe-oublie/demander")
def demander_reset_mot_de_passe(
    request: Request,
    donnees: DemandeResetMotDePasse,
    db: Session = Depends(get_db),
):
    ip_client = extraire_ip_client(request)
    verifier_limite_requetes(
        f"reset_req:{ip_client}",
        max_essais=5,
        fenetre_secondes=900,
        message_erreur="Trop de demandes de réinitialisation. Patientez 15 minutes.",
    )
    email_propre = (donnees.email or "").strip().lower()[:254]
    # Limite par compte (indépendante de l'IP) : empêche le bombardement d'emails et la
    # régénération illimitée de codes depuis des IP tournantes.
    verifier_limite_requetes(
        f"reset_req_email:{email_propre}",
        max_essais=3,
        fenetre_secondes=900,
        message_erreur="Trop de demandes de réinitialisation. Patientez 15 minutes.",
    )
    user = db.query(Utilisateur).filter(func.lower(Utilisateur.email) == email_propre).first()

    if user and not user.est_invite and not user.en_quarantaine:
        code_6_chiffres = "".join(secrets.choice(string.digits) for _ in range(6))
        user.code_reset_hash = pwd_context.hash(code_6_chiffres)
        user.expiration_reset = datetime.now(timezone.utc) + timedelta(minutes=15)
        user.reset_tentatives_echouees = 0
        db.commit()
        envoyer_email_reset_si_configure(user.email, user.pseudo, code_6_chiffres)

    # Réponse strictement identique que le compte existe ou non (anti-énumération d'emails)
    return {
        "statut": "succès",
        "mode_envoi": "neutre",
        "message": "Si un compte correspond à cet email, un code de réinitialisation valable 15 minutes a été généré.",
    }


@router.post("/api/utilisateurs/mot-de-passe-oublie/confirmer-code")
def confirmer_reset_par_code(
    request: Request,
    donnees: ConfirmerResetCode,
    db: Session = Depends(get_db),
):
    ip_client = extraire_ip_client(request)
    email_propre = (donnees.email or "").strip().lower()
    verifier_limite_requetes(
        f"reset_code:{ip_client}:{email_propre}",
        max_essais=5,
        fenetre_secondes=900,
        message_erreur="Trop de tentatives sur ce code. Demandez un nouveau code dans 15 minutes.",
    )
    verifier_limite_requetes(
        f"reset_code_email:{email_propre}",
        max_essais=10,
        fenetre_secondes=3600,
        message_erreur="Trop de tentatives sur ce compte. Réessayez dans une heure.",
    )
    nouveau_mdp_valide = valider_mot_de_passe_nouveau(donnees.nouveau_mot_de_passe)

    user = db.query(Utilisateur).filter(func.lower(Utilisateur.email) == email_propre).first()

    if not user or not user.code_reset_hash or not user.expiration_reset:
        raise HTTPException(status_code=400, detail="Code invalide ou aucune demande en cours.")

    exp_utc = normaliser_utc(user.expiration_reset)
    if not exp_utc or datetime.now(timezone.utc) > exp_utc:
        user.code_reset_hash = None
        user.expiration_reset = None
        user.reset_tentatives_echouees = 0
        db.commit()
        raise HTTPException(
            status_code=400,
            detail="Ce code a expiré (validité 15 minutes). Demandez-en un nouveau.",
        )

    if not pwd_context.verify(donnees.code.strip(), user.code_reset_hash):
        # Verrouillage par compte (indépendant de l'IP) : après 5 essais ratés, le code est détruit
        user.reset_tentatives_echouees = int(user.reset_tentatives_echouees or 0) + 1
        if user.reset_tentatives_echouees >= 5:
            user.code_reset_hash = None
            user.expiration_reset = None
            user.reset_tentatives_echouees = 0
            db.commit()
            raise HTTPException(
                status_code=400,
                detail="Code invalidé après trop de tentatives erronées. Veuillez demander un nouveau code.",
            )
        db.commit()
        raise HTTPException(status_code=400, detail="Code à 6 chiffres incorrect.")

    user.mot_de_passe = pwd_context.hash(nouveau_mdp_valide)
    user.mot_de_passe_defini = True
    user.code_reset_hash = None
    user.expiration_reset = None
    user.reset_tentatives_echouees = 0
    user.token_version = int(user.token_version or 1) + 1
    finaliser_compte_confirme(db, user)  # le code reçu par email prouve la possession de l'adresse
    db.commit()
    return {"statut": "succès", "message": "Mot de passe réinitialisé avec succès."}


@router.post("/api/utilisateurs/mot-de-passe-oublie/confirmer-cle")
def confirmer_reset_par_cle_secours(
    request: Request,
    donnees: ConfirmerResetCleSecours,
    db: Session = Depends(get_db),
):
    ip_client = extraire_ip_client(request)
    email_propre = (donnees.email or "").strip().lower()
    verifier_limite_requetes(
        f"reset_cle:{ip_client}:{email_propre}",
        max_essais=5,
        fenetre_secondes=900,
        message_erreur="Trop de tentatives sur la clé de secours. Patientez 15 minutes.",
    )
    verifier_limite_requetes(
        f"reset_cle_email:{email_propre}",
        max_essais=10,
        fenetre_secondes=3600,
        message_erreur="Trop de tentatives sur ce compte. Réessayez dans une heure.",
    )
    nouveau_mdp_valide = valider_mot_de_passe_nouveau(donnees.nouveau_mot_de_passe)

    user = db.query(Utilisateur).filter(func.lower(Utilisateur.email) == email_propre).first()

    cle_normalisee = donnees.cle_secours.strip().upper()
    if not user or not user.cle_secours_hash or not pwd_context.verify(cle_normalisee, user.cle_secours_hash):
        raise HTTPException(status_code=400, detail="Email ou Clé de Secours DJ invalide.")

    user.mot_de_passe = pwd_context.hash(nouveau_mdp_valide)
    user.mot_de_passe_defini = True
    user.code_reset_hash = None
    user.expiration_reset = None
    user.reset_tentatives_echouees = 0
    # Usage unique : la clé de secours est révoquée après utilisation + toutes les sessions sont invalidées
    user.cle_secours_hash = None
    user.token_version = int(user.token_version or 1) + 1
    creer_notification(
        db=db,
        utilisateur_id=user.id,
        titre="Clé de Secours utilisée",
        message="Votre mot de passe a été réinitialisé via votre Clé de Secours DJ. Par sécurité, cette clé a été désactivée : pensez à en générer une nouvelle dans vos paramètres.",
        lien="/parametres",
    )
    db.commit()
    return {
        "statut": "succès",
        "message": "Mot de passe réinitialisé via votre Clé de Secours (pensez à en régénérer une nouvelle dans vos paramètres).",
    }


@router.post("/api/utilisateurs/invite")
def creer_session_invite(request: Request, db: Session = Depends(get_db)):
    ip_client = extraire_ip_client(request)
    verifier_limite_requetes(
        f"invite:{ip_client}",
        max_essais=15,
        fenetre_secondes=900,
        message_erreur="Trop de sessions invitées ouvertes récemment. Réessayez dans quelques minutes.",
    )
    pseudo_invite = ""
    email_invite = ""
    for _ in range(10):
        suffixe = "".join(secrets.choice(string.digits) for _ in range(4))
        sel = "".join(secrets.choice(string.ascii_lowercase) for _ in range(6))
        pseudo_candidat = f"Invité_{suffixe}"
        existe = db.query(Utilisateur).filter(Utilisateur.pseudo == pseudo_candidat).first()
        if not existe:
            pseudo_invite = pseudo_candidat
            email_invite = f"invite_{suffixe}_{sel}@invite.local"
            break

    if not pseudo_invite:
        aleat = uuid.uuid4().hex[:8]
        pseudo_invite = f"Invité_{aleat}"
        email_invite = f"invite_{aleat}@invite.local"

    mot_de_passe_crypte = pwd_context.hash(secrets.token_urlsafe(24))
    invite_user = Utilisateur(
        pseudo=pseudo_invite,
        email=email_invite,
        mot_de_passe=mot_de_passe_crypte,
        est_admin=False,
        est_invite=True,
        est_premium=False,
        bibliotheque_publique=False,
        token_version=1,
        mot_de_passe_defini=False,
        email_verifie=False,
    )
    db.add(invite_user)
    db.commit()
    db.refresh(invite_user)

    token = creer_jeton_session(invite_user, duree_minutes=1440)
    return {
        "access_token": token,
        "token_type": "bearer",
        "pseudo": invite_user.pseudo,
        "est_invite": True,
        "est_premium": False,
    }


@router.post("/api/media/token")
def generer_jeton_media_ephemere(
    donnees: MediaTokenRequest,
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    """
    Émet un jeton média éphémère (valable 5–15 min, strictement limité à une seule ressource audio)
    pour alimenter `<audio src="...?mt=...">` sans jamais exposer le JWT de session/Admin dans l'URL.
    """
    scope = (donnees.scope or "").strip()
    rid = (donnees.resource_id or "").strip()
    if not rid or len(rid) > 64:
        raise HTTPException(status_code=400, detail="Identifiant média invalide.")

    if scope == "biblio":
        try:
            pid = int(rid)
        except ValueError:
            raise HTTPException(status_code=400, detail="Identifiant de piste invalide.")
        if not storage.resoudre_possession_dj(db, utilisateur_actuel.id, pid):
            raise HTTPException(status_code=403, detail="Accès refusé à cette piste.")
        return {"media_token": creer_jeton_media(utilisateur_actuel, "biblio", str(pid), ttl_seconds=900)}

    if scope == "echange":
        if ":" not in rid:
            raise HTTPException(status_code=400, detail="Identifiant d'échange invalide.")
        code_ech, _ = rid.split(":", 1)
        ech = db.query(Echange).filter(Echange.code == code_ech).first()
        if not ech or utilisateur_actuel.id not in (ech.createur_id, ech.invite_id):
            raise HTTPException(status_code=403, detail="Accès refusé à cette salle.")
        return {"media_token": creer_jeton_media(utilisateur_actuel, "echange", rid, ttl_seconds=600)}

    if scope == "proposition":
        try:
            prop_id = int(rid)
        except ValueError:
            raise HTTPException(status_code=400, detail="Identifiant de proposition invalide.")
        prop = db.query(PropositionQuete).filter(PropositionQuete.id == prop_id).first()
        if not prop:
            raise HTTPException(status_code=404, detail="Proposition introuvable.")
        annonce = db.query(Quete).filter(Quete.id == prop.quete_id).first()
        if not annonce or annonce.createur_id != utilisateur_actuel.id:
            raise HTTPException(status_code=403, detail="Accès refusé à cette proposition.")
        return {"media_token": creer_jeton_media(utilisateur_actuel, "proposition", str(prop_id), ttl_seconds=600)}

    if scope == "admin_piste":
        if utilisateur_actuel.est_invite or not utilisateur_actuel.est_admin:
            raise HTTPException(status_code=403, detail="Accès réservé aux administrateurs.")
        try:
            fid = int(rid)
        except ValueError:
            raise HTTPException(status_code=400, detail="Identifiant de fichier invalide.")
        return {"media_token": creer_jeton_media(utilisateur_actuel, "admin_piste", str(fid), ttl_seconds=300)}

    raise HTTPException(status_code=400, detail="Portée média non reconnue.")


# ==========================================
# CLOCHE DE NOTIFICATIONS + COMPTEUR AMIS EN DIRECT
# ==========================================


@router.get("/api/notifications")
def lister_notifications(
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    if utilisateur_actuel.est_invite:
        return {"non_lues": 0, "amis_non_lus": 0, "notifications": []}

    purger_messages_amis_lus_48h(db)

    notifs = (
        db.query(Notification)
        .filter(Notification.utilisateur_id == utilisateur_actuel.id)
        .order_by(Notification.date_creation.desc())
        .limit(30)
        .all()
    )

    non_lues = (
        db.query(Notification)
        .filter(
            Notification.utilisateur_id == utilisateur_actuel.id,
            Notification.est_lue == False,
        )
        .count()
    )

    nb_demandes_amis = (
        db.query(Amitie)
        .filter(
            Amitie.destinataire_id == utilisateur_actuel.id,
            Amitie.statut == "en_attente",
        )
        .count()
    )
    nb_messages_amis_non_lus = (
        db.query(MessageAmi)
        .join(Amitie, Amitie.id == MessageAmi.amitie_id)
        .filter(
            MessageAmi.destinataire_id == utilisateur_actuel.id,
            MessageAmi.lu_par_destinataire_le.is_(None),
            Amitie.statut == "acceptee",
        )
        .count()
    )

    return {
        "non_lues": non_lues,
        "amis_non_lus": nb_demandes_amis + nb_messages_amis_non_lus,
        "demandes_amis_attente": nb_demandes_amis,
        "messages_amis_non_lus": nb_messages_amis_non_lus,
        "notifications": [
            {
                "id": n.id,
                "titre": n.titre,
                "message": n.message,
                "lien": n.lien,
                "est_lue": bool(n.est_lue),
                "date": n.date_creation.strftime("%d/%m %H:%M") if n.date_creation else "",
            }
            for n in notifs
        ],
    }


@router.put("/api/notifications/tout-lire")
def marquer_toutes_notifications_lues(
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    db.query(Notification).filter(
        Notification.utilisateur_id == utilisateur_actuel.id,
        Notification.est_lue == False,
    ).update({"est_lue": True})
    db.commit()
    return {"statut": "succès"}


@router.put("/api/notifications/{notif_id}/lire")
def marquer_notification_lue(
    notif_id: int,
    utilisateur_actuel: Utilisateur = Depends(get_utilisateur_actuel),
    db: Session = Depends(get_db),
):
    notif = (
        db.query(Notification)
        .filter(
            Notification.id == notif_id,
            Notification.utilisateur_id == utilisateur_actuel.id,
        )
        .first()
    )
    if notif:
        notif.est_lue = True
        db.commit()
    return {"statut": "succès"}
