from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.sql import func

from src.database import Base


class Echange(Base):
    __tablename__ = "echanges"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(10), unique=True, index=True, nullable=False)
    nom = Column(String(150), nullable=True)
    createur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False)
    invite_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=True)
    piste_createur_id = Column(Integer, ForeignKey("fichiers_audio.id"), nullable=True)
    piste_invite_id = Column(Integer, ForeignKey("fichiers_audio.id"), nullable=True)
    validation_createur = Column(Boolean, default=False)
    validation_invite = Column(Boolean, default=False)
    statut = Column(String(50), default="en_attente")
    date_creation = Column(DateTime(timezone=True), server_default=func.now())


class PisteEchange(Base):
    """
    Liste des pistes déposées de chaque côté dans une salle d'échange (1 contre 1 en Gratuit,
    jusqu'à 5 pistes par côté dès qu'au moins l'un des deux participants est Premium).
    """

    __tablename__ = "echanges_pistes"

    id = Column(Integer, primary_key=True, index=True)
    echange_id = Column(Integer, ForeignKey("echanges.id"), nullable=False, index=True)
    # 'createur' | 'invite'
    role = Column(String(20), nullable=False, index=True)
    utilisateur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False)
    fichier_id = Column(Integer, ForeignKey("fichiers_audio.id"), nullable=False, index=True)
    ordre = Column(Integer, default=1, nullable=False)
    date_ajout = Column(DateTime(timezone=True), server_default=func.now())


class MessageEchange(Base):
    """
    Tchat éphémère en salle d'échange :
    - Visible par les deux participants UNIQUEMENT tant que `echange.statut == 'en_attente'`.
    - Conservé en coulisses pour l'Admin uniquement en cas de signalement sur cet échange,
      et purgé automatiquement après 30 jours s'il n'y a aucun signalement.
    """

    __tablename__ = "messages_echange"

    id = Column(Integer, primary_key=True, index=True)
    echange_id = Column(Integer, ForeignKey("echanges.id"), nullable=False, index=True)
    auteur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=True)
    auteur_pseudo = Column(String(60), nullable=False)
    # 'texte' | 'systeme'
    type_message = Column(String(20), default="texte", nullable=False)
    contenu = Column(String(600), nullable=False)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())
