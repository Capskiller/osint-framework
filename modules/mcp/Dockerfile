# Dockerfile pour le serveur MCP OSINT
FROM osint/base:latest

# Métadonnées
LABEL description="Serveur MCP pour l'intégration Claude avec le framework OSINT"
LABEL version="1.0.0"

# Variables d'environnement spécifiques
ENV OSINT_MODULE_TYPE="mcp-server" \
    MCP_SERVER_PORT=8081 \
    PYTHONPATH=/app

# Installation des dépendances spécifiques au MCP
USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
    # Dépendances pour Docker client
    docker.io \
    && rm -rf /var/lib/apt/lists/*

# Retour à l'utilisateur osint
USER osint

# Copie des fichiers du projet
COPY --chown=osint:osint core/ /app/core/
COPY --chown=osint:osint modules/mcp/ /app/modules/mcp/
COPY --chown=osint:osint pyproject.toml /app/

# Installation des dépendances Python spécifiques
COPY --chown=osint:osint requirements-mcp.txt /app/
RUN pip install --user --no-cache-dir -r requirements-mcp.txt

# Configuration de santé
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD python -c "import asyncio; from core.cache import redis_manager; asyncio.run(redis_manager.ping())" || exit 1

# Exposition du port MCP
EXPOSE 8081

# Variables d'environnement par défaut
ENV MCP_SERVER_HOST=0.0.0.0 \
    MCP_SERVER_NAME=osint-framework \
    LOG_LEVEL=INFO

# Point d'entrée
CMD ["python", "-m", "modules.mcp.server"]