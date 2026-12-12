from typing import Optional

from src.schemas import CustomModel, Identifiant, TexteCourt, TexteLong


class EchangeCreate(CustomModel):
    nom: Optional[TexteCourt] = None


class EchangeResponse(CustomModel):
    id: int
    code: str
    nom: Optional[str] = None
    statut: str


class ChoixPiste(CustomModel):
    piste_id: Identifiant


class MessageEchangeCreate(CustomModel):
    contenu: TexteLong
