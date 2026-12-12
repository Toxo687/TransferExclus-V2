from datetime import datetime
from typing import Annotated, Literal, Optional

from pydantic import StringConstraints

from src.schemas import Code, CustomModel, Email, MotDePasse, Pseudo, TexteCourt, Url


class UtilisateurCreate(CustomModel):
    pseudo: Pseudo
    email: Email
    mot_de_passe: MotDePasse
    accepte_cgu: bool = False
    demande_artiste: bool = False
    lien_reseau_artiste: Optional[Url] = None
    code_parrainage: Optional[Code] = None


class UtilisateurResponse(CustomModel):
    id: int
    pseudo: str
    email: str
    date_creation: datetime


class UtilisateurLogin(CustomModel):
    email: Email
    mot_de_passe: MotDePasse


class GoogleAuthRequest(CustomModel):
    credential: Annotated[str, StringConstraints(max_length=4096)]
    pseudo_choisi: Optional[Pseudo] = None
    accepte_cgu: bool = False
    demande_artiste: bool = False
    lien_reseau_artiste: Optional[Url] = None
    code_parrainage: Optional[Code] = None


class DemandeStatutArtisteRequest(CustomModel):
    lien_reseau_artiste: Optional[Url] = None


class ModifierEmailRequest(CustomModel):
    nouvel_email: Email
    mot_de_passe_actuel: MotDePasse


class ModifierMotDePasseRequest(CustomModel):
    mot_de_passe_actuel: MotDePasse
    nouveau_mot_de_passe: MotDePasse


class VerifierEmailRequest(CustomModel):
    email: Email
    code: Code


class ConfirmerChangementEmailRequest(CustomModel):
    code: Code


class RenvoyerCodeVerificationRequest(CustomModel):
    email: Email


class DemandeResetMotDePasse(CustomModel):
    email: Email


class ConfirmerResetCode(CustomModel):
    email: Email
    code: Code
    nouveau_mot_de_passe: MotDePasse


class ConfirmerResetCleSecours(CustomModel):
    email: Email
    cle_secours: Code
    nouveau_mot_de_passe: MotDePasse


class SuppressionCompteRequest(CustomModel):
    mot_de_passe: Optional[MotDePasse] = None
    confirmation_texte: Optional[TexteCourt] = None


class MediaTokenRequest(CustomModel):
    scope: Literal["biblio", "echange", "proposition", "admin_piste"]
    resource_id: Annotated[str, StringConstraints(max_length=64)]
