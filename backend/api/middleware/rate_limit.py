"""
Middleware de limitation de débit (Rate Limiting) pour l'API Gateway
"""
import hashlib
import time
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from fastapi import Request, HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
import structlog

from core.config import settings
from core.cache import redis_manager

logger = structlog.get_logger(__name__)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Middleware de limitation de débit avec sliding window"""

    def __init__(self, app):
        super().__init__(app)
        self.default_requests = settings.rate_limit.requests_per_window
        self.default_window = settings.rate_limit.window_seconds

        # Limites spécifiques par endpoint
        self.endpoint_limits = {
            # Authentification - plus restrictif
            "/auth/login": {"requests": 5, "window": 300},  # 5 tentatives par 5 minutes
            "/auth/register": {"requests": 3, "window": 3600},  # 3 inscriptions par heure

            # Endpoints d'administration - modérément restrictif
            "/admin": {"requests": 50, "window": 3600},

            # Health checks - plus permissif
            "/health": {"requests": 1000, "window": 3600},

            # API normale - limite standard
            "/api/v1": {"requests": self.default_requests, "window": self.default_window}
        }

        # Limites par rôle utilisateur
        self.role_multipliers = {
            "admin": 5.0,      # Les admins ont 5x plus de requêtes
            "premium": 3.0,    # Les utilisateurs premium ont 3x plus
            "user": 1.0,       # Utilisateurs standard
            "guest": 0.5       # Invités ont 50% des requêtes standard
        }

    async def dispatch(self, request: Request, call_next):
        """Traitement du rate limiting"""
        # Identification du client
        client_id = await self._get_client_id(request)

        # Détermination des limites
        limits = self._get_limits_for_request(request)

        # Vérification du rate limit
        is_allowed, remaining, reset_time = await self._check_rate_limit(
            client_id,
            request.url.path,
            limits["requests"],
            limits["window"]
        )

        if not is_allowed:
            logger.warning(
                "Rate limit dépassé",
                client_id=client_id,
                path=request.url.path,
                limits=limits
            )
            return self._rate_limit_exceeded_response(remaining, reset_time)

        # Exécution de la requête
        response = await call_next(request)

        # Ajout des en-têtes de rate limiting
        response.headers["X-RateLimit-Limit"] = str(limits["requests"])
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        response.headers["X-RateLimit-Reset"] = str(int(reset_time))

        return response

    async def _get_client_id(self, request: Request) -> str:
        """Génère un identifiant unique pour le client"""
        # Priorité à l'utilisateur authentifié
        if hasattr(request.state, "user") and request.state.user:
            return f"user:{request.state.user['id']}"

        # Sinon, utilisation de l'IP
        client_ip = self._get_client_ip(request)
        return f"ip:{client_ip}"

    def _get_client_ip(self, request: Request) -> str:
        """Récupère l'IP réelle du client"""
        # Vérification des en-têtes de proxy
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            # Prendre la première IP (le client original)
            return forwarded_for.split(",")[0].strip()

        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip

        # IP directe
        return request.client.host if request.client else "unknown"

    def _get_limits_for_request(self, request: Request) -> Dict[str, int]:
        """Détermine les limites pour cette requête"""
        path = request.url.path

        # Recherche des limites spécifiques par endpoint
        for endpoint_pattern, limits in self.endpoint_limits.items():
            if path.startswith(endpoint_pattern):
                base_limits = limits.copy()
                break
        else:
            # Limites par défaut
            base_limits = {
                "requests": self.default_requests,
                "window": self.default_window
            }

        # Application du multiplicateur de rôle
        if hasattr(request.state, "user") and request.state.user:
            user_roles = request.state.user.get("roles", ["user"])
            # Prendre le multiplicateur le plus élevé
            multiplier = max(
                self.role_multipliers.get(role, 1.0)
                for role in user_roles
            )
            base_limits["requests"] = int(base_limits["requests"] * multiplier)

        return base_limits

    async def _check_rate_limit(
        self,
        client_id: str,
        endpoint: str,
        max_requests: int,
        window_seconds: int
    ) -> tuple[bool, int, float]:
        """
        Vérifie le rate limit avec algorithme sliding window

        Returns:
            (is_allowed, remaining_requests, reset_timestamp)
        """
        try:
            current_time = time.time()
            window_start = current_time - window_seconds

            # Clé Redis pour cette combinaison client/endpoint
            key = f"rate_limit:{client_id}:{hashlib.md5(endpoint.encode()).hexdigest()}"

            # Utilisation d'une sorted set pour le sliding window
            pipe = redis_manager.client.pipeline()

            # Nettoyage des anciennes entrées
            pipe.zremrangebyscore(key, 0, window_start)

            # Comptage des requêtes dans la fenêtre
            pipe.zcard(key)

            # Ajout de la requête actuelle
            pipe.zadd(key, {str(current_time): current_time})

            # Définition de l'expiration de la clé
            pipe.expire(key, window_seconds + 1)

            results = await pipe.execute()
            current_count = results[1]

            # Vérification si la limite est dépassée
            if current_count >= max_requests:
                # Calcul du temps de reset (prochaine expiration)
                oldest_request_time = await redis_manager.client.zrange(key, 0, 0, withscores=True)
                if oldest_request_time:
                    reset_time = oldest_request_time[0][1] + window_seconds
                else:
                    reset_time = current_time + window_seconds

                return False, 0, reset_time

            remaining = max_requests - current_count - 1  # -1 pour la requête actuelle
            reset_time = current_time + window_seconds

            return True, remaining, reset_time

        except Exception as e:
            logger.error("Erreur lors de la vérification du rate limit", error=str(e))
            # En cas d'erreur Redis, on autorise la requête (fail-open)
            return True, max_requests - 1, time.time() + window_seconds

    def _rate_limit_exceeded_response(self, remaining: int, reset_time: float) -> JSONResponse:
        """Retourne une réponse d'erreur de rate limit"""
        reset_datetime = datetime.fromtimestamp(reset_time)

        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={
                "error": "Rate limit exceeded",
                "message": "Too many requests. Please try again later.",
                "remaining": remaining,
                "reset_at": reset_datetime.isoformat(),
                "retry_after": int(reset_time - time.time()),
                "timestamp": datetime.utcnow().isoformat()
            },
            headers={
                "Retry-After": str(int(reset_time - time.time())),
                "X-RateLimit-Remaining": str(remaining),
                "X-RateLimit-Reset": str(int(reset_time))
            }
        )


