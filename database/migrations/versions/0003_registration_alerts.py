"""Persist each administrator's registration alert preference."""

import sqlalchemy as sa
from alembic import op

revision = "0003_registration_alerts"
down_revision = "0002_template"


def upgrade() -> None:
    op.create_table(
        "registration_alerts",
        sa.Column(
            "admin_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            primary_key=True,
            autoincrement=False,
        ),
    )


def downgrade() -> None:
    op.drop_table("registration_alerts")
