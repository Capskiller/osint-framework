"""
Serveur MCP (Model Context Protocol) pour l'intégration Claude avec le framework OSINT
Version simplifiée en attendant le SDK MCP officiel
"""
import asyncio
import json
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Any
import docker
import structlog

from core.config import settings
from core.database import get_db_session, db_manager
from core.cache import task_queue, OSINTTask, TaskPriority, redis_manager
from core.models import Investigation, Target, OSINTModule, TargetType, InvestigationStatus

logger = structlog.get_logger(__name__)

# Client Docker pour gérer les containers
docker_client = docker.from_env()


class SimpleMCPServer:
    """Serveur MCP simplifié pour démonstration"""

    def __init__(self, name: str):
        self.name = name
        self.tools = {}
        self.resources = {}

    def tool(self, name: str = None):
        """Décorateur pour enregistrer un outil"""
        def decorator(func):
            tool_name = name or func.__name__
            self.tools[tool_name] = func
            return func
        return decorator

    def resource(self, uri: str):
        """Décorateur pour enregistrer une ressource"""
        def decorator(func):
            self.resources[uri] = func
            return func
        return decorator

    async def run(self):
        """Démarre le serveur simplifié"""
        logger.info(f"Serveur MCP simplifié '{self.name}' démarré")
        logger.info(f"Outils disponibles: {list(self.tools.keys())}")
        logger.info(f"Ressources disponibles: {list(self.resources.keys())}")

        # Pour le moment, juste attendre
        while True:
            await asyncio.sleep(1)


# Initialisation du serveur MCP simplifié
mcp = SimpleMCPServer("OSINT-Framework")


@mcp.tool()
async def collect_domain_intelligence(
    domain: str,
    modules: Optional[List[str]] = None,
    priority: str = "normal"
) -> Dict[str, Any]:
    """
    Lance une collecte d'intelligence complète sur un domaine

    Args:
        domain: Le domaine à analyser (ex: example.com)
        modules: Liste des modules à utiliser (optionnel)
        priority: Priorité de l'investigation (low, normal, high, critical)

    Returns:
        Dictionnaire avec les résultats de l'investigation
    """
    try:
        logger.info("Début de collecte d'intelligence", domain=domain, modules=modules)

        # Validation du domaine
        if not domain or not isinstance(domain, str):
            return {"error": "Domaine invalide", "status": "failed"}

        # Modules par défaut si non spécifiés
        if not modules:
            modules = ["dns", "whois", "certificates", "subdomains"]

        # Conversion de la priorité
        priority_map = {
            "low": TaskPriority.LOW,
            "normal": TaskPriority.NORMAL,
            "high": TaskPriority.HIGH,
            "critical": TaskPriority.CRITICAL
        }
        task_priority = priority_map.get(priority.lower(), TaskPriority.NORMAL)

        # Création d'une nouvelle investigation
        async with db_manager.get_session() as session:
            investigation = Investigation(
                name=f"Intelligence - {domain}",
                description=f"Collecte d'intelligence automatique pour le domaine {domain}",
                status=InvestigationStatus.RUNNING,
                config={
                    "target_domain": domain,
                    "modules_requested": modules,
                    "priority": priority,
                    "automated": True
                },
                started_at=datetime.utcnow()
            )
            session.add(investigation)
            await session.flush()

            # Création de la cible
            target = Target(
                value=domain,
                target_type=TargetType.DOMAIN,
                investigation_id=investigation.id,
                description=f"Domaine principal: {domain}"
            )
            session.add(target)
            await session.flush()

            investigation_id = investigation.id
            target_id = target.id

        # Création des tâches pour chaque module
        tasks_created = []
        for module_name in modules:
            task = OSINTTask(
                id=str(uuid.uuid4()),
                investigation_id=investigation_id,
                target_id=target_id,
                module_name=module_name,
                task_type="domain_intelligence",
                parameters={
                    "domain": domain,
                    "output_format": "json"
                },
                priority=task_priority
            )

            success = await task_queue.enqueue_task(task)
            if success:
                tasks_created.append({
                    "task_id": task.id,
                    "module": module_name,
                    "status": "queued"
                })

        # Publication d'un événement de début d'investigation
        await redis_manager.publish(
            "osint:investigation:started",
            {
                "investigation_id": investigation_id,
                "domain": domain,
                "modules": modules,
                "tasks_count": len(tasks_created)
            }
        )

        return {
            "status": "success",
            "investigation_id": investigation_id,
            "target_id": target_id,
            "domain": domain,
            "modules_launched": modules,
            "tasks_created": tasks_created,
            "priority": priority,
            "estimated_completion": "5-10 minutes"
        }

    except Exception as e:
        logger.error("Erreur lors de la collecte d'intelligence", domain=domain, error=str(e))
        return {
            "status": "error",
            "error": str(e),
            "domain": domain
        }


