"""Website requests stay new until staff review them."""

import sqlalchemy as sa
from alembic import op

revision = "b7e2c4a91f30"
down_revision = "9af5327ce221"


def upgrade() -> None:
    with op.batch_alter_table("enquiry") as batch:
        batch.add_column(sa.Column("reviewed_at", sa.DateTime, nullable=True))
        batch.add_column(sa.Column("reviewed_by", sa.String(80), nullable=False, server_default=""))


def downgrade() -> None:
    with op.batch_alter_table("enquiry") as batch:
        batch.drop_column("reviewed_by")
        batch.drop_column("reviewed_at")
