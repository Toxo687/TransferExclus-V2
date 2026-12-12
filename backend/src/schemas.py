"""Modèle Pydantic de base partagé et types bornés (limite la taille des entrées : anti-DoS)."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

# Bornes volontairement plus larges que les validations métier (qui tronquent/valident ensuite) :
# elles rejettent seulement les charges utiles aberrantes avant tout traitement.
Email = Annotated[str, StringConstraints(max_length=254)]
MotDePasse = Annotated[str, StringConstraints(max_length=256)]
Pseudo = Annotated[str, StringConstraints(max_length=64)]
Code = Annotated[str, StringConstraints(max_length=64)]
Url = Annotated[str, StringConstraints(max_length=600)]
TexteCourt = Annotated[str, StringConstraints(max_length=300)]
TexteLong = Annotated[str, StringConstraints(max_length=2000)]
Identifiant = Annotated[int, Field(ge=1, le=2_147_483_647)]


class CustomModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
