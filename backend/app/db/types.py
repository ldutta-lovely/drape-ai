"""Cross-dialect SQLAlchemy column types (pgvector on Postgres, JSON on SQLite)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import JSON
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator


class EmbeddingVector(TypeDecorator[list[float]]):
    """Stores 768-d vectors using pgvector on PostgreSQL and JSON on SQLite."""

    impl = JSON
    cache_ok = True

    class comparator_factory(TypeDecorator.Comparator[list[float]]):
        """Expose pgvector distance operators on TypeDecorator expressions."""

        def cosine_distance(self, other: Any) -> Any:
            from pgvector.sqlalchemy import Vector
            from sqlalchemy import type_coerce

            vec_type = Vector(self.type.dim)
            return vec_type.comparator_factory(type_coerce(self.expr, vec_type)).cosine_distance(other)

    def __init__(self, dim: int = 768) -> None:
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect: Dialect) -> Any:
        if dialect.name == "postgresql":
            from pgvector.sqlalchemy import Vector

            return dialect.type_descriptor(Vector(self.dim))
        return dialect.type_descriptor(JSON())

    def process_bind_param(self, value: list[float] | None, dialect: Dialect) -> Any:
        if value is None:
            return None
        return [float(x) for x in value]

    def process_result_value(self, value: Any, dialect: Dialect) -> list[float] | None:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("[") and stripped.endswith("]"):
                inner = stripped[1:-1].strip()
                return [float(x) for x in inner.split(",") if x.strip()] if inner else []
        if hasattr(value, "to_list"):
            return [float(x) for x in value.to_list()]
        return [float(x) for x in value]
