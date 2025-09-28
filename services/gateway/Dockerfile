# Dockerfile pour l'API Gateway OSINT
FROM osint/base:latest

# Métadonnées
LABEL description="API Gateway pour le framework OSINT"
LABEL version="1.0.0"

# Variables d'environnement spécifiques
ENV OSINT_MODULE_TYPE="api-gateway" \
    API_GATEWAY_PORT=8080 \
    PYTHONPATH=/app

# Copie des fichiers du projet
COPY --chown=osint:osint core/ /app/core/
COPY --chown=osint:osint backend/ /app/backend/
COPY --chown=osint:osint services/gateway/ /app/services/gateway/
COPY --chown=osint:osint pyproject.toml /app/

# Installation des dépendances spécifiques à l'API Gateway
USER osint
RUN pip install --user --no-cache-dir \
    fastapi[all]>=0.104.0 \
    uvicorn[standard]>=0.24.0 \
    python-jose[cryptography]>=3.3.0 \
    passlib[bcrypt]>=1.7.4

# Configuration de santé
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:8080/health || exit 1

# Exposition du port API Gateway
EXPOSE 8080

# Variables d'environnement par défaut
ENV API_GATEWAY_HOST=0.0.0.0 \
    LOG_LEVEL=INFO

# Point d'entrée
CMD ["python", "-m", "services.gateway.main"]