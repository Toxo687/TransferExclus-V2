from sqlalchemy import Column, Integer, BigInteger, String, Boolean, DateTime, Float, ForeignKey, Text, UniqueConstraint
from sqlalchemy.sql import func
from database import Base


class Utilisateur(Base):
    __tablename__ = "utilisateurs"

    id = Column(Integer, primary_key=True, index=True)
    pseudo = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    mot_de_passe = Column(String(255), nullable=False)
    est_admin = Column(Boolean, default=False)
    est_invite = Column(Boolean, default=False)
    est_premium = Column(Boolean, default=False)
    premium_permanent = Column(Boolean, default=False)
    premium_jusqu_au = Column(DateTime(timezone=True), nullable=True)
    bibliotheque_publique = Column(Boolean, default=True)
    en_quarantaine = Column(Boolean, default=False)

    # Système de Parrainage (3 amis inscrits ayant réussi leur 1er échange = +7 jours de Premium)
    code_parrainage = Column(String(20), unique=True, index=True, nullable=True)
    parrain_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=True, index=True)
    parrainage_valide = Column(Boolean, default=False)
    paliers_parrainage_recompenses = Column(Integer, default=0)

    # Statut Artiste Vérifié & Disponibilité Dédicaces
    est_artiste = Column(Boolean, default=False)
    # 'aucune' | 'en_attente' | 'verifie' | 'refuse'
    statut_demande_artiste = Column(String(30), default="aucune")
    lien_reseau_artiste = Column(String(300), nullable=True)
    dedicaces_ouvertes = Column(Boolean, default=False)
    message_dedicaces = Column(String(180), nullable=True)

    code_reset_hash = Column(String(255), nullable=True)
    expiration_reset = Column(DateTime(timezone=True), nullable=True)
    reset_tentatives_echouees = Column(Integer, default=0, nullable=False)
    cle_secours_hash = Column(String(255), nullable=True)
    google_sub = Column(String(64), unique=True, index=True, nullable=True)
    token_version = Column(Integer, default=1, nullable=False)
    mot_de_passe_defini = Column(Boolean, default=True, nullable=False)
    email_verifie = Column(Boolean, default=False, nullable=False)
    date_acceptation_cgu = Column(DateTime(timezone=True), nullable=True)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())


class FichierAudio(Base):
    """
    Coffre-fort physique dédupliqué par SHA-256.
    Porte également le Tampon « Original Certifié » (`artiste_certifie_id`)
    et les compteurs de propagation privés de l'artiste.
    """
    __tablename__ = "fichiers_audio"

    id = Column(Integer, primary_key=True, index=True)
    hash_sha256 = Column(String(64), unique=True, index=True, nullable=False)
    nom_original = Column(String(255), nullable=False)
    chemin_disque = Column(String(500), nullable=False)
    chemin_extrait_20s = Column(String(500), nullable=True)
    taille_octets = Column(BigInteger, default=0)
    premier_uploadeur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=True)

    # Tampon « Original Certifié » (uniquement si déposé par le compte vérifié de l'artiste)
    artiste_certifie_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=True, index=True)
    verrouille_par_artiste = Column(Boolean, default=False, nullable=False)
    nb_echanges_generes = Column(Integer, default=0)
    nb_livraisons_initiales = Column(Integer, default=0)

    # Détection par le Bot Scanner YouTube (affichée exclusivement aux membres Premium)
    youtube_detecte = Column(Boolean, default=False)
    youtube_url = Column(String(400), nullable=True)
    youtube_titre = Column(String(300), nullable=True)
    youtube_chaine_nom = Column(String(150), nullable=True)
    youtube_date_detection = Column(DateTime(timezone=True), nullable=True)

    date_creation = Column(DateTime(timezone=True), server_default=func.now())


class EntreeBibliotheque(Base):
    __tablename__ = "bibliotheque"
    __table_args__ = (
        UniqueConstraint("utilisateur_id", "fichier_id", name="uq_utilisateur_fichier"),
    )

    id = Column(Integer, primary_key=True, index=True)
    utilisateur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    fichier_id = Column(Integer, ForeignKey("fichiers_audio.id"), nullable=False, index=True)
    nom_affiche = Column(String(255), nullable=False)
    est_public = Column(Boolean, default=True, nullable=False)
    echange_autorise = Column(Boolean, default=True, nullable=False)
    visibilite = Column(String(40), default="publique_echangeable", nullable=False)
    date_ajout = Column(DateTime(timezone=True), server_default=func.now())


