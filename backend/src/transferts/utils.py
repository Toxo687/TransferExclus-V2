from datetime import datetime, timezone
from typing import Optional

from src.transferts.models import Transfert
from src.utils import normaliser_utc


def verifier_expiration_transfert(transfert: Transfert) -> Optional[str]:
    if transfert.date_expiration is not None:
        maintenant = datetime.now(timezone.utc)
        exp_utc = normaliser_utc(transfert.date_expiration)
        if exp_utc and maintenant >= exp_utc:
            return "Ce lien de transfert a expiré."

    if transfert.max_telechargements is not None:
        if transfert.telechargements >= transfert.max_telechargements:
            return "Ce lien de transfert a atteint sa limite maximale de téléchargements."

    return None
