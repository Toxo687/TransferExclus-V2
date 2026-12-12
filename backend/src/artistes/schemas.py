from typing import List, Optional

from pydantic import Field

from src.schemas import CustomModel, Identifiant, Pseudo, TexteCourt


class StatutDedicacesRequest(CustomModel):
    dedicaces_ouvertes: bool
    message_dedicaces: Optional[TexteCourt] = None


class AjouterCercleProcheRequest(CustomModel):
    pseudo: Pseudo


class LivrerDepuisCoffreArtisteRequest(CustomModel):
    fichier_id: Identifiant
    pseudos_destinataires: List[Pseudo] = Field(default_factory=list, max_length=100)
    creer_lien_externe: bool = False
    nom_destinataire_lien: Optional[TexteCourt] = None
    lien_usage_unique: bool = True
    autoriser_depot_seul: bool = False
    verrouiller_ecoute_seule: bool = False


class VerrouillageArtisteRequest(CustomModel):
    verrouille: bool
