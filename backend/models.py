from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey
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
    en_quarantaine = Column(Boolean, default=False)
    code_reset_hash = Column(String(255), nullable=True)
    expiration_reset = Column(DateTime(timezone=True), nullable=True)
    cle_secours_hash = Column(String(255), nullable=True)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())

class Piste(Base):
    __tablename__ = "pistes"

    id = Column(Integer, primary_key=True, index=True)
    nom_fichier = Column(String(255), nullable=False)
    chemin_fichier = Column(String(500), nullable=False)
    utilisateur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False)
    date_ajout = Column(DateTime(timezone=True), server_default=func.now())

class Echange(Base):
    __tablename__ = "echanges"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(10), unique=True, index=True, nullable=False)
    nom = Column(String(150), nullable=True)
    createur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False)
    invite_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=True)
    piste_createur_id = Column(Integer, ForeignKey("pistes.id"), nullable=True)
    piste_invite_id = Column(Integer, ForeignKey("pistes.id"), nullable=True)
    validation_createur = Column(Boolean, default=False)
    validation_invite = Column(Boolean, default=False)
    statut = Column(String(50), default="en_attente")
    date_creation = Column(DateTime(timezone=True), server_default=func.now())

class Transfert(Base):
    __tablename__ = "transferts"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(10), unique=True, index=True, nullable=False)
    createur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False)
    piste_id = Column(Integer, ForeignKey("pistes.id"), nullable=False)
    telechargements = Column(Integer, default=0)
    date_expiration = Column(DateTime(timezone=True), nullable=True)
    max_telechargements = Column(Integer, nullable=True)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())
