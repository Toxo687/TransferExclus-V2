from typing import Optional

from sqlalchemy.orm import Session

from src.notifications.models import Notification

# ==========================================
# NOTIFICATIONS, EMAILS & MOTEUR PREMIUM / PARRAINAGE
# ==========================================


def creer_notification(
    db: Session,
    utilisateur_id: int,
    titre: str,
    message: str,
    lien: Optional[str] = "/bibliotheque",
):
    db.add(
        Notification(
            utilisateur_id=utilisateur_id,
            titre=titre,
            message=message,
            lien=lien,
            est_lue=False,
        )
    )
