from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.sql import func

from src.database import Base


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
