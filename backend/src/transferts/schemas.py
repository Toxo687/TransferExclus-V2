from datetime import datetime
from typing import Optional

from pydantic import Field

from src.schemas import CustomModel, Identifiant


class TransfertCreate(CustomModel):
    piste_id: Identifiant
    # Bornes : évite les débordements de date (timedelta) et les valeurs absurdes
    duree_heures: Optional[int] = Field(default=None, ge=0, le=24 * 365)
    max_telechargements: Optional[int] = Field(default=None, ge=0, le=100_000)


class TransfertResponse(CustomModel):
    id: int
    code: str
    piste_id: int
    telechargements: int
    date_expiration: Optional[datetime] = None
    max_telechargements: Optional[int] = None
    date_creation: datetime
