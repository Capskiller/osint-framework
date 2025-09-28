# Guide complet pour créer un framework OSINT modulaire avec Claude Code

## Architecture complète du framework OSINT dockerisé

L'architecture microservices proposée pour un framework OSINT modulaire s'articule autour de plusieurs composants clés communicant via Docker et orchestrés par Claude via le Model Context Protocol (MCP). Cette approche garantit scalabilité, modularité et isolation sécurisée entre les différents modules.

### Structure architecturale recommandée

Le framework s'organise en quatre couches principales : la couche d'orchestration Claude/MCP en haut, suivie de la couche des services OSINT dockerisés, puis l'infrastructure de données et enfin la couche de monitoring et sécurité. Chaque module OSINT fonctionne comme un microservice indépendant dans son propre conteneur Docker, communiquant via des API REST ou WebSocket.

Les patterns architecturaux essentiels incluent le Publisher/Subscriber pour la communication événementielle entre modules, le Module Registry pour la gestion dynamique des modules inspiré de Recon-ng, et l'API Gateway servant de point d'entrée unique avec authentification centralisée. Cette architecture stateless facilite le scaling horizontal et permet l'ajout ou la suppression de modules à chaud.

## Création d'une image Docker template pour modules OSINT

L'image Docker de base constitue le fondement de tous les modules OSINT. Elle doit inclure les outils réseau essentiels, les langages de programmation nécessaires et les configurations de sécurité appropriées.

```dockerfile
# Image base optimisée pour OSINT
FROM python:3.11-slim-bookworm AS osint-base

# Installation des dépendances système communes
RUN apt-get update && apt-get install -y \
    curl wget git dnsutils netcat-traditional \
    nmap whois && rm -rf /var/lib/apt/lists/*

# Création utilisateur non-root pour la sécurité
RUN groupadd -r osint && useradd -r -g osint osint

WORKDIR /app

# Variables d'environnement communes
ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

# Configuration de base pour tous les modules
COPY requirements-base.txt .
RUN pip install --no-cache-dir -r requirements-base.txt

USER osint
```

Cette image utilise une approche multi-stage pour optimiser la taille finale, séparer les dépendances de build des dépendances runtime, et garantir qu'aucun outil de compilation n'est présent dans l'image finale. Les modules spécialisés héritent de cette image de base et ajoutent leurs fonctionnalités spécifiques.

## Structure du fichier claude.md pour projet OSINT

Le fichier `claude.md` sert de configuration persistante pour Claude Code, définissant le contexte, les règles et l'architecture du projet OSINT. Cette configuration agit comme un briefing pré-vol établissant les paramètres critiques avant chaque session de travail.

```markdown
# OSINT Framework - Claude Configuration

## 🚨 RÈGLES CRITIQUES
- NE PAS exposer de données sensibles dans les logs
- Respecter les limites légales et éthiques de l'OSINT
- Toujours valider les sources avant exploitation

## 🎯 CONTEXTE PROJET
- Type : Framework OSINT modulaire
- Architecture : Microservices avec orchestration MCP
- Stack : Python 3.11+, FastMCP, Docker, PostgreSQL, Redis

## 📁 STRUCTURE MODULES
- modules/osint/: Modules de collecte OSINT
- modules/mcp/: Serveurs MCP spécialisés  
- orchestrator/: Logique d'orchestration sous-agents
- docker/: Configurations conteneurs

## 🐝 ORCHESTRATION SOUS-AGENTS
- osint-coordinator: Agent principal de coordination
- data-collector: Collecte données depuis sources publiques
- analyzer: Analyse et enrichissement des données
- reporter: Génération de rapports d'intelligence

## ⚙️ COMMANDES ESSENTIELLES
- docker-compose up osint-stack: Lance l'infrastructure
- mcp-cli start-server osint-server: Démarre serveur MCP
- claude-orchestrator run-analysis: Lance analyse OSINT
```

Le fichier claude.md peut également inclure des imports modulaires pour des configurations spécifiques par environnement ou par module, permettant une personnalisation flexible selon les besoins du projet.

## Implémentation du serveur MCP pour intégration Claude

Le Model Context Protocol permet une communication bidirectionnelle standardisée entre Claude et les modules OSINT. L'implémentation utilise FastMCP pour créer des serveurs Python exposant des outils et ressources aux agents Claude.

