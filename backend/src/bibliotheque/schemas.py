from datetime import datetime
from typing import List, Optional

from src.schemas import CustomModel, TexteCourt


class ReglagesBibliothequeRequest(CustomModel):
    bibliotheque_publique: bool


class VisibilitePisteRequest(CustomModel):
    visibilite: TexteCourt


class PisteResponse(CustomModel):
    id: int
    fichier_id: int
    nom_fichier: str
    taille_mo: float = 0.0
    visibilite: str = "publique_echangeable"
    est_public: bool = True
    echange_autorise: bool = True
    artiste_certifie_pseudo: Optional[str] = None
    verrouille_par_artiste: bool = False
    est_proprietaire_artiste: bool = False
    dossiers_ids: List[int] = []
    youtube_detecte: bool = False
    youtube_url: Optional[str] = None
    youtube_titre: Optional[str] = None
    youtube_chaine_nom: Optional[str] = None
    date_ajout: datetime
