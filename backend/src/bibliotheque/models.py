from sqlalchemy import BigInteger, Boolean, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.sql import func

from src.database import Base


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
    __table_args__ = (UniqueConstraint("utilisateur_id", "fichier_id", name="uq_utilisateur_fichier"),)

    id = Column(Integer, primary_key=True, index=True)
    utilisateur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    fichier_id = Column(Integer, ForeignKey("fichiers_audio.id"), nullable=False, index=True)
    nom_affiche = Column(String(255), nullable=False)
    est_public = Column(Boolean, default=True, nullable=False)
    echange_autorise = Column(Boolean, default=True, nullable=False)
    visibilite = Column(String(40), default="publique_echangeable", nullable=False)
    date_ajout = Column(DateTime(timezone=True), server_default=func.now())
