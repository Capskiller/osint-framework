#!/usr/bin/env python3
"""
API Gateway OSINT - Version simplifiée pour les tests
"""

import logging
import asyncio
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import redis.asyncio as aioredis
import asyncpg
import sys
import os

# Ajouter le chemin racine
sys.path.insert(0, "/app")

# Import direct pour éviter les problèmes de l'__init__.py
sys.path.insert(0, "/app/core/config")
from simple_settings import settings

# Configuration des logs
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Variables globales pour les connexions
redis_client = None
db_pool = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Gestion du cycle de vie de l'application"""
    global redis_client, db_pool

    logger.info("🚀 Démarrage de l'API Gateway OSINT...")

    # Test des connexions
    try:
        # Test Redis
        redis_client = aioredis.from_url(settings.redis_url, decode_responses=True)
        await redis_client.ping()
        logger.info("✅ Redis connecté")

        # Test PostgreSQL
        db_pool = await asyncpg.create_pool(
            host=settings.postgres_host,
            port=settings.postgres_port,
            database=settings.postgres_db,
            user=settings.postgres_user,
            password=settings.postgres_password,
            min_size=1,
            max_size=5
        )
        async with db_pool.acquire() as conn:
            result = await conn.fetchval("SELECT version()")
        logger.info(f"✅ PostgreSQL connecté: {result}")

    except Exception as e:
        logger.error(f"❌ Erreur de connexion: {e}")
        # Ne pas arrêter le serveur, juste logger l'erreur

    yield

    # Nettoyage
    if redis_client:
        await redis_client.close()
    if db_pool:
        await db_pool.close()
    logger.info("🛑 API Gateway arrêtée")

# Créer l'application FastAPI
app = FastAPI(
    title="OSINT Framework API Gateway",
    description="Gateway pour le framework d'investigation OSINT",
    version="0.1.0",
    lifespan=lifespan
)

# Middleware CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
async def root():
    """Endpoint racine"""
    return {
        "message": "OSINT Framework API Gateway",
        "version": "0.1.0",
        "status": "running",
        "environment": settings.environment
    }

@app.get("/health")
async def health_check():
    """Check de santé détaillé"""
    health_status = {
        "status": "healthy",
        "timestamp": asyncio.get_event_loop().time(),
        "environment": settings.environment,
        "services": {}
    }

    # Test Redis
    try:
        if redis_client:
            await redis_client.ping()
            health_status["services"]["redis"] = "healthy"
        else:
            health_status["services"]["redis"] = "not_connected"
    except Exception as e:
        health_status["services"]["redis"] = f"error: {str(e)}"
        health_status["status"] = "degraded"

    # Test PostgreSQL
    try:
        if db_pool:
            async with db_pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            health_status["services"]["postgres"] = "healthy"
        else:
            health_status["services"]["postgres"] = "not_connected"
    except Exception as e:
        health_status["services"]["postgres"] = f"error: {str(e)}"
        health_status["status"] = "degraded"

    return health_status

@app.get("/config")
async def get_config():
    """Endpoint de configuration (sans données sensibles)"""
    return {
        "environment": settings.environment,
        "debug": settings.debug,
        "postgres_host": settings.postgres_host,
        "postgres_port": settings.postgres_port,
        "postgres_db": settings.postgres_db,
        "redis_host": settings.redis_host,
        "redis_port": settings.redis_port,
        # Ne pas exposer les mots de passe
        "has_secret_key": bool(settings.secret_key),
        "has_jwt_secret": bool(settings.jwt_secret_key),
    }

@app.post("/test/redis")
async def test_redis():
    """Test d'écriture/lecture Redis"""
    if not redis_client:
        raise HTTPException(status_code=503, detail="Redis non connecté")

    test_key = "test:api:timestamp"
    test_value = str(asyncio.get_event_loop().time())

    try:
        # Écriture
        await redis_client.set(test_key, test_value, ex=60)
        # Lecture
        stored_value = await redis_client.get(test_key)

        return {
            "status": "success",
            "written": test_value,
            "read": stored_value,
            "match": test_value == stored_value
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur Redis: {str(e)}")

@app.post("/test/postgres")
async def test_postgres():
    """Test d'écriture/lecture PostgreSQL"""
    if not db_pool:
        raise HTTPException(status_code=503, detail="PostgreSQL non connecté")

    try:
        async with db_pool.acquire() as conn:
            # Créer une table temporaire
            await conn.execute("""
                CREATE TEMP TABLE test_table (
                    id SERIAL PRIMARY KEY,
                    data TEXT,
                    created_at TIMESTAMP DEFAULT NOW()
                )
            """)

            # Insérer des données
            test_data = f"test-{asyncio.get_event_loop().time()}"
            row_id = await conn.fetchval(
                "INSERT INTO test_table (data) VALUES ($1) RETURNING id",
                test_data
            )

            # Lire les données
            result = await conn.fetchrow(
                "SELECT * FROM test_table WHERE id = $1", row_id
            )

            return {
                "status": "success",
                "inserted_id": row_id,
                "inserted_data": test_data,
                "retrieved_data": dict(result) if result else None
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur PostgreSQL: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main_simple:app",
        host="0.0.0.0",
        port=8080,
        log_level="info",
        reload=False
    )