"""
Gestionnaire Redis pour cache, queues et communication pub/sub
"""
import asyncio
import json
import pickle
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Union
import redis.asyncio as redis
from redis.asyncio import ConnectionPool
import structlog

from ..config import settings

logger = structlog.get_logger(__name__)


class RedisManager:
    """Gestionnaire centralisé pour Redis"""

    def __init__(self):
        self._pool: Optional[ConnectionPool] = None
        self._client: Optional[redis.Redis] = None
        self._pubsub_client: Optional[redis.Redis] = None

    def _create_pool(self) -> ConnectionPool:
        """Crée le pool de connexions Redis"""
        if self._pool is not None:
            return self._pool

        pool_kwargs = {
            "host": settings.redis.host,
            "port": settings.redis.port,
            "db": settings.redis.db,
            "decode_responses": False,  # Permet de stocker des données binaires
            "retry_on_timeout": True,
            "health_check_interval": 30,
            "max_connections": 50,
        }

        if settings.redis.password:
            pool_kwargs["password"] = settings.redis.password

        self._pool = ConnectionPool(**pool_kwargs)
        logger.info("Pool de connexions Redis créé")
        return self._pool

    @property
    def client(self) -> redis.Redis:
        """Client Redis principal"""
        if self._client is None:
            pool = self._create_pool()
            self._client = redis.Redis(connection_pool=pool)
        return self._client

    @property
    def pubsub_client(self) -> redis.Redis:
        """Client Redis dédié au pub/sub"""
        if self._pubsub_client is None:
            pool = self._create_pool()
            self._pubsub_client = redis.Redis(connection_pool=pool)
        return self._pubsub_client

    async def ping(self) -> bool:
        """Vérifie la connexion Redis"""
        try:
            await self.client.ping()
            return True
        except Exception as e:
            logger.error("Erreur de connexion Redis", error=str(e))
            return False

    async def close(self) -> None:
        """Ferme les connexions Redis"""
        if self._client:
            await self._client.close()
        if self._pubsub_client:
            await self._pubsub_client.close()
        if self._pool:
            await self._pool.disconnect()
        logger.info("Connexions Redis fermées")

    # ========================================================================
    # Cache Operations
    # ========================================================================

    async def set_cache(
        self,
        key: str,
        value: Any,
        ttl: Optional[int] = None,
        serialize: bool = True
    ) -> bool:
        """Stocke une valeur dans le cache"""
        try:
            # Sérialisation de la valeur
            if serialize:
                if isinstance(value, (dict, list)):
                    stored_value = json.dumps(value)
                else:
                    stored_value = pickle.dumps(value)
            else:
                stored_value = value

            # Stockage avec TTL optionnel
            if ttl:
                await self.client.setex(key, ttl, stored_value)
            else:
                await self.client.set(key, stored_value)

            logger.debug("Valeur stockée en cache", key=key, ttl=ttl)
            return True

        except Exception as e:
            logger.error("Erreur lors du stockage en cache", key=key, error=str(e))
            return False

    async def get_cache(
        self,
        key: str,
        deserialize: bool = True,
        default: Any = None
    ) -> Any:
        """Récupère une valeur du cache"""
        try:
            value = await self.client.get(key)
            if value is None:
                return default

            # Désérialisation
            if deserialize:
                try:
                    # Tentative de désérialisation JSON
                    return json.loads(value)
                except (json.JSONDecodeError, TypeError):
                    try:
                        # Tentative de désérialisation Pickle
                        return pickle.loads(value)
                    except (pickle.PickleError, TypeError):
                        return value.decode() if isinstance(value, bytes) else value
            else:
                return value.decode() if isinstance(value, bytes) else value

        except Exception as e:
            logger.error("Erreur lors de la récupération du cache", key=key, error=str(e))
            return default

    async def delete_cache(self, *keys: str) -> int:
        """Supprime des clés du cache"""
        try:
            result = await self.client.delete(*keys)
            logger.debug("Clés supprimées du cache", keys=keys, count=result)
            return result
        except Exception as e:
            logger.error("Erreur lors de la suppression du cache", keys=keys, error=str(e))
            return 0

    async def cache_exists(self, key: str) -> bool:
        """Vérifie si une clé existe dans le cache"""
        try:
            return bool(await self.client.exists(key))
        except Exception as e:
            logger.error("Erreur lors de la vérification d'existence", key=key, error=str(e))
            return False

    async def set_cache_ttl(self, key: str, ttl: int) -> bool:
        """Définit un TTL pour une clé existante"""
        try:
            result = await self.client.expire(key, ttl)
            logger.debug("TTL défini pour la clé", key=key, ttl=ttl)
            return bool(result)
        except Exception as e:
            logger.error("Erreur lors de la définition du TTL", key=key, error=str(e))
            return False

    # ========================================================================
    # Queue Operations
    # ========================================================================

    async def push_to_queue(
        self,
        queue_name: str,
        item: Any,
        priority: bool = False
    ) -> bool:
        """Ajoute un élément à une queue"""
        try:
            serialized_item = json.dumps({
                "data": item,
                "timestamp": datetime.utcnow().isoformat(),
                "id": f"task_{datetime.now().timestamp()}"
            })

            if priority:
                # Ajoute au début de la queue (priorité haute)
                await self.client.lpush(queue_name, serialized_item)
            else:
                # Ajoute à la fin de la queue (priorité normale)
                await self.client.rpush(queue_name, serialized_item)

            logger.debug("Élément ajouté à la queue", queue=queue_name, priority=priority)
            return True

        except Exception as e:
            logger.error("Erreur lors de l'ajout à la queue", queue=queue_name, error=str(e))
            return False

    async def pop_from_queue(
        self,
        queue_name: str,
        timeout: Optional[int] = None,
        blocking: bool = True
    ) -> Optional[Dict[str, Any]]:
        """Récupère un élément d'une queue"""
        try:
            if blocking and timeout:
                # Pop bloquant avec timeout
                result = await self.client.blpop(queue_name, timeout=timeout)
                if result:
                    _, item = result
                else:
                    return None
            elif blocking:
                # Pop bloquant sans timeout
                _, item = await self.client.blpop(queue_name)
            else:
                # Pop non-bloquant
                item = await self.client.lpop(queue_name)
                if item is None:
                    return None

            # Désérialisation
            return json.loads(item)

        except Exception as e:
            logger.error("Erreur lors de la récupération de la queue", queue=queue_name, error=str(e))
            return None

    async def get_queue_length(self, queue_name: str) -> int:
        """Retourne la longueur d'une queue"""
        try:
            return await self.client.llen(queue_name)
        except Exception as e:
            logger.error("Erreur lors de la récupération de la longueur de queue", queue=queue_name, error=str(e))
            return 0

    async def clear_queue(self, queue_name: str) -> bool:
        """Vide complètement une queue"""
        try:
            await self.client.delete(queue_name)
            logger.info("Queue vidée", queue=queue_name)
            return True
        except Exception as e:
            logger.error("Erreur lors de la suppression de la queue", queue=queue_name, error=str(e))
            return False

    # ========================================================================
    # Pub/Sub Operations
    # ========================================================================

    async def publish(self, channel: str, message: Dict[str, Any]) -> int:
        """Publie un message sur un channel"""
        try:
            message_data = {
                "timestamp": datetime.utcnow().isoformat(),
                "data": message
            }
            result = await self.pubsub_client.publish(channel, json.dumps(message_data))
            logger.debug("Message publié", channel=channel, subscribers=result)
            return result
        except Exception as e:
            logger.error("Erreur lors de la publication", channel=channel, error=str(e))
            return 0

    async def subscribe_to_channels(self, *channels: str):
        """Souscrit à des channels pub/sub"""
        try:
            pubsub = self.pubsub_client.pubsub()
            await pubsub.subscribe(*channels)
            logger.info("Souscription aux channels", channels=channels)
            return pubsub
        except Exception as e:
            logger.error("Erreur lors de la souscription", channels=channels, error=str(e))
            return None

    # ========================================================================
    # Utilities
    # ========================================================================

    async def health_check(self) -> Dict[str, Any]:
        """Vérifie l'état de Redis et retourne des statistiques"""
        try:
            start_time = asyncio.get_event_loop().time()
            await self.client.ping()
            response_time = (asyncio.get_event_loop().time() - start_time) * 1000

            # Informations sur Redis
            info = await self.client.info()

            return {
                "status": "healthy",
                "response_time_ms": round(response_time, 2),
                "version": info.get("redis_version"),
                "connected_clients": info.get("connected_clients"),
                "used_memory": info.get("used_memory_human"),
                "total_commands_processed": info.get("total_commands_processed"),
                "uptime_seconds": info.get("uptime_in_seconds"),
            }

        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e),
                "host": settings.redis.host,
                "port": settings.redis.port,
            }

    async def get_pattern_keys(self, pattern: str) -> List[str]:
        """Récupère toutes les clés correspondant à un pattern"""
        try:
            keys = await self.client.keys(pattern)
            return [key.decode() if isinstance(key, bytes) else key for key in keys]
        except Exception as e:
            logger.error("Erreur lors de la récupération des clés", pattern=pattern, error=str(e))
            return []

    async def flush_database(self) -> bool:
        """Vide complètement la base Redis (utilisation avec précaution)"""
        if settings.environment != "testing":
            raise RuntimeError("Flush de la base Redis autorisé uniquement en mode test")

        try:
            await self.client.flushdb()
            logger.warning("Base Redis vidée")
            return True
        except Exception as e:
            logger.error("Erreur lors du flush de la base", error=str(e))
            return False


# Instance globale du gestionnaire Redis
redis_manager = RedisManager()


# Fonctions utilitaires pour faciliter l'usage
async def cache_get(key: str, default: Any = None) -> Any:
    """Raccourci pour récupérer une valeur du cache"""
    return await redis_manager.get_cache(key, default=default)


async def cache_set(key: str, value: Any, ttl: Optional[int] = None) -> bool:
    """Raccourci pour stocker une valeur en cache"""
    return await redis_manager.set_cache(key, value, ttl=ttl)


async def queue_push(queue: str, item: Any, priority: bool = False) -> bool:
    """Raccourci pour ajouter à une queue"""
    return await redis_manager.push_to_queue(queue, item, priority=priority)


async def queue_pop(queue: str, timeout: Optional[int] = None) -> Optional[Dict[str, Any]]:
    """Raccourci pour récupérer d'une queue"""
    return await redis_manager.pop_from_queue(queue, timeout=timeout)


async def publish_event(channel: str, event_type: str, data: Dict[str, Any]) -> int:
    """Raccourci pour publier un événement"""
    message = {
        "event_type": event_type,
        "data": data
    }
    return await redis_manager.publish(channel, message)