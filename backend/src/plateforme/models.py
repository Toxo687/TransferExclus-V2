from sqlalchemy import Column, DateTime, String
from sqlalchemy.sql import func

from src.database import Base


class ParametreSite(Base):
    """
    Paramètres globaux persistants de la plateforme (ex: activation/désactivation du mode Premium).
    """

    __tablename__ = "parametres_site"

    cle = Column(String(80), primary_key=True)
    valeur = Column(String(255), nullable=False)
    date_maj = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
