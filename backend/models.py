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
    est_premium = Column(Boolean, default=True)
    bibliotheque_publique = Column(Boolean, default=True)
    en_quarantaine = Column(Boolean, default=False)
    code_reset_hash = Column(String(255), nullable=True)
    expiration_reset = Column(DateTime(timezone=True), nullable=True)
    cle_secours_hash = Column(String(255), nullable=True)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())


class FichierAudio(Base):
    """
    Pilier 2.1 — Le Coffre-fort physique :
    Chaque musique unique (identifiée par son empreinte binaire SHA-256)
    n'est stockée qu'une seule et unique fois sur le disque du serveur.
    """
    __tablename__ = "fichiers_audio"

    id = Column(Integer, primary_key=True, index=True)
    hash_sha256 = Column(String(64), unique=True, index=True, nullable=False)
    nom_original = Column(String(255), nullable=False)
    chemin_disque = Column(String(500), nullable=False)
    chemin_extrait_20s = Column(String(500), nullable=True)
    taille_octets = Column(BigInteger, default=0)
    premier_uploadeur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=True)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())


class EntreeBibliotheque(Base):
    """
    Pilier 2.2 — Les Possessions individuelles des DJs :
    Relie un DJ à un fichier unique du coffre-fort physique avec ses propres règles de confidentialité.
    """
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
    # États : 'publique_echangeable' | 'visible_non_echangeable' | 'cachee'
    visibilite = Column(String(40), default="publique_echangeable", nullable=False)
    date_ajout = Column(DateTime(timezone=True), server_default=func.now())


class Echange(Base):
    __tablename__ = "echanges"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(10), unique=True, index=True, nullable=False)
    nom = Column(String(150), nullable=True)
    createur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False)
    invite_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=True)
    # Référence vers fichiers_audio.id (Coffre-fort physique)
    piste_createur_id = Column(Integer, ForeignKey("fichiers_audio.id"), nullable=True)
    piste_invite_id = Column(Integer, ForeignKey("fichiers_audio.id"), nullable=True)
    validation_createur = Column(Boolean, default=False)
    validation_invite = Column(Boolean, default=False)
    statut = Column(String(50), default="en_attente")
    date_creation = Column(DateTime(timezone=True), server_default=func.now())


class Transfert(Base):
    __tablename__ = "transferts"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(10), unique=True, index=True, nullable=False)
    createur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False)
    # Référence vers fichiers_audio.id (Coffre-fort physique)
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
    # Référence vers bibliotheque.id ou fichiers_audio.id du créateur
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
