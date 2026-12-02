"""course narrator voice

Revision ID: c7a1f0d2b9e4
Revises: b4d45e906198
"""
from alembic import op
import sqlalchemy as sa

revision = "c7a1f0d2b9e4"
down_revision = "b4d45e906198"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("lms_courses", sa.Column("narrator_voice", sa.String(length=40), nullable=True))


def downgrade() -> None:
    op.drop_column("lms_courses", "narrator_voice")
