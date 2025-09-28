# Image base optimisée pour modules OSINT
# Architecture multi-stage pour réduire la taille finale

FROM python:3.11-slim-bookworm AS builder

# Variables d'environnement pour le build
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Installation des dépendances de build uniquement
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

# Création du répertoire de travail
WORKDIR /build

# Copie et installation des dépendances Python
COPY requirements-base.txt .
RUN pip install --user --no-cache-dir -r requirements-base.txt

# =============================================================================
# Image finale runtime
FROM python:3.11-slim-bookworm AS osint-base

# Labels pour la documentation
LABEL maintainer="OSINT Framework Team"
LABEL description="Image de base pour modules OSINT dockerisés"
LABEL version="1.0.0"

# Variables d'environnement pour runtime
ENV PYTHONPATH=/app \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/home/osint/.local/bin:$PATH"

# Installation des outils système essentiels pour OSINT
RUN apt-get update && apt-get install -y --no-install-recommends \
    # Outils réseau de base
    curl \
    wget \
    git \
    ca-certificates \
    # Outils DNS et réseau
    dnsutils \
    netcat-openbsd \
    iputils-ping \
    traceroute \
    # Outils OSINT
    nmap \
    whois \
    # Utilitaires système
    jq \
    procps \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* \
    && rm -rf /tmp/* \
    && rm -rf /var/tmp/*

# Création de l'utilisateur non-root pour la sécurité
RUN groupadd -r osint --gid=1000 && \
    useradd -r -g osint --uid=1000 --home-dir=/home/osint --shell=/bin/bash osint && \
    mkdir -p /home/osint/.local && \
    chown -R osint:osint /home/osint

# Création du répertoire de travail
WORKDIR /app
RUN chown osint:osint /app

# Copie des dépendances Python depuis le builder
COPY --from=builder --chown=osint:osint /root/.local /home/osint/.local

# Création des répertoires nécessaires
RUN mkdir -p /app/logs /app/data /app/config && \
    chown -R osint:osint /app

# Basculement vers l'utilisateur non-root
USER osint

# Configuration par défaut
ENV OSINT_MODULE_NAME="base" \
    OSINT_LOG_LEVEL="INFO" \
    OSINT_OUTPUT_FORMAT="json"

# Répertoire de travail par défaut
WORKDIR /app

# Health check par défaut (à surcharger dans les modules spécialisés)
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import sys; sys.exit(0)" || exit 1

# Point d'entrée par défaut (à surcharger dans les modules)
CMD ["python", "-c", "print('OSINT Base Image - Ready')"]