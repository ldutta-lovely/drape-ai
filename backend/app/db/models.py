"""SQLAlchemy 2 ORM models for DrapeAI."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import EmbeddingVector


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    external_auth_id: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    auth_provider: Mapped[str] = mapped_column(String(32), nullable=False, default="dev")
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    consents: Mapped[list["UserConsent"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    profile: Mapped["Profile | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan", passive_deletes=True
    )
    wardrobes: Mapped[list["Wardrobe"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    scans: Mapped[list["Scan"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    garments: Mapped[list["Garment"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    outfits: Mapped[list["Outfit"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    feedback: Mapped[list["OutfitFeedback"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


class UserConsent(Base):
    __tablename__ = "user_consents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False, default="2026-11-v1")
    essential_processing: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    ml_training_opt_in: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    analytics_opt_in: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    consented_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="consents")


class Profile(Base):
    __tablename__ = "profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    display_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    undertone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    body_shape: Mapped[str | None] = mapped_column(String(64), nullable=True)
    style_prefs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    region: Mapped[str] = mapped_column(String(16), default="IN", nullable=False)
    climate_zone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="profile")


class Wardrobe(Base):
    __tablename__ = "wardrobes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), default="My Wardrobe", nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="wardrobes")
    garments: Mapped[list["Garment"]] = relationship(back_populates="wardrobe")


class Scan(Base):
    __tablename__ = "scans"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_scans_user_idempotency"),
        Index("ix_scans_user_created", "user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    image_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    primary_image_key: Mapped[str] = mapped_column(String(512), nullable=False)
    macro_image_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    label_image_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    context: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    fast_result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    deep_result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    timings_ms: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    celery_task_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="scans")
    garment: Mapped["Garment | None"] = relationship(back_populates="scan", uselist=False, cascade="all, delete-orphan")
    outfits: Mapped[list["Outfit"]] = relationship(back_populates="scan", cascade="all, delete-orphan")


class Garment(Base):
    __tablename__ = "garments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    wardrobe_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("wardrobes.id", ondelete="SET NULL"), index=True, nullable=True
    )
    is_in_wardrobe: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    scan_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("scans.id", ondelete="CASCADE"), unique=True, nullable=True
    )
    image_urls: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    segmentation_mask_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    garment_type: Mapped[str] = mapped_column(String(64), nullable=False)
    cultural_category: Mapped[str] = mapped_column(String(32), default="global", nullable=False)
    colors: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    pattern: Mapped[str] = mapped_column(String(64), default="solid", nullable=False)
    style: Mapped[str] = mapped_column(String(64), default="casual", nullable=False)
    formality: Mapped[str] = mapped_column(String(64), default="smart_casual", nullable=False)
    season: Mapped[str] = mapped_column(String(64), default="all_season", nullable=False)
    fabric_pred: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    fabric_confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    label_data: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    quality_scores: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    quality_confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    care_guidance: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(EmbeddingVector(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="garments")
    wardrobe: Mapped["Wardrobe | None"] = relationship(back_populates="garments")
    scan: Mapped["Scan | None"] = relationship(back_populates="garment")
    outfits: Mapped[list["Outfit"]] = relationship(back_populates="source_garment", cascade="all, delete-orphan")


class Outfit(Base):
    __tablename__ = "outfits"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    source_garment_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("garments.id", ondelete="CASCADE"), index=True, nullable=True
    )
    scan_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("scans.id", ondelete="CASCADE"), index=True, nullable=True
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    garment_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    explanation: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    context: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="outfits")
    source_garment: Mapped["Garment | None"] = relationship(back_populates="outfits")
    scan: Mapped["Scan | None"] = relationship(back_populates="outfits")
    feedback: Mapped[list["OutfitFeedback"]] = relationship(back_populates="outfit", cascade="all, delete-orphan")
    shopping_items: Mapped[list["ShoppingItem"]] = relationship(back_populates="outfit", cascade="all, delete-orphan")


class OutfitFeedback(Base):
    __tablename__ = "outfit_feedback"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    outfit_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("outfits.id", ondelete="CASCADE"), index=True, nullable=False
    )
    action: Mapped[str] = mapped_column(String(24), nullable=False)  # like | dislike | save | wear
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="feedback")
    outfit: Mapped["Outfit"] = relationship(back_populates="feedback")


class ShoppingItem(Base):
    __tablename__ = "shopping_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    outfit_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("outfits.id", ondelete="CASCADE"), index=True, nullable=False
    )
    garment_role: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(120), nullable=True)
    price: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    affiliate_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    source: Mapped[str] = mapped_column(String(64), default="catalog", nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    outfit: Mapped["Outfit"] = relationship(back_populates="shopping_items")
