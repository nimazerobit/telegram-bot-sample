"""Preserve user data and add localized preferences, access control, and feedback."""

import sqlalchemy as sa
from alembic import op

revision = "0002_template"
down_revision = "0001_legacy_users"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("UPDATE users SET language = 'fa' WHERE language IS NULL OR language = ''"))
    op.execute(sa.text("UPDATE users SET is_blocked = 1 WHERE is_blocked NOT IN (0, 1)"))
    postgres = op.get_bind().dialect.name == "postgresql"
    with op.batch_alter_table("users") as batch:
        if postgres:
            batch.alter_column(
                "telegram_id",
                existing_type=sa.Integer(),
                type_=sa.BigInteger(),
                existing_nullable=False,
                server_default=None,
            )
        batch.alter_column("language", existing_type=sa.String(), nullable=False)
        for column in ("joined_at", "last_seen_at"):
            batch.alter_column(column, existing_type=sa.DateTime(), server_default=sa.func.now())
        batch.alter_column(
            "is_blocked",
            existing_type=sa.Integer(),
            type_=sa.Boolean(),
            server_default=sa.false(),
            postgresql_using="is_blocked <> 0",
        )
    op.create_index("ix_users_language", "users", ["language"])
    op.create_table(
        "feedback",
        sa.Column("request_id", sa.String(32), primary_key=True),
        sa.Column(
            "telegram_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            sa.ForeignKey("users.telegram_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_feedback_telegram_id", "feedback", ["telegram_id"])


def downgrade() -> None:
    raise RuntimeError(
        "This revision stores feedback and 64-bit IDs. Restore from a backup to revert it."
    )
