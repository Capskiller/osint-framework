"""
Middleware de gestion d'erreurs pour l'API Gateway
"""
import traceback
from datetime import datetime
from typing import Dict, Any, Optional
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import structlog

from core.config import settings
from .logging import structured_logger

logger = structlog.get_logger(__name__)


class ErrorHandlingMiddleware(BaseHTTPMiddleware):
    """Middleware pour la gestion centralisée des erreurs"""

    def __init__(self, app):
        super().__init__(app)
        self.include_traceback = settings.debug

    async def dispatch(self, request: Request, call_next):
        """Traitement des erreurs"""
        try:
            response = await call_next(request)
            return response

        except HTTPException as e:
            # Gestion des erreurs HTTP explicites
            return await self._handle_http_exception(request, e)

        except ValidationError as e:
            # Erreurs de validation Pydantic
            return await self._handle_validation_error(request, e)

        except DatabaseError as e:
            # Erreurs de base de données
            return await self._handle_database_error(request, e)

        except ExternalAPIError as e:
            # Erreurs d'APIs externes
            return await self._handle_external_api_error(request, e)

        except RateLimitError as e:
            # Erreurs de rate limiting
            return await self._handle_rate_limit_error(request, e)

        except AuthenticationError as e:
            # Erreurs d'authentification
            return await self._handle_authentication_error(request, e)

        except AuthorizationError as e:
            # Erreurs d'autorisation
            return await self._handle_authorization_error(request, e)

        except Exception as e:
            # Erreurs non gérées
            return await self._handle_unexpected_error(request, e)

    async def _handle_http_exception(self, request: Request, exc: HTTPException) -> JSONResponse:
        """Gestion des erreurs HTTP explicites"""
        correlation_id = getattr(request.state, "correlation_id", "unknown")

        error_response = {
            "error": {
                "type": "http_error",
                "code": exc.status_code,
                "message": exc.detail,
                "timestamp": datetime.utcnow().isoformat(),
                "correlation_id": correlation_id
            }
        }

        # Log selon le niveau d'erreur
        if exc.status_code >= 500:
            logger.error("Erreur HTTP serveur", status_code=exc.status_code, message=exc.detail)
        elif exc.status_code >= 400:
            logger.warning("Erreur HTTP client", status_code=exc.status_code, message=exc.detail)

        return JSONResponse(
            status_code=exc.status_code,
            content=error_response,
            headers=getattr(exc, "headers", None)
        )

    async def _handle_validation_error(self, request: Request, exc) -> JSONResponse:
        """Gestion des erreurs de validation"""
        correlation_id = getattr(request.state, "correlation_id", "unknown")

        # Extraction des détails de validation
        validation_errors = []
        if hasattr(exc, "errors"):
            for error in exc.errors():
                validation_errors.append({
                    "field": ".".join(str(x) for x in error.get("loc", [])),
                    "message": error.get("msg", "Erreur de validation"),
                    "type": error.get("type", "validation_error")
                })

        error_response = {
            "error": {
                "type": "validation_error",
                "code": 422,
                "message": "Erreur de validation des données",
                "details": validation_errors,
                "timestamp": datetime.utcnow().isoformat(),
                "correlation_id": correlation_id
            }
        }

        logger.warning("Erreur de validation", validation_errors=validation_errors)

        return JSONResponse(
            status_code=422,
            content=error_response
        )

    async def _handle_database_error(self, request: Request, exc) -> JSONResponse:
        """Gestion des erreurs de base de données"""
        correlation_id = getattr(request.state, "correlation_id", "unknown")

        # Log détaillé pour les administrateurs
        logger.error(
            "Erreur de base de données",
            error=str(exc),
            correlation_id=correlation_id,
            exc_info=True
        )

        # Log de sécurité si nécessaire
        await structured_logger.log_security_event(
            event_type="database_error",
            severity="medium",
            details={
                "error_type": type(exc).__name__,
                "correlation_id": correlation_id
            },
            client_ip=self._get_client_ip(request)
        )

        error_response = {
            "error": {
                "type": "database_error",
                "code": 503,
                "message": "Erreur temporaire de la base de données",
                "timestamp": datetime.utcnow().isoformat(),
                "correlation_id": correlation_id
            }
        }

        if self.include_traceback:
            error_response["error"]["debug"] = str(exc)

        return JSONResponse(
            status_code=503,
            content=error_response
        )

    async def _handle_external_api_error(self, request: Request, exc) -> JSONResponse:
        """Gestion des erreurs d'APIs externes"""
        correlation_id = getattr(request.state, "correlation_id", "unknown")

        logger.warning(
            "Erreur API externe",
            api_name=getattr(exc, "api_name", "unknown"),
            error=str(exc),
            correlation_id=correlation_id
        )

        error_response = {
            "error": {
                "type": "external_api_error",
                "code": 502,
                "message": "Service externe temporairement indisponible",
                "timestamp": datetime.utcnow().isoformat(),
                "correlation_id": correlation_id
            }
        }

        if hasattr(exc, "api_name"):
            error_response["error"]["service"] = exc.api_name

        return JSONResponse(
            status_code=502,
            content=error_response
        )

    async def _handle_rate_limit_error(self, request: Request, exc) -> JSONResponse:
        """Gestion des erreurs de rate limiting"""
        correlation_id = getattr(request.state, "correlation_id", "unknown")

        logger.warning(
            "Rate limit dépassé",
            client_ip=self._get_client_ip(request),
            correlation_id=correlation_id
        )

        error_response = {
            "error": {
                "type": "rate_limit_error",
                "code": 429,
                "message": "Trop de requêtes. Veuillez réessayer plus tard.",
                "timestamp": datetime.utcnow().isoformat(),
                "correlation_id": correlation_id
            }
        }

        if hasattr(exc, "retry_after"):
            error_response["error"]["retry_after"] = exc.retry_after

        return JSONResponse(
            status_code=429,
            content=error_response,
            headers={"Retry-After": str(getattr(exc, "retry_after", 60))}
        )

    async def _handle_authentication_error(self, request: Request, exc) -> JSONResponse:
        """Gestion des erreurs d'authentification"""
        correlation_id = getattr(request.state, "correlation_id", "unknown")

        # Log de sécurité
        await structured_logger.log_security_event(
            event_type="authentication_failure",
            severity="medium",
            details={
                "reason": str(exc),
                "endpoint": request.url.path,
                "correlation_id": correlation_id
            },
            client_ip=self._get_client_ip(request)
        )

        error_response = {
            "error": {
                "type": "authentication_error",
                "code": 401,
                "message": "Authentification requise",
                "timestamp": datetime.utcnow().isoformat(),
                "correlation_id": correlation_id
            }
        }

        return JSONResponse(
            status_code=401,
            content=error_response,
            headers={"WWW-Authenticate": "Bearer"}
        )

    async def _handle_authorization_error(self, request: Request, exc) -> JSONResponse:
        """Gestion des erreurs d'autorisation"""
        correlation_id = getattr(request.state, "correlation_id", "unknown")
        user_id = getattr(request.state, "user", {}).get("id", "anonymous")

        # Log de sécurité
        await structured_logger.log_security_event(
            event_type="authorization_failure",
            severity="medium",
            details={
                "reason": str(exc),
                "endpoint": request.url.path,
                "correlation_id": correlation_id
            },
            client_ip=self._get_client_ip(request),
            user_id=user_id
        )

        error_response = {
            "error": {
                "type": "authorization_error",
                "code": 403,
                "message": "Accès non autorisé",
                "timestamp": datetime.utcnow().isoformat(),
                "correlation_id": correlation_id
            }
        }

        return JSONResponse(
            status_code=403,
            content=error_response
        )

    async def _handle_unexpected_error(self, request: Request, exc: Exception) -> JSONResponse:
        """Gestion des erreurs inattendues"""
        correlation_id = getattr(request.state, "correlation_id", "unknown")

        # Log détaillé de l'erreur
        logger.error(
            "Erreur inattendue",
            error=str(exc),
            error_type=type(exc).__name__,
            correlation_id=correlation_id,
            path=request.url.path,
            method=request.method,
            exc_info=True
        )

        # Log de sécurité pour les erreurs critiques
        await structured_logger.log_security_event(
            event_type="unexpected_error",
            severity="high",
            details={
                "error_type": type(exc).__name__,
                "error_message": str(exc),
                "endpoint": request.url.path,
                "correlation_id": correlation_id
            },
            client_ip=self._get_client_ip(request)
        )

        error_response = {
            "error": {
                "type": "internal_error",
                "code": 500,
                "message": "Erreur interne du serveur",
                "timestamp": datetime.utcnow().isoformat(),
                "correlation_id": correlation_id
            }
        }

        # Ajout du traceback en mode debug
        if self.include_traceback:
            error_response["error"]["debug"] = {
                "exception": str(exc),
                "type": type(exc).__name__,
                "traceback": traceback.format_exc()
            }

        return JSONResponse(
            status_code=500,
            content=error_response
        )

    def _get_client_ip(self, request: Request) -> str:
        """Récupère l'IP du client"""
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()

        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip

        return request.client.host if request.client else "unknown"


