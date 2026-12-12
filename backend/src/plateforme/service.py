from sqlalchemy.orm import Session

from src.plateforme.models import ParametreSite


def est_premium_actif_plateforme(db: Session) -> bool:
    """
    Retourne True si les fonctionnalités Premium sont actives sur la plateforme.
    Par défaut True tant que l'administrateur n'a pas activé le mode « 100 % gratuit / Premium masqué ».
    """
    try:
        param = db.query(ParametreSite).filter(ParametreSite.cle == "premium_actif").first()
        if not param:
            return True
        return str(param.valeur).strip().lower() not in ("0", "false", "non", "off")
    except Exception:
        return True


def definir_premium_actif_plateforme(db: Session, actif: bool) -> bool:
    val = "true" if actif else "false"
    param = db.query(ParametreSite).filter(ParametreSite.cle == "premium_actif").first()
    if param:
        param.valeur = val
    else:
        db.add(ParametreSite(cle="premium_actif", valeur=val))
    db.flush()
    return bool(actif)
