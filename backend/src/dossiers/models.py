from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.sql import func

from src.database import Base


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
    __table_args__ = (UniqueConstraint("dossier_id", "entree_bibliotheque_id", name="uq_dossier_entree_biblio"),)

    id = Column(Integer, primary_key=True, index=True)
    dossier_id = Column(Integer, ForeignKey("dossiers_bibliotheque.id"), nullable=False, index=True)
    entree_bibliotheque_id = Column(Integer, ForeignKey("bibliotheque.id"), nullable=False, index=True)
    date_ajout = Column(DateTime(timezone=True), server_default=func.now())