class AdaptiveRateLimiter:
    """Rate limiter adaptatif basé sur la charge système"""

    def __init__(self):
        self.base_limits = {
            "requests": settings.rate_limit.requests_per_window,
            "window": settings.rate_limit.window_seconds
        }
        self.load_check_interval = 60  # Vérification de la charge chaque minute
        self.last_load_check = 0
        self.current_multiplier = 1.0

    async def get_adaptive_limits(self) -> Dict[str, int]:
        """Retourne les limites adaptées à la charge actuelle"""
        current_time = time.time()

        # Vérification périodique de la charge
        if current_time - self.last_load_check > self.load_check_interval:
            await self._update_load_multiplier()
            self.last_load_check = current_time

        return {
            "requests": int(self.base_limits["requests"] * self.current_multiplier),
            "window": self.base_limits["window"]
        }

    async def _update_load_multiplier(self):
        """Met à jour le multiplicateur basé sur la charge système"""
        try:
            # Récupération des métriques de charge
            load_metrics = await self._get_system_load()

            # Calcul du multiplicateur
            # Plus la charge est élevée, plus on réduit les limites
            cpu_load = load_metrics.get("cpu_percent", 50)
            memory_load = load_metrics.get("memory_percent", 50)
            queue_size = load_metrics.get("queue_size", 0)

            # Logique d'adaptation
            if cpu_load > 80 or memory_load > 80 or queue_size > 1000:
                self.current_multiplier = 0.5  # Réduction drastique
            elif cpu_load > 60 or memory_load > 60 or queue_size > 500:
                self.current_multiplier = 0.7  # Réduction modérée
            elif cpu_load < 30 and memory_load < 30 and queue_size < 100:
                self.current_multiplier = 1.5  # Augmentation
            else:
                self.current_multiplier = 1.0  # Normal

            logger.info(
                "Multiplicateur de rate limit mis à jour",
                multiplier=self.current_multiplier,
                cpu_load=cpu_load,
                memory_load=memory_load,
                queue_size=queue_size
            )

        except Exception as e:
            logger.error("Erreur lors de la mise à jour du multiplicateur", error=str(e))
            self.current_multiplier = 1.0  # Valeur de sécurité

    async def _get_system_load(self) -> Dict[str, Any]:
        """Récupère les métriques de charge système"""
        try:
            # Métriques Redis
            redis_info = await redis_manager.client.info()

            # Métriques des queues
            from core.cache import task_queue
            queue_stats = await task_queue.get_queue_stats()
            total_queue_size = sum(queue_stats.values())

            return {
                "memory_percent": redis_info.get("used_memory_peak_perc", 50),
                "connected_clients": redis_info.get("connected_clients", 0),
                "queue_size": total_queue_size,
                "cpu_percent": 50  # TODO: Implémenter métriques CPU réelles
            }

        except Exception as e:
            logger.error("Erreur lors de la récupération des métriques", error=str(e))
            return {"cpu_percent": 50, "memory_percent": 50, "queue_size": 0}


# Instance globale du rate limiter adaptatif
adaptive_limiter = AdaptiveRateLimiter()