from pydantic import BaseModel
from datetime import datetime
from typing import Optional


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


class ModifierEmailRequest(BaseModel):
    nouvel_email: str
    mot_de_passe_actuel: str


class ModifierMotDePasseRequest(BaseModel):
    mot_de_passe_actuel: str
    nouveau_mot_de_passe: str


class DemandeResetMotDePasse(BaseModel):
    email: str


class ConfirmerResetCode(BaseModel):
    email: str
    code: str
    nouveau_mot_de_passe: str


class ConfirmerResetCleSecours(BaseModel):
    email: str
    cle_secours: str
    nouveau_mot_de_passe: str


class ReglagesBibliothequeRequest(BaseModel):
    bibliotheque_publique: bool


class VisibilitePisteRequest(BaseModel):
    visibilite: str  # 'publique_echangeable' | 'cachee' | 'visible_non_echangeable'


class PisteResponse(BaseModel):
    id: int  # ID de la ligne bibliotheque du DJ
    fichier_id: int  # ID unique du fichier physique (fichiers_audio.id)
    nom_fichier: str
    taille_mo: float = 0.0
    visibilite: str = "publique_echangeable"
    est_public: bool = True
    echange_autorise: bool = True
    date_ajout: datetime

    class Config:
        from_attributes = True


class EchangeCreate(BaseModel):
    nom: Optional[str] = None


class EchangeResponse(BaseModel):
    id: int
    code: str
    nom: Optional[str] = None
    statut: str

    class Config:
        from_attributes = True


class ChoixPiste(BaseModel):
    piste_id: int  # Accepte l'ID bibliotheque du DJ (ou fichier_id)


class TransfertCreate(BaseModel):
    piste_id: int  # Accepte l'ID bibliotheque du DJ (ou fichier_id)
    duree_heures: Optional[int] = None
    max_telechargements: Optional[int] = None


class TransfertResponse(BaseModel):
    id: int
    code: str
    piste_id: int
    telechargements: int
    date_expiration: Optional[datetime] = None
    max_telechargements: Optional[int] = None
    date_creation: datetime

    class Config:
        from_attributes = True


class QueteCreate(BaseModel):
    titre_recherche: str
    lien_tiktok: Optional[str] = None
    description: Optional[str] = None


class FinaliserQueteAutoRequest(BaseModel):
    proposition_id: int
    jeton_validation: str
    piste_recompense_id: int
