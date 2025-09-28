"""
Middlewares pour l'API Gateway OSINT
"""
from .auth import AuthenticationMiddleware, JWTManager, jwt_manager
from .rate_limit import RateLimitMiddleware, adaptive_limiter
from .logging import LoggingMiddleware, structured_logger
from .error_handling import (
    ErrorHandlingMiddleware,
    BaseAPIException,
    ValidationError,
    DatabaseError,
    ExternalAPIError,
    RateLimitError,
    AuthenticationError,
    AuthorizationError,
    ModuleExecutionError,
    InvestigationError,
)

__all__ = [
    # Middlewares
    "AuthenticationMiddleware",
    "RateLimitMiddleware",
    "LoggingMiddleware",
    "ErrorHandlingMiddleware",
    # Gestionnaires
    "JWTManager",
    "jwt_manager",
    "adaptive_limiter",
    "structured_logger",
    # Exceptions
    "BaseAPIException",
    "ValidationError",
    "DatabaseError",
    "ExternalAPIError",
    "RateLimitError",
    "AuthenticationError",
    "AuthorizationError",
    "ModuleExecutionError",
    "InvestigationError",
]