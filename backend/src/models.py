"""Registre de tous les modèles ORM (utilisé par Alembic et au démarrage pour résoudre les clés étrangères)."""

from src.admin.models import Signalement
from src.amis.models import Amitie, BlocageUtilisateur, MessageAmi
from src.artistes.models import LivraisonArtisteLien, MembreCercleProche
from src.audit.models import AuditLog
from src.bibliotheque.models import EntreeBibliotheque, FichierAudio
from src.communaute.models import PropositionQuete, Quete
from src.database import Base
from src.dossiers.models import DossierBibliotheque, DossierPiste
from src.echanges.models import Echange, MessageEchange, PisteEchange
from src.notifications.models import Notification
from src.plateforme.models import ParametreSite
from src.transferts.models import Transfert
from src.utilisateurs.models import Utilisateur
from src.youtube.models import ChaineYoutubeSurveillee, VideoYoutubeScannee

__all__ = [
    "AuditLog",
    "Amitie",
    "Base",
    "BlocageUtilisateur",
    "ChaineYoutubeSurveillee",
    "DossierBibliotheque",
    "DossierPiste",
    "Echange",
    "EntreeBibliotheque",
    "FichierAudio",
    "LivraisonArtisteLien",
    "MembreCercleProche",
    "MessageAmi",
    "MessageEchange",
    "Notification",
    "ParametreSite",
    "PisteEchange",
    "PropositionQuete",
    "Quete",
    "Signalement",
    "Transfert",
    "Utilisateur",
    "VideoYoutubeScannee",
]
