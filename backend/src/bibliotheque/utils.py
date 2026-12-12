from typing import Optional

from src.bibliotheque.models import FichierAudio
from src.utilisateurs.models import Utilisateur


def est_verrouille_pour_utilisateur(
    fichier_audio: Optional[FichierAudio],
    utilisateur: Optional[Utilisateur],
) -> bool:
    """
    Retourne True si le morceau est verrouillé en mode « Écoute seule » par son Artiste Vérifié
    ET que l'utilisateur courant n'est ni cet artiste ni un administrateur.
    """
    if not fichier_audio or not getattr(fichier_audio, "verrouille_par_artiste", False):
        return False
    if utilisateur and utilisateur.est_admin:
        return False
    if utilisateur and fichier_audio.artiste_certifie_id and utilisateur.id == fichier_audio.artiste_certifie_id:
        return False
    return True
