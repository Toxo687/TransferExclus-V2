from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.sql import func

from src.database import Base


class MembreCercleProche(Base):
    """Liste d'amis / proches pré-enregistrée par un Artiste Vérifié."""

    __tablename__ = "cercle_proche"
    __table_args__ = (UniqueConstraint("artiste_id", "membre_id", name="uq_artiste_membre_cercle"),)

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