class MembreCercleProche(Base):
    """Liste d'amis / proches pré-enregistrée par un Artiste Vérifié."""
    __tablename__ = "cercle_proche"
    __table_args__ = (
        UniqueConstraint("artiste_id", "membre_id", name="uq_artiste_membre_cercle"),
    )

    id = Column(Integer, primary_key=True, index=True)
    artiste_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    membre_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False)
    date_ajout = Column(DateTime(timezone=True), server_default=func.now())


class LivraisonArtisteLien(Base):
    """Lien propre généré par un Artiste Vérifié lorsqu'un client ou proche n'a pas encore de compte."""
    __tablename__ = "livraisons_artiste"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(12), unique=True, index=True, nullable=False)
    artiste_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    fichier_id = Column(Integer, ForeignKey("fichiers_audio.id"), nullable=False, index=True)
    nom_destinataire = Column(String(100), nullable=True)
    usage_unique = Column(Boolean, default=True, nullable=False)
    telechargements = Column(Integer, default=0, nullable=False)
    reclame_par_utilisateur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=True)
    est_consomme = Column(Boolean, default=False, nullable=False)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())


class Echange(Base):
    __tablename__ = "echanges"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(10), unique=True, index=True, nullable=False)
    nom = Column(String(150), nullable=True)
    createur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False)
    invite_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=True)
    piste_createur_id = Column(Integer, ForeignKey("fichiers_audio.id"), nullable=True)
    piste_invite_id = Column(Integer, ForeignKey("fichiers_audio.id"), nullable=True)
    validation_createur = Column(Boolean, default=False)
    validation_invite = Column(Boolean, default=False)
    statut = Column(String(50), default="en_attente")
    date_creation = Column(DateTime(timezone=True), server_default=func.now())


class PisteEchange(Base):
    """
    Liste des pistes déposées de chaque côté dans une salle d'échange (1 contre 1 en Gratuit,
    jusqu'à 5 pistes par côté dès qu'au moins l'un des deux participants est Premium).
    """
    __tablename__ = "echanges_pistes"

    id = Column(Integer, primary_key=True, index=True)
    echange_id = Column(Integer, ForeignKey("echanges.id"), nullable=False, index=True)
    # 'createur' | 'invite'
    role = Column(String(20), nullable=False, index=True)
    utilisateur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False)
    fichier_id = Column(Integer, ForeignKey("fichiers_audio.id"), nullable=False, index=True)
    ordre = Column(Integer, default=1, nullable=False)
    date_ajout = Column(DateTime(timezone=True), server_default=func.now())


class Transfert(Base):
    __tablename__ = "transferts"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(10), unique=True, index=True, nullable=False)
    createur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False)
    piste_id = Column(Integer, ForeignKey("fichiers_audio.id"), nullable=False)
    telechargements = Column(Integer, default=0)
    date_expiration = Column(DateTime(timezone=True), nullable=True)
    max_telechargements = Column(Integer, nullable=True)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())


class Quete(Base):
    __tablename__ = "quetes"

    id = Column(Integer, primary_key=True, index=True)
    createur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    titre_recherche = Column(String(255), nullable=False)
    lien_tiktok = Column(String(500), nullable=True)
    tiktok_video_id = Column(String(64), nullable=True)
    description = Column(Text, nullable=True)
    chemin_signature = Column(String(500), nullable=True)
    verification_auto = Column(Boolean, default=False)
    statut = Column(String(30), default="active", index=True)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())


class PropositionQuete(Base):
    __tablename__ = "propositions_quetes"

    id = Column(Integer, primary_key=True, index=True)
    quete_id = Column(Integer, ForeignKey("quetes.id"), nullable=False, index=True)
    repondant_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False)
    fichier_propose_id = Column(Integer, ForeignKey("fichiers_audio.id"), nullable=True)
    nom_fichier_propose = Column(String(255), nullable=False)
    chemin_fichier_propose = Column(String(500), nullable=True)
    piste_recompense_id = Column(Integer, ForeignKey("fichiers_audio.id"), nullable=True)
    score_confiance = Column(Float, default=0.0)
    jeton_validation = Column(String(100), nullable=True)
    statut = Column(String(40), default="en_attente_createur")
    date_creation = Column(DateTime(timezone=True), server_default=func.now())


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    utilisateur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    titre = Column(String(180), nullable=False)
    message = Column(String(600), nullable=False)
    lien = Column(String(200), nullable=True)
    est_lue = Column(Boolean, default=False)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())


