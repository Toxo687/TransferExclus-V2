"""Confirmation obligatoire de l'email à l'inscription.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-13

Les comptes existants gardent verification_email_requise = false : seuls les comptes créés
par email + mot de passe après cette version doivent confirmer leur adresse.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _colonnes() -> list[sa.Column]:
    return [
        sa.Column("verification_email_requise", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("code_verification_hash", sa.String(length=255), nullable=True),
        sa.Column("expiration_verification", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verification_tentatives", sa.Integer(), server_default="0", nullable=False),
    ]


def _colonnes_existantes() -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns("utilisateurs")}


def upgrade() -> None:
    existantes = _colonnes_existantes()  # idempotent : une base déjà à jour n'est pas modifiée
    for colonne in _colonnes():
        if colonne.name not in existantes:
            op.add_column("utilisateurs", colonne)


def downgrade() -> None:
    existantes = _colonnes_existantes()
    for colonne in reversed(_colonnes()):
        if colonne.name in existantes:
            op.drop_column("utilisateurs", colonne.name)
