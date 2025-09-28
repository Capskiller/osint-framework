"""
Middleware de logging pour l'API Gateway
"""
import time
import uuid
from datetime import datetime
from typing import Dict, Any, Optional
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
import structlog

from core.config import settings
from core.cache import redis_manager

logger = structlog.get_logger(__name__)


class LoggingMiddleware(BaseHTTPMiddleware):
    """Middleware pour le logging des requêtes et réponses"""

    def __init__(self, app):
        super().__init__(app)
        self.sensitive_headers = {
            "authorization",
            "cookie",
            "x-api-key",
            "x-auth-token"
        }
        self.log_request_body = settings.debug
        self.log_response_body = settings.debug

    async def dispatch(self, request: Request, call_next):
        """Traitement du logging des requêtes"""
        # Génération d'un ID de corrélation si pas déjà présent
        correlation_id = getattr(request.state, "request_id", str(uuid.uuid4()))
        request.state.correlation_id = correlation_id

        # Début du traitement
        start_time = time.time()
        request_data = await self._prepare_request_log(request)

        # Log de la requête entrante
        logger.info(
            "Requête entrante",
            **request_data,
            correlation_id=correlation_id
        )

        # Traitement de la requête
        try:
            response = await call_next(request)
            processing_time = time.time() - start_time

            # Log de la réponse
            response_data = self._prepare_response_log(response, processing_time)
            logger.info(
                "Requête traitée",
                **request_data,
                **response_data,
                correlation_id=correlation_id
            )

            # Ajout de l'en-tête de corrélation
            response.headers["X-Correlation-ID"] = correlation_id

            # Stockage des métriques
            await self._store_metrics(request, response, processing_time)

            return response

        except Exception as e:
            processing_time = time.time() - start_time

            # Log de l'erreur
            logger.error(
                "Erreur lors du traitement de la requête",
                **request_data,
                error=str(e),
                error_type=type(e).__name__,
                processing_time=processing_time,
                correlation_id=correlation_id,
                exc_info=True
            )

            # Stockage des métriques d'erreur
            await self._store_error_metrics(request, e, processing_time)

            raise

    async def _prepare_request_log(self, request: Request) -> Dict[str, Any]:
        """Prépare les données de log pour la requête"""
        # Informations de base
        log_data = {
            "method": request.method,
            "url": str(request.url),
            "path": request.url.path,
            "query_params": dict(request.query_params),
            "client_ip": self._get_client_ip(request),
            "user_agent": request.headers.get("user-agent"),
            "timestamp": datetime.utcnow().isoformat()
        }

        # En-têtes (filtrés)
        headers = self._filter_sensitive_headers(dict(request.headers))
        log_data["headers"] = headers

        # Informations utilisateur si disponible
        if hasattr(request.state, "user") and request.state.user:
            log_data["user"] = {
                "id": request.state.user.get("id"),
                "username": request.state.user.get("username"),
                "roles": request.state.user.get("roles", [])
            }

        # Body de la requête (si activé et non sensible)
        if self.log_request_body and await self._should_log_body(request):
            try:
                body = await request.body()
                if body:
                    log_data["request_size"] = len(body)
                    # Ne logguer le contenu que si c'est du texte/JSON
                    if self._is_text_content(request.headers.get("content-type")):
                        log_data["request_body"] = body.decode("utf-8")[:1000]  # Limité à 1000 chars
            except Exception as e:
                log_data["request_body_error"] = str(e)

        return log_data

    def _prepare_response_log(self, response, processing_time: float) -> Dict[str, Any]:
        """Prépare les données de log pour la réponse"""
        log_data = {
            "status_code": response.status_code,
            "processing_time": round(processing_time, 4),
            "response_headers": self._filter_sensitive_headers(dict(response.headers))
        }

        # Taille de la réponse
        content_length = response.headers.get("content-length")
        if content_length:
            log_data["response_size"] = int(content_length)

        return log_data

    def _get_client_ip(self, request: Request) -> str:
        """Récupère l'IP réelle du client"""
        # Même logique que dans le rate limiter
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()

        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip

        return request.client.host if request.client else "unknown"

    def _filter_sensitive_headers(self, headers: Dict[str, str]) -> Dict[str, str]:
        """Filtre les en-têtes sensibles"""
        filtered = {}
        for key, value in headers.items():
            if key.lower() in self.sensitive_headers:
                filtered[key] = "***FILTERED***"
            else:
                filtered[key] = value
        return filtered

    async def _should_log_body(self, request: Request) -> bool:
        """Détermine si on doit logger le body de la requête"""
        # Ne pas logger les bodies pour certains endpoints
        sensitive_paths = ["/auth/login", "/auth/register"]
        if any(request.url.path.startswith(path) for path in sensitive_paths):
            return False

        # Ne pas logger les gros uploads
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > 10000:  # 10KB max
            return False

        return True

    def _is_text_content(self, content_type: Optional[str]) -> bool:
        """Vérifie si le contenu est du texte loggable"""
        if not content_type:
            return False

        text_types = [
            "application/json",
            "application/xml",
            "text/",
            "application/x-www-form-urlencoded"
        ]

        return any(content_type.startswith(t) for t in text_types)

    async def _store_metrics(self, request: Request, response, processing_time: float):
        """Stocke les métriques de performance"""
        try:
            # Clés de métriques
            endpoint_key = f"metrics:endpoint:{request.method}:{request.url.path}"
            status_key = f"metrics:status:{response.status_code}"
            user_key = None

            if hasattr(request.state, "user") and request.state.user:
                user_key = f"metrics:user:{request.state.user['id']}"

            # Stockage dans Redis avec TTL
            pipe = redis_manager.client.pipeline()

            # Compteurs
            pipe.incr(f"{endpoint_key}:count")
            pipe.incr(f"{status_key}:count")
            if user_key:
                pipe.incr(f"{user_key}:requests")

            # Temps de traitement
            pipe.lpush(f"{endpoint_key}:times", processing_time)
            pipe.ltrim(f"{endpoint_key}:times", 0, 99)  # Garde les 100 derniers

            # TTL de 24h pour les métriques
            pipe.expire(f"{endpoint_key}:count", 86400)
            pipe.expire(f"{status_key}:count", 86400)
            pipe.expire(f"{endpoint_key}:times", 86400)
            if user_key:
                pipe.expire(f"{user_key}:requests", 86400)

            await pipe.execute()

        except Exception as e:
            logger.error("Erreur lors du stockage des métriques", error=str(e))

    async def _store_error_metrics(self, request: Request, error: Exception, processing_time: float):
        """Stocke les métriques d'erreur"""
        try:
            error_key = f"metrics:error:{type(error).__name__}"
            endpoint_error_key = f"metrics:endpoint:{request.method}:{request.url.path}:errors"

            pipe = redis_manager.client.pipeline()

            # Compteurs d'erreurs
            pipe.incr(error_key)
            pipe.incr(endpoint_error_key)

            # Détails de l'erreur
            error_details = {
                "timestamp": datetime.utcnow().isoformat(),
                "error_type": type(error).__name__,
                "error_message": str(error),
                "endpoint": f"{request.method} {request.url.path}",
                "processing_time": processing_time,
                "client_ip": self._get_client_ip(request)
            }

            pipe.lpush(f"metrics:errors:recent", error_details)
            pipe.ltrim(f"metrics:errors:recent", 0, 499)  # Garde les 500 dernières erreurs

            # TTL
            pipe.expire(error_key, 86400)
            pipe.expire(endpoint_error_key, 86400)
            pipe.expire(f"metrics:errors:recent", 86400)

            await pipe.execute()

        except Exception as e:
            logger.error("Erreur lors du stockage des métriques d'erreur", error=str(e))


