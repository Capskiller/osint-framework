# Dockerfile pour le module DNS OSINT
FROM osint/base:latest

# Métadonnées
LABEL maintainer="OSINT Framework Team"
LABEL description="Module DNS pour le Framework OSINT"

# Copier le code
COPY --chown=osint:osint core/ /app/core/
COPY --chown=osint:osint modules/osint/dns/ /app/modules/osint/dns/

# Installer les dépendances DNS
RUN pip install --user --no-cache-dir \
    dnspython>=2.4.0 \
    python-whois>=0.8.0 \
    redis[hiredis]>=5.0.0

# Variables d'environnement
ENV MODULE_NAME=dns
ENV PYTHONPATH=/app

# Point d'entrée
WORKDIR /app
CMD ["python", "-m", "modules.osint.dns.main"]