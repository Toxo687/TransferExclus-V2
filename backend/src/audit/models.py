from sqlalchemy import Column, DateTime, Integer, String, Text
from sqlalchemy.sql import func

from src.database import Base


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
