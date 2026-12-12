from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.sql import expression, func

from src.database import Base


class Utilisateur(Base):
    __tablename__ = "utilisateurs"

    id = Column(Integer, primary_key=True, index=True)
    pseudo = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    mot_de_passe = Column(String(255), nullable=False)
    est_admin = Column(Boolean, default=False)
    est_invite = Column(Boolean, default=False)
    est_premium = Column(Boolean, default=False)
    premium_permanent = Column(Boolean, default=False)
    premium_jusqu_au = Column(DateTime(timezone=True), nullable=True)
    bibliotheque_publique = Column(Boolean, default=True)
    en_quarantaine = Column(Boolean, default=False)

    # Système de Parrainage (3 amis inscrits ayant réussi leur 1er échange = +7 jours de Premium)
    code_parrainage = Column(String(20), unique=True, index=True, nullable=True)
    parrain_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=True, index=True)
    parrainage_valide = Column(Boolean, default=False)
    paliers_parrainage_recompenses = Column(Integer, default=0)

    # Statut Artiste Vérifié & Disponibilité Dédicaces
    est_artiste = Column(Boolean, default=False)
    # 'aucune' | 'en_attente' | 'verifie' | 'refuse'
    statut_demande_artiste = Column(String(30), default="aucune")
    lien_reseau_artiste = Column(String(300), nullable=True)
    dedicaces_ouvertes = Column(Boolean, default=False)
    message_dedicaces = Column(String(180), nullable=True)

    code_reset_hash = Column(String(255), nullable=True)
    expiration_reset = Column(DateTime(timezone=True), nullable=True)
    reset_tentatives_echouees = Column(Integer, default=0, nullable=False)
    cle_secours_hash = Column(String(255), nullable=True)
    google_sub = Column(String(64), unique=True, index=True, nullable=True)
    token_version = Column(Integer, default=1, nullable=False)
    mot_de_passe_defini = Column(Boolean, default=True, nullable=False)
    email_verifie = Column(Boolean, default=False, nullable=False)
    # Confirmation d'email obligatoire pour les comptes créés par email/mot de passe (pas les comptes historiques)
    verification_email_requise = Column(Boolean, default=False, server_default=expression.false(), nullable=False)
    code_verification_hash = Column(String(255), nullable=True)
    expiration_verification = Column(DateTime(timezone=True), nullable=True)
    verification_tentatives = Column(Integer, default=0, server_default="0", nullable=False)
    # Changement d'email : la nouvelle adresse n'est appliquée qu'après saisie du code reçu sur celle-ci
    email_en_attente = Column(String(100), nullable=True)
    code_changement_email_hash = Column(String(255), nullable=True)
    expiration_changement_email = Column(DateTime(timezone=True), nullable=True)
    changement_email_tentatives = Column(Integer, default=0, server_default="0", nullable=False)
    date_acceptation_cgu = Column(DateTime(timezone=True), nullable=True)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())