class MessageEchange(Base):
    """
    Tchat éphémère en salle d'échange :
    - Visible par les deux participants UNIQUEMENT tant que `echange.statut == 'en_attente'`.
    - Conservé en coulisses pour l'Admin uniquement en cas de signalement sur cet échange,
      et purgé automatiquement après 30 jours s'il n'y a aucun signalement.
    """
    __tablename__ = "messages_echange"

    id = Column(Integer, primary_key=True, index=True)
    echange_id = Column(Integer, ForeignKey("echanges.id"), nullable=False, index=True)
    auteur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=True)
    auteur_pseudo = Column(String(60), nullable=False)
    # 'texte' | 'systeme'
    type_message = Column(String(20), default="texte", nullable=False)
    contenu = Column(String(600), nullable=False)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())


class Signalement(Base):
    """
    Dossier de signalement strictement réservé aux échanges (Salle en direct ou Recherche musicale).
    Jamais applicable aux Transferts Directs.
    """
    __tablename__ = "signalements"

    id = Column(Integer, primary_key=True, index=True)
    # 'echange_direct' | 'recherche_auto'
    type_source = Column(String(25), nullable=False, index=True)
    echange_id = Column(Integer, ForeignKey("echanges.id"), nullable=True, index=True)
    proposition_quete_id = Column(Integer, ForeignKey("propositions_quetes.id"), nullable=True, index=True)

    plaignant_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    accuse_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)

    # Piste suspecte reçue par la victime (envoyée par l'accusé)
    fichier_recu_par_plaignant_id = Column(Integer, ForeignKey("fichiers_audio.id"), nullable=True)
    # Piste légitime volée par l'accusé (envoyée par la victime — retirée en 1 clic en cas de sanction)
    fichier_obtenu_par_accuse_id = Column(Integer, ForeignKey("fichiers_audio.id"), nullable=True)

    # 'fichier_coupe_piege' | 'enregistrement_ecran' | 'mauvais_morceau' | 'comportement_abusif'
    motif = Column(String(50), nullable=False)
    details = Column(Text, nullable=True)
    # 'ouvert' | 'sanctionne' | 'classe'
    statut = Column(String(30), default="ouvert", nullable=False, index=True)
    note_admin = Column(String(400), nullable=True)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())
    date_traitement = Column(DateTime(timezone=True), nullable=True)


class Amitie(Base):
    """
    Lien d'amitié entre deux membres inscrits :
    - `statut == 'en_attente'` : demande envoyée (droit à 1 seul message d'accroche unique côté demandeur).
    - `statut == 'acceptee'` : discussion libre dans les deux sens + bouton '+' actif.
    """
    __tablename__ = "amities"
    __table_args__ = (
        UniqueConstraint("demandeur_id", "destinataire_id", name="uq_couple_amitie_sens"),
    )

    id = Column(Integer, primary_key=True, index=True)
    demandeur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    destinataire_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    # 'en_attente' | 'acceptee'
    statut = Column(String(20), default="en_attente", nullable=False, index=True)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())
    date_acceptation = Column(DateTime(timezone=True), nullable=True)


class BlocageUtilisateur(Base):
    """Permet de bloquer un compte pénible pour empêcher toute demande d'ami ou prise de contact."""
    __tablename__ = "blocages_utilisateurs"
    __table_args__ = (
        UniqueConstraint("bloqueur_id", "bloque_id", name="uq_blocage_utilisateur"),
    )

    id = Column(Integer, primary_key=True, index=True)
    bloqueur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    bloque_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())


class MessageAmi(Base):
    """
    Messagerie éphémère intelligente (48h après lecture) entre amis :
    - Un message non lu (`lu_par_destinataire_le == None`) ne disparaît JAMAIS.
    - Dès lecture par le destinataire, `lu_par_destinataire_le` est horodaté et le message
      s'efface automatiquement 48 heures plus tard.
    - Supporte les cartes interactives automatiques (`carte_type`: 'transfert' | 'echange').
    """
    __tablename__ = "messages_amis"

    id = Column(Integer, primary_key=True, index=True)
    amitie_id = Column(Integer, ForeignKey("amities.id"), nullable=False, index=True)
    expediteur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    destinataire_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    contenu = Column(String(600), nullable=True)
    est_message_accroche = Column(Boolean, default=False, nullable=False)
    # None | 'transfert' | 'echange'
    carte_type = Column(String(25), nullable=True)
    carte_code = Column(String(20), nullable=True, index=True)
    lu_par_destinataire_le = Column(DateTime(timezone=True), nullable=True, index=True)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())


