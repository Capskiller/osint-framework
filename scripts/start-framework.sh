#!/bin/bash
# Script de démarrage complet du framework OSINT

set -e

echo "🚀 Démarrage du Framework OSINT"
echo "================================"

# Configuration
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

# Couleurs pour le terminal
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Fonction d'affichage avec couleur
print_status() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Vérification des prérequis
print_status "Vérification des prérequis..."

# Docker
if ! command -v docker &> /dev/null; then
    print_error "Docker n'est pas installé"
    exit 1
fi

# Docker Compose
if ! command -v docker-compose &> /dev/null; then
    print_error "Docker Compose n'est pas installé"
    exit 1
fi

# Python
if ! command -v python &> /dev/null; then
    print_error "Python n'est pas installé"
    exit 1
fi

print_success "Prérequis vérifiés"

# Vérification du fichier .env
if [ ! -f ".env" ]; then
    print_warning "Fichier .env non trouvé, création depuis .env.example"
    if [ -f ".env.example" ]; then
        cp .env.example .env
        print_warning "Veuillez configurer vos variables dans .env avant de continuer"
        echo "Appuyez sur Entrée après avoir configuré .env..."
        read
    else
        print_error "Fichier .env.example non trouvé"
        exit 1
    fi
fi

# Construction des images Docker
print_status "Construction de l'image de base OSINT..."
chmod +x docker/base/build.sh
./docker/base/build.sh

if [ $? -eq 0 ]; then
    print_success "Image de base construite avec succès"
else
    print_error "Échec de construction de l'image de base"
    exit 1
fi

# Démarrage de l'infrastructure
print_status "Démarrage de l'infrastructure (PostgreSQL, Redis)..."
docker-compose up -d postgres redis

# Attente que les services soient prêts
print_status "Attente que les services soient prêts..."
sleep 10

# Vérification de PostgreSQL
print_status "Vérification de PostgreSQL..."
for i in {1..30}; do
    if docker-compose exec -T postgres pg_isready -U ${POSTGRES_USER:-osint_user} &> /dev/null; then
        print_success "PostgreSQL est prêt"
        break
    fi
    echo -n "."
    sleep 2
done

# Vérification de Redis
print_status "Vérification de Redis..."
for i in {1..30}; do
    if docker-compose exec -T redis redis-cli ping &> /dev/null; then
        print_success "Redis est prêt"
        break
    fi
    echo -n "."
    sleep 2
done

# Installation des dépendances Python
print_status "Installation des dépendances Python..."
pip install -e ".[dev]"

# Initialisation de la base de données
print_status "Initialisation de la base de données..."
python -c "
import asyncio
from core.database import init_database
asyncio.run(init_database())
print('Base de données initialisée')
"

# Chargement des modules par défaut
print_status "Chargement des modules OSINT par défaut..."
python -c "
import asyncio
from core.utils.module_loader import load_default_modules
asyncio.run(load_default_modules())
print('Modules par défaut chargés')
"

# Démarrage des services
print_status "Démarrage de l'API Gateway..."
docker-compose up -d api-gateway

print_status "Démarrage du serveur MCP..."
docker-compose up -d mcp-server

print_status "Démarrage du serveur WebSocket..."
docker-compose up -d websocket-server

# Attente et vérification
sleep 5

# Vérification des services
print_status "Vérification des services..."

# API Gateway
if curl -s -f http://localhost:8080/health > /dev/null; then
    print_success "API Gateway démarré (http://localhost:8080)"
else
    print_warning "API Gateway non accessible"
fi

# Serveur MCP
if nc -z localhost 8081 2>/dev/null; then
    print_success "Serveur MCP démarré (localhost:8081)"
else
    print_warning "Serveur MCP non accessible"
fi

# WebSocket
if nc -z localhost 8082 2>/dev/null; then
    print_success "Serveur WebSocket démarré (localhost:8082)"
else
    print_warning "Serveur WebSocket non accessible"
fi

# Affichage du statut final
echo ""
echo "🎉 Framework OSINT démarré avec succès !"
echo "========================================"
echo ""
echo "📊 Services disponibles :"
echo "  • API Gateway:    http://localhost:8080"
echo "  • Documentation:  http://localhost:8080/docs"
echo "  • Health Check:   http://localhost:8080/health"
echo "  • Serveur MCP:    localhost:8081"
echo "  • WebSocket:      ws://localhost:8082"
echo "  • PostgreSQL:     localhost:5432"
echo "  • Redis:          localhost:6379"
echo ""
echo "🔧 Commandes utiles :"
echo "  • make status     - Afficher le statut des services"
echo "  • make logs       - Voir les logs"
echo "  • make down       - Arrêter tous les services"
echo "  • make clean      - Nettoyer les containers"
echo ""
echo "📚 Configuration Claude Desktop :"
echo "  Copiez le contenu de claude-desktop-config.json"
echo "  dans votre configuration Claude Desktop MCP"
echo ""
echo "🚀 Le framework est prêt pour l'orchestration Claude !"
echo ""

# Test rapide de l'API
print_status "Test rapide de l'API..."
curl -s http://localhost:8080/ | python -m json.tool || print_warning "Impossible de tester l'API"

print_success "Démarrage terminé !"