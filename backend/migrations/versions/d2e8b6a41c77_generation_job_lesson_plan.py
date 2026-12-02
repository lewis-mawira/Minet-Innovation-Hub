"""generation job lesson plan

Revision ID: d2e8b6a41c77
Revises: c7a1f0d2b9e4
"""
from alembic import op
import sqlalchemy as sa

revision = "d2e8b6a41c77"
down_revision = "c7a1f0d2b9e4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("lms_generation_jobs", sa.Column("plan", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("lms_generation_jobs", "plan")
