#!/usr/bin/env bash
#
# Build and push PortainerBro Docker image to registry
#
# Usage:
#   ./build-and-push.sh [version] [registry]
#   ./build-and-push.sh 1.0.0
#   ./build-and-push.sh latest dreg.fifer.dev
#

set -euo pipefail

# Configuration
VERSION="${1:-latest}"
REGISTRY="${2:-dreg.fifer.dev}"
IMAGE_NAME="portainerbro"
FULL_IMAGE_NAME="${REGISTRY}/${IMAGE_NAME}"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
CYAN='\033[0;36m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Helper functions
print_step() {
    echo -e "\n${CYAN}==> $1${NC}"
}

print_success() {
    echo -e "${GREEN}✓ $1${NC}"
}

print_error() {
    echo -e "${RED}✗ $1${NC}"
}

print_info() {
    echo -e "${YELLOW}$1${NC}"
}

# Check Docker availability
print_step "Checking Docker availability..."
if ! command -v docker &> /dev/null; then
    print_error "Docker is not installed or not in PATH"
    exit 1
fi

if ! docker version &> /dev/null; then
    print_error "Docker is not running"
    exit 1
fi

DOCKER_VERSION=$(docker version --format '{{.Server.Version}}')
print_success "Docker is available (version: $DOCKER_VERSION)"

# Check if we're in the correct directory
if [[ ! -f "app.py" ]] || [[ ! -f "Dockerfile" ]]; then
    print_error "app.py or Dockerfile not found. Please run this script from the PortainerBro directory."
    exit 1
fi

# Build the image
print_step "Building Docker image..."
echo "Image: $FULL_IMAGE_NAME"
echo "Tags: latest${VERSION:+, $VERSION}"

if ! docker build -t "${FULL_IMAGE_NAME}:latest" -t "${FULL_IMAGE_NAME}:${VERSION}" .; then
    print_error "Failed to build Docker image"
    exit 1
fi
print_success "Image built successfully"

# Check registry access
print_step "Checking registry access..."
echo "Registry: $REGISTRY (authentication will be handled automatically if required)"

# Push the image(s)
print_step "Pushing image to registry..."

# Push latest tag
echo "Pushing ${FULL_IMAGE_NAME}:latest..."
if ! docker push "${FULL_IMAGE_NAME}:latest"; then
    print_error "Failed to push latest tag"
    exit 1
fi
print_success "Pushed latest tag"

# Push version tag if not "latest"
if [[ "$VERSION" != "latest" ]]; then
    echo "Pushing ${FULL_IMAGE_NAME}:${VERSION}..."
    if ! docker push "${FULL_IMAGE_NAME}:${VERSION}"; then
        print_error "Failed to push version tag"
        exit 1
    fi
    print_success "Pushed version tag: $VERSION"
fi

# Summary
print_step "Build and push completed successfully!"
echo ""
print_info "Image details:"
echo "  Registry: $REGISTRY"
echo "  Image: $IMAGE_NAME"
echo "  Tags: latest${VERSION:+, $VERSION}"
echo ""
print_info "To use this image in your docker-compose.yml:"
echo "  image: ${FULL_IMAGE_NAME}:latest"
echo ""
print_info "To pull on another machine:"
echo "  docker pull ${FULL_IMAGE_NAME}:latest"
