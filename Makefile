# Framework OSINT - Makefile pour l'orchestration
# Utilisation: make <command>

.PHONY: help build up down restart logs clean test security monitoring

# Configuration par défaut
COMPOSE_FILE := docker-compose.yml
PROJECT_NAME := osint-framework

# ==============================================================================
# Aide et documentation
# ==============================================================================

help: ## Affiche cette aide
	@echo "Framework OSINT - Commandes disponibles:"
	@echo ""
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  %-20s %s\n", $$1, $$2}'
	@echo ""
	@echo "Profiles disponibles:"
	@echo "  - default: Services de base (API, MCP, modules core)"
	@echo "  - monitoring: Ajout de Prometheus/Grafana"
	@echo "  - security: Ajout de HashiCorp Vault"
	@echo "  - premium: Modules nécessitant des APIs payantes"

# ==============================================================================
# Construction et déploiement
# ==============================================================================

build: ## Construit toutes les images Docker
	@echo "🔧 Construction des images Docker..."
	@chmod +x docker/base/build.sh
	@./docker/base/build.sh
	@docker-compose build --parallel

build-base: ## Construit uniquement l'image de base OSINT
	@echo "🔧 Construction de l'image de base OSINT..."
	@chmod +x docker/base/build.sh
	@./docker/base/build.sh

up: ## Lance l'infrastructure complète
	@echo "🚀 Lancement de l'infrastructure OSINT..."
	@docker-compose up -d
	@echo "✅ Infrastructure démarrée!"
	@make status

up-monitoring: ## Lance avec monitoring (Prometheus/Grafana)
	@echo "🚀 Lancement avec monitoring..."
	@docker-compose --profile monitoring up -d
	@make status

up-security: ## Lance avec sécurité avancée (Vault)
	@echo "🚀 Lancement avec sécurité avancée..."
	@docker-compose --profile security up -d
	@make status

up-full: ## Lance tous les services (monitoring + sécurité)
	@echo "🚀 Lancement complet..."
	@docker-compose --profile monitoring --profile security up -d
	@make status

down: ## Arrête tous les services
	@echo "🛑 Arrêt de l'infrastructure..."
	@docker-compose down
	@echo "✅ Infrastructure arrêtée!"

restart: ## Redémarre tous les services
	@echo "🔄 Redémarrage de l'infrastructure..."
	@docker-compose restart
	@make status

# ==============================================================================
# Monitoring et logs
# ==============================================================================

status: ## Affiche le statut des services
	@echo "📊 Statut des services:"
	@docker-compose ps

logs: ## Affiche les logs de tous les services
	@docker-compose logs -f

logs-api: ## Affiche les logs de l'API Gateway
	@docker-compose logs -f api-gateway

logs-mcp: ## Affiche les logs du serveur MCP
	@docker-compose logs -f mcp-server

logs-db: ## Affiche les logs de la base de données
	@docker-compose logs -f postgres

health: ## Vérification de santé des services
	@echo "🏥 Vérification de santé des services:"
	@echo ""
	@echo "PostgreSQL:"
	@docker-compose exec postgres pg_isready || echo "❌ PostgreSQL non disponible"
	@echo ""
	@echo "Redis:"
	@docker-compose exec redis redis-cli ping || echo "❌ Redis non disponible"
	@echo ""
	@echo "API Gateway:"
	@curl -s -f http://localhost:8080/health > /dev/null && echo "✅ API Gateway OK" || echo "❌ API Gateway non disponible"

# ==============================================================================
# Gestion des données
# ==============================================================================

db-migrate: ## Exécute les migrations de base de données
	@echo "🗃️ Exécution des migrations..."
	@docker-compose exec api-gateway python -m alembic upgrade head

db-shell: ## Ouvre un shell PostgreSQL
	@docker-compose exec postgres psql -U ${POSTGRES_USER:-osint_user} -d ${POSTGRES_DB:-osint_framework}

redis-cli: ## Ouvre un shell Redis
	@docker-compose exec redis redis-cli

# ==============================================================================
# Développement et tests
# ==============================================================================

test: ## Lance les tests
	@echo "🧪 Exécution des tests..."
	@python -m pytest tests/ -v

test-integration: ## Lance les tests d'intégration
	@echo "🧪 Tests d'intégration..."
	@python -m pytest tests/integration/ -v

test-docker: ## Lance les tests dans Docker
	@echo "🧪 Tests dans Docker..."
	@docker-compose -f docker-compose.test.yml up --build --abort-on-container-exit

lint: ## Vérifie le code avec les linters
	@echo "🔍 Vérification du code..."
	@black --check .
	@ruff check .
	@mypy .

format: ## Formate le code
	@echo "✨ Formatage du code..."
	@black .
	@ruff --fix .

# ==============================================================================
# Nettoyage et maintenance
# ==============================================================================

clean: ## Nettoie les containers et images inutilisés
	@echo "🧹 Nettoyage..."
	@docker-compose down -v --remove-orphans
	@docker system prune -f
	@docker volume prune -f

clean-all: ## Nettoyage complet (⚠️ supprime toutes les données)
	@echo "🧹 Nettoyage complet (données incluses)..."
	@read -p "Êtes-vous sûr? Cette action supprimera toutes les données. [y/N] " confirm && \
		if [ "$$confirm" = "y" ] || [ "$$confirm" = "Y" ]; then \
			docker-compose down -v --remove-orphans; \
			docker system prune -a -f; \
			docker volume prune -f; \
			echo "✅ Nettoyage complet terminé!"; \
		else \
			echo "❌ Nettoyage annulé."; \
		fi

reset: ## Reset complet et redémarrage
	@make clean-all
	@make build
	@make up

# ==============================================================================
# Utilitaires
# ==============================================================================

shell-api: ## Ouvre un shell dans le container API Gateway
	@docker-compose exec api-gateway /bin/bash

shell-mcp: ## Ouvre un shell dans le container MCP
	@docker-compose exec mcp-server /bin/bash

ports: ## Affiche les ports utilisés
	@echo "🔌 Ports utilisés par l'infrastructure:"
	@echo "  - API Gateway:    http://localhost:8080"
	@echo "  - MCP Server:     http://localhost:8081"
	@echo "  - WebSocket:      ws://localhost:8082"
	@echo "  - PostgreSQL:     localhost:5432"
	@echo "  - Redis:          localhost:6379"
	@echo "  - Prometheus:     http://localhost:9090 (si monitoring activé)"
	@echo "  - Grafana:        http://localhost:3000 (si monitoring activé)"
	@echo "  - Vault:          http://localhost:8200 (si security activé)"

install-deps: ## Installe les dépendances de développement
	@echo "📦 Installation des dépendances..."
	@pip install -e ".[dev]"
	@pre-commit install

# ==============================================================================
# Production
# ==============================================================================

prod-deploy: ## Déploie en production (nécessite configuration)
	@echo "🚀 Déploiement en production..."
	@echo "⚠️ Assurez-vous que toutes les variables d'environnement sont configurées"
	@ENVIRONMENT=production docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d

# Commande par défaut
.DEFAULT_GOAL := help