"""Add wardrobe ownership flags, notes, and pgvector HNSW index

Revision ID: 20261110_0002
Revises: 20261110_0001
Create Date: 2026-11-10
"""

from alembic import op
import sqlalchemy as sa

revision = "20261110_0002"
down_revision = "20261110_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "garments",
        sa.Column("is_in_wardrobe", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("garments", sa.Column("notes", sa.Text(), nullable=True))
    op.create_index("ix_garments_is_in_wardrobe", "garments", ["is_in_wardrobe"])
    op.create_index("ix_garments_user_wardrobe", "garments", ["user_id", "is_in_wardrobe"])

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_garments_embedding_hnsw "
            "ON garments USING hnsw (embedding vector_cosine_ops)"
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP INDEX IF EXISTS ix_garments_embedding_hnsw")

    op.drop_index("ix_garments_user_wardrobe", table_name="garments")
    op.drop_index("ix_garments_is_in_wardrobe", table_name="garments")
    op.drop_column("garments", "notes")
    op.drop_column("garments", "is_in_wardrobe")
