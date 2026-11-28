#!/bin/bash
# Quick script to build and push to Docker registry

set -e

# Configuration
REGISTRY="${1}"
VERSION="${2:-latest}"

if [ -z "$REGISTRY" ]; then
    echo "Usage: $0 <registry> [version]"
    echo ""
    echo "Examples:"
    echo "  $0 yourusername              # Push to Docker Hub as yourusername/fairy-lights-controller:latest"
    echo "  $0 yourusername v1.0.0       # Push with version tag v1.0.0"
    echo "  $0 ghcr.io/yourusername      # Push to GitHub Container Registry"
    echo "  $0 registry.example.com      # Push to private registry"
    echo ""
    exit 1
fi

echo "Building and pushing to: ${REGISTRY}"
echo "Version: ${VERSION}"
echo ""

# Login check
echo "Checking Docker login status..."
if ! docker info &>/dev/null; then
    echo "Error: Docker is not running"
    exit 1
fi

# Prompt for login if needed (for Docker Hub)
if [[ "$REGISTRY" != *"."* ]]; then
    echo "Note: For Docker Hub, make sure you're logged in with: docker login"
    read -p "Press Enter to continue or Ctrl+C to abort..."
fi

# Build and push
export DOCKER_REGISTRY="$REGISTRY"
./build-multiarch.sh "$VERSION"
