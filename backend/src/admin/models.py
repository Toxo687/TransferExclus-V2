from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.sql import func

from src.database import Base


class Signalement(Base):
    """
    Dossier de signalement strictement réservé aux échanges (Salle en direct ou Recherche musicale).
    Jamais applicable aux Transferts Directs.
    """

    __tablename__ = "signalements"

    id = Column(Integer, primary_key=True, index=True)
    # 'echange_direct' | 'recherche_auto'
    type_source = Column(String(25), nullable=False, index=True)
    echange_id = Column(Integer, ForeignKey("echanges.id"), nullable=True, index=True)
    proposition_quete_id = Column(Integer, ForeignKey("propositions_quetes.id"), nullable=True, index=True)

    plaignant_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)
    accuse_id = Column(Integer, ForeignKey("utilisateurs.id"), nullable=False, index=True)

    # Piste suspecte reçue par la victime (envoyée par l'accusé)
    fichier_recu_par_plaignant_id = Column(Integer, ForeignKey("fichiers_audio.id"), nullable=True)
    # Piste légitime volée par l'accusé (envoyée par la victime — retirée en 1 clic en cas de sanction)
    fichier_obtenu_par_accuse_id = Column(Integer, ForeignKey("fichiers_audio.id"), nullable=True)

    # 'fichier_coupe_piege' | 'enregistrement_ecran' | 'mauvais_morceau' | 'comportement_abusif'
    motif = Column(String(50), nullable=False)
    details = Column(Text, nullable=True)
    # 'ouvert' | 'sanctionne' | 'classe'
    statut = Column(String(30), default="ouvert", nullable=False, index=True)
    note_admin = Column(String(400), nullable=True)
    date_creation = Column(DateTime(timezone=True), server_default=func.now())
    date_traitement = Column(DateTime(timezone=True), nullable=True)