# Exceptions personnalisées
class BaseAPIException(Exception):
    """Exception de base pour l'API"""
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        self.message = message
        self.details = details or {}
        super().__init__(message)


class ValidationError(BaseAPIException):
    """Erreur de validation des données"""
    pass


class DatabaseError(BaseAPIException):
    """Erreur de base de données"""
    pass


class ExternalAPIError(BaseAPIException):
    """Erreur d'API externe"""
    def __init__(self, message: str, api_name: str, details: Optional[Dict[str, Any]] = None):
        self.api_name = api_name
        super().__init__(message, details)


class RateLimitError(BaseAPIException):
    """Erreur de rate limiting"""
    def __init__(self, message: str, retry_after: int = 60):
        self.retry_after = retry_after
        super().__init__(message)


class AuthenticationError(BaseAPIException):
    """Erreur d'authentification"""
    pass


class AuthorizationError(BaseAPIException):
    """Erreur d'autorisation"""
    pass


class ModuleExecutionError(BaseAPIException):
    """Erreur d'exécution de module OSINT"""
    def __init__(self, message: str, module_name: str, details: Optional[Dict[str, Any]] = None):
        self.module_name = module_name
        super().__init__(message, details)


class InvestigationError(BaseAPIException):
    """Erreur liée aux investigations"""
    def __init__(self, message: str, investigation_id: Optional[int] = None, details: Optional[Dict[str, Any]] = None):
        self.investigation_id = investigation_id
        super().__init__(message, details)