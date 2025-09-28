"""
Modèles pour les données OSINT
"""
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from sqlalchemy import (
    String, Text, JSON, Boolean, Integer, ForeignKey,
    DateTime, Float, Enum as SQLEnum, Index
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .base import Base, AuditModel


class InvestigationStatus(str, Enum):
    """Statuts d'investigation OSINT"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    PAUSED = "paused"


class TargetType(str, Enum):
    """Types de cibles OSINT"""
    DOMAIN = "domain"
    IP = "ip"
    EMAIL = "email"
    USERNAME = "username"
    PHONE = "phone"
    COMPANY = "company"
    PERSON = "person"
    URL = "url"
    HASH = "hash"
    CRYPTOCURRENCY = "cryptocurrency"


class ModuleStatus(str, Enum):
    """Statuts des modules OSINT"""
    ACTIVE = "active"
    INACTIVE = "inactive"
    ERROR = "error"
    MAINTENANCE = "maintenance"


class DataClassification(str, Enum):
    """Classification des données collectées"""
    PUBLIC = "public"
    SENSITIVE = "sensitive"
    CONFIDENTIAL = "confidential"
    RESTRICTED = "restricted"


class Investigation(AuditModel):
    """Investigation OSINT principale"""

    __tablename__ = "investigations"

    # Informations de base
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[InvestigationStatus] = mapped_column(
        SQLEnum(InvestigationStatus),
        default=InvestigationStatus.PENDING,
        nullable=False
    )

    # Configuration
    config: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    priority: Mapped[int] = mapped_column(Integer, default=5, nullable=False)  # 1-10

    # Temporalité
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    estimated_duration: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # minutes

    # Métriques
    total_targets: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_targets: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_targets: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Relations
    targets: Mapped[List["Target"]] = relationship("Target", back_populates="investigation")
    results: Mapped[List["OSINTResult"]] = relationship("OSINTResult", back_populates="investigation")

    # Index pour les requêtes fréquentes
    __table_args__ = (
        Index('ix_investigations_status_created', 'status', 'created_at'),
        Index('ix_investigations_priority_status', 'priority', 'status'),
    )

    @property
    def progress_percentage(self) -> float:
        """Calcule le pourcentage de progression"""
        if self.total_targets == 0:
            return 0.0
        return (self.completed_targets / self.total_targets) * 100


class Target(AuditModel):
    """Cible d'investigation OSINT"""

    __tablename__ = "targets"

    # Informations de base
    value: Mapped[str] = mapped_column(String(500), nullable=False)
    target_type: Mapped[TargetType] = mapped_column(SQLEnum(TargetType), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Classification et sécurité
    classification: Mapped[DataClassification] = mapped_column(
        SQLEnum(DataClassification),
        default=DataClassification.PUBLIC,
        nullable=False
    )
    tags: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)

    # Relations
    investigation_id: Mapped[int] = mapped_column(ForeignKey("investigations.id"), nullable=False)
    investigation: Mapped["Investigation"] = relationship("Investigation", back_populates="targets")
    results: Mapped[List["OSINTResult"]] = relationship("OSINTResult", back_populates="target")

    # Métriques
    scan_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_scanned: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Index
    __table_args__ = (
        Index('ix_targets_value_type', 'value', 'target_type'),
        Index('ix_targets_investigation_status', 'investigation_id', 'classification'),
    )


class OSINTModule(Base):
    """Configuration des modules OSINT"""

    __tablename__ = "osint_modules"

    # Informations de base
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    version: Mapped[str] = mapped_column(String(50), nullable=False)

    # Configuration technique
    docker_image: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[ModuleStatus] = mapped_column(
        SQLEnum(ModuleStatus),
        default=ModuleStatus.ACTIVE,
        nullable=False
    )

    # Capacités
    supported_target_types: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    required_config: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    optional_config: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    # Limitations et quotas
    rate_limit_per_hour: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    daily_quota: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    requires_api_key: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Métriques d'utilisation
    total_executions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    successful_executions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_executions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    average_execution_time: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Relations
    results: Mapped[List["OSINTResult"]] = relationship("OSINTResult", back_populates="module")

    @property
    def success_rate(self) -> float:
        """Calcule le taux de succès du module"""
        if self.total_executions == 0:
            return 0.0
        return (self.successful_executions / self.total_executions) * 100


class OSINTResult(AuditModel):
    """Résultats d'analyse OSINT"""

    __tablename__ = "osint_results"

    # Relations
    investigation_id: Mapped[int] = mapped_column(ForeignKey("investigations.id"), nullable=False)
    target_id: Mapped[int] = mapped_column(ForeignKey("targets.id"), nullable=False)
    module_id: Mapped[int] = mapped_column(ForeignKey("osint_modules.id"), nullable=False)

    investigation: Mapped["Investigation"] = relationship("Investigation", back_populates="results")
    target: Mapped["Target"] = relationship("Target", back_populates="results")
    module: Mapped["OSINTModule"] = relationship("OSINTModule", back_populates="results")

    # Données du résultat
    data: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    raw_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # Données brutes

    # Statut et métriques
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    execution_time: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # secondes

    # Classification et enrichissement
    confidence_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 0-1
    relevance_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # 0-1
    tags: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)

    # Sécurité
    contains_pii: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    data_classification: Mapped[DataClassification] = mapped_column(
        SQLEnum(DataClassification),
        default=DataClassification.PUBLIC,
        nullable=False
    )

    # Hash pour éviter les doublons
    result_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    # Index pour les performances
    __table_args__ = (
        Index('ix_results_investigation_target', 'investigation_id', 'target_id'),
        Index('ix_results_module_success', 'module_id', 'success'),
        Index('ix_results_hash', 'result_hash'),
        Index('ix_results_classification', 'data_classification'),
    )


class APIKey(AuditModel):
    """Gestion des clés API pour les modules OSINT"""

    __tablename__ = "api_keys"

    # Informations de base
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    service: Mapped[str] = mapped_column(String(100), nullable=False)  # GitHub, Shodan, etc.

    # Clé chiffrée
    encrypted_key: Mapped[str] = mapped_column(Text, nullable=False)
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    # Configuration
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    quota_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    quota_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    quota_reset_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Rotation
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    @property
    def quota_remaining(self) -> Optional[int]:
        """Calcule le quota restant"""
        if self.quota_limit is None:
            return None
        return max(0, self.quota_limit - self.quota_used)

    @property
    def is_quota_exceeded(self) -> bool:
        """Vérifie si le quota est dépassé"""
        if self.quota_limit is None:
            return False
        return self.quota_used >= self.quota_limit