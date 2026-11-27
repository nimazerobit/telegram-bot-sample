"""Baseline for fresh installs and the original unversioned users table."""

import sqlalchemy as sa
from alembic import op

revision = "0001_legacy_users"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if inspector.has_table("users"):
        columns = {column["name"] for column in inspector.get_columns("users")}
        expected = {
            "telegram_id",
            "username",
            "first_name",
            "language",
            "joined_at",
            "last_seen_at",
            "is_blocked",
        }
        primary_key = inspector.get_pk_constraint("users").get("constrained_columns")
        if columns != expected or primary_key != ["telegram_id"]:
            raise RuntimeError(
                "Unversioned users table does not match the original template schema"
            )
        return

    op.create_table(
        "users",
        sa.Column("telegram_id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("username", sa.String()),
        sa.Column("first_name", sa.String(), nullable=False),
        sa.Column("language", sa.String()),
        sa.Column("joined_at", sa.DateTime(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(), nullable=False),
        sa.Column("is_blocked", sa.Integer(), nullable=False),
    )


def downgrade() -> None:
    raise RuntimeError(
        "The baseline may contain pre-existing user data. Restore from a backup to revert it."
    )
