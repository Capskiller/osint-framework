"""
Configuration et connexion à la base de données PostgreSQL
"""
import asyncio
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    AsyncEngine,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool
from sqlalchemy import text
import structlog

from ..config import settings
from ..models.base import Base

logger = structlog.get_logger(__name__)


class DatabaseManager:
    """Gestionnaire de connexion à la base de données"""

    def __init__(self):
        self._engine: Optional[AsyncEngine] = None
        self._session_factory: Optional[async_sessionmaker[AsyncSession]] = None

    def create_engine(self) -> AsyncEngine:
        """Crée le moteur de base de données"""
        if self._engine is not None:
            return self._engine

        # Configuration du moteur
        engine_kwargs = {
            "echo": settings.debug,
            "echo_pool": settings.debug,
            "future": True,
            "pool_pre_ping": True,
            "pool_recycle": 3600,  # 1 heure
        }

        # Configuration spéciale pour les tests
        if settings.environment == "testing":
            engine_kwargs.update({
                "poolclass": NullPool,
                "strategy": "mock",
            })

        self._engine = create_async_engine(
            settings.database.url,
            **engine_kwargs
        )

        logger.info(
            "Moteur de base de données créé",
            host=settings.database.host,
            database=settings.database.database,
            environment=settings.environment
        )

        return self._engine

    def create_session_factory(self) -> async_sessionmaker[AsyncSession]:
        """Crée la factory de sessions"""
        if self._session_factory is not None:
            return self._session_factory

        engine = self.create_engine()
        self._session_factory = async_sessionmaker(
            engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
            autocommit=False,
        )

        logger.info("Factory de sessions créée")
        return self._session_factory

    @property
    def engine(self) -> AsyncEngine:
        """Récupère l'engine ou le crée s'il n'existe pas"""
        if self._engine is None:
            return self.create_engine()
        return self._engine

    @property
    def session_factory(self) -> async_sessionmaker[AsyncSession]:
        """Récupère la session factory ou la crée si elle n'existe pas"""
        if self._session_factory is None:
            return self.create_session_factory()
        return self._session_factory

    async def create_tables(self) -> None:
        """Crée toutes les tables de la base de données"""
        logger.info("Création des tables de la base de données...")

        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        logger.info("Tables créées avec succès")

    async def drop_tables(self) -> None:
        """Supprime toutes les tables (pour les tests uniquement)"""
        if settings.environment != "testing":
            raise RuntimeError("La suppression des tables n'est autorisée qu'en mode test")

        logger.warning("Suppression de toutes les tables...")

        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)

        logger.info("Tables supprimées")

    async def check_connection(self) -> bool:
        """Vérifie la connexion à la base de données"""
        try:
            async with self.engine.begin() as conn:
                await conn.execute(text("SELECT 1"))
            logger.info("Connexion à la base de données vérifiée")
            return True
        except Exception as e:
            logger.error("Erreur de connexion à la base de données", error=str(e))
            return False

    async def close(self) -> None:
        """Ferme les connexions à la base de données"""
        if self._engine:
            await self._engine.dispose()
            logger.info("Connexions à la base de données fermées")

    @asynccontextmanager
    async def get_session(self) -> AsyncGenerator[AsyncSession, None]:
        """Context manager pour obtenir une session de base de données"""
        session = self.session_factory()
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


# Instance globale du gestionnaire de base de données
db_manager = DatabaseManager()


# Fonctions utilitaires
async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Dependency injection pour obtenir une session de base de données"""
    async with db_manager.get_session() as session:
        yield session


async def init_database() -> None:
    """Initialise la base de données"""
    logger.info("Initialisation de la base de données...")

    # Vérification de la connexion
    if not await db_manager.check_connection():
        raise RuntimeError("Impossible de se connecter à la base de données")

    # Création des tables
    await db_manager.create_tables()

    logger.info("Base de données initialisée avec succès")


async def close_database() -> None:
    """Ferme les connexions à la base de données"""
    await db_manager.close()


# Health check pour la base de données
async def health_check() -> dict:
    """Vérifie l'état de la base de données"""
    try:
        start_time = asyncio.get_event_loop().time()
        is_connected = await db_manager.check_connection()
        response_time = (asyncio.get_event_loop().time() - start_time) * 1000

        return {
            "status": "healthy" if is_connected else "unhealthy",
            "response_time_ms": round(response_time, 2),
            "database": settings.database.database,
            "host": settings.database.host,
        }
    except Exception as e:
        return {
            "status": "unhealthy",
            "error": str(e),
            "database": settings.database.database,
            "host": settings.database.host,
        }