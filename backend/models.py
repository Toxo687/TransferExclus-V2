from sqlalchemy import Column, Integer, String, Boolean, DateTime
from sqlalchemy.sql import func
from database import Base
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey

class Utilisateur(Base):
    __tablename__ = "utilisateurs"

    id = Column(Integer, primary_key=True, index=True)
    pseudo = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    mot_de_passe = Column(String(255), nullable=False)
    banni = Column(Boolean, default=False)
    # L'ORM gérera tout seul le timestamp de création
    date_creation = Column(DateTime(timezone=True), server_default=func.now())

class Piste(Base):
    __tablename__ = "pistes"

    id = Column(Integer, primary_key=True, index=True)
    nom_fichier = Column(String(255), nullable=False)
    chemin_fichier = Column(String(500), nullable=False)
    # C'est ici qu'on fait le lien avec l'ID de l'utilisateur
    utilisateur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False)
    date_ajout = Column(DateTime(timezone=True), server_default=func.now())