from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.sql import func

from src.database import Base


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
