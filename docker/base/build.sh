#!/bin/bash
# Script de build pour l'image Docker OSINT de base

set -e

# Configuration
IMAGE_NAME="osint/base"
TAG="latest"
DOCKERFILE_PATH="docker/base/Dockerfile"

echo "🔧 Build de l'image Docker OSINT de base..."
echo "📦 Image: ${IMAGE_NAME}:${TAG}"

# Vérification que nous sommes dans le bon répertoire
if [ ! -f "requirements-base.txt" ]; then
    echo "❌ Erreur: requirements-base.txt non trouvé. Exécutez depuis la racine du projet."
    exit 1
fi

# Build de l'image avec optimisations
docker build \
    --file "${DOCKERFILE_PATH}" \
    --tag "${IMAGE_NAME}:${TAG}" \
    --tag "${IMAGE_NAME}:$(date +%Y%m%d)" \
    --build-arg BUILDKIT_INLINE_CACHE=1 \
    --progress=plain \
    .

echo "✅ Build terminé avec succès!"
echo "🐳 Image disponible: ${IMAGE_NAME}:${TAG}"

# Affichage des informations sur l'image
echo "📊 Taille de l'image:"
docker images "${IMAGE_NAME}:${TAG}" --format "table {{.Repository}}\t{{.Tag}}\t{{.Size}}"

# Test rapide de l'image
echo "🧪 Test de l'image..."
docker run --rm "${IMAGE_NAME}:${TAG}" python --version
docker run --rm "${IMAGE_NAME}:${TAG}" nmap --version | head -2

echo "🎉 L'image OSINT de base est prête à l'utilisation!"