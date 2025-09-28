"""
Configuration centralisée du framework OSINT avec Pydantic Settings
"""
from functools import lru_cache
from typing import Optional
from pydantic import Field, validator
from pydantic_settings import BaseSettings


class DatabaseSettings(BaseSettings):
    """Configuration de la base de données PostgreSQL"""

    host: str = Field(default="localhost", env="POSTGRES_HOST")
    port: int = Field(default=5432, env="POSTGRES_PORT")
    database: str = Field(default="osint_framework", env="POSTGRES_DB")
    username: str = Field(default="osint_user", env="POSTGRES_USER")
    password: str = Field(..., env="POSTGRES_PASSWORD")

    @property
    def url(self) -> str:
        """URL de connexion PostgreSQL"""
        return f"postgresql+asyncpg://{self.username}:{self.password}@{self.host}:{self.port}/{self.database}"


class RedisSettings(BaseSettings):
    """Configuration Redis pour cache et queues"""

    host: str = Field(default="localhost", env="REDIS_HOST")
    port: int = Field(default=6379, env="REDIS_PORT")
    password: Optional[str] = Field(default=None, env="REDIS_PASSWORD")
    db: int = Field(default=0, env="REDIS_DB")

    @property
    def url(self) -> str:
        """URL de connexion Redis"""
        auth = f":{self.password}@" if self.password else ""
        return f"redis://{auth}{self.host}:{self.port}/{self.db}"


class SecuritySettings(BaseSettings):
    """Configuration sécurité et authentification"""

    secret_key: str = Field(..., env="SECRET_KEY")
    jwt_secret_key: str = Field(..., env="JWT_SECRET_KEY")
    jwt_algorithm: str = Field(default="HS256", env="JWT_ALGORITHM")
    jwt_expire_minutes: int = Field(default=60, env="JWT_EXPIRE_MINUTES")
    encryption_key: Optional[str] = Field(default=None, env="ENCRYPTION_KEY")

    # HashiCorp Vault
    vault_url: Optional[str] = Field(default=None, env="VAULT_URL")
    vault_token: Optional[str] = Field(default=None, env="VAULT_TOKEN")

    @validator("secret_key", "jwt_secret_key")
    def validate_keys(cls, v):
        """Validation des clés de sécurité"""
        if len(v) < 32:
            raise ValueError("Les clés de sécurité doivent faire au moins 32 caractères")
        return v


class OSINTAPISettings(BaseSettings):
    """Configuration des APIs OSINT externes"""

    # GitHub
    github_token: Optional[str] = Field(default=None, env="GITHUB_API_TOKEN")

    # Shodan
    shodan_api_key: Optional[str] = Field(default=None, env="SHODAN_API_KEY")

    # VirusTotal
    virustotal_api_key: Optional[str] = Field(default=None, env="VIRUSTOTAL_API_KEY")

    # Hunter.io
    hunter_api_key: Optional[str] = Field(default=None, env="HUNTER_API_KEY")

    # SecurityTrails
    securitytrails_api_key: Optional[str] = Field(default=None, env="SECURITYTRAILS_API_KEY")


class NetworkSettings(BaseSettings):
    """Configuration réseau et services"""

    # API Gateway
    api_gateway_host: str = Field(default="0.0.0.0", env="API_GATEWAY_HOST")
    api_gateway_port: int = Field(default=8080, env="API_GATEWAY_PORT")

    # MCP Server
    mcp_server_host: str = Field(default="0.0.0.0", env="MCP_SERVER_HOST")
    mcp_server_port: int = Field(default=8081, env="MCP_SERVER_PORT")
    mcp_server_name: str = Field(default="osint-framework", env="MCP_SERVER_NAME")

    # WebSocket
    websocket_host: str = Field(default="0.0.0.0", env="WEBSOCKET_HOST")
    websocket_port: int = Field(default=8082, env="WEBSOCKET_PORT")

    # Docker
    docker_network: str = Field(default="osint-network", env="DOCKER_NETWORK")
    docker_registry: str = Field(default="localhost:5000", env="DOCKER_REGISTRY")


class MonitoringSettings(BaseSettings):
    """Configuration monitoring et observabilité"""

    prometheus_port: int = Field(default=9090, env="PROMETHEUS_PORT")
    grafana_port: int = Field(default=3000, env="GRAFANA_PORT")
    log_level: str = Field(default="INFO", env="LOG_LEVEL")

    @validator("log_level")
    def validate_log_level(cls, v):
        """Validation du niveau de log"""
        valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        if v.upper() not in valid_levels:
            raise ValueError(f"Niveau de log invalide. Doit être un de: {valid_levels}")
        return v.upper()


class RateLimitSettings(BaseSettings):
    """Configuration limitation de débit"""

    requests_per_window: int = Field(default=100, env="RATE_LIMIT_REQUESTS")
    window_seconds: int = Field(default=3600, env="RATE_LIMIT_WINDOW")


class StorageSettings(BaseSettings):
    """Configuration stockage et rétention"""

    # S3 Configuration
    s3_bucket: Optional[str] = Field(default=None, env="S3_BUCKET")
    s3_region: str = Field(default="us-east-1", env="S3_REGION")
    s3_access_key: Optional[str] = Field(default=None, env="S3_ACCESS_KEY")
    s3_secret_key: Optional[str] = Field(default=None, env="S3_SECRET_KEY")

    # Rétention des données
    data_retention_days: int = Field(default=30, env="DATA_RETENTION_DAYS")
    log_retention_days: int = Field(default=7, env="LOG_RETENTION_DAYS")


class Settings(BaseSettings):
    """Configuration principale du framework OSINT"""

    # Configuration générale
    environment: str = Field(default="development", env="ENVIRONMENT")
    debug: bool = Field(default=False, env="DEBUG")
    app_name: str = "OSINT Framework"
    version: str = "0.1.0"

    def __init__(self, **data):
        super().__init__(**data)
        # Initialisation des sous-configurations après le chargement des settings principales
        self.database = DatabaseSettings()
        self.redis = RedisSettings()
        self.security = SecuritySettings()
        self.osint_apis = OSINTAPISettings()
        self.network = NetworkSettings()
        self.monitoring = MonitoringSettings()
        self.rate_limit = RateLimitSettings()
        self.storage = StorageSettings()

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False

    @validator("environment")
    def validate_environment(cls, v):
        """Validation de l'environnement"""
        valid_envs = ["development", "testing", "staging", "production"]
        if v.lower() not in valid_envs:
            raise ValueError(f"Environnement invalide. Doit être un de: {valid_envs}")
        return v.lower()

    @property
    def is_development(self) -> bool:
        """Vérifie si on est en environnement de développement"""
        return self.environment == "development"

    @property
    def is_production(self) -> bool:
        """Vérifie si on est en environnement de production"""
        return self.environment == "production"


@lru_cache()
def get_settings() -> Settings:
    """
    Factory pour obtenir les settings avec cache LRU
    Utilise le cache pour éviter de recharger la configuration à chaque appel
    """
    return Settings()


# Instance globale des settings
settings = get_settings()