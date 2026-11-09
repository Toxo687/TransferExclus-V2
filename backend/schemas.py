from pydantic import BaseModel
from datetime import datetime

class UtilisateurCreate(BaseModel):
    pseudo: str
    email: str
    mot_de_passe: str

class UtilisateurResponse(BaseModel):
    id: int
    pseudo: str
    email: str
    date_creation: datetime
    class Config:
        from_attributes = True

class UtilisateurLogin(BaseModel):
    email: str
    mot_de_passe: str

class PisteResponse(BaseModel):
    id: int
    nom_fichier: str
    date_ajout: datetime
    class Config:
        from_attributes = True

class EchangeResponse(BaseModel):
    id: int
    code: str
    statut: str
    class Config:
        from_attributes = True

class ChoixPiste(BaseModel):
    piste_id: int

class TransfertCreate(BaseModel):
    piste_id: int

class TransfertResponse(BaseModel):
    id: int
    code: str
    piste_id: int
    telechargements: int
    date_creation: datetime
    class Config:
        from_attributes = True