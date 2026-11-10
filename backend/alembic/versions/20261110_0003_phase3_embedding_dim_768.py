"""Upgrade garments.embedding from 512-d stub to 768-d SigLIP/DINOv2 vector

Revision ID: 20261110_0003
Revises: 20261110_0002
Create Date: 2026-11-10
"""

from alembic import op

revision = "20261110_0003"
down_revision = "20261110_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP INDEX IF EXISTS ix_garments_embedding_hnsw")
        op.execute(
            "ALTER TABLE garments ALTER COLUMN embedding TYPE vector(768) USING NULL"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_garments_embedding_hnsw "
            "ON garments USING hnsw (embedding vector_cosine_ops)"
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP INDEX IF EXISTS ix_garments_embedding_hnsw")
        op.execute(
            "ALTER TABLE garments ALTER COLUMN embedding TYPE vector(512) USING NULL"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_garments_embedding_hnsw "
            "ON garments USING hnsw (embedding vector_cosine_ops)"
        )
