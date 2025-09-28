"""
Système de queues pour les tâches OSINT
"""
import asyncio
import uuid
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass, asdict
import structlog

from .redis_manager import redis_manager

logger = structlog.get_logger(__name__)


class TaskStatus(str, Enum):
    """Statuts des tâches dans les queues"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    RETRY = "retry"
    CANCELLED = "cancelled"


class TaskPriority(int, Enum):
    """Priorités des tâches"""
    LOW = 1
    NORMAL = 5
    HIGH = 8
    CRITICAL = 10


@dataclass
class OSINTTask:
    """Représentation d'une tâche OSINT"""
    id: str
    investigation_id: int
    target_id: int
    module_name: str
    task_type: str
    parameters: Dict[str, Any]
    priority: TaskPriority = TaskPriority.NORMAL
    max_retries: int = 3
    retry_count: int = 0
    timeout: int = 300  # 5 minutes
    created_at: datetime = None
    status: TaskStatus = TaskStatus.PENDING
    assigned_worker: Optional[str] = None
    error_message: Optional[str] = None
    result: Optional[Dict[str, Any]] = None

    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()
        if not self.id:
            self.id = str(uuid.uuid4())

    def to_dict(self) -> Dict[str, Any]:
        """Convertit la tâche en dictionnaire"""
        data = asdict(self)
        data['created_at'] = self.created_at.isoformat()
        data['priority'] = self.priority.value
        data['status'] = self.status.value
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'OSINTTask':
        """Crée une tâche depuis un dictionnaire"""
        data['created_at'] = datetime.fromisoformat(data['created_at'])
        data['priority'] = TaskPriority(data['priority'])
        data['status'] = TaskStatus(data['status'])
        return cls(**data)

    @property
    def should_retry(self) -> bool:
        """Détermine si la tâche peut être relancée"""
        return (
            self.status == TaskStatus.FAILED and
            self.retry_count < self.max_retries
        )

    def mark_failed(self, error_message: str) -> None:
        """Marque la tâche comme échouée"""
        self.status = TaskStatus.FAILED
        self.error_message = error_message
        self.assigned_worker = None

    def mark_completed(self, result: Dict[str, Any]) -> None:
        """Marque la tâche comme terminée"""
        self.status = TaskStatus.COMPLETED
        self.result = result
        self.assigned_worker = None

    def prepare_retry(self) -> None:
        """Prépare la tâche pour un nouvel essai"""
        self.retry_count += 1
        self.status = TaskStatus.RETRY
        self.assigned_worker = None
        self.error_message = None


