"""
Configuration simplifiée pour les tests
"""
import os
from typing import Optional


class SimpleSettings:
    """Configuration simplifiée sans Pydantic pour les tests"""

    def __init__(self):
        # Base de données
        self.postgres_host = os.getenv("POSTGRES_HOST", "localhost")
        self.postgres_port = int(os.getenv("POSTGRES_PORT", "5432"))
        self.postgres_db = os.getenv("POSTGRES_DB", "osint_framework")
        self.postgres_user = os.getenv("POSTGRES_USER", "osint_user")
        self.postgres_password = os.getenv("POSTGRES_PASSWORD", "")

        # Redis
        self.redis_host = os.getenv("REDIS_HOST", "localhost")
        self.redis_port = int(os.getenv("REDIS_PORT", "6379"))
        self.redis_password = os.getenv("REDIS_PASSWORD")

        # Application
        self.environment = os.getenv("ENVIRONMENT", "development")
        self.debug = os.getenv("DEBUG", "false").lower() == "true"
        self.secret_key = os.getenv("SECRET_KEY", "")
        self.jwt_secret_key = os.getenv("JWT_SECRET_KEY", "")

    @property
    def database_url(self) -> str:
        """URL de connexion PostgreSQL"""
        return f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"

    @property
    def redis_url(self) -> str:
        """URL de connexion Redis"""
        auth = f":{self.redis_password}@" if self.redis_password else ""
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/0"


# Instance globale
settings = SimpleSettings()