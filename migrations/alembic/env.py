"""
Configuration Alembic pour les migrations de la base de données OSINT
"""
import asyncio
from logging.config import fileConfig
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from alembic import context

# Importation des modèles pour la détection automatique
from core.models.base import Base
from core.config import settings

# Configuration Alembic
config = context.config

# Configuration du logging
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Métadonnées pour la génération automatique
target_metadata = Base.metadata

# Autres valeurs depuis config, définies par les besoins


def get_url():
    """Récupère l'URL de la base de données depuis la configuration"""
    return settings.database.url


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.
    """
    url = get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
        include_schemas=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Exécute les migrations avec une connexion existante"""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
        include_schemas=True,
        # Options spécifiques pour PostgreSQL
        render_as_batch=False,
        # Fonction pour inclure ou exclure des objets
        include_object=include_object,
    )

    with context.begin_transaction():
        context.run_migrations()


def include_object(object, name, type_, reflected, compare_to):
    """
    Détermine si un objet doit être inclus dans la migration
    """
    # Exclure les tables système
    if type_ == "table" and name in ["spatial_ref_sys", "geography_columns", "geometry_columns"]:
        return False

    # Exclure les index automatiques de PostgreSQL
    if type_ == "index" and name.startswith("_"):
        return False

    return True


async def run_async_migrations() -> None:
    """Exécute les migrations en mode asynchrone"""
    # Configuration du moteur asynchrone
    connectable = create_async_engine(
        get_url(),
        poolclass=pool.NullPool,
        echo=settings.debug,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.
    """
    asyncio.run(run_async_migrations())


# Détermination du mode d'exécution
if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()