"""Initial DrapeAI schema with pgvector support

Revision ID: 20261110_0001
Revises:
Create Date: 2026-11-10
"""

from alembic import op
import sqlalchemy as sa

from app.db.types import EmbeddingVector

revision = "20261110_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("external_auth_id", sa.String(length=255), nullable=False, unique=True),
        sa.Column("auth_provider", sa.String(length=32), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_external_auth_id", "users", ["external_auth_id"], unique=True)

    op.create_table(
        "user_consents",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("policy_version", sa.String(length=32), nullable=False),
        sa.Column("essential_processing", sa.Boolean(), nullable=False),
        sa.Column("ml_training_opt_in", sa.Boolean(), nullable=False),
        sa.Column("analytics_opt_in", sa.Boolean(), nullable=False),
        sa.Column("consented_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_user_consents_user_id", "user_consents", ["user_id"])

    op.create_table(
        "profiles",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("display_name", sa.String(length=120), nullable=True),
        sa.Column("undertone", sa.String(length=64), nullable=True),
        sa.Column("body_shape", sa.String(length=64), nullable=True),
        sa.Column("style_prefs", sa.JSON(), nullable=False),
        sa.Column("region", sa.String(length=16), nullable=False),
        sa.Column("climate_zone", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "wardrobes",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_wardrobes_user_id", "wardrobes", ["user_id"])

    op.create_table(
        "scans",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("image_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("primary_image_key", sa.String(length=512), nullable=False),
        sa.Column("macro_image_key", sa.String(length=512), nullable=True),
        sa.Column("label_image_key", sa.String(length=512), nullable=True),
        sa.Column("context", sa.JSON(), nullable=False),
        sa.Column("fast_result", sa.JSON(), nullable=True),
        sa.Column("deep_result", sa.JSON(), nullable=True),
        sa.Column("timings_ms", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("celery_task_id", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_scans_user_idempotency"),
    )
    op.create_index("ix_scans_user_id", "scans", ["user_id"])
    op.create_index("ix_scans_image_hash", "scans", ["image_hash"])
    op.create_index("ix_scans_user_created", "scans", ["user_id", "created_at"])

    op.create_table(
        "garments",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("wardrobe_id", sa.String(length=36), sa.ForeignKey("wardrobes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("scan_id", sa.String(length=36), sa.ForeignKey("scans.id", ondelete="CASCADE"), nullable=True, unique=True),
        sa.Column("image_urls", sa.JSON(), nullable=False),
        sa.Column("segmentation_mask_url", sa.String(length=512), nullable=True),
        sa.Column("garment_type", sa.String(length=64), nullable=False),
        sa.Column("cultural_category", sa.String(length=32), nullable=False),
        sa.Column("colors", sa.JSON(), nullable=False),
        sa.Column("pattern", sa.String(length=64), nullable=False),
        sa.Column("style", sa.String(length=64), nullable=False),
        sa.Column("formality", sa.String(length=64), nullable=False),
        sa.Column("season", sa.String(length=64), nullable=False),
        sa.Column("fabric_pred", sa.JSON(), nullable=False),
        sa.Column("fabric_confidence", sa.Float(), nullable=False),
        sa.Column("label_data", sa.JSON(), nullable=True),
        sa.Column("quality_scores", sa.JSON(), nullable=False),
        sa.Column("quality_confidence", sa.Float(), nullable=False),
        sa.Column("care_guidance", sa.JSON(), nullable=False),
        sa.Column("embedding", EmbeddingVector(512), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_garments_user_id", "garments", ["user_id"])
    op.create_index("ix_garments_wardrobe_id", "garments", ["wardrobe_id"])

    op.create_table(
        "outfits",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_garment_id", sa.String(length=36), sa.ForeignKey("garments.id", ondelete="CASCADE"), nullable=True),
        sa.Column("scan_id", sa.String(length=36), sa.ForeignKey("scans.id", ondelete="CASCADE"), nullable=True),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("garment_ids", sa.JSON(), nullable=False),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("explanation", sa.JSON(), nullable=False),
        sa.Column("context", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_outfits_user_id", "outfits", ["user_id"])
    op.create_index("ix_outfits_source_garment_id", "outfits", ["source_garment_id"])
    op.create_index("ix_outfits_scan_id", "outfits", ["scan_id"])

    op.create_table(
        "outfit_feedback",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("outfit_id", sa.String(length=36), sa.ForeignKey("outfits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("action", sa.String(length=24), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_outfit_feedback_user_id", "outfit_feedback", ["user_id"])
    op.create_index("ix_outfit_feedback_outfit_id", "outfit_feedback", ["outfit_id"])

    op.create_table(
        "shopping_items",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("outfit_id", sa.String(length=36), sa.ForeignKey("outfits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("garment_role", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("brand", sa.String(length=120), nullable=True),
        sa.Column("price", sa.Float(), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("affiliate_url", sa.String(length=1024), nullable=True),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_shopping_items_outfit_id", "shopping_items", ["outfit_id"])


def downgrade() -> None:
    op.drop_table("shopping_items")
    op.drop_table("outfit_feedback")
    op.drop_table("outfits")
    op.drop_table("garments")
    op.drop_table("scans")
    op.drop_table("wardrobes")
    op.drop_table("profiles")
    op.drop_table("user_consents")
    op.drop_table("users")
