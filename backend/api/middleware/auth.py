"""
Middleware d'authentification pour l'API Gateway
"""
import uuid
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
import jwt
from fastapi import Request, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from starlette.middleware.base import BaseHTTPMiddleware
import structlog

from core.config import settings
from core.cache import redis_manager

logger = structlog.get_logger(__name__)

# Instance du gestionnaire de tokens Bearer
bearer_scheme = HTTPBearer(auto_error=False)


class AuthenticationMiddleware(BaseHTTPMiddleware):
    """Middleware d'authentification JWT"""

    # Endpoints publics qui ne nécessitent pas d'authentification
    PUBLIC_ENDPOINTS = {
        "/",
        "/info",
        "/health",
        "/health/",
        "/health/liveness",
        "/health/readiness",
        "/auth/login",
        "/auth/register",
        "/docs",
        "/redoc",
        "/openapi.json"
    }

    def __init__(self, app):
        super().__init__(app)
        self.secret_key = settings.security.jwt_secret_key
        self.algorithm = settings.security.jwt_algorithm

    async def dispatch(self, request: Request, call_next):
        """Traitement de l'authentification"""
        # Génération d'un ID de requête unique
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        request.state.user = None
        request.state.authenticated = False

        # Vérification si l'endpoint est public
        if self._is_public_endpoint(request.url.path):
            logger.debug("Endpoint public, pas d'authentification requise", path=request.url.path)
            return await call_next(request)

        # Extraction du token
        token = await self._extract_token(request)
        if not token:
            logger.warning("Token manquant", path=request.url.path, request_id=request_id)
            return self._unauthorized_response("Token d'authentification manquant")

        # Validation du token
        try:
            payload = await self._validate_token(token)
            if not payload:
                return self._unauthorized_response("Token invalide")

            # Vérification si le token n'est pas blacklisté
            if await self._is_token_blacklisted(token):
                return self._unauthorized_response("Token révoqué")

            # Extraction des informations utilisateur
            user_info = await self._get_user_info(payload)
            if not user_info:
                return self._unauthorized_response("Utilisateur non trouvé")

            # Stockage des informations dans la requête
            request.state.user = user_info
            request.state.authenticated = True
            request.state.token_payload = payload

            logger.debug(
                "Authentification réussie",
                user_id=user_info.get("id"),
                username=user_info.get("username"),
                request_id=request_id
            )

        except jwt.ExpiredSignatureError:
            logger.warning("Token expiré", request_id=request_id)
            return self._unauthorized_response("Token expiré")

        except jwt.InvalidTokenError as e:
            logger.warning("Token invalide", error=str(e), request_id=request_id)
            return self._unauthorized_response("Token invalide")

        except Exception as e:
            logger.error("Erreur d'authentification", error=str(e), request_id=request_id)
            return self._internal_error_response("Erreur d'authentification interne")

        return await call_next(request)

    def _is_public_endpoint(self, path: str) -> bool:
        """Vérifie si un endpoint est public"""
        # Normalisation du chemin
        normalized_path = path.rstrip("/")
        if normalized_path == "":
            normalized_path = "/"

        # Vérification exacte
        if normalized_path in self.PUBLIC_ENDPOINTS:
            return True

        # Vérification des patterns
        public_patterns = ["/health", "/docs", "/redoc", "/openapi"]
        return any(normalized_path.startswith(pattern) for pattern in public_patterns)

    async def _extract_token(self, request: Request) -> Optional[str]:
        """Extrait le token JWT de la requête"""
        # Vérification de l'en-tête Authorization
        authorization = request.headers.get("Authorization")
        if authorization and authorization.startswith("Bearer "):
            return authorization[7:]  # Supprime "Bearer "

        # Vérification des cookies (optionnel)
        token_cookie = request.cookies.get("access_token")
        if token_cookie:
            return token_cookie

        return None

    async def _validate_token(self, token: str) -> Optional[Dict[str, Any]]:
        """Valide et décode un token JWT"""
        try:
            payload = jwt.decode(
                token,
                self.secret_key,
                algorithms=[self.algorithm]
            )

            # Vérifications additionnelles
            if not payload.get("sub"):  # Subject (user ID)
                return None

            if not payload.get("exp"):  # Expiration
                return None

            return payload

        except Exception as e:
            logger.debug("Erreur de validation du token", error=str(e))
            return None

    async def _is_token_blacklisted(self, token: str) -> bool:
        """Vérifie si un token est blacklisté"""
        try:
            # Génération d'une clé unique pour le token
            import hashlib
            token_hash = hashlib.sha256(token.encode()).hexdigest()
            blacklist_key = f"auth:blacklist:{token_hash}"

            # Vérification dans Redis
            is_blacklisted = await redis_manager.cache_exists(blacklist_key)
            return is_blacklisted

        except Exception as e:
            logger.error("Erreur lors de la vérification de blacklist", error=str(e))
            # En cas d'erreur Redis, on autorise (fail-open)
            return False

    async def _get_user_info(self, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Récupère les informations utilisateur depuis le payload JWT"""
        try:
            user_id = payload.get("sub")
            if not user_id:
                return None

            # Informations de base depuis le token
            user_info = {
                "id": user_id,
                "username": payload.get("username"),
                "email": payload.get("email"),
                "roles": payload.get("roles", []),
                "permissions": payload.get("permissions", []),
                "issued_at": payload.get("iat"),
                "expires_at": payload.get("exp")
            }

            # Cache des informations utilisateur (optionnel)
            cache_key = f"auth:user:{user_id}"
            cached_user = await redis_manager.get_cache(cache_key)
            if cached_user:
                user_info.update(cached_user)

            return user_info

        except Exception as e:
            logger.error("Erreur lors de la récupération des infos utilisateur", error=str(e))
            return None

    def _unauthorized_response(self, message: str):
        """Retourne une réponse d'erreur 401"""
        from fastapi.responses import JSONResponse
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={
                "error": "Unauthorized",
                "message": message,
                "timestamp": datetime.utcnow().isoformat()
            },
            headers={"WWW-Authenticate": "Bearer"}
        )

    def _internal_error_response(self, message: str):
        """Retourne une réponse d'erreur 500"""
        from fastapi.responses import JSONResponse
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": "Internal Server Error",
                "message": message,
                "timestamp": datetime.utcnow().isoformat()
            }
        )


