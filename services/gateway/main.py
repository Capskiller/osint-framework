"""
API Gateway principal pour le framework OSINT
Point d'entrée unique avec authentification, rate limiting et routage
"""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Dict, Any
import structlog
import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

from core.config import settings
from core.database import init_database, close_database, health_check as db_health_check
from core.cache import redis_manager
from backend.api.middleware import (
    LoggingMiddleware,
    RateLimitMiddleware,
    AuthenticationMiddleware,
    ErrorHandlingMiddleware
)
from backend.api.routes import (
    auth_router,
    investigations_router,
    modules_router,
    targets_router,
    results_router,
    health_router,
    admin_router
)

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Gestionnaire du cycle de vie de l'application"""
    # Démarrage
    logger.info("Démarrage de l'API Gateway OSINT")

    try:
        # Initialisation de la base de données
        await init_database()
        logger.info("Base de données initialisée")

        # Vérification de Redis
        redis_ok = await redis_manager.ping()
        if not redis_ok:
            raise Exception("Redis non accessible")
        logger.info("Redis connecté")

        # Initialisation des composants additionnels
        await initialize_components()

        logger.info(
            "API Gateway démarré avec succès",
            environment=settings.environment,
            host=settings.network.api_gateway_host,
            port=settings.network.api_gateway_port
        )

    except Exception as e:
        logger.error("Erreur lors du démarrage", error=str(e))
        raise

    yield

    # Arrêt
    logger.info("Arrêt de l'API Gateway")
    try:
        await redis_manager.close()
        await close_database()
        logger.info("Ressources fermées proprement")
    except Exception as e:
        logger.error("Erreur lors de l'arrêt", error=str(e))


async def initialize_components():
    """Initialise les composants additionnels"""
    # Chargement des modules OSINT par défaut
    from core.utils.module_loader import load_default_modules
    await load_default_modules()

    # Initialisation des métriques
    from core.utils.metrics import init_metrics
    init_metrics()


# Création de l'application FastAPI
app = FastAPI(
    title="OSINT Framework API",
    description="API Gateway pour le framework OSINT modulaire",
    version="1.0.0",
    docs_url="/docs" if settings.debug else None,
    redoc_url="/redoc" if settings.debug else None,
    openapi_url="/openapi.json" if settings.debug else None,
    lifespan=lifespan
)

# Configuration CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:8080"] if settings.debug else [],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    allow_headers=["*"],
)

# Middleware de sécurité
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["localhost", "127.0.0.1", "api-gateway"] if settings.debug else ["api-gateway"]
)

# Middlewares personnalisés (ordre important)
app.add_middleware(ErrorHandlingMiddleware)
app.add_middleware(LoggingMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(AuthenticationMiddleware)

# Enregistrement des routeurs
app.include_router(health_router, prefix="/health", tags=["Health"])
app.include_router(auth_router, prefix="/auth", tags=["Authentication"])
app.include_router(investigations_router, prefix="/api/v1/investigations", tags=["Investigations"])
app.include_router(modules_router, prefix="/api/v1/modules", tags=["Modules"])
app.include_router(targets_router, prefix="/api/v1/targets", tags=["Targets"])
app.include_router(results_router, prefix="/api/v1/results", tags=["Results"])
app.include_router(admin_router, prefix="/admin", tags=["Administration"])


@app.get("/")
async def root():
    """Point d'entrée racine de l'API"""
    return {
        "name": "OSINT Framework API Gateway",
        "version": "1.0.0",
        "status": "operational",
        "timestamp": datetime.utcnow().isoformat(),
        "environment": settings.environment,
        "documentation": "/docs" if settings.debug else "Contact administrator"
    }


@app.get("/info")
async def get_api_info():
    """Informations détaillées sur l'API"""
    return {
        "api": {
            "name": "OSINT Framework",
            "version": "1.0.0",
            "environment": settings.environment,
            "debug": settings.debug
        },
        "endpoints": {
            "health": "/health",
            "authentication": "/auth",
            "investigations": "/api/v1/investigations",
            "modules": "/api/v1/modules",
            "targets": "/api/v1/targets",
            "results": "/api/v1/results",
            "admin": "/admin"
        },
        "capabilities": [
            "OSINT data collection",
            "Multi-module orchestration",
            "Real-time investigations",
            "Automated analysis",
            "Claude integration via MCP"
        ],
        "system": {
            "timestamp": datetime.utcnow().isoformat(),
            "uptime": "Not implemented yet"
        }
    }


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Ajoute des en-têtes de sécurité"""
    response = await call_next(request)

    # En-têtes de sécurité
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

    if not settings.debug:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

    return response


@app.exception_handler(404)
async def not_found_handler(request: Request, exc):
    """Gestionnaire d'erreur 404 personnalisé"""
    return JSONResponse(
        status_code=404,
        content={
            "error": "Endpoint not found",
            "message": f"The requested endpoint {request.url.path} was not found",
            "timestamp": datetime.utcnow().isoformat(),
            "suggestion": "Check the API documentation at /docs"
        }
    )


@app.exception_handler(500)
async def internal_error_handler(request: Request, exc):
    """Gestionnaire d'erreur 500 personnalisé"""
    logger.error("Erreur interne du serveur", error=str(exc), path=request.url.path)

    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "message": "An unexpected error occurred",
            "timestamp": datetime.utcnow().isoformat(),
            "request_id": getattr(request.state, "request_id", "unknown")
        }
    )


def create_app() -> FastAPI:
    """Factory pour créer l'application (utile pour les tests)"""
    return app


if __name__ == "__main__":
    # Configuration de logging
    import structlog
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            structlog.processors.JSONRenderer()
        ],
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # Démarrage du serveur
    uvicorn.run(
        "services.gateway.main:app",
        host=settings.network.api_gateway_host,
        port=settings.network.api_gateway_port,
        reload=settings.debug,
        log_level=settings.monitoring.log_level.lower(),
        access_log=settings.debug,
        proxy_headers=True,
        forwarded_allow_ips="*" if settings.debug else None
    )