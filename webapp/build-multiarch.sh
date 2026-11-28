#!/bin/bash
# Multi-architecture Docker build script for Fairy Lights Controller

set -e

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Configuration
IMAGE_NAME="fairy-lights-controller"
VERSION="${1:-latest}"
REGISTRY="${DOCKER_REGISTRY:-}" # Optional: set to push to registry
PLATFORMS="${DOCKER_PLATFORMS:-linux/amd64,linux/arm64}"

echo -e "${GREEN}Building Fairy Lights Controller - Multi-architecture${NC}"
echo "Image: ${IMAGE_NAME}:${VERSION}"
echo "Platforms: ${PLATFORMS}"
echo ""

# Check if buildx is available
if ! docker buildx version &> /dev/null; then
    echo -e "${RED}Error: docker buildx is not available${NC}"
    echo "Please install Docker Desktop or enable buildx"
    exit 1
fi

# Create buildx builder if it doesn't exist
if ! docker buildx ls | grep -q multiarch-builder; then
    echo -e "${YELLOW}Creating buildx builder: multiarch-builder${NC}"
    docker buildx create --name multiarch-builder --driver docker-container --use
    docker buildx inspect --bootstrap
else
    echo -e "${YELLOW}Using existing buildx builder: multiarch-builder${NC}"
    docker buildx use multiarch-builder
fi

# Build arguments
BUILD_ARGS=""
TAGS=""
if [ -n "$REGISTRY" ]; then
    FULL_IMAGE="${REGISTRY}/${IMAGE_NAME}:${VERSION}"
    TAGS="--tag ${FULL_IMAGE}"
    if [ "$VERSION" != "latest" ]; then
        TAGS="${TAGS} --tag ${REGISTRY}/${IMAGE_NAME}:latest"
    fi
    BUILD_ARGS="--push"
    echo -e "${YELLOW}Will push to registry: ${REGISTRY}${NC}"
    echo -e "${YELLOW}Tags: ${VERSION}, latest${NC}"
else
    FULL_IMAGE="${IMAGE_NAME}:${VERSION}"
    TAGS="--tag ${FULL_IMAGE} --tag ${IMAGE_NAME}:latest"
    # Note: --load only works with single platform
    if [[ "$PLATFORMS" == *","* ]]; then
        echo -e "${YELLOW}Building for multiple platforms without registry${NC}"
        echo -e "${YELLOW}Images will be in buildx cache only (not loaded to docker)${NC}"
        echo -e "${RED}To use locally, either:${NC}"
        echo -e "${RED}  1. Set DOCKER_REGISTRY and push to a registry${NC}"
        echo -e "${RED}  2. Build for single platform with: docker build --platform linux/amd64 .${NC}"
        BUILD_ARGS=""
    else
        BUILD_ARGS="--load"
        echo -e "${YELLOW}Building for local use only${NC}"
    fi
fi

echo -e "${GREEN}Building multi-architecture image...${NC}"
docker buildx build \
    --platform ${PLATFORMS} \
    ${TAGS} \
    ${BUILD_ARGS} \
    --progress=plain \
    .

echo ""
echo -e "${GREEN}✓ Build complete!${NC}"
echo ""
echo "Image: ${FULL_IMAGE}"
echo ""
echo "To run locally:"
echo "  docker run -d -p 5002:5000 -v \$(pwd)/config.yaml:/app/config.yaml ${IMAGE_NAME}:${VERSION}"
echo ""
echo "Or use docker-compose:"
echo "  docker-compose up -d"
echo ""

if [ -n "$REGISTRY" ]; then
    echo "Image pushed to registry: ${REGISTRY}"
    echo "To pull on target machine:"
    echo "  docker pull ${FULL_IMAGE}"
    echo ""
fi
