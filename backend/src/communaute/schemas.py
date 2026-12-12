from typing import Optional

from src.schemas import Code, CustomModel, Identifiant, TexteCourt, TexteLong, Url


class QueteCreate(CustomModel):
    titre_recherche: TexteCourt
    lien_tiktok: Optional[Url] = None
    description: Optional[TexteLong] = None


class FinaliserQueteAutoRequest(CustomModel):
    proposition_id: Identifiant
    jeton_validation: Code
    piste_recompense_id: Identifiant
