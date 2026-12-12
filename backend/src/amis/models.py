from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.sql import func

from src.database import Base


class Amitie(Base):
    """
    Lien d'amitié entre deux membres inscrits :
    - `statut == 'en_attente'` : demande envoyée (droit à 1 seul message d'accroche unique côté demandeur).
    - `statut == 'acceptee'` : discussion libre dans les deux sens + bouton '+' actif.
    """

    __tablename__ = "amities"
    __table_args__ = (UniqueConstraint("demandeur_id", "destinataire_id", name="uq_couple_amitie_sens"),)

    id = Column(Integer, primary_key=True, index=True)
    demandeur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    destinataire_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    # 'en_attente' | 'acceptee'
    statut = Column(String(20), default="en_attente", nullable=False, index=True)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())
    date_acceptation = Column(DateTime(timezone=True), nullable=True)


class BlocageUtilisateur(Base):
    """Permet de bloquer un compte pénible pour empêcher toute demande d'ami ou prise de contact."""

    __tablename__ = "blocages_utilisateurs"
    __table_args__ = (UniqueConstraint("bloqueur_id", "bloque_id", name="uq_blocage_utilisateur"),)

    id = Column(Integer, primary_key=True, index=True)
    bloqueur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    bloque_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())


class MessageAmi(Base):
    """
    Messagerie éphémère intelligente (48h après lecture) entre amis :
    - Un message non lu (`lu_par_destinataire_le == None`) ne disparaît JAMAIS.
    - Dès lecture par le destinataire, `lu_par_destinataire_le` est horodaté et le message
      s'efface automatiquement 48 heures plus tard.
    - Supporte les cartes interactives automatiques (`carte_type`: 'transfert' | 'echange').
    """

    __tablename__ = "messages_amis"

    id = Column(Integer, primary_key=True, index=True)
    amitie_id = Column(Integer, ForeignKey("amities.id"), nullable=False, index=True)
    expediteur_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    destinataire_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    contenu = Column(String(600), nullable=True)
    est_message_accroche = Column(Boolean, default=False, nullable=False)
    # None | 'transfert' | 'echange'
    carte_type = Column(String(25), nullable=True)
    carte_code = Column(String(20), nullable=True, index=True)
    lu_par_destinataire_le = Column(DateTime(timezone=True), nullable=True, index=True)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())
