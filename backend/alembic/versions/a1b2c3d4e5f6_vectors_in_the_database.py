"""keep passage vectors in the database (pgvector)

Revision ID: a1b2c3d4e5f6
Revises: 7a6429eb0e18
"""

import sqlalchemy as sa
from alembic import op

from app.models import Vector

revision = "a1b2c3d4e5f6"
down_revision = "7a6429eb0e18"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.add_column("document_chunks", sa.Column("embedding", Vector(), nullable=True))
    # Vectors used to live elsewhere; this makes every document be indexed again.
    op.execute("UPDATE documents SET index_model = NULL")


def downgrade() -> None:
    with op.batch_alter_table("document_chunks") as batch:
        batch.drop_column("embedding")
