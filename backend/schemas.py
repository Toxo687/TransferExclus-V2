from pydantic import BaseModel
from datetime import datetime

# Ce qu'on EXIGE de recevoir du frontend pour une inscription
class UtilisateurCreate(BaseModel):
    pseudo: str
    email: str
    mot_de_passe: str

# Ce qu'on AUTORISE à renvoyer au frontend (pas de mot de passe !)
class UtilisateurResponse(BaseModel):
    id: int
    pseudo: str
    email: str
    date_creation: datetime

    # Cette ligne permet à Pydantic de lire les données de SQLAlchemy
    class Config:
        from_attributes = True
        
# Ce qu'on EXIGE de recevoir pour une connexion
class UtilisateurLogin(BaseModel):
    email: str
    mot_de_passe: str