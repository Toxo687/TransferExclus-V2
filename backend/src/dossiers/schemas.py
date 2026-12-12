from typing import List

from pydantic import Field

from src.schemas import CustomModel, Identifiant, TexteCourt


class DossierCreateUpdate(CustomModel):
    nom: TexteCourt


class DossierPistesAssignRequest(CustomModel):
    entrees_ids: List[Identifiant] = Field(default_factory=list, max_length=2000)


class SynchroniserDossiersPisteRequest(CustomModel):
    dossiers_ids: List[Identifiant] = Field(default_factory=list, max_length=500)
