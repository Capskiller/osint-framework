"""
Registre de modules OSINT pour la découverte et gestion dynamique
Inspiré de Recon-ng mais adapté pour l'architecture containerisée
"""
import asyncio
import json
import os
from datetime import datetime
from typing import Dict, List, Optional, Any, Set
from pathlib import Path
import docker
import structlog
from sqlalchemy import select, update, delete
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.database import get_db_session, db_manager
from core.models import OSINTModule, ModuleStatus
from core.cache import redis_manager

logger = structlog.get_logger(__name__)


class ModuleRegistry:
    """Registre centralisé des modules OSINT"""

    def __init__(self):
        self.docker_client = docker.from_env()
        self.modules_cache = {}
        self.discovery_paths = [
            "./modules/osint",
            "/app/modules/osint"
        ]
        self.module_prefix = "osint/"

    async def discover_modules(self) -> List[Dict[str, Any]]:
        """Découvre automatiquement les modules OSINT disponibles"""
        discovered_modules = []

        # Découverte depuis le système de fichiers
        filesystem_modules = await self._discover_from_filesystem()
        discovered_modules.extend(filesystem_modules)

        # Découverte depuis les images Docker
        docker_modules = await self._discover_from_docker()
        discovered_modules.extend(docker_modules)

        # Découverte depuis le registre Docker
        registry_modules = await self._discover_from_registry()
        discovered_modules.extend(registry_modules)

        logger.info(f"Découverte terminée : {len(discovered_modules)} modules trouvés")
        return discovered_modules

    async def _discover_from_filesystem(self) -> List[Dict[str, Any]]:
        """Découvre les modules depuis le système de fichiers"""
        modules = []

        for discovery_path in self.discovery_paths:
            path = Path(discovery_path)
            if not path.exists():
                continue

            logger.debug(f"Scan du répertoire : {path}")

            for module_dir in path.iterdir():
                if not module_dir.is_dir():
                    continue

                module_config = await self._load_module_config(module_dir)
                if module_config:
                    module_config["discovery_source"] = "filesystem"
                    module_config["module_path"] = str(module_dir)
                    modules.append(module_config)

        return modules

    async def _discover_from_docker(self) -> List[Dict[str, Any]]:
        """Découvre les modules depuis les images Docker locales"""
        modules = []

        try:
            # Liste des images Docker avec le préfixe OSINT
            images = self.docker_client.images.list(name=f"{self.module_prefix}*")

            for image in images:
                for tag in image.tags:
                    if not tag.startswith(self.module_prefix):
                        continue

                    module_name = tag.replace(f"{self.module_prefix}", "").split(":")[0]
                    module_config = await self._extract_module_config_from_image(image, module_name)

                    if module_config:
                        module_config["discovery_source"] = "docker_local"
                        module_config["docker_image"] = tag
                        modules.append(module_config)

        except Exception as e:
            logger.error(f"Erreur lors de la découverte Docker : {e}")

        return modules

    async def _discover_from_registry(self) -> List[Dict[str, Any]]:
        """Découvre les modules depuis un registre Docker distant"""
        modules = []

        # TODO: Implémenter la découverte depuis un registre Docker
        # Nécessite configuration du registre dans settings

        return modules

    async def _load_module_config(self, module_dir: Path) -> Optional[Dict[str, Any]]:
        """Charge la configuration d'un module depuis son répertoire"""
        config_file = module_dir / "module.json"

        if not config_file.exists():
            # Tentative de génération automatique
            return await self._generate_module_config(module_dir)

        try:
            with open(config_file, 'r') as f:
                config = json.load(f)

            # Validation de la configuration
            if self._validate_module_config(config):
                config["name"] = config.get("name", module_dir.name)
                return config

        except Exception as e:
            logger.warning(f"Erreur lors du chargement de {config_file}: {e}")

        return None

    async def _generate_module_config(self, module_dir: Path) -> Optional[Dict[str, Any]]:
        """Génère automatiquement une configuration de module"""
        module_name = module_dir.name

        # Recherche d'un Dockerfile
        dockerfile_path = module_dir / "Dockerfile"
        if not dockerfile_path.exists():
            return None

        # Configuration par défaut
        config = {
            "name": module_name,
            "display_name": module_name.title(),
            "description": f"Module OSINT {module_name}",
            "version": "1.0.0",
            "docker_image": f"{self.module_prefix}{module_name}:latest",
            "supported_target_types": ["domain", "ip", "url"],
            "required_config": {},
            "optional_config": {},
            "rate_limit_per_hour": 100,
            "requires_api_key": False,
            "auto_generated": True
        }

        # Analyse du Dockerfile pour plus de détails
        try:
            with open(dockerfile_path, 'r') as f:
                dockerfile_content = f.read()

            # Extraction des variables d'environnement
            env_vars = self._extract_env_vars_from_dockerfile(dockerfile_content)
            if env_vars:
                config["optional_config"] = env_vars

        except Exception as e:
            logger.debug(f"Impossible d'analyser le Dockerfile de {module_name}: {e}")

        return config

    async def _extract_module_config_from_image(self, image, module_name: str) -> Optional[Dict[str, Any]]:
        """Extrait la configuration d'un module depuis une image Docker"""
        try:
            # Inspection de l'image pour les labels
            image_info = image.attrs
            labels = image_info.get("Config", {}).get("Labels", {}) or {}

            config = {
                "name": module_name,
                "display_name": labels.get("osint.module.display_name", module_name.title()),
                "description": labels.get("osint.module.description", f"Module OSINT {module_name}"),
                "version": labels.get("osint.module.version", "1.0.0"),
                "docker_image": image.tags[0] if image.tags else f"{self.module_prefix}{module_name}:latest",
                "supported_target_types": json.loads(labels.get("osint.module.target_types", '["domain"]')),
                "requires_api_key": labels.get("osint.module.requires_api_key", "false").lower() == "true",
                "rate_limit_per_hour": int(labels.get("osint.module.rate_limit", "100")),
                "required_config": json.loads(labels.get("osint.module.required_config", "{}")),
                "optional_config": json.loads(labels.get("osint.module.optional_config", "{}")),
                "created_at": image_info.get("Created"),
                "size": image_info.get("Size", 0)
            }

            return config

        except Exception as e:
            logger.warning(f"Erreur lors de l'extraction de config pour {module_name}: {e}")
            return None

    def _extract_env_vars_from_dockerfile(self, dockerfile_content: str) -> Dict[str, str]:
        """Extrait les variables d'environnement d'un Dockerfile"""
        env_vars = {}
        lines = dockerfile_content.split('\n')

        for line in lines:
            line = line.strip()
            if line.startswith('ENV '):
                # Parse ENV instructions
                env_part = line[4:].strip()
                if '=' in env_part:
                    parts = env_part.split('=', 1)
                    key = parts[0].strip()
                    value = parts[1].strip().strip('"\'')
                    env_vars[key] = value

        return env_vars

    def _validate_module_config(self, config: Dict[str, Any]) -> bool:
        """Valide la configuration d'un module"""
        required_fields = ["name", "display_name", "version", "docker_image"]

        for field in required_fields:
            if field not in config:
                logger.warning(f"Champ requis manquant: {field}")
                return False

        return True

    async def register_module(self, module_config: Dict[str, Any]) -> bool:
        """Enregistre un module dans la base de données"""
        try:
            async with db_manager.get_session() as session:
                # Vérification si le module existe déjà
                stmt = select(OSINTModule).where(OSINTModule.name == module_config["name"])
                result = await session.execute(stmt)
                existing_module = result.scalar_one_or_none()

                if existing_module:
                    # Mise à jour du module existant
                    await self._update_existing_module(session, existing_module, module_config)
                    logger.info(f"Module mis à jour: {module_config['name']}")
                else:
                    # Création d'un nouveau module
                    await self._create_new_module(session, module_config)
                    logger.info(f"Nouveau module enregistré: {module_config['name']}")

                await session.commit()

            # Mise à jour du cache
            await self._update_module_cache(module_config["name"])

            return True

        except Exception as e:
            logger.error(f"Erreur lors de l'enregistrement du module {module_config['name']}: {e}")
            return False

    async def _create_new_module(self, session: AsyncSession, config: Dict[str, Any]) -> None:
        """Crée un nouveau module dans la base de données"""
        module = OSINTModule(
            name=config["name"],
            display_name=config["display_name"],
            description=config.get("description"),
            version=config["version"],
            docker_image=config["docker_image"],
            status=ModuleStatus.ACTIVE,
            supported_target_types=config.get("supported_target_types", []),
            required_config=config.get("required_config", {}),
            optional_config=config.get("optional_config", {}),
            rate_limit_per_hour=config.get("rate_limit_per_hour"),
            requires_api_key=config.get("requires_api_key", False)
        )

        session.add(module)

    async def _update_existing_module(
        self,
        session: AsyncSession,
        module: OSINTModule,
        config: Dict[str, Any]
    ) -> None:
        """Met à jour un module existant"""
        module.display_name = config["display_name"]
        module.description = config.get("description", module.description)
        module.version = config["version"]
        module.docker_image = config["docker_image"]
        module.supported_target_types = config.get("supported_target_types", module.supported_target_types)
        module.required_config = config.get("required_config", module.required_config)
        module.optional_config = config.get("optional_config", module.optional_config)
        module.rate_limit_per_hour = config.get("rate_limit_per_hour", module.rate_limit_per_hour)
        module.requires_api_key = config.get("requires_api_key", module.requires_api_key)

    async def get_module(self, module_name: str) -> Optional[Dict[str, Any]]:
        """Récupère les informations d'un module"""
        # Vérification du cache
        if module_name in self.modules_cache:
            return self.modules_cache[module_name]

        # Récupération depuis la base de données
        try:
            async with db_manager.get_session() as session:
                stmt = select(OSINTModule).where(OSINTModule.name == module_name)
                result = await session.execute(stmt)
                module = result.scalar_one_or_none()

                if module:
                    module_data = {
                        "id": module.id,
                        "name": module.name,
                        "display_name": module.display_name,
                        "description": module.description,
                        "version": module.version,
                        "docker_image": module.docker_image,
                        "status": module.status.value,
                        "supported_target_types": module.supported_target_types,
                        "required_config": module.required_config,
                        "optional_config": module.optional_config,
                        "rate_limit_per_hour": module.rate_limit_per_hour,
                        "requires_api_key": module.requires_api_key,
                        "success_rate": module.success_rate,
                        "total_executions": module.total_executions
                    }

                    # Mise en cache
                    self.modules_cache[module_name] = module_data
                    return module_data

        except Exception as e:
            logger.error(f"Erreur lors de la récupération du module {module_name}: {e}")

        return None

    async def list_modules(self, status_filter: Optional[ModuleStatus] = None) -> List[Dict[str, Any]]:
        """Liste tous les modules disponibles"""
        try:
            async with db_manager.get_session() as session:
                stmt = select(OSINTModule)
                if status_filter:
                    stmt = stmt.where(OSINTModule.status == status_filter)

                result = await session.execute(stmt)
                modules = result.scalars().all()

                return [
                    {
                        "id": module.id,
                        "name": module.name,
                        "display_name": module.display_name,
                        "description": module.description,
                        "version": module.version,
                        "status": module.status.value,
                        "supported_target_types": module.supported_target_types,
                        "requires_api_key": module.requires_api_key,
                        "success_rate": module.success_rate,
                        "total_executions": module.total_executions
                    }
                    for module in modules
                ]

        except Exception as e:
            logger.error(f"Erreur lors de la liste des modules: {e}")
            return []

    async def update_module_status(self, module_name: str, status: ModuleStatus) -> bool:
        """Met à jour le statut d'un module"""
        try:
            async with db_manager.get_session() as session:
                stmt = (
                    update(OSINTModule)
                    .where(OSINTModule.name == module_name)
                    .values(status=status)
                )
                await session.execute(stmt)
                await session.commit()

            # Invalidation du cache
            if module_name in self.modules_cache:
                del self.modules_cache[module_name]

            logger.info(f"Statut du module {module_name} mis à jour: {status.value}")
            return True

        except Exception as e:
            logger.error(f"Erreur lors de la mise à jour du statut de {module_name}: {e}")
            return False

    async def _update_module_cache(self, module_name: str) -> None:
        """Met à jour le cache pour un module spécifique"""
        if module_name in self.modules_cache:
            del self.modules_cache[module_name]

        # Rechargement depuis la base
        await self.get_module(module_name)

    async def validate_module_docker_image(self, docker_image: str) -> bool:
        """Valide qu'une image Docker est disponible et fonctionnelle"""
        try:
            # Test de pull de l'image
            self.docker_client.images.pull(docker_image)

            # Test d'exécution basique
            container = self.docker_client.containers.run(
                docker_image,
                command="--help",
                remove=True,
                detach=False,
                timeout=30
            )

            logger.info(f"Image Docker validée: {docker_image}")
            return True

        except Exception as e:
            logger.error(f"Validation échouée pour l'image {docker_image}: {e}")
            return False

    async def refresh_all_modules(self) -> Dict[str, Any]:
        """Actualise tous les modules (découverte + enregistrement)"""
        logger.info("Début de l'actualisation des modules")

        # Découverte des modules
        discovered_modules = await self.discover_modules()

        # Statistiques
        stats = {
            "discovered": len(discovered_modules),
            "registered": 0,
            "updated": 0,
            "errors": 0
        }

        # Enregistrement des modules découverts
        for module_config in discovered_modules:
            try:
                success = await self.register_module(module_config)
                if success:
                    stats["registered"] += 1
                else:
                    stats["errors"] += 1

            except Exception as e:
                logger.error(f"Erreur lors de l'enregistrement de {module_config.get('name', 'unknown')}: {e}")
                stats["errors"] += 1

        # Nettoyage du cache
        self.modules_cache.clear()

        logger.info("Actualisation des modules terminée", **stats)
        return stats


