import os

from sqlalchemy.orm import Session

from src.bibliotheque.models import EntreeBibliotheque, FichierAudio
from src.bibliotheque.storage import compter_references_et_purger_si_orphelin, lier_fichier_a_bibliotheque_dj
from src.communaute.models import PropositionQuete, Quete
from src.notifications.service import creer_notification
from src.utilisateurs.models import Utilisateur
from src.utilisateurs.service import verifier_et_recompenser_parrainage_utilisateur


def executer_echange_sans_copie_disque(
    db: Session,
    annonce: Quete,
    prop: PropositionQuete,
    fichier_propose: FichierAudio,
    fichier_recompense: FichierAudio,
    demandeur: Utilisateur,
    repondant: Utilisateur,
) -> EntreeBibliotheque:
    """
    Cas B — Échange 100 % dédupliqué (0 octet copié sur le disque dur) :
    Ajoute uniquement les deux références dans la table `bibliotheque` en une milliseconde !
    """
    annonce.statut = "terminee"
    prop.statut = "acceptee"
    prop.piste_recompense_id = fichier_recompense.id

    # 1. Référence vers le fichier livré pour le demandeur (DJ A)
    lier_fichier_a_bibliotheque_dj(
        db=db, utilisateur_id=demandeur.id, fichier_audio=fichier_propose, visibilite="publique_echangeable"
    )

    # 2. Référence vers la récompense pour le répondant (DJ B)
    entree_repondant, _ = lier_fichier_a_bibliotheque_dj(
        db=db, utilisateur_id=repondant.id, fichier_audio=fichier_recompense, visibilite="publique_echangeable"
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
    autres_props = (
        db.query(PropositionQuete).filter(PropositionQuete.quete_id == annonce.id, PropositionQuete.id != prop.id).all()
    )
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
        lien="/bibliotheque",
    )

    return entree_repondant
