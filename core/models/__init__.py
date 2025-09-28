"""
Modèles de données pour le framework OSINT
"""
from .base import Base, TimestampedModel, SoftDeleteModel, AuditModel
from .osint import (
    Investigation,
    Target,
    OSINTModule,
    OSINTResult,
    APIKey,
    InvestigationStatus,
    TargetType,
    ModuleStatus,
    DataClassification,
)

__all__ = [
    # Base models
    "Base",
    "TimestampedModel",
    "SoftDeleteModel",
    "AuditModel",
    # OSINT models
    "Investigation",
    "Target",
    "OSINTModule",
    "OSINTResult",
    "APIKey",
    # Enums
    "InvestigationStatus",
    "TargetType",
    "ModuleStatus",
    "DataClassification",
]