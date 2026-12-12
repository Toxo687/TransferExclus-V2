from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.sql import func

from src.database import Base


class ChaineYoutubeSurveillee(Base):
    """
    Chaîne relais ou chaîne d'artiste surveillée par le Bot Scanner YouTube défini par l'Admin
    (ex. Mooz Vibes, Polynesian Vibes, chaînes officielles d'artistes).
    """

    __tablename__ = "chaines_youtube"

    id = Column(Integer, primary_key=True, index=True)
    nom = Column(String(150), nullable=False)
    url_chaine = Column(String(400), nullable=False)
    active = Column(Boolean, default=True, nullable=False)
    derniere_verification = Column(DateTime(timezone=True), nullable=True)
    nb_videos_scannees = Column(Integer, default=0, nullable=False)
    nb_exclus_detectees = Column(Integer, default=0, nullable=False)
    derniere_erreur = Column(String(300), nullable=True)
    date_ajout = Column(DateTime(timezone=True), server_default=func.now())


class VideoYoutubeScannee(Base):
    """
    Journal des vidéos YouTube déjà analysées par empreinte acoustique pour éviter
    de retélécharger deux fois une même sortie vidéo.
    """

    __tablename__ = "videos_youtube_scannees"

    id = Column(Integer, primary_key=True, index=True)
    video_id = Column(String(32), unique=True, index=True, nullable=False)
    chaine_id = Column(Integer, ForeignKey("chaines_youtube.id"), nullable=True, index=True)
    titre_youtube = Column(String(300), nullable=False)
    url_youtube = Column(String(400), nullable=False)
    fichier_correspondant_id = Column(Integer, ForeignKey("fichiers_audio.id"), nullable=True, index=True)
    score_confiance = Column(Float, default=0.0)
    chemin_empreinte = Column(String(500), nullable=True)
    date_scan = Column(DateTime(timezone=True), server_default=func.now())
