from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.sql import func

from src.database import Base


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    utilisateur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    titre = Column(String(180), nullable=False)
    message = Column(String(600), nullable=False)
    lien = Column(String(200), nullable=True)
    est_lue = Column(Boolean, default=False)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())
