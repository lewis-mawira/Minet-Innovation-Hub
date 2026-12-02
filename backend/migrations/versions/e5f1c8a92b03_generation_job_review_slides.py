"""generation job review slides

Revision ID: e5f1c8a92b03
Revises: d2e8b6a41c77
"""
from alembic import op
import sqlalchemy as sa

revision = "e5f1c8a92b03"
down_revision = "d2e8b6a41c77"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("lms_generation_jobs", sa.Column("review", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("lms_generation_jobs", "review")
