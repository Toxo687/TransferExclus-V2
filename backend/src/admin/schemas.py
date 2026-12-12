from typing import Literal, Optional

from pydantic import Field

from src.schemas import CustomModel, Identifiant, TexteCourt, TexteLong, Url


class SignalementCreate(CustomModel):
    type_source: Literal["echange_direct", "recherche_auto"]
    source_id: Identifiant
    motif: TexteCourt
    details: Optional[TexteLong] = None


class DecisionSignalementAdmin(CustomModel):
    note_admin: Optional[TexteLong] = None


class ConfigPremiumRequest(CustomModel):
    actif: bool


class ChaineYoutubeCreateRequest(CustomModel):
    nom: TexteCourt
    url_chaine: Url


class ChaineYoutubeToggleRequest(CustomModel):
    active: bool


class LancerScanYoutubeRequest(CustomModel):
    url_video_test: Optional[Url] = None
    nom_chaine_test: Optional[TexteCourt] = None
    limite_par_chaine: int = Field(default=25, ge=1, le=100)
    forcer_comparaison_cache: bool = True