# Instance globale du registre
module_registry = ModuleRegistry()


async def load_default_modules() -> None:
    """Charge les modules par défaut au démarrage"""
    logger.info("Chargement des modules par défaut")

    # Modules de base à créer
    default_modules = [
        {
            "name": "dns",
            "display_name": "DNS Analysis",
            "description": "Analyse DNS complète avec résolution de sous-domaines",
            "version": "1.0.0",
            "docker_image": "osint/dns:latest",
            "supported_target_types": ["domain"],
            "required_config": {},
            "optional_config": {"timeout": "30", "max_subdomains": "1000"},
            "rate_limit_per_hour": 500,
            "requires_api_key": False
        },
        {
            "name": "whois",
            "display_name": "WHOIS Lookup",
            "description": "Requêtes WHOIS pour informations de domaine",
            "version": "1.0.0",
            "docker_image": "osint/whois:latest",
            "supported_target_types": ["domain", "ip"],
            "required_config": {},
            "optional_config": {},
            "rate_limit_per_hour": 100,
            "requires_api_key": False
        },
        {
            "name": "github",
            "display_name": "GitHub OSINT",
            "description": "Reconnaissance GitHub pour utilisateurs et repositories",
            "version": "1.0.0",
            "docker_image": "osint/github:latest",
            "supported_target_types": ["username", "email", "company"],
            "required_config": {"github_token": "Token d'accès GitHub"},
            "optional_config": {"include_forks": "false", "max_repos": "100"},
            "rate_limit_per_hour": 5000,
            "requires_api_key": True
        }
    ]

    # Enregistrement des modules par défaut
    for module_config in default_modules:
        try:
            await module_registry.register_module(module_config)
        except Exception as e:
            logger.error(f"Erreur lors du chargement du module {module_config['name']}: {e}")

    logger.info(f"Modules par défaut chargés: {len(default_modules)}")