```python
from mcp.server.fastmcp import FastMCP
from typing import Dict, List
import docker
import asyncio

# Initialisation du serveur MCP OSINT
mcp = FastMCP("OSINT-Framework")

@mcp.tool()
async def collect_domain_intelligence(domain: str, modules: List[str] = None) -> Dict:
    """
    Collecte d'intelligence sur un domaine via modules OSINT
    """
    if not modules:
        modules = ["whois", "dns", "certificates", "subdomains"]
    
    docker_client = docker.from_env()
    results = {}
    
    for module in modules:
        container = docker_client.containers.run(
            f"osint/{module}:latest",
            command=f"--target {domain} --format json",
            detach=True,
            remove=True,
            network="osint-network"
        )
        
        logs = container.logs(follow=True)
        results[module] = json.loads(logs.decode())
    
    return {
        "target": domain,
        "timestamp": datetime.utcnow().isoformat(),
        "modules_used": modules,
        "results": results
    }

@mcp.resource("osint://analysis/{analysis_id}")
def get_analysis_results(analysis_id: str) -> str:
    """Récupération des résultats d'analyse stockés"""
    return load_analysis_from_storage(analysis_id)
```

La configuration MCP pour Claude Desktop s'effectue via le fichier de configuration JSON spécifiant les serveurs disponibles, leurs commandes de lancement et les variables d'environnement nécessaires.

## Configuration des sous-agents pour orchestration

L'orchestration multi-agents permet de distribuer efficacement les tâches OSINT complexes. Chaque sous-agent se spécialise dans un domaine spécifique et peut travailler en parallèle avec les autres.

Le coordinateur principal planifie les investigations multi-phases, distribue les tâches aux agents spécialisés, consolide les résultats et génère les rapports finaux. Les agents collecteurs se concentrent sur la récupération passive d'informations depuis diverses sources OSINT, tandis que les agents analyseurs effectuent la corrélation multi-sources et l'enrichissement contextuel.

L'orchestration parallèle s'implémente via des patterns asynchrones permettant l'exécution simultanée de multiples tâches de collecte et d'analyse :

```python
async def run_osint_investigation(target: str) -> Dict:
    # Phase 1: Collecte parallèle
    collection_tasks = [
        spawn_subagent("osint-data-collector", f"DNS/WHOIS pour {target}"),
        spawn_subagent("osint-data-collector", f"Scan Shodan pour {target}"),
        spawn_subagent("osint-data-collector", f"Réseaux sociaux pour {target}")
    ]
    
    collection_results = await asyncio.gather(*collection_tasks)
    
    # Phase 2: Analyse et synthèse
    final_report = await spawn_subagent("osint-coordinator",
                                       f"Synthèse investigation {target}")
    
    return final_report
```

## Interface graphique modulaire pour gestion des modules

L'interface utilisateur s'appuie sur React.js avec Material-UI pour créer un dashboard dynamique permettant l'activation et la désactivation des modules OSINT à la demande. La communication temps réel s'effectue via WebSocket pour les mises à jour instantanées du statut des scans.

Le Module Manager implémente le pattern Observer pour surveiller l'état des modules et notifier l'interface des changements. Chaque module expose son état, ses capacités et ses métriques via une API standardisée. L'architecture micro-frontend avec Module Federation permet le chargement dynamique des interfaces spécifiques à chaque module OSINT.

Le backend FastAPI gère les connexions WebSocket et orchestre les modules Docker :

```python
class OSINTOrchestrator:
    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
    
    async def broadcast_update(self, message):
        for connection in self.active_connections:
            await connection.send_text(json.dumps(message))
```

## Meilleures pratiques pour architecture microservices OSINT

L'isolation des responsabilités constitue le principe fondamental : chaque module se concentre sur une source de données spécifique avec une interface standardisée JSON. La configuration externalisée via variables d'environnement ou ConfigMaps facilite la gestion des API keys et des paramètres spécifiques à l'environnement.

Le design stateless des modules sans persistance locale permet le scaling horizontal automatique. Les données sont stockées dans des bases externes (PostgreSQL pour les métadonnées, Redis pour le cache, S3 pour les rapports). La communication inter-services utilise des patterns asynchrones avec retry automatique et circuit breaker pour la résilience.

Le monitoring complet inclut des métriques Prometheus pour chaque module, des logs structurés avec correlation ID pour le tracing distribué, et des health checks standardisés pour la détection automatique des pannes.

## Exemples de modules OSINT dockerisés

### Module GitHub OSINT
Ce module exploite l'API GitHub pour la reconnaissance sur les utilisateurs, repositories et organisations. Il implémente la pagination automatique et le respect des rate limits :

