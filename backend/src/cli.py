"""Commandes d'administration : python -m src.cli <commande>."""

import argparse
import sys

from sqlalchemy import func

import src.models  # noqa: F401
from src.database import SessionLocal
from src.migrations_runner import appliquer_migrations
from src.tasks import executer_maintenance
from src.utilisateurs.models import Utilisateur


def _definir_admin(email: str, actif: bool) -> int:
    db = SessionLocal()
    try:
        user = db.query(Utilisateur).filter(func.lower(Utilisateur.email) == email.strip().lower()).first()
        if not user or user.est_invite:
            print(f"Aucun compte membre trouvé pour {email}.", file=sys.stderr)
            return 1
        user.est_admin = actif
        if actif:
            user.est_premium = True
            user.premium_permanent = True
        # Révoque les sessions en cours pour appliquer immédiatement le nouveau rôle
        user.token_version = int(user.token_version or 1) + 1
        db.commit()
        print(f"{user.pseudo} ({user.email}) : administrateur = {actif}.")
        return 0
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.cli", description="Administration TrackDeck")
    sub = parser.add_subparsers(dest="commande", required=True)
    sub.add_parser("migrer", help="Applique les migrations Alembic (upgrade head)")
    sub.add_parser("maintenance", help="Exécute immédiatement les purges planifiées")
    p = sub.add_parser("promouvoir-admin", help="Donne le rôle Administrateur à un compte existant")
    p.add_argument("email")
    p = sub.add_parser("revoquer-admin", help="Retire le rôle Administrateur")
    p.add_argument("email")
    args = parser.parse_args(argv)

    if args.commande == "migrer":
        appliquer_migrations()
        return 0
    if args.commande == "maintenance":
        executer_maintenance()
        return 0
    if args.commande == "promouvoir-admin":
        return _definir_admin(args.email, True)
    if args.commande == "revoquer-admin":
        return _definir_admin(args.email, False)
    return 1


if __name__ == "__main__":
    sys.exit(main())
