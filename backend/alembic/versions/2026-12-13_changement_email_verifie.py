"""Changement d'email confirmé par un code envoyé à la nouvelle adresse.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _colonnes() -> list[sa.Column]:
    return [
        sa.Column("email_en_attente", sa.String(length=100), nullable=True),
        sa.Column("code_changement_email_hash", sa.String(length=255), nullable=True),
        sa.Column("expiration_changement_email", sa.DateTime(timezone=True), nullable=True),
        sa.Column("changement_email_tentatives", sa.Integer(), server_default="0", nullable=False),
    ]


def _colonnes_existantes() -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns("utilisateurs")}


def upgrade() -> None:
    existantes = _colonnes_existantes()  # idempotent
    for colonne in _colonnes():
        if colonne.name not in existantes:
            op.add_column("utilisateurs", colonne)


def downgrade() -> None:
    existantes = _colonnes_existantes()
    for colonne in reversed(_colonnes()):
        if colonne.name in existantes:
            op.drop_column("utilisateurs", colonne.name)
