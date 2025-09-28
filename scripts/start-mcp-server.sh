#!/bin/bash
# Script de démarrage du serveur MCP OSINT

set -e

echo "🚀 Démarrage du serveur MCP OSINT..."

# Vérification de l'environnement
if [ ! -f ".env" ]; then
    echo "⚠️ Fichier .env non trouvé. Utilisation des variables d'environnement par défaut."
    echo "📋 Copiez .env.example vers .env et configurez vos valeurs."
fi

# Vérification des dépendances
echo "🔍 Vérification des dépendances..."
python -c "import mcp.server.fastmcp" 2>/dev/null || {
    echo "❌ FastMCP non installé. Installation..."
    pip install fastmcp
}

# Vérification de la connectivité
echo "🔗 Vérification de la connectivité..."

# PostgreSQL
python -c "
import asyncio
from core.database import db_manager
async def check():
    result = await db_manager.check_connection()
    if not result:
        print('❌ PostgreSQL non accessible')
        exit(1)
    print('✅ PostgreSQL OK')
asyncio.run(check())
" || {
    echo "💡 Conseil: Lancez 'make up' pour démarrer l'infrastructure"
    exit 1
}

# Redis
python -c "
import asyncio
from core.cache import redis_manager
async def check():
    result = await redis_manager.ping()
    if not result:
        print('❌ Redis non accessible')
        exit(1)
    print('✅ Redis OK')
asyncio.run(check())
" || {
    echo "💡 Conseil: Vérifiez que Redis est démarré"
    exit 1
}

# Docker (optionnel)
docker info >/dev/null 2>&1 && echo "✅ Docker OK" || echo "⚠️ Docker non accessible (fonctionnalités limitées)"

echo "🎯 Démarrage du serveur MCP sur ${MCP_SERVER_HOST:-localhost}:${MCP_SERVER_PORT:-8081}"
echo "📊 Environnement: ${ENVIRONMENT:-development}"
echo "🔧 Mode debug: ${DEBUG:-false}"

# Démarrage du serveur
export PYTHONPATH="${PYTHONPATH}:$(pwd)"
exec python -m modules.mcp.server