```python
class GitHubOSINTModule:
    async def search_repositories(self, query: str) -> List[Dict]:
        async with aiohttp.ClientSession() as session:
            headers = {'Authorization': f'token {self.token}'}
            url = f"{self.base_url}/search/repositories"
            params = {'q': query, 'per_page': 100, 'sort': 'stars'}
            
            async with session.get(url, headers=headers, params=params) as response:
                data = await response.json()
                return data.get('items', [])
```

### Module Shodan
Intégration complète avec l'API Shodan pour la reconnaissance d'infrastructure, incluant la recherche d'hôtes et la découverte de services exposés. Le module gère automatiquement les limitations du tier gratuit (100 requêtes/mois).

### Modules APIs publiques
Support des principales APIs OSINT gratuites : Have I Been Pwned pour les violations de données, VirusTotal pour l'analyse de malware, Hunter.io pour la découverte d'emails, SecurityTrails pour l'historique DNS. Chaque module standardise les formats de sortie et implémente la gestion des erreurs spécifique à chaque API.

## Communication inter-modules et orchestration Docker Compose

La configuration Docker Compose orchestre l'ensemble des services avec des réseaux segmentés pour l'isolation :

```yaml
version: '3.8'
services:
  api-gateway:
    build: ./services/gateway
    ports:
      - "8080:8080"
    networks:
      - osint-internal
      - osint-external
  
  github-module:
    build: ./modules/github
    environment:
      - GITHUB_API_TOKEN=${GITHUB_API_TOKEN}
    networks:
      - osint-internal
  
  postgres:
    image: postgres:15-alpine
    volumes:
      - postgres-data:/var/lib/postgresql/data
    networks:
      - osint-internal

networks:
  osint-internal:
    driver: bridge
    internal: true
  osint-external:
    driver: bridge

volumes:
  postgres-data:
```

Le service discovery via Consul permet l'enregistrement dynamique des modules et le load balancing automatique. Les patterns de communication incluent REST pour les requêtes synchrones, message queues (RabbitMQ/Redis) pour le traitement asynchrone, et WebSocket pour les mises à jour temps réel.

## Patterns de sécurité pour API keys et données sensibles

La sécurité constitue une priorité absolue dans un framework OSINT. Docker Secrets fournit le mécanisme principal pour stocker les API keys de manière sécurisée, avec chiffrement au repos et en transit. Les secrets sont montés en lecture seule sous `/run/secrets/` et jamais exposés via variables d'environnement.

HashiCorp Vault offre une solution enterprise pour la gestion centralisée des secrets avec rotation automatique :

```python
class SecretManager:
    def get_secret(self, secret_name):
        # Priorité aux Docker secrets
        secret_file = Path(f'/run/secrets/{secret_name}')
        if secret_file.exists():
            return secret_file.read_text().strip()
        
        # Fallback vers Vault
        if self.vault_client:
            response = self.vault_client.secrets.kv.v2.read_secret_version(path=secret_name)
            return response['data']['data']
```

Le chiffrement des données collectées utilise Fernet (AES 128) avec des clés stockées séparément des données. L'isolation réseau entre modules empêche les accès non autorisés, tandis que l'audit logging complet assure la traçabilité de toutes les opérations OSINT.

La conformité GDPR s'implémente via des politiques de rétention automatique, l'anonymisation des données personnelles, et la capacité de suppression sur demande. Le respect des ToS des APIs inclut le rate limiting adaptatif et le monitoring des quotas.

Le scanning de vulnérabilités avec Trivy/Docker Scout s'intègre dans le pipeline CI/CD pour détecter les failles de sécurité avant le déploiement. Falco surveille le comportement runtime des conteneurs et génère des alertes en cas d'activité suspecte.

## Conclusion et recommandations

Ce framework OSINT modulaire avec Claude Code offre une solution complète, sécurisée et scalable pour l'intelligence open source. L'architecture microservices garantit la flexibilité et la maintenabilité, tandis que l'intégration MCP permet une orchestration intelligente via Claude. Les patterns de sécurité implémentés assurent la protection des données sensibles et la conformité réglementaire.

Pour démarrer, commencez par implémenter l'image Docker de base et un module simple comme GitHub OSINT. Ajoutez progressivement les autres composants en testant l'intégration à chaque étape. Priorisez la sécurité dès le début avec Docker Secrets et l'isolation réseau. Documentez chaque module et maintenez le fichier claude.md à jour pour faciliter l'orchestration par Claude.