@mcp.tool()
async def get_investigation_status(investigation_id: int) -> Dict[str, Any]:
    """
    Récupère le statut détaillé d'une investigation

    Args:
        investigation_id: ID de l'investigation à vérifier

    Returns:
        Statut complet de l'investigation avec les résultats
    """
    try:
        async with db_manager.get_session() as session:
            # Récupération de l'investigation
            investigation = await session.get(Investigation, investigation_id)
            if not investigation:
                return {"error": "Investigation non trouvée", "status": "not_found"}

            # Récupération des cibles et résultats
            targets = investigation.targets
            results = investigation.results

            # Statistiques
            total_tasks = len(results) if results else 0
            completed_tasks = len([r for r in results if r.success]) if results else 0
            failed_tasks = len([r for r in results if not r.success]) if results else 0

            # Statut des queues pour cette investigation
            queue_stats = await task_queue.get_queue_stats()

            return {
                "status": "success",
                "investigation": {
                    "id": investigation.id,
                    "name": investigation.name,
                    "status": investigation.status.value,
                    "created_at": investigation.created_at.isoformat(),
                    "started_at": investigation.started_at.isoformat() if investigation.started_at else None,
                    "completed_at": investigation.completed_at.isoformat() if investigation.completed_at else None,
                    "progress_percentage": investigation.progress_percentage,
                    "config": investigation.config
                },
                "targets": [
                    {
                        "id": target.id,
                        "value": target.value,
                        "type": target.target_type.value,
                        "scan_count": target.scan_count
                    }
                    for target in targets
                ],
                "statistics": {
                    "total_tasks": total_tasks,
                    "completed_tasks": completed_tasks,
                    "failed_tasks": failed_tasks,
                    "success_rate": (completed_tasks / total_tasks * 100) if total_tasks > 0 else 0
                },
                "queue_status": queue_stats,
                "results_summary": [
                    {
                        "module": result.module.name,
                        "success": result.success,
                        "execution_time": result.execution_time,
                        "confidence_score": result.confidence_score,
                        "created_at": result.created_at.isoformat()
                    }
                    for result in results
                ] if results else []
            }

    except Exception as e:
        logger.error("Erreur lors de la récupération du statut", investigation_id=investigation_id, error=str(e))
        return {
            "status": "error",
            "error": str(e),
            "investigation_id": investigation_id
        }