class OSINTTaskQueue:
    """Gestionnaire de queues pour les tâches OSINT"""

    def __init__(self, queue_prefix: str = "osint:tasks"):
        self.queue_prefix = queue_prefix
        self.worker_id = str(uuid.uuid4())

    def _get_queue_name(self, priority: TaskPriority) -> str:
        """Génère le nom de la queue selon la priorité"""
        return f"{self.queue_prefix}:{priority.name.lower()}"

    def _get_processing_key(self, task_id: str) -> str:
        """Génère la clé pour les tâches en cours de traitement"""
        return f"{self.queue_prefix}:processing:{task_id}"

    def _get_worker_key(self, worker_id: str) -> str:
        """Génère la clé pour les tâches assignées à un worker"""
        return f"{self.queue_prefix}:worker:{worker_id}"

    async def enqueue_task(self, task: OSINTTask) -> bool:
        """Ajoute une tâche à la queue appropriée"""
        try:
            queue_name = self._get_queue_name(task.priority)
            task_data = task.to_dict()

            # Ajout à la queue prioritaire
            success = await redis_manager.push_to_queue(
                queue_name,
                task_data,
                priority=(task.priority == TaskPriority.CRITICAL)
            )

            if success:
                # Stockage des métadonnées de la tâche
                await redis_manager.set_cache(
                    f"{self.queue_prefix}:task:{task.id}",
                    task_data,
                    ttl=86400  # 24 heures
                )

                logger.info(
                    "Tâche ajoutée à la queue",
                    task_id=task.id,
                    priority=task.priority.name,
                    queue=queue_name
                )

            return success

        except Exception as e:
            logger.error("Erreur lors de l'ajout de tâche", task_id=task.id, error=str(e))
            return False

    async def dequeue_task(self, timeout: int = 30) -> Optional[OSINTTask]:
        """Récupère la tâche de plus haute priorité disponible"""
        try:
            # Ordre de priorité des queues (de la plus haute à la plus basse)
            priority_order = [
                TaskPriority.CRITICAL,
                TaskPriority.HIGH,
                TaskPriority.NORMAL,
                TaskPriority.LOW
            ]

            for priority in priority_order:
                queue_name = self._get_queue_name(priority)
                task_data = await redis_manager.pop_from_queue(
                    queue_name,
                    timeout=1,  # Timeout court pour vérifier chaque queue
                    blocking=True
                )

                if task_data:
                    task = OSINTTask.from_dict(task_data["data"])
                    task.status = TaskStatus.RUNNING
                    task.assigned_worker = self.worker_id

                    # Marquer la tâche comme en cours de traitement
                    await redis_manager.set_cache(
                        self._get_processing_key(task.id),
                        task.to_dict(),
                        ttl=task.timeout + 60  # TTL légèrement supérieur au timeout
                    )

                    # Ajouter à la liste des tâches du worker
                    await redis_manager.push_to_queue(
                        self._get_worker_key(self.worker_id),
                        {"task_id": task.id, "started_at": datetime.utcnow().isoformat()}
                    )

                    logger.info(
                        "Tâche récupérée de la queue",
                        task_id=task.id,
                        worker_id=self.worker_id,
                        priority=priority.name
                    )

                    return task

            return None

        except Exception as e:
            logger.error("Erreur lors de la récupération de tâche", error=str(e))
            return None

    async def complete_task(self, task: OSINTTask, result: Dict[str, Any]) -> bool:
        """Marque une tâche comme terminée avec succès"""
        try:
            task.mark_completed(result)

            # Mise à jour des métadonnées
            await redis_manager.set_cache(
                f"{self.queue_prefix}:task:{task.id}",
                task.to_dict(),
                ttl=86400
            )

            # Suppression du traitement en cours
            await redis_manager.delete_cache(self._get_processing_key(task.id))

            # Publication d'un événement
            await redis_manager.publish(
                "osint:task:completed",
                {
                    "task_id": task.id,
                    "investigation_id": task.investigation_id,
                    "module_name": task.module_name,
                    "worker_id": self.worker_id,
                    "result": result
                }
            )

            logger.info("Tâche terminée avec succès", task_id=task.id)
            return True

        except Exception as e:
            logger.error("Erreur lors de la finalisation de tâche", task_id=task.id, error=str(e))
            return False

    async def fail_task(self, task: OSINTTask, error_message: str) -> bool:
        """Marque une tâche comme échouée et gère les tentatives"""
        try:
            task.mark_failed(error_message)

            if task.should_retry:
                # Préparer pour un nouveau essai
                task.prepare_retry()

                # Réajouter à la queue avec délai
                await asyncio.sleep(min(2 ** task.retry_count, 60))  # Backoff exponentiel
                await self.enqueue_task(task)

                logger.warning(
                    "Tâche échouée, tentative de nouveau",
                    task_id=task.id,
                    retry_count=task.retry_count,
                    error=error_message
                )
            else:
                # Plus de tentatives possibles
                await redis_manager.set_cache(
                    f"{self.queue_prefix}:task:{task.id}",
                    task.to_dict(),
                    ttl=86400
                )

                # Publication d'un événement d'échec
                await redis_manager.publish(
                    "osint:task:failed",
                    {
                        "task_id": task.id,
                        "investigation_id": task.investigation_id,
                        "module_name": task.module_name,
                        "error_message": error_message,
                        "retry_count": task.retry_count
                    }
                )

                logger.error(
                    "Tâche définitivement échouée",
                    task_id=task.id,
                    error=error_message,
                    retries=task.retry_count
                )

            # Suppression du traitement en cours
            await redis_manager.delete_cache(self._get_processing_key(task.id))

            return True

        except Exception as e:
            logger.error("Erreur lors de l'échec de tâche", task_id=task.id, error=str(e))
            return False

    async def get_task_status(self, task_id: str) -> Optional[OSINTTask]:
        """Récupère le statut d'une tâche"""
        try:
            task_data = await redis_manager.get_cache(f"{self.queue_prefix}:task:{task_id}")
            if task_data:
                return OSINTTask.from_dict(task_data)
            return None
        except Exception as e:
            logger.error("Erreur lors de la récupération du statut", task_id=task_id, error=str(e))
            return None

    async def get_queue_stats(self) -> Dict[str, Any]:
        """Récupère les statistiques des queues"""
        try:
            stats = {}
            for priority in TaskPriority:
                queue_name = self._get_queue_name(priority)
                length = await redis_manager.get_queue_length(queue_name)
                stats[priority.name.lower()] = length

            # Nombre de tâches en cours de traitement
            processing_keys = await redis_manager.get_pattern_keys(f"{self.queue_prefix}:processing:*")
            stats["processing"] = len(processing_keys)

            return stats

        except Exception as e:
            logger.error("Erreur lors de la récupération des statistiques", error=str(e))
            return {}

    async def cancel_task(self, task_id: str) -> bool:
        """Annule une tâche"""
        try:
            task_data = await redis_manager.get_cache(f"{self.queue_prefix}:task:{task_id}")
            if not task_data:
                return False

            task = OSINTTask.from_dict(task_data)
            task.status = TaskStatus.CANCELLED

            await redis_manager.set_cache(
                f"{self.queue_prefix}:task:{task.id}",
                task.to_dict(),
                ttl=86400
            )

            # Suppression du traitement en cours si nécessaire
            await redis_manager.delete_cache(self._get_processing_key(task.id))

            logger.info("Tâche annulée", task_id=task_id)
            return True

        except Exception as e:
            logger.error("Erreur lors de l'annulation", task_id=task_id, error=str(e))
            return False


# Instance globale de la queue
task_queue = OSINTTaskQueue()