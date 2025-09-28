"""
Routes de vérification de santé pour l'API Gateway
"""
from datetime import datetime
from typing import Dict, Any
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from core.database import health_check as db_health
from core.cache import redis_manager, task_queue
from core.config import settings

router = APIRouter()


class HealthResponse(BaseModel):
    """Modèle de réponse pour le health check"""
    status: str
    timestamp: str
    version: str
    environment: str
    components: Dict[str, Any]
    uptime: str = "Not implemented"


@router.get("/", response_model=HealthResponse)
async def health_check():
    """Vérification de santé générale"""
    # Vérification des composants
    db_status = await db_health()
    redis_status = await redis_manager.health_check()
    queue_stats = await task_queue.get_queue_stats()

    # Détermination du statut global
    all_healthy = (
        db_status.get("status") == "healthy" and
        redis_status.get("status") == "healthy"
    )

    return HealthResponse(
        status="healthy" if all_healthy else "degraded",
        timestamp=datetime.utcnow().isoformat(),
        version="1.0.0",
        environment=settings.environment,
        components={
            "database": db_status,
            "redis": redis_status,
            "queues": queue_stats
        }
    )


@router.get("/liveness")
async def liveness_check():
    """Liveness probe pour Kubernetes"""
    return {
        "status": "alive",
        "timestamp": datetime.utcnow().isoformat()
    }


@router.get("/readiness")
async def readiness_check():
    """Readiness probe pour Kubernetes"""
    # Vérification rapide des services critiques
    try:
        db_ok = await db_health()
        redis_ok = await redis_manager.ping()

        if db_ok.get("status") == "healthy" and redis_ok:
            return {
                "status": "ready",
                "timestamp": datetime.utcnow().isoformat()
            }
        else:
            return {
                "status": "not_ready",
                "timestamp": datetime.utcnow().isoformat(),
                "reason": "Dependencies not available"
            }

    except Exception as e:
        return {
            "status": "not_ready",
            "timestamp": datetime.utcnow().isoformat(),
            "reason": str(e)
        }