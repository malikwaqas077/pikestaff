"""Keep original enquiries and completed job measurements."""

import sqlalchemy as sa
from alembic import op

revision = "9af5327ce221"
down_revision = "ddf9b4a41dcb"


def upgrade() -> None:
    op.create_table(
        "enquiry",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("quote_id", sa.Integer, sa.ForeignKey("quote.id"), unique=True),
    )
    op.create_table(
        "job_actual", sa.Column("quote_id", sa.Integer, sa.ForeignKey("quote.id"), primary_key=True), sa.Column("values_json", sa.JSON, nullable=False)
    )


def downgrade() -> None:
    op.drop_table("job_actual")
    op.drop_table("enquiry")