class JWTManager:
    """Gestionnaire pour la création et validation des tokens JWT"""

    def __init__(self):
        self.secret_key = settings.security.jwt_secret_key
        self.algorithm = settings.security.jwt_algorithm
        self.expire_minutes = settings.security.jwt_expire_minutes

    async def create_access_token(
        self,
        user_id: str,
        username: str,
        email: Optional[str] = None,
        roles: Optional[list] = None,
        permissions: Optional[list] = None,
        expires_delta: Optional[timedelta] = None
    ) -> str:
        """Crée un token d'accès JWT"""
        if expires_delta:
            expire = datetime.utcnow() + expires_delta
        else:
            expire = datetime.utcnow() + timedelta(minutes=self.expire_minutes)

        payload = {
            "sub": user_id,
            "username": username,
            "email": email,
            "roles": roles or [],
            "permissions": permissions or [],
            "iat": datetime.utcnow(),
            "exp": expire,
            "type": "access_token"
        }

        token = jwt.encode(payload, self.secret_key, algorithm=self.algorithm)

        # Cache des informations utilisateur
        await self._cache_user_info(user_id, {
            "username": username,
            "email": email,
            "roles": roles or [],
            "permissions": permissions or []
        })

        logger.info("Token d'accès créé", user_id=user_id, username=username, expires_at=expire.isoformat())
        return token

    async def create_refresh_token(self, user_id: str) -> str:
        """Crée un token de rafraîchissement"""
        expire = datetime.utcnow() + timedelta(days=7)  # Refresh token valide 7 jours

        payload = {
            "sub": user_id,
            "iat": datetime.utcnow(),
            "exp": expire,
            "type": "refresh_token"
        }

        return jwt.encode(payload, self.secret_key, algorithm=self.algorithm)

    async def blacklist_token(self, token: str) -> bool:
        """Ajoute un token à la blacklist"""
        try:
            # Décodage pour obtenir l'expiration
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            exp_timestamp = payload.get("exp")

            if exp_timestamp:
                # Calcul du TTL basé sur l'expiration du token
                expire_datetime = datetime.fromtimestamp(exp_timestamp)
                ttl = int((expire_datetime - datetime.utcnow()).total_seconds())

                if ttl > 0:
                    # Hash du token pour la blacklist
                    import hashlib
                    token_hash = hashlib.sha256(token.encode()).hexdigest()
                    blacklist_key = f"auth:blacklist:{token_hash}"

                    await redis_manager.set_cache(blacklist_key, True, ttl=ttl)
                    logger.info("Token ajouté à la blacklist", token_hash=token_hash[:16])
                    return True

        except Exception as e:
            logger.error("Erreur lors de la blacklist du token", error=str(e))

        return False

    async def _cache_user_info(self, user_id: str, user_info: Dict[str, Any]) -> None:
        """Cache les informations utilisateur dans Redis"""
        try:
            cache_key = f"auth:user:{user_id}"
            await redis_manager.set_cache(cache_key, user_info, ttl=3600)  # 1 heure
        except Exception as e:
            logger.error("Erreur lors du cache des infos utilisateur", error=str(e))


# Instance globale du gestionnaire JWT
jwt_manager = JWTManager()