class StructuredLogger:
    """Logger structuré pour l'application"""

    def __init__(self):
        self.logger = structlog.get_logger("osint.api")

    async def log_investigation_event(
        self,
        event_type: str,
        investigation_id: int,
        user_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        """Log des événements d'investigation"""
        log_data = {
            "event_type": event_type,
            "investigation_id": investigation_id,
            "timestamp": datetime.utcnow().isoformat(),
            "category": "investigation"
        }

        if user_id:
            log_data["user_id"] = user_id

        if details:
            log_data["details"] = details

        self.logger.info("Événement d'investigation", **log_data)

        # Stockage dans Redis pour analytics
        try:
            await redis_manager.push_to_queue(
                "logs:investigation:events",
                log_data
            )
        except Exception as e:
            self.logger.error("Erreur lors du stockage de l'événement", error=str(e))

    async def log_module_execution(
        self,
        module_name: str,
        target_value: str,
        success: bool,
        execution_time: float,
        details: Optional[Dict[str, Any]] = None
    ):
        """Log de l'exécution des modules"""
        log_data = {
            "event_type": "module_execution",
            "module_name": module_name,
            "target_value": target_value,
            "success": success,
            "execution_time": execution_time,
            "timestamp": datetime.utcnow().isoformat(),
            "category": "module"
        }

        if details:
            log_data["details"] = details

        if success:
            self.logger.info("Module exécuté avec succès", **log_data)
        else:
            self.logger.warning("Échec d'exécution de module", **log_data)

        # Stockage pour analytics
        try:
            await redis_manager.push_to_queue(
                "logs:module:executions",
                log_data
            )
        except Exception as e:
            self.logger.error("Erreur lors du stockage de l'exécution", error=str(e))

    async def log_security_event(
        self,
        event_type: str,
        severity: str,
        details: Dict[str, Any],
        client_ip: Optional[str] = None,
        user_id: Optional[str] = None
    ):
        """Log des événements de sécurité"""
        log_data = {
            "event_type": event_type,
            "severity": severity,
            "timestamp": datetime.utcnow().isoformat(),
            "category": "security",
            "details": details
        }

        if client_ip:
            log_data["client_ip"] = client_ip

        if user_id:
            log_data["user_id"] = user_id

        # Log avec niveau approprié
        if severity in ["high", "critical"]:
            self.logger.error("Événement de sécurité", **log_data)
        elif severity == "medium":
            self.logger.warning("Événement de sécurité", **log_data)
        else:
            self.logger.info("Événement de sécurité", **log_data)

        # Stockage prioritaire pour les événements de sécurité
        try:
            await redis_manager.push_to_queue(
                "logs:security:events",
                log_data,
                priority=True
            )
        except Exception as e:
            self.logger.error("Erreur lors du stockage de l'événement de sécurité", error=str(e))


# Instance globale du logger structuré
structured_logger = StructuredLogger()