@mcp.tool()
async def launch_module_container(
    module_name: str,
    target: str,
    parameters: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Lance un module OSINT spécifique dans un container Docker

    Args:
        module_name: Nom du module à lancer (github, shodan, dns, etc.)
        target: Cible à analyser
        parameters: Paramètres additionnels pour le module

    Returns:
        Résultats de l'exécution du module
    """
    try:
        logger.info("Lancement de module Docker", module=module_name, target=target)

        # Validation du module
        async with db_manager.get_session() as session:
            # Vérification que le module existe et est actif
            module_query = await session.execute(
                "SELECT * FROM osint_modules WHERE name = :name AND status = 'active'",
                {"name": module_name}
            )
            module = module_query.fetchone()

            if not module:
                return {
                    "status": "error",
                    "error": f"Module '{module_name}' non trouvé ou inactif"
                }

        # Préparation des paramètres
        if not parameters:
            parameters = {}

        # Configuration du container
        container_config = {
            "image": f"osint/{module_name}:latest",
            "command": [
                "--target", target,
                "--format", "json",
                "--output", "/tmp/output.json"
            ],
            "environment": {
                "OSINT_MODULE_NAME": module_name,
                "OSINT_TARGET": target,
                "OSINT_OUTPUT_FORMAT": "json"
            },
            "network": "osint-network",
            "remove": True,
            "detach": False,
            "mem_limit": "512m",
            "cpu_count": 1
        }

        # Ajout des paramètres spécifiques
        for key, value in parameters.items():
            container_config["environment"][f"OSINT_{key.upper()}"] = str(value)

        # Exécution du container
        start_time = datetime.utcnow()
        try:
            container = docker_client.containers.run(**container_config)
            logs = container.logs(stdout=True, stderr=True).decode('utf-8')
            execution_time = (datetime.utcnow() - start_time).total_seconds()

            # Tentative de parsing JSON des résultats
            try:
                results = json.loads(logs)
            except json.JSONDecodeError:
                # Si ce n'est pas du JSON, retourner les logs bruts
                results = {"raw_output": logs}

            return {
                "status": "success",
                "module": module_name,
                "target": target,
                "execution_time": execution_time,
                "results": results,
                "container_logs": logs[-1000:]  # Derniers 1000 caractères des logs
            }

        except docker.errors.ContainerError as e:
            return {
                "status": "error",
                "error": f"Erreur d'exécution du container: {str(e)}",
                "module": module_name,
                "target": target,
                "exit_code": e.exit_status
            }

    except Exception as e:
        logger.error("Erreur lors du lancement de module", module=module_name, error=str(e))
        return {
            "status": "error",
            "error": str(e),
            "module": module_name,
            "target": target
        }


@mcp.tool()
async def get_available_modules() -> Dict[str, Any]:
    """
    Récupère la liste des modules OSINT disponibles

    Returns:
        Liste des modules avec leurs capacités et statuts
    """
    try:
        async with db_manager.get_session() as session:
            # Récupération de tous les modules
            modules_query = await session.execute("SELECT * FROM osint_modules ORDER BY name")
            modules = modules_query.fetchall()

            modules_list = []
            for module in modules:
                modules_list.append({
                    "name": module.name,
                    "display_name": module.display_name,
                    "description": module.description,
                    "version": module.version,
                    "status": module.status,
                    "supported_target_types": module.supported_target_types,
                    "requires_api_key": module.requires_api_key,
                    "rate_limit_per_hour": module.rate_limit_per_hour,
                    "success_rate": module.success_rate,
                    "total_executions": module.total_executions
                })

            return {
                "status": "success",
                "modules": modules_list,
                "total_modules": len(modules_list),
                "active_modules": len([m for m in modules_list if m["status"] == "active"])
            }

    except Exception as e:
        logger.error("Erreur lors de la récupération des modules", error=str(e))
        return {
            "status": "error",
            "error": str(e)
        }


@mcp.tool()
async def get_system_health() -> Dict[str, Any]:
    """
    Vérifie l'état de santé complet du système OSINT

    Returns:
        Statut de tous les composants du système
    """
    try:
        # Vérification de la base de données
        db_health = await db_manager.check_connection()

        # Vérification de Redis
        redis_health = await redis_manager.health_check()

        # Statistiques des queues
        queue_stats = await task_queue.get_queue_stats()

        # Vérification Docker
        try:
            docker_info = docker_client.info()
            docker_healthy = True
        except Exception as e:
            docker_info = {"error": str(e)}
            docker_healthy = False

        # Statistiques générales
        async with db_manager.get_session() as session:
            investigations_count = await session.execute("SELECT COUNT(*) FROM investigations")
            active_investigations = await session.execute(
                "SELECT COUNT(*) FROM investigations WHERE status IN ('running', 'pending')"
            )

        return {
            "status": "healthy" if all([db_health, redis_health["status"] == "healthy", docker_healthy]) else "degraded",
            "timestamp": datetime.utcnow().isoformat(),
            "components": {
                "database": {
                    "status": "healthy" if db_health else "unhealthy",
                    "connected": db_health
                },
                "redis": redis_health,
                "docker": {
                    "status": "healthy" if docker_healthy else "unhealthy",
                    "info": docker_info
                },
                "queues": queue_stats
            },
            "statistics": {
                "total_investigations": investigations_count.scalar() if db_health else 0,
                "active_investigations": active_investigations.scalar() if db_health else 0
            }
        }

    except Exception as e:
        logger.error("Erreur lors de la vérification de santé", error=str(e))
        return {
            "status": "unhealthy",
            "error": str(e),
            "timestamp": datetime.utcnow().isoformat()
        }


@mcp.resource("osint://analysis/{analysis_id}")
async def get_analysis_results(analysis_id: str) -> Dict[str, Any]:
    """
    Récupère les résultats détaillés d'une analyse OSINT

    Args:
        analysis_id: ID de l'investigation ou du résultat

    Returns:
        Ressource contenant les résultats détaillés
    """
    try:
        # Tentative de récupération depuis le cache
        cached_result = await redis_manager.get_cache(f"analysis:{analysis_id}")
        if cached_result:
            return Resource(
                uri=f"osint://analysis/{analysis_id}",
                name=f"Analysis {analysis_id}",
                mimeType="application/json",
                text=json.dumps(cached_result, indent=2)
            )

        # Récupération depuis la base de données
        async with db_manager.get_session() as session:
            if analysis_id.isdigit():
                # C'est un ID d'investigation
                investigation = await session.get(Investigation, int(analysis_id))
                if investigation:
                    results_data = {
                        "investigation": {
                            "id": investigation.id,
                            "name": investigation.name,
                            "status": investigation.status.value,
                            "created_at": investigation.created_at.isoformat()
                        },
                        "results": [
                            {
                                "module": result.module.name,
                                "target": result.target.value,
                                "success": result.success,
                                "data": result.data,
                                "confidence_score": result.confidence_score
                            }
                            for result in investigation.results
                        ]
                    }

                    # Cache du résultat
                    await redis_manager.set_cache(
                        f"analysis:{analysis_id}",
                        results_data,
                        ttl=3600  # 1 heure
                    )

                    return {
                        "uri": f"osint://analysis/{analysis_id}",
                        "name": f"Investigation {investigation.name}",
                        "mimeType": "application/json",
                        "data": results_data
                    }

        # Aucun résultat trouvé
        return {
            "uri": f"osint://analysis/{analysis_id}",
            "name": f"Analysis {analysis_id} - Not Found",
            "mimeType": "application/json",
            "data": {"error": "Analysis not found", "id": analysis_id}
        }

    except Exception as e:
        logger.error("Erreur lors de la récupération d'analyse", analysis_id=analysis_id, error=str(e))
        return {
            "uri": f"osint://analysis/{analysis_id}",
            "name": f"Analysis {analysis_id} - Error",
            "mimeType": "application/json",
            "data": {"error": str(e), "id": analysis_id}
        }


async def main():
    """Point d'entrée principal du serveur MCP"""
    logger.info("Démarrage du serveur MCP OSINT")

    # Initialisation de la base de données
    try:
        await db_manager.check_connection()
        logger.info("Connexion à la base de données établie")
    except Exception as e:
        logger.error("Impossible de se connecter à la base de données", error=str(e))
        raise

    # Vérification de Redis
    try:
        redis_healthy = await redis_manager.ping()
        if not redis_healthy:
            raise Exception("Redis non disponible")
        logger.info("Connexion à Redis établie")
    except Exception as e:
        logger.error("Impossible de se connecter à Redis", error=str(e))
        raise

    # Démarrage du serveur
    logger.info(
        "Serveur MCP OSINT démarré",
        host=settings.network.mcp_server_host,
        port=settings.network.mcp_server_port
    )

    # Le serveur FastMCP gère automatiquement le démarrage
    await mcp.run()


if __name__ == "__main__":
    asyncio.run(main())