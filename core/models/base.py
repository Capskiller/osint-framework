"""
Modèles de base pour la base de données OSINT
"""
from datetime import datetime
from typing import Any, Dict, Optional
from sqlalchemy import DateTime, String, Text, JSON, Boolean, Integer
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.sql import func


class Base(AsyncAttrs, DeclarativeBase):
    """Classe de base pour tous les modèles SQLAlchemy"""

    # Colonnes communes à tous les modèles
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )

    def to_dict(self) -> Dict[str, Any]:
        """Convertit le modèle en dictionnaire"""
        return {
            column.name: getattr(self, column.name)
            for column in self.__table__.columns
        }


class TimestampedModel(Base):
    """Modèle abstrait avec gestion des timestamps"""

    __abstract__ = True

    # Métadonnées de tracking
    created_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    updated_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class SoftDeleteModel(TimestampedModel):
    """Modèle avec soft delete (suppression logique)"""

    __abstract__ = True

    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    def soft_delete(self, deleted_by: Optional[str] = None) -> None:
        """Effectue une suppression logique"""
        self.is_deleted = True
        self.deleted_at = datetime.utcnow()
        self.deleted_by = deleted_by


class AuditModel(SoftDeleteModel):
    """Modèle avec audit complet"""

    __abstract__ = True

    # Métadonnées d'audit
    source_ip: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)  # IPv6 support
    user_agent: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    session_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Données étendues en JSON
    metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)

    def add_metadata(self, key: str, value: Any) -> None:
        """Ajoute des métadonnées"""
        if self.metadata is None:
            self.metadata = {}
        self.metadata[key] = value