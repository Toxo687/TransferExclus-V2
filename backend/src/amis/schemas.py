from typing import Optional

from src.schemas import Code, CustomModel, Identifiant, Pseudo, TexteCourt, TexteLong


class DemandeAmiRequest(CustomModel):
    cible_utilisateur_id: Optional[Identifiant] = None
    cible_pseudo: Optional[Pseudo] = None
    code_invitation: Optional[Code] = None
    message_accroche: Optional[TexteLong] = None


class MessageAmiCreate(CustomModel):
    contenu: TexteLong


class ActionSalleAmiRequest(CustomModel):
    nom: Optional[TexteCourt] = None
    texte: Optional[TexteLong] = None


class ActionTransfertAmiRequest(CustomModel):
    piste_id: Identifiant
    usage_unique: bool = False
    texte: Optional[TexteLong] = None


class InteretPisteAmiRequest(CustomModel):
    cible_utilisateur_id: Identifiant
    fichier_id: Identifiant
    message_accroche: Optional[TexteLong] = None