class DossierBibliotheque(Base):
    """
    Dossier personnel 100 % manuel créé par l'utilisateur dans sa Bibliothèque.
    Aucun dossier automatique n'est imposé ; design homogène (nom + nombre de pistes).
    """
    __tablename__ = "dossiers_bibliotheque"

    id = Column(Integer, primary_key=True, index=True)
    utilisateur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    nom = Column(String(80), nullable=False)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())


class DossierPiste(Base):
    """
    Table de liaison multi-dossiers : une même entrée de bibliothèque peut appartenir
    à plusieurs dossiers simultanément sans dupliquer le fichier audio.
    """
    __tablename__ = "dossiers_pistes"
    __table_args__ = (
        UniqueConstraint("dossier_id", "entree_bibliotheque_id", name="uq_dossier_entree_biblio"),
    )

    id = Column(Integer, primary_key=True, index=True)
    dossier_id = Column(Integer, ForeignKey("dossiers_bibliotheque.id"), nullable=False, index=True)
    entree_bibliotheque_id = Column(Integer, ForeignKey("bibliotheque.id"), nullable=False, index=True)
    date_ajout = Column(DateTime(timezone=True), server_default=func.now())


class ChaineYoutubeSurveillee(Base):
    """
    Chaîne relais ou chaîne d'artiste surveillée par le Bot Scanner YouTube défini par l'Admin
    (ex. Mooz Vibes, Polynesian Vibes, chaînes officielles d'artistes).
    """
    __tablename__ = "chaines_youtube"

    id = Column(Integer, primary_key=True, index=True)
    nom = Column(String(150), nullable=False)
    url_chaine = Column(String(400), nullable=False)
    active = Column(Boolean, default=True, nullable=False)
    derniere_verification = Column(DateTime(timezone=True), nullable=True)
    nb_videos_scannees = Column(Integer, default=0, nullable=False)
    nb_exclus_detectees = Column(Integer, default=0, nullable=False)
    derniere_erreur = Column(String(300), nullable=True)
    date_ajout = Column(DateTime(timezone=True), server_default=func.now())


class VideoYoutubeScannee(Base):
    """
    Journal des vidéos YouTube déjà analysées par empreinte acoustique pour éviter
    de retélécharger deux fois une même sortie vidéo.
    """
    __tablename__ = "videos_youtube_scannees"

    id = Column(Integer, primary_key=True, index=True)
    video_id = Column(String(32), unique=True, index=True, nullable=False)
    chaine_id = Column(Integer, ForeignKey("chaines_youtube.id"), nullable=True, index=True)
    titre_youtube = Column(String(300), nullable=False)
    url_youtube = Column(String(400), nullable=False)
    fichier_correspondant_id = Column(Integer, ForeignKey("fichiers_audio.id"), nullable=True, index=True)
    score_confiance = Column(Float, default=0.0)
    chemin_empreinte = Column(String(500), nullable=True)
    date_scan = Column(DateTime(timezone=True), server_default=func.now())


class AuditLog(Base):
    """
    Journal d'audit et de traçabilité serveur (conservé 1 an pour la sécurité et la conformité légale).
    Enregistre les connexions, actions critiques, échanges, transferts et contenus de messagerie
    tout en conservant l'effacement visuel éphémère côté utilisateurs.
    """
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    date_creation = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    categorie = Column(String(40), nullable=False, index=True)
    action = Column(String(80), nullable=False, index=True)
    utilisateur_id = Column(Integer, nullable=True, index=True)
    utilisateur_pseudo = Column(String(60), nullable=True, index=True)
    cible_utilisateur_id = Column(Integer, nullable=True, index=True)
    cible_pseudo = Column(String(60), nullable=True)
    ip_client = Column(String(64), nullable=True, index=True)
    user_agent = Column(String(255), nullable=True)
    ressource_type = Column(String(40), nullable=True)
    ressource_id = Column(String(80), nullable=True)
    contenu = Column(Text, nullable=True)
    metadonnees = Column(Text, nullable=True)


class ParametreSite(Base):
    """
    Paramètres globaux persistants de la plateforme (ex: activation/désactivation du mode Premium).
    """
    __tablename__ = "parametres_site"

    cle = Column(String(80), primary_key=True)
    valeur = Column(String(255), nullable=False)
    date_